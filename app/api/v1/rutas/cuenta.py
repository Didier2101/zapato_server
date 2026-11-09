import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencias import exigir_administrador, exigir_experto, NOMBRE_COOKIE_SESION
from app.base_datos.conexion import obtener_sesion
from app.esquemas.cuenta import CambioContrasena, CambioCorreo, ConfirmarCorreo, DecisionSolicitud, EstadoSolicitud, SolicitudAdmin, SolicitudDesactivacionDatos
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import hashear_contrasena, verificar_contrasena
from app.servicios.correo import enviar_correo

router = APIRouter(tags=["cuenta"])


def usuario_bloqueado(sesion: Session, usuario: Usuario) -> Usuario:
    version = usuario.version_sesion
    usuario = sesion.execute(select(Usuario).where(Usuario.id == usuario.id).with_for_update().execution_options(populate_existing=True)).scalar_one()
    if not usuario.activo or usuario.version_sesion != version:
        raise HTTPException(status_code=401, detail="La sesión no es válida o expiró.")
    return usuario


def verificar_actual(usuario: Usuario, contrasena: str) -> None:
    if not verificar_contrasena(contrasena, usuario.hash_contrasena):
        raise HTTPException(status_code=400, detail="La contraseña actual es incorrecta.")


def limpiar_correo_pendiente(usuario: Usuario) -> None:
    usuario.correo_pendiente = None
    usuario.token_correo_hash = None
    usuario.token_correo_vence = None


