from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.modelos.lectura_notificacion import LecturaNotificacion
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.modelos.usuario import Usuario
from app.modelos.coincidencia import Coincidencia
from app.servicios.matching import anonimizar_texto_necesidad

TIPO_NECESIDAD_PUBLICADA = "necesidad_publicada"
TIPO_PERFIL_APROBADO = "perfil_aprobado"
TIPO_SOLICITUD_EXPERTO = "solicitud_experto"
TIPO_RESPUESTA_SOLICITUD_EMPRESA = "respuesta_solicitud_experto"
TIPOS_EVENTO_RESPUESTA_SOLICITUD = (
    "experto_acepto_solicitud",
    "experto_rechazo_solicitud",
    "solicitud_experto_vencio",
)
TIPOS_EVENTO_SOLICITUD_EXPERTO = (
    "empresa_solicito_experto",
    "empresa_cancelo_solicitud_experto",
)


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


def solicitudes_experto_no_leidas(
    sesion: Session, usuario_id: UUID
) -> list[dict[str, str]]:
    leida = exists().where(
        LecturaNotificacion.usuario_id == usuario_id,
        LecturaNotificacion.tipo == TIPO_SOLICITUD_EXPERTO,
        LecturaNotificacion.recurso_id == EventoAuditoria.id,
    )
    filas = sesion.execute(
        select(EventoAuditoria, Necesidad)
        .join(
            Coincidencia,
            (Coincidencia.id == EventoAuditoria.recurso_id)
            & (EventoAuditoria.tipo_recurso == "coincidencia"),
        )
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .where(
            PerfilExperto.usuario_id == usuario_id,
            EventoAuditoria.tipo_evento.in_(TIPOS_EVENTO_SOLICITUD_EXPERTO),
            (
                (EventoAuditoria.tipo_evento == "empresa_cancelo_solicitud_experto")
                | (Coincidencia.estado == "pendiente_aceptacion")
            ),
            ~leida,
        )
        .order_by(EventoAuditoria.creado_en.desc())
        .limit(10)
    ).all()
    return [
        {
            "evento_id": str(evento.id),
            "necesidad_id": str(necesidad.id),
            "titulo": anonimizar_texto_necesidad(
                sesion, necesidad, necesidad.titulo
            ),
            "tipo_evento": evento.tipo_evento,
            "mensaje": (
                "La empresa te envió una solicitud. Tienes 48 horas para responder."
                if evento.tipo_evento == "empresa_solicito_experto"
                else "La empresa canceló su solicitud de colaboración."
            ),
        }
        for evento, necesidad in filas
    ]


def respuestas_empresa_no_leidas(
    sesion: Session, usuario_id: UUID
) -> list[dict[str, str]]:
    leida = exists().where(
        LecturaNotificacion.usuario_id == usuario_id,
        LecturaNotificacion.tipo == TIPO_RESPUESTA_SOLICITUD_EMPRESA,
        LecturaNotificacion.recurso_id == EventoAuditoria.id,
    )
    filas = sesion.execute(
        select(EventoAuditoria, Necesidad)
        .join(
            Coincidencia,
            (Coincidencia.id == EventoAuditoria.recurso_id)
            & (EventoAuditoria.tipo_recurso == "coincidencia"),
        )
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .where(
            PerfilEmpresa.usuario_id == usuario_id,
            EventoAuditoria.tipo_evento.in_(TIPOS_EVENTO_RESPUESTA_SOLICITUD),
            ~leida,
        )
        .order_by(EventoAuditoria.creado_en.desc())
        .limit(10)
    ).all()
    mensajes = {
        "experto_acepto_solicitud": "El experto aceptó tu solicitud.",
        "experto_rechazo_solicitud": "El experto rechazó tu solicitud.",
        "solicitud_experto_vencio": (
            "La solicitud venció. Ya puedes elegir a otro experto."
        ),
        "empresa_cancelo_solicitud_experto": (
            "La empresa canceló la solicitud de colaboración."
        ),
    }
    return [
        {
            "evento_id": str(evento.id),
            "necesidad_id": str(necesidad.id),
            "titulo": necesidad.titulo,
            "tipo_evento": evento.tipo_evento,
            "mensaje": mensajes[evento.tipo_evento],
        }
        for evento, necesidad in filas
    ]


def marcar_solicitud_experto_vista(
    sesion: Session, usuario_id: UUID, evento_id: UUID
) -> None:
    evento = sesion.scalar(
        select(EventoAuditoria.id)
        .join(
            Coincidencia,
            (Coincidencia.id == EventoAuditoria.recurso_id)
            & (EventoAuditoria.tipo_recurso == "coincidencia"),
        )
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .where(
            EventoAuditoria.id == evento_id,
            EventoAuditoria.tipo_evento.in_(TIPOS_EVENTO_SOLICITUD_EXPERTO),
            PerfilExperto.usuario_id == usuario_id,
        )
    )
    if evento is None:
        raise HTTPException(status_code=404, detail="No se encontró la notificación.")
    _registrar_lectura(sesion, usuario_id, TIPO_SOLICITUD_EXPERTO, evento_id)


def marcar_respuesta_empresa_vista(
    sesion: Session, usuario_id: UUID, evento_id: UUID
) -> None:
    evento = sesion.scalar(
        select(EventoAuditoria.id)
        .join(
            Coincidencia,
            (Coincidencia.id == EventoAuditoria.recurso_id)
            & (EventoAuditoria.tipo_recurso == "coincidencia"),
        )
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .where(
            EventoAuditoria.id == evento_id,
            EventoAuditoria.tipo_evento.in_(TIPOS_EVENTO_RESPUESTA_SOLICITUD),
            PerfilEmpresa.usuario_id == usuario_id,
        )
    )
    if evento is None:
        raise HTTPException(status_code=404, detail="No se encontró la notificación.")
    _registrar_lectura(
        sesion, usuario_id, TIPO_RESPUESTA_SOLICITUD_EMPRESA, evento_id
    )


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
