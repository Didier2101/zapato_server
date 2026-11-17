import math
import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.coincidencia import Coincidencia
from app.modelos.credencial import Credencial
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.usuario import Usuario
from app.servicios.cursos import experto_habilitado_para_empresas
from app.servicios.comercial import calcular_estimacion, obtener_configuracion
from app.servicios.perfil_tecnico import indexar_perfil_tecnico

_TOKEN = re.compile(r"[a-z][a-z0-9]{1,}")
_PATRON_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.IGNORECASE)
_PATRON_TELEFONO = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
_PATRON_IDENTIFICACION = re.compile(r"(?<!\w)\d{6,12}(?!\w)")
UMBRAL_COINCIDENCIA = 15.0
_STOPWORDS = {
    "a", "al", "de", "del", "el", "en", "es", "la", "las", "lo", "los", "o",
    "y", "un", "una", "uno", "unos", "unas", "para", "con", "por", "que",
    "como", "desde", "sobre", "entre", "este", "esta", "estos", "estas", "sus",
}


def _normalizar(texto: str) -> str:
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.casefold())
        if not unicodedata.combining(caracter)
    )


def anonimizar_texto_necesidad(
    sesion: Session, necesidad: Necesidad, texto: str
) -> str:
    empresa = sesion.get(PerfilEmpresa, necesidad.empresa_id)
    if empresa is not None:
        for dato_privado in (
            empresa.razon_social,
            empresa.nit,
            empresa.nombre_contacto,
            empresa.telefono_contacto,
            empresa.direccion,
        ):
            if dato_privado and dato_privado.strip():
                texto = re.sub(
                    rf"(?<!\w){re.escape(dato_privado.strip())}(?!\w)",
                    "dato reservado",
                    texto,
                    flags=re.IGNORECASE,
                )
    texto = _PATRON_EMAIL.sub("dato reservado", texto)
    texto = _PATRON_TELEFONO.sub("dato reservado", texto)
    return _PATRON_IDENTIFICACION.sub("dato reservado", texto)


def _terminos(texto: str) -> Counter[str]:
    return Counter(
        token
        for token in _TOKEN.findall(_normalizar(texto))
        if token not in _STOPWORDS
    )


def _vector_tfidf(
    terminos: Counter[str], frecuencia_documental: Counter[str], total: int
) -> dict[str, float]:
    return {
        termino: (1 + math.log(conteo))
        * (math.log((total + 1) / (frecuencia_documental[termino] + 1)) + 1)
        for termino, conteo in terminos.items()
    }


def _coseno(izquierdo: dict[str, float], derecho: dict[str, float]) -> float:
    norma_izquierda = math.sqrt(sum(valor * valor for valor in izquierdo.values()))
    norma_derecha = math.sqrt(sum(valor * valor for valor in derecho.values()))
    if not norma_izquierda or not norma_derecha:
        return 0.0
    producto = sum(
        valor * derecho.get(termino, 0.0) for termino, valor in izquierdo.items()
    )
    return producto / (norma_izquierda * norma_derecha)


