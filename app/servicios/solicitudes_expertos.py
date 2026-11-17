from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.coincidencia import Coincidencia
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.servicios.correos_pendientes import encolar_correo

HORAS_PARA_RESPONDER = 48
TIPO_SOLICITUD_ENVIADA = "empresa_solicito_experto"


def vence_solicitud(coincidencia: Coincidencia) -> datetime | None:
    if coincidencia.solicitud_enviada_en is None:
        return None
    enviada = coincidencia.solicitud_enviada_en
    if enviada.tzinfo is None:
        enviada = enviada.replace(tzinfo=UTC)
    return enviada + timedelta(
        hours=HORAS_PARA_RESPONDER
    )


def registrar_solicitud_enviada(
    sesion: Session,
    empresa_usuario: Usuario,
    empresa: PerfilEmpresa,
    necesidad: Necesidad,
    coincidencia: Coincidencia,
    experto_usuario: Usuario,
    ahora: datetime | None = None,
) -> None:
    momento = ahora or datetime.now(UTC)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    coincidencia.solicitud_enviada_en = momento
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=empresa_usuario.id,
            tipo_evento=TIPO_SOLICITUD_ENVIADA,
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    enlace = (
        f"{configuracion.origen_frontend.rstrip('/')}/expertos/oportunidades"
    )
    encolar_correo(
        sesion,
        experto_usuario.correo,
        "Nueva solicitud de colaboración",
        (
            f"Una empresa quiere contar contigo para la necesidad "
            f"«{necesidad.titulo}».\n\n"
            "Tienes 48 horas para aceptar o rechazar la solicitud. "
            "La empresa y sus datos de contacto permanecen reservados "
            "hasta que aceptes.\n\n"
            f"Revisa la solicitud en: {enlace}"
        ),
    )


def registrar_cancelacion_solicitud(
    sesion: Session,
    empresa_usuario: Usuario,
    necesidad: Necesidad,
    coincidencia: Coincidencia,
    experto_usuario: Usuario,
) -> None:
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=empresa_usuario.id,
            tipo_evento="empresa_cancelo_solicitud_experto",
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    enlace = (
        f"{configuracion.origen_frontend.rstrip('/')}/expertos/oportunidades"
    )
    encolar_correo(
        sesion,
        experto_usuario.correo,
        "Solicitud de colaboración cancelada",
        (
            f"La empresa canceló su solicitud para «{necesidad.titulo}».\n\n"
            f"Consulta tus oportunidades: {enlace}"
        ),
    )


def responder_solicitud_experto(
    sesion: Session,
    usuario_experto: Usuario,
    coincidencia_id: UUID,
    aceptar: bool,
    ahora: datetime | None = None,
) -> Coincidencia:
    fila = sesion.execute(
        select(Coincidencia, Necesidad, PerfilEmpresa, Usuario)
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .join(Usuario, Usuario.id == PerfilEmpresa.usuario_id)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .where(
            Coincidencia.id == coincidencia_id,
            PerfilExperto.usuario_id == usuario_experto.id,
        )
        .with_for_update()
    ).first()
    if fila is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la solicitud de este experto.",
        )
    coincidencia, necesidad, _, usuario_empresa = fila
    if coincidencia.estado != "pendiente_aceptacion":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta solicitud ya no está pendiente de respuesta.",
        )

    momento = ahora or datetime.now(UTC)
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=UTC)
    vence_en = vence_solicitud(coincidencia)
    if vence_en is None or vence_en <= momento:
        coincidencia.estado = "no_seleccionado"
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=None,
                tipo_evento="solicitud_experto_vencio",
                tipo_recurso="coincidencia",
                recurso_id=coincidencia.id,
            )
        )
        _encolar_aviso_empresa(
            sesion,
            usuario_empresa,
            necesidad,
            "La solicitud venció",
            "El experto no respondió dentro de las 48 horas. Ya puedes elegir otro experto.",
        )
        sesion.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El plazo de 48 horas para responder ya venció.",
        )

    if aceptar:
        coincidencia.estado = "empresa_selecciono"
        tipo_evento = "experto_acepto_solicitud"
        asunto = "El experto aceptó tu solicitud"
        mensaje = (
            "El experto aceptó la solicitud. Ingresa a la plataforma para "
            "continuar con la coordinación."
        )
    else:
        coincidencia.estado = "no_seleccionado"
        tipo_evento = "experto_rechazo_solicitud"
        asunto = "El experto rechazó tu solicitud"
        mensaje = (
            "El experto no puede aceptar esta solicitud. Ya puedes elegir "
            "a otro experto para la necesidad."
        )

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario_experto.id,
            tipo_evento=tipo_evento,
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    _encolar_aviso_empresa(
        sesion,
        usuario_empresa,
        necesidad,
        asunto,
        mensaje,
    )
    sesion.commit()
    sesion.refresh(coincidencia)
    return coincidencia


def expirar_solicitudes_expertos(
    sesion: Session, ahora: datetime | None = None
) -> int:
    momento = ahora or datetime.now(UTC)
    vencidas = sesion.execute(
        select(Coincidencia, Necesidad, Usuario)
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .join(Usuario, Usuario.id == PerfilEmpresa.usuario_id)
        .where(
            Coincidencia.estado == "pendiente_aceptacion",
            Coincidencia.solicitud_enviada_en.is_not(None),
            Coincidencia.solicitud_enviada_en
            <= momento - timedelta(hours=HORAS_PARA_RESPONDER),
        )
        .order_by(Coincidencia.solicitud_enviada_en, Coincidencia.id)
        .limit(100)
        .with_for_update(skip_locked=True)
    ).all()
    for coincidencia, necesidad, usuario_empresa in vencidas:
        coincidencia.estado = "no_seleccionado"
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=None,
                tipo_evento="solicitud_experto_vencio",
                tipo_recurso="coincidencia",
                recurso_id=coincidencia.id,
            )
        )
        _encolar_aviso_empresa(
            sesion,
            usuario_empresa,
            necesidad,
            "La solicitud venció",
            "El experto no respondió dentro de las 48 horas. Ya puedes elegir otro experto.",
        )
    if vencidas:
        sesion.commit()
    return len(vencidas)


def _encolar_aviso_empresa(
    sesion: Session,
    usuario_empresa: Usuario,
    necesidad: Necesidad,
    asunto: str,
    mensaje: str,
) -> None:
    enlace = (
        f"{configuracion.origen_frontend.rstrip('/')}"
        f"/empresas/necesidades/{necesidad.id}"
    )
    encolar_correo(
        sesion,
        usuario_empresa.correo,
        asunto,
        f"{mensaje}\n\nNecesidad: {necesidad.titulo}\n\n{enlace}",
    )
