from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.modelos.lectura_notificacion import LecturaNotificacion
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.modelos.usuario import Usuario

TIPO_NECESIDAD_PUBLICADA = "necesidad_publicada"
TIPO_PERFIL_APROBADO = "perfil_aprobado"


def aprobacion_pendiente(sesion: Session, usuario_id: UUID) -> UUID | None:
    ultima_aprobacion = (
        select(EventoAuditoria.id)
        .join(PerfilExperto, PerfilExperto.id == EventoAuditoria.recurso_id)
        .where(
            PerfilExperto.usuario_id == usuario_id,
            PerfilExperto.estado_verificacion == "verificado",
            EventoAuditoria.tipo_evento == "administrador_aprobo_experto",
            EventoAuditoria.tipo_recurso == "perfil_experto",
        )
        .order_by(EventoAuditoria.creado_en.desc(), EventoAuditoria.id.desc())
        .limit(1)
        .correlate(None)
        .scalar_subquery()
    )
    leida = exists().where(
        LecturaNotificacion.usuario_id == usuario_id,
        LecturaNotificacion.tipo == TIPO_PERFIL_APROBADO,
        LecturaNotificacion.recurso_id == EventoAuditoria.id,
    )
    return sesion.scalar(
        select(EventoAuditoria.id)
        .where(EventoAuditoria.id == ultima_aprobacion, ~leida)
    )


def marcar_aprobacion_vista(sesion: Session, usuario_id: UUID, evento_id: UUID) -> None:
    evento = sesion.scalar(
        select(EventoAuditoria.id)
        .join(PerfilExperto, PerfilExperto.id == EventoAuditoria.recurso_id)
        .where(
            EventoAuditoria.id == evento_id,
            EventoAuditoria.tipo_evento == "administrador_aprobo_experto",
            EventoAuditoria.tipo_recurso == "perfil_experto",
            PerfilExperto.usuario_id == usuario_id,
        )
    )
    if evento is None:
        raise HTTPException(status_code=404, detail="No se encontró la notificación.")
    _registrar_lectura(sesion, usuario_id, TIPO_PERFIL_APROBADO, evento_id)


def necesidad_no_vista(usuario_id: UUID) -> ColumnElement[bool]:
    return (Necesidad.estado == "publicada") & ~exists().where(
        LecturaNotificacion.usuario_id == usuario_id,
        LecturaNotificacion.tipo == TIPO_NECESIDAD_PUBLICADA,
        LecturaNotificacion.recurso_id == Necesidad.id,
    )


def contadores_administracion(sesion: Session, usuario_id: UUID) -> dict[str, int]:
    necesidades = sesion.scalar(
        select(func.count()).select_from(Necesidad).where(
            necesidad_no_vista(usuario_id)
        )
    )
    expertos = sesion.scalar(
        select(func.count()).select_from(PerfilExperto)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(PerfilExperto.estado_verificacion == "pendiente", Usuario.rol == "experto")
    )
    solicitudes = sesion.scalar(
        select(func.count()).select_from(SolicitudDesactivacion)
        .where(SolicitudDesactivacion.estado == "pendiente")
    )
    if necesidades is None or expertos is None or solicitudes is None:
        raise RuntimeError("No se pudieron consultar los contadores administrativos.")
    return {"necesidades": necesidades, "revisiones": expertos, "solicitudes_cuenta": solicitudes}


def marcar_necesidad_vista(sesion: Session, usuario_id: UUID, necesidad_id: UUID) -> None:
    necesidad = sesion.scalar(
        select(Necesidad).where(Necesidad.id == necesidad_id, Necesidad.estado == "publicada")
    )
    if necesidad is None:
        raise HTTPException(status_code=404, detail="No se encontró la necesidad publicada.")

    _registrar_lectura(sesion, usuario_id, TIPO_NECESIDAD_PUBLICADA, necesidad_id)


def _registrar_lectura(sesion: Session, usuario_id: UUID, tipo: str, recurso_id: UUID) -> None:
    lectura = select(LecturaNotificacion.id).where(
        LecturaNotificacion.usuario_id == usuario_id,
        LecturaNotificacion.tipo == tipo,
        LecturaNotificacion.recurso_id == recurso_id,
    )
    if sesion.scalar(lectura) is not None:
        return
    sesion.add(LecturaNotificacion(
        usuario_id=usuario_id, tipo=tipo, recurso_id=recurso_id
    ))
    try:
        sesion.commit()
    except IntegrityError:
        sesion.rollback()
        if sesion.scalar(lectura) is None:
            raise