def _requisitos_cumplidos(
    sesion: Session, necesidad: Necesidad, perfil: PerfilExperto
) -> bool:
    if necesidad.experiencia_minima is not None and (
        perfil.anos_experiencia is None
        or perfil.anos_experiencia < necesidad.experiencia_minima
    ):
        return False
    if (
        necesidad.fecha_inicio is not None
        and necesidad.tipo_duracion is not None
        and necesidad.cantidad_duracion is not None
    ):
        if necesidad.hora_inicio is None:
            return False
        if necesidad.tipo_duracion == "dias":
            if necesidad.hora_fin is None:
                return False
            dias_horario = necesidad.cantidad_duracion + int(
                necesidad.hora_fin <= necesidad.hora_inicio
            )
        else:
            minutos_inicio = (
                necesidad.hora_inicio.hour * 60 + necesidad.hora_inicio.minute
            )
            dias_horario = 1 + int(
                minutos_inicio + necesidad.cantidad_duracion * 60 > 24 * 60
            )
        dias_solicitados = {
            (necesidad.fecha_inicio + timedelta(days=offset)).weekday()
            for offset in range(dias_horario)
        }
        if not dias_solicitados.issubset(set(perfil.dias_disponibles or [])):
            return False
        if (
            necesidad.presupuesto_minimo is not None
            or necesidad.presupuesto_maximo is not None
        ):
            valor_estimado = calcular_valor_estimado(perfil, necesidad)
            if valor_estimado is None:
                return False
            valor_estimado = calcular_estimacion(valor_estimado, obtener_configuracion(sesion))[0].total
            if (
                necesidad.presupuesto_minimo is not None
                and valor_estimado < necesidad.presupuesto_minimo
            ):
                return False
            if (
                necesidad.presupuesto_maximo is not None
                and valor_estimado > necesidad.presupuesto_maximo
            ):
                return False
    if necesidad.certificaciones_requeridas:
        certificaciones_verificadas = {
            _normalizar(nombre).strip()
            for nombre in sesion.scalars(
                select(Credencial.nombre_documento).where(
                    Credencial.experto_id == perfil.id,
                    Credencial.tipo.in_(("certificacion", "certificacion_adicional")),
                    Credencial.estado == "verificado",
                    (Credencial.vence_el.is_(None))
                    | (Credencial.vence_el >= date.today()),
                )
            ).all()
            if nombre
        }
        if any(
            _normalizar(valor).strip() not in certificaciones_verificadas
            for valor in necesidad.certificaciones_requeridas
        ):
            return False
    if necesidad.requiere_tarjeta_profesional:
        tarjeta = sesion.scalar(
            select(Credencial.id).where(
                Credencial.experto_id == perfil.id,
                Credencial.tipo == "tarjeta_profesional",
                Credencial.estado == "verificado",
                (Credencial.vence_el.is_(None))
                | (Credencial.vence_el >= date.today()),
            )
        )
        if tarjeta is None:
            return False
    if necesidad.modalidad in {"presencial", "hibrida"}:
        if not necesidad.ciudad:
            return False
        if (
            not perfil.ciudad
            or _normalizar(perfil.ciudad).strip()
            != _normalizar(necesidad.ciudad).strip()
        ):
            return False
    return True


def calcular_valor_estimado(
    perfil: PerfilExperto, necesidad: Necesidad
) -> Decimal | None:
    if necesidad.tipo_duracion == "horas":
        tarifa = perfil.tarifa_por_hora
    elif necesidad.tipo_duracion == "dias":
        tarifa = perfil.tarifa_por_dia
    else:
        return None
    if tarifa is None or necesidad.cantidad_duracion is None:
        return None
    return tarifa * necesidad.cantidad_duracion


