from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.repositorios import administracion as repositorio_administracion
from app.servicios.registro_experto import (
    documentos_requeridos_faltantes,
    requisitos_expediente_faltantes,
)
from app.servicios.cursos import detalle_progreso_cursos, progreso_cursos
from app.servicios.perfil_tecnico import indexar_perfil_tecnico
from app.servicios.matching import calcular_coincidencias
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from sqlalchemy import select


def progreso_experto(
    sesion: Session, perfil: PerfilExperto, usuario: Usuario
) -> dict[str, object]:
    datos_personales = bool(
        usuario.nombres and usuario.apellidos and perfil.fecha_nacimiento
    )
    if perfil.estado_verificacion in {"borrador", "rechazado"}:
        datos_personales = datos_personales and bool(perfil.telefono)
    datos_profesionales = bool(
        perfil.titulo_profesional
        and perfil.resumen_tecnico
        and len(perfil.resumen_tecnico.strip()) >= 40
        and perfil.sectores
        and perfil.especialidades
        and perfil.anos_experiencia is not None
    )
    datos_educativos = bool(
        perfil.nivel_academico
        and perfil.institucion_educativa
        and perfil.programa_academico
        and perfil.anio_graduacion is not None
    )
    documentos_completos = not documentos_requeridos_faltantes(sesion, perfil)
    if perfil.estado_verificacion in {"borrador", "rechazado"}:
        documentos_completos = documentos_completos and bool(perfil.foto_clave)

    estado_revision = {
        "pendiente": "en_revision",
        "verificado": "completado",
        "rechazado": "rechazado",
    }.get(perfil.estado_verificacion, "pendiente")
    if perfil.estado_verificacion == "borrador" and all(
        (datos_personales, datos_profesionales, datos_educativos, documentos_completos)
    ):
        estado_revision = "pendiente_envio"

    estado_cursos, detalle_cursos, _, total_cursos = progreso_cursos(sesion, perfil)
    detalles_cursos = detalle_progreso_cursos(sesion, perfil)
    if perfil.estado_verificacion == "verificado" and total_cursos:
        if any(curso["estado"] == "en_curso" for curso in detalles_cursos):
            estado_cursos = "en_curso"

    pasos = [
        {"clave": "cuenta", "titulo": "Cuenta", "estado": "completado"},
        {
            "clave": "datos_personales",
            "titulo": "Datos personales",
            "estado": "completado" if datos_personales else "pendiente",
        },
        {
            "clave": "datos_profesionales",
            "titulo": "Datos profesionales",
            "estado": "completado" if datos_profesionales else "pendiente",
        },
        {
            "clave": "datos_educativos",
            "titulo": "Datos educativos",
            "estado": "completado" if datos_educativos else "pendiente",
        },
        {
            "clave": "documentos",
            "titulo": "Documentos y foto",
            "estado": "completado" if documentos_completos else "pendiente",
        },
        {
            "clave": "revision",
            "titulo": "Aprobación administrativa",
            "estado": estado_revision,
        },
        {
            "clave": "cursos",
            "titulo": "Cursos obligatorios",
            "estado": estado_cursos,
            "detalle": detalle_cursos,
        },
    ]
    completados = sum(paso["estado"] == "completado" for paso in pasos)
    return {
        "porcentaje": round(completados * 100 / len(pasos)),
        "pasos": pasos,
        "cursos": detalles_cursos,
    }


def estado_ciclo_experto(sesion: Session, perfil: PerfilExperto) -> str:
    if perfil.estado_verificacion == "rechazado":
        return "requiere_correcciones"
    if perfil.estado_verificacion == "pendiente":
        return "en_revision"
    if perfil.estado_verificacion == "borrador":
        return "en_proceso"
    estado, _, total_completados, total_cursos = progreso_cursos(sesion, perfil)
    if estado == "completado" and total_cursos > 0:
        return "activo"
    if any(
        curso["estado"] == "en_curso"
        for curso in detalle_progreso_cursos(sesion, perfil)
    ):
        return "en_cursos"
    return "admitido"


