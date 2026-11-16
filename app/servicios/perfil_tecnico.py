import re
import unicodedata
from io import BytesIO
from collections import Counter
from uuid import uuid4

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.credencial import Credencial
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.usuario import Usuario
from app.servicios.documentos import leer_pdf_privado

_PATRON_TOKEN = re.compile(r"[a-z][a-z0-9]{1,}")
_PATRON_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.IGNORECASE)
_PATRON_TELEFONO = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
_PATRON_IDENTIFICACION = re.compile(r"(?<!\w)\d{6,12}(?!\w)")
_STOPWORDS = {
    "a", "al", "de", "del", "el", "en", "es", "la", "las", "lo", "los", "o",
    "y", "un", "una", "uno", "unos", "unas", "para", "con", "por", "que",
    "como", "desde", "sobre", "entre", "este", "esta", "estos", "estas", "sus",
    "ser", "fue", "son", "han", "tiene", "tener", "anos", "ano", "experiencia",
    "profesional", "profesionales", "empresa", "empresas", "trabajo", "servicio",
    "servicios", "realizado", "realiza", "responsable", "especialista",
}


def _normalizar(texto: str) -> str:
    return "".join(
        caracter
        for caracter in unicodedata.normalize("NFKD", texto.casefold())
        if not unicodedata.combining(caracter)
    )


def _sanear_texto(texto: str, usuario: Usuario) -> str:
    texto = _PATRON_EMAIL.sub(" ", texto)
    texto = _PATRON_TELEFONO.sub(" ", texto)
    texto = _PATRON_IDENTIFICACION.sub(" ", texto)
    nombre_completo = " ".join(
        parte for parte in (usuario.nombres or "", usuario.apellidos or "") if parte
    )
    texto = _normalizar(texto)
    for dato_personal in (
        usuario.correo,
        nombre_completo,
        usuario.nombres or "",
        usuario.apellidos or "",
    ):
        if dato_personal.strip():
            texto = texto.replace(_normalizar(dato_personal), " ")
    return texto


def _texto_pdf_tecnico(
    sesion: Session, perfil: PerfilExperto, usuario: Usuario
) -> tuple[list[str], int]:
    consulta = select(Credencial).where(
        Credencial.experto_id == perfil.id,
        Credencial.estado == "verificado",
        Credencial.tipo.in_(
            ("titulo", "certificacion", "certificacion_adicional", "estudio_adicional")
        ),
    )
    documentos = list(sesion.scalars(consulta).all())
    terminos: list[str] = []
    documentos_leidos = 0
    for documento in documentos:
        lector = PdfReader(BytesIO(leer_pdf_privado(documento.clave_almacenamiento)))
        texto = " ".join(
            pagina.extract_text() or "" for pagina in lector.pages[:30]
        )[:50000]
        if not texto.strip():
            continue
        documentos_leidos += 1
        texto = _normalizar(_sanear_texto(texto, usuario))
        terminos.extend(
            token
            for token in _PATRON_TOKEN.findall(texto)
            if token not in _STOPWORDS and not token.isdigit()
        )
    return terminos, documentos_leidos


def indexar_perfil_tecnico(
    sesion: Session, perfil: PerfilExperto, usuario: Usuario
) -> PerfilTecnicoIndexado:
    terminos_pdf, documentos_leidos = _texto_pdf_tecnico(sesion, perfil, usuario)
    formacion_adicional = [
        " ".join(
            valor
            for valor in (
                documento.nombre_documento,
                documento.nivel_academico,
                documento.institucion,
                str(documento.anio_graduacion) if documento.anio_graduacion else None,
            )
            if valor
        )
        for documento in sesion.scalars(
            select(Credencial).where(
                Credencial.experto_id == perfil.id,
                Credencial.tipo == "estudio_adicional",
                Credencial.estado == "verificado",
            )
        ).all()
    ]
    hoja_vida = {
        "titulo_profesional": perfil.titulo_profesional,
        "resumen_tecnico": (
            _sanear_texto(perfil.resumen_tecnico, usuario)
            if perfil.resumen_tecnico
            else None
        ),
        "sectores": perfil.sectores or [],
        "especialidades": perfil.especialidades or [],
        "certificaciones": perfil.certificaciones or [],
        "anos_experiencia": perfil.anos_experiencia,
        "nivel_academico": perfil.nivel_academico,
        "programa_academico": perfil.programa_academico,
        "anio_graduacion": perfil.anio_graduacion,
        "formacion_adicional": formacion_adicional,
    }
    texto_perfil = " ".join(
        str(valor)
        for clave, valor in hoja_vida.items()
        if clave != "anio_graduacion" and valor is not None
    )
    texto_perfil = _normalizar(texto_perfil)
    terminos_perfil = [
        token
        for token in _PATRON_TOKEN.findall(texto_perfil)
        if token not in _STOPWORDS
    ]
    conteo = Counter(terminos_perfil + terminos_pdf)
    indice = sesion.scalar(
        select(PerfilTecnicoIndexado).where(
            PerfilTecnicoIndexado.experto_id == perfil.id
        )
    )
    if indice is None:
        indice = PerfilTecnicoIndexado(
            id=uuid4(),
            experto_id=perfil.id,
            hoja_vida=hoja_vida,
            terminos=dict(conteo),
            documentos_tecnicos_indizados=documentos_leidos,
            version_vectorizador="tfidf-es-v1",
        )
        sesion.add(indice)
    else:
        indice.hoja_vida = hoja_vida
        indice.terminos = dict(conteo)
        indice.documentos_tecnicos_indizados = documentos_leidos
        indice.version_vectorizador = "tfidf-es-v1"
    return indice