def calcular_coincidencias(sesion: Session, necesidad: Necesidad) -> list[Coincidencia]:
    candidatos = list(
        sesion.execute(
            select(PerfilExperto, Usuario)
            .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
            .where(
                PerfilExperto.estado_verificacion == "verificado",
                Usuario.activo.is_(True),
            )
        ).all()
    )
    elegibles: list[tuple[PerfilExperto, PerfilTecnicoIndexado]] = []
    for perfil, usuario in candidatos:
        if not experto_habilitado_para_empresas(sesion, perfil):
            continue
        if not _requisitos_cumplidos(sesion, necesidad, perfil):
            continue
        indice = sesion.scalar(
            select(PerfilTecnicoIndexado).where(
                PerfilTecnicoIndexado.experto_id == perfil.id
            )
        )
        if indice is None:
            indice = indexar_perfil_tecnico(sesion, perfil, usuario)
        elegibles.append((perfil, indice))
    if not elegibles:
        _marcar_coincidencias_no_elegibles(sesion, necesidad, set())
        return []

    empresa = sesion.get(PerfilEmpresa, necesidad.empresa_id)
    texto_necesidad = " ".join(
        [
            necesidad.titulo,
            necesidad.descripcion,
            *(necesidad.requisitos_obligatorios or []),
            *(necesidad.certificaciones_requeridas or []),
            empresa.sector if empresa and empresa.sector else "",
        ]
    )
    terminos_necesidad = _terminos(texto_necesidad)
    corpus = [
        Counter(indice.terminos)
        for _, indice in elegibles
    ] + [terminos_necesidad]
    frecuencia_documental = Counter(
        termino for documento in corpus for termino in set(documento)
    )
    total_documentos = len(corpus)
    vector_necesidad = _vector_tfidf(
        terminos_necesidad, frecuencia_documental, total_documentos
    )
    sesion.flush()

    resultados: list[tuple[float, PerfilExperto, PerfilTecnicoIndexado, list[dict[str, str]]]] = []
    for perfil, indice in elegibles:
        terminos_perfil = Counter(indice.terminos)
        vector_perfil = _vector_tfidf(
            terminos_perfil, frecuencia_documental, total_documentos
        )
        similitud = _coseno(vector_perfil, vector_necesidad)
        coincidencias_terminos = sorted(
            set(terminos_perfil) & set(terminos_necesidad),
            key=lambda termino: (terminos_necesidad[termino], termino),
            reverse=True,
        )[:5]
        porcentaje = similitud * 100
        if porcentaje < UMBRAL_COINCIDENCIA:
            continue
        justificacion = [
            {
                "tipo": "similitud_textual",
                "detalle": (
                    "Coincide en: " + ", ".join(coincidencias_terminos)
                    if coincidencias_terminos
                    else "Coincidencia técnica entre la necesidad y el perfil."
                ),
            }
        ]
        if necesidad.experiencia_minima is not None:
            justificacion.append(
                {
                    "tipo": "experiencia",
                    "detalle": (
                        f"Cumple el mínimo de {necesidad.experiencia_minima} años "
                        f"con {perfil.anos_experiencia} años declarados y verificados."
                    ),
                }
            )
        if necesidad.certificaciones_requeridas:
            justificacion.append(
                {
                    "tipo": "certificaciones",
                    "detalle": (
                        "Cumple las certificaciones obligatorias con credenciales "
                        "revisadas y vigentes."
                    ),
                }
            )
        if necesidad.fecha_inicio is not None:
            justificacion.append(
                {
                    "tipo": "disponibilidad",
                    "detalle": "Está disponible en los días solicitados.",
                }
            )
        valor_estimado = calcular_valor_estimado(perfil, necesidad)
        if valor_estimado is not None:
            justificacion.append(
                {
                    "tipo": "tarifa",
                    "detalle": (
                        f"Tarifa estimada para la duración solicitada: "
                        f"{valor_estimado:.2f} COP."
                    ),
                }
            )
        resultados.append((porcentaje, perfil, indice, justificacion))

    resultados.sort(key=lambda elemento: elemento[0], reverse=True)
    coincidencias: list[Coincidencia] = []
    for porcentaje, perfil, _, justificacion in resultados:
        coincidencia = sesion.scalar(
            select(Coincidencia).where(
                Coincidencia.necesidad_id == necesidad.id,
                Coincidencia.experto_id == perfil.id,
            )
        )
        if coincidencia is None:
            coincidencia = Coincidencia(
                id=uuid4(),
                necesidad_id=necesidad.id,
                experto_id=perfil.id,
                porcentaje=Decimal(f"{porcentaje:.2f}"),
                justificacion=justificacion,
                estado="pendiente_revision",
            )
            sesion.add(coincidencia)
        else:
            coincidencia.porcentaje = Decimal(f"{porcentaje:.2f}")
            coincidencia.justificacion = justificacion
            if coincidencia.estado not in {
                "empresa_selecciono",
                "pendiente_aceptacion",
                "no_seleccionado",
            }:
                coincidencia.estado = "pendiente_revision"
        coincidencias.append(coincidencia)
    _marcar_coincidencias_no_elegibles(
        sesion, necesidad, {coincidencia.id for coincidencia in coincidencias}
    )
    sesion.flush()
    return coincidencias