def listar_expertos_pendientes(
    sesion: Session, administrador: Usuario
) -> list[tuple[PerfilExperto, Usuario]]:
    expertos = repositorio_administracion.listar_expertos_pendientes(sesion)
    if expertos:
        sesion.add_all(
            [
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=administrador.id,
                    tipo_evento="administrador_consulto_perfil_experto",
                    tipo_recurso="perfil_experto",
                    recurso_id=perfil.id,
                )
                for perfil, _ in expertos
            ]
        )
    else:
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=administrador.id,
                tipo_evento="administrador_consulto_cola_expertos",
                tipo_recurso="perfil_experto",
            )
        )
    sesion.commit()
    return expertos


def listar_expertos_para_seguimiento(
    sesion: Session, administrador: Usuario
) -> list[tuple[PerfilExperto, Usuario]]:
    expertos = repositorio_administracion.listar_expertos_para_seguimiento(sesion)
    if expertos:
        sesion.add_all(
            [
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=administrador.id,
                    tipo_evento="administrador_consulto_seguimiento_expertos",
                    tipo_recurso="perfil_experto",
                    recurso_id=perfil.id,
                )
                for perfil, _ in expertos
            ]
        )
    else:
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=administrador.id,
                tipo_evento="administrador_consulto_seguimiento_expertos",
                tipo_recurso="perfil_experto",
            )
        )
    sesion.commit()
    return expertos


def obtener_experto_para_seguimiento(
    sesion: Session, administrador: Usuario, perfil_id: UUID
) -> tuple[PerfilExperto, Usuario]:
    resultado = repositorio_administracion.buscar_experto_para_seguimiento(
        sesion, perfil_id
    )
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil experto.",
        )
    perfil, usuario = resultado
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_consulto_detalle_seguimiento_experto",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil, usuario


def decidir_experto(
    sesion: Session,
    administrador: Usuario,
    perfil_id: UUID,
    *,
    aprobado: bool,
    motivo: str | None = None,
) -> tuple[PerfilExperto, Usuario]:
    resultado = repositorio_administracion.buscar_experto(sesion, perfil_id)
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil experto.",
        )

    perfil, usuario = resultado
    usuario = sesion.execute(
        select(Usuario).where(Usuario.id == usuario.id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    desactivada_por_solicitud = sesion.scalar(
        select(SolicitudDesactivacion.id).where(
            SolicitudDesactivacion.usuario_id == usuario.id,
            SolicitudDesactivacion.estado == "aprobada",
        )
    )
    if not usuario.activo and desactivada_por_solicitud:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No se puede revisar un perfil con la cuenta desactivada por solicitud.")
    if perfil.estado_verificacion != "pendiente":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este perfil ya fue revisado.",
        )

    if aprobado:
        faltantes = requisitos_expediente_faltantes(sesion, usuario, perfil)
        if faltantes:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No se puede aprobar un expediente incompleto: "
                    + "; ".join(faltantes)
                ),
            )

    perfil.estado_verificacion = "verificado" if aprobado else "rechazado"
    usuario.activo = True
    if aprobado:
        for credencial in repositorio_administracion.listar_credenciales(
            sesion, perfil.id
        ):
            credencial.estado = "verificado"
        indexar_perfil_tecnico(sesion, perfil, usuario)
        necesidades_publicadas = sesion.scalars(
            select(Necesidad).where(Necesidad.estado == "publicada")
        ).all()
        for necesidad in necesidades_publicadas:
            calcular_coincidencias(sesion, necesidad)
    else:
        indice = sesion.scalar(
            select(PerfilTecnicoIndexado).where(
                PerfilTecnicoIndexado.experto_id == perfil.id
            )
        )
        if indice is not None:
            sesion.delete(indice)
    evento = EventoAuditoria(
        id=uuid4(),
        actor_id=administrador.id,
        tipo_evento=(
            "administrador_aprobo_experto"
            if aprobado
            else "administrador_rechazo_experto"
        ),
        tipo_recurso="perfil_experto",
        recurso_id=perfil.id,
        detalles=None if aprobado else motivo,
    )
    sesion.add(evento)
    sesion.commit()
    return perfil, usuario