@router.post("/cuenta/contrasena", status_code=204)
def cambiar_contrasena(
    datos: CambioContrasena,
    respuesta: Response,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    usuario = usuario_bloqueado(sesion, usuario)
    verificar_actual(usuario, datos.contrasena_actual)
    if verificar_contrasena(datos.contrasena_nueva, usuario.hash_contrasena):
        raise HTTPException(status_code=400, detail="La nueva contraseña debe ser diferente de la actual.")
    usuario.hash_contrasena = hashear_contrasena(datos.contrasena_nueva)
    usuario.version_sesion += 1
    limpiar_correo_pendiente(usuario)
    sesion.add(EventoAuditoria(actor_id=usuario.id, tipo_evento="contrasena_actualizada", tipo_recurso="usuario", recurso_id=usuario.id))
    sesion.commit()
    respuesta.delete_cookie(key=NOMBRE_COOKIE_SESION, path="/", httponly=True, secure=configuracion.cookie_segura, samesite="lax")
    respuesta.status_code = 204
    return respuesta


@router.post("/cuenta/correo", status_code=204)
def solicitar_cambio_correo(
    datos: CambioCorreo,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    usuario = usuario_bloqueado(sesion, usuario)
    verificar_actual(usuario, datos.contrasena_actual)
    correo = str(datos.correo).strip().lower()
    if sesion.scalar(select(Usuario.id).where(Usuario.correo == correo)) is not None:
        raise HTTPException(status_code=409, detail="Este correo ya está asociado a una cuenta.")
    token = secrets.token_urlsafe(32)
    usuario.correo_pendiente = correo
    usuario.token_correo_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    usuario.token_correo_vence = datetime.now(timezone.utc) + timedelta(hours=1)
    enlace = f"{configuracion.origen_frontend.rstrip('/')}/confirmar-correo#{token}"
    enviar_correo(correo, "Confirma tu nuevo correo", f"Confirma tu nuevo correo en el siguiente enlace. Debes iniciar sesión con tu cuenta actual. El enlace vence en una hora:\n\n{enlace}\n\nSi no solicitaste este cambio, ignora este mensaje.")
    sesion.add(EventoAuditoria(actor_id=usuario.id, tipo_evento="cambio_correo_solicitado", tipo_recurso="usuario", recurso_id=usuario.id))
    sesion.commit()
    return Response(status_code=204)


@router.post("/cuenta/correo/confirmar", status_code=204)
def confirmar_correo(
    datos: ConfirmarCorreo,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    usuario = usuario_bloqueado(sesion, usuario)
    token_hash = hashlib.sha256(datos.token.encode("utf-8")).hexdigest()
    if not usuario.token_correo_hash or not secrets.compare_digest(usuario.token_correo_hash, token_hash) or not usuario.token_correo_vence or usuario.token_correo_vence <= datetime.now(timezone.utc) or not usuario.correo_pendiente:
        raise HTTPException(status_code=400, detail="El enlace no es válido o ha vencido.")
    usuario.correo = usuario.correo_pendiente
    limpiar_correo_pendiente(usuario)
    sesion.add(EventoAuditoria(actor_id=usuario.id, tipo_evento="correo_actualizado", tipo_recurso="usuario", recurso_id=usuario.id))
    try:
        sesion.commit()
    except IntegrityError:
        sesion.rollback()
        raise HTTPException(status_code=409, detail="Este correo ya está asociado a otra cuenta.")
    return Response(status_code=204)


@router.get("/cuenta/desactivacion", response_model=EstadoSolicitud)
def estado_desactivacion(usuario: Usuario = Depends(exigir_experto), sesion: Session = Depends(obtener_sesion)) -> EstadoSolicitud:
    solicitud = sesion.scalar(select(SolicitudDesactivacion).where(SolicitudDesactivacion.usuario_id == usuario.id))
    return EstadoSolicitud(estado=solicitud.estado if solicitud else None)


@router.post("/cuenta/desactivacion", response_model=EstadoSolicitud)
def solicitar_desactivacion(datos: SolicitudDesactivacionDatos, usuario: Usuario = Depends(exigir_experto), sesion: Session = Depends(obtener_sesion)) -> EstadoSolicitud:
    usuario = usuario_bloqueado(sesion, usuario)
    solicitud = sesion.scalar(select(SolicitudDesactivacion).where(SolicitudDesactivacion.usuario_id == usuario.id))
    if solicitud is None:
        solicitud = SolicitudDesactivacion(usuario_id=usuario.id, estado="pendiente")
        sesion.add(solicitud)
    elif solicitud.estado == "pendiente":
        raise HTTPException(status_code=409, detail="Ya tienes una solicitud pendiente.")
    else:
        solicitud.estado = "pendiente"
        solicitud.creado_en = datetime.now(timezone.utc)
        solicitud.revisado_en = None
        solicitud.administrador_id = None
    solicitud.motivo = datos.motivo
    solicitud.detalle_motivo = datos.detalle_motivo
    sesion.add(EventoAuditoria(actor_id=usuario.id, tipo_evento="desactivacion_solicitada", tipo_recurso="usuario", recurso_id=usuario.id))
    sesion.commit()
    return EstadoSolicitud(estado="pendiente")


@router.get("/administracion/solicitudes-desactivacion", response_model=list[SolicitudAdmin])
def listar_solicitudes(administrador: Usuario = Depends(exigir_administrador), sesion: Session = Depends(obtener_sesion)) -> list[SolicitudAdmin]:
    filas = sesion.execute(select(SolicitudDesactivacion, Usuario).join(Usuario, Usuario.id == SolicitudDesactivacion.usuario_id).where(SolicitudDesactivacion.estado == "pendiente").order_by(SolicitudDesactivacion.creado_en)).all()
    return [SolicitudAdmin(id=s.id, usuario_id=u.id, correo=u.correo, nombres=u.nombres, apellidos=u.apellidos, creado_en=s.creado_en, motivo=s.motivo, detalle_motivo=s.detalle_motivo) for s, u in filas]


@router.post("/administracion/solicitudes-desactivacion/{solicitud_id}", status_code=204)
def decidir_solicitud(solicitud_id: UUID, datos: DecisionSolicitud, administrador: Usuario = Depends(exigir_administrador), sesion: Session = Depends(obtener_sesion)) -> Response:
    usuario_id = sesion.scalar(select(SolicitudDesactivacion.usuario_id).where(SolicitudDesactivacion.id == solicitud_id))
    if usuario_id is None:
        raise HTTPException(status_code=404, detail="No se encontró la solicitud.")
    usuario = sesion.execute(select(Usuario).where(Usuario.id == usuario_id).with_for_update()).scalar_one()
    solicitud = sesion.execute(select(SolicitudDesactivacion).where(SolicitudDesactivacion.id == solicitud_id).with_for_update().execution_options(populate_existing=True)).scalar_one()
    if solicitud.estado != "pendiente":
        raise HTTPException(status_code=409, detail="Esta solicitud ya fue revisada.")
    solicitud.estado = "aprobada" if datos.decision == "aprobar" else "rechazada"
    solicitud.revisado_en = datetime.now(timezone.utc)
    solicitud.administrador_id = administrador.id
    if datos.decision == "aprobar":
        usuario.activo = False
        usuario.version_sesion += 1
        limpiar_correo_pendiente(usuario)
    sesion.add(EventoAuditoria(actor_id=administrador.id, tipo_evento=f"desactivacion_{solicitud.estado}", tipo_recurso="usuario", recurso_id=usuario.id))
    sesion.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