def _marcar_coincidencias_no_elegibles(
    sesion: Session, necesidad: Necesidad, ids_elegibles: set[UUID]
) -> None:
    existentes = sesion.scalars(
        select(Coincidencia).where(Coincidencia.necesidad_id == necesidad.id)
    ).all()
    for coincidencia in existentes:
        if (
            coincidencia.id not in ids_elegibles
            and coincidencia.estado not in {
                "empresa_selecciono",
                "pendiente_aceptacion",
            }
        ):
            coincidencia.porcentaje = Decimal("0")
            coincidencia.estado = "no_elegible"


def recalcular_coincidencias_solicitadas(sesion: Session) -> None:
    necesidades = sesion.scalars(
        select(Necesidad).where(
            Necesidad.estado == "publicada",
            Necesidad.busqueda_expertos_en.is_not(None),
        )
    ).all()
    for necesidad in necesidades:
        calcular_coincidencias(sesion, necesidad)


def listar_coincidencias_administracion(
    sesion: Session, necesidad_id: UUID
) -> list[tuple[Coincidencia, PerfilExperto, PerfilTecnicoIndexado]]:
    necesidad = sesion.get(Necesidad, necesidad_id)
    if necesidad is None or necesidad.busqueda_expertos_en is None:
        return []
    return listar_coincidencias_elegibles(sesion, necesidad)


def listar_coincidencias_elegibles(
    sesion: Session,
    necesidad: Necesidad,
    *,
    limite: int | None = None,
) -> list[tuple[Coincidencia, PerfilExperto, PerfilTecnicoIndexado]]:
    if necesidad.busqueda_expertos_en is None:
        return []
    resultado = sesion.execute(
        select(Coincidencia, PerfilExperto, PerfilTecnicoIndexado, Usuario)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .join(
            PerfilTecnicoIndexado,
            PerfilTecnicoIndexado.experto_id == PerfilExperto.id,
        )
        .where(
            Coincidencia.necesidad_id == necesidad.id,
            PerfilExperto.estado_verificacion == "verificado",
            Usuario.activo.is_(True),
            Coincidencia.porcentaje >= UMBRAL_COINCIDENCIA,
        )
        .order_by(Coincidencia.porcentaje.desc())
    ).all()
    elegibles = [
        (coincidencia, perfil, indice)
        for coincidencia, perfil, indice, _ in resultado
        if experto_habilitado_para_empresas(sesion, perfil)
        and _requisitos_cumplidos(sesion, necesidad, perfil)
    ]
    elegibles.sort(key=lambda fila: fila[0].porcentaje, reverse=True)
    return elegibles[:limite] if limite is not None else elegibles


def listar_recomendaciones_experto(
    sesion: Session, perfil: PerfilExperto
) -> list[tuple[Coincidencia, Necesidad]]:
    return list(
        sesion.execute(
            select(Coincidencia, Necesidad)
            .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
            .where(
                Coincidencia.experto_id == perfil.id,
                Necesidad.busqueda_expertos_en.is_not(None),
                Coincidencia.porcentaje >= UMBRAL_COINCIDENCIA,
                Coincidencia.estado.in_(
                    (
                        "pendiente_revision",
                        "pendiente_aceptacion",
                        "empresa_selecciono",
                    )
                ),
                Necesidad.estado == "publicada",
            )
            .order_by(
                Coincidencia.porcentaje.desc(),
                Necesidad.fecha_inicio.asc(),
            )
        ).all()
    )
