import hashlib
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencias import NOMBRE_COOKIE_SESION, obtener_usuario_actual
from app.base_datos.conexion import obtener_sesion
from app.esquemas.autenticacion import (
    InicioSesionSolicitud,
    UsuarioSesionRespuesta,
)
from app.esquemas.cuenta import ConfirmarCorreo
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import crear_token_sesion, verificar_contrasena
from app.servicios.autenticacion import (
    autenticar_usuario,
    validar_configuracion_sesion,
)
from app.servicios.verificacion_registro import enviar_verificacion_registro

router = APIRouter(prefix="/autenticacion", tags=["autenticación"])


@router.post("/confirmar-registro", status_code=204)
def confirmar_registro(datos: ConfirmarCorreo, sesion: Session = Depends(obtener_sesion)) -> Response:
    token_hash = hashlib.sha256(datos.token.encode("utf-8")).hexdigest()
    usuario = sesion.scalar(
        select(Usuario).where(
            Usuario.token_registro_hash == token_hash,
            Usuario.token_registro_vence > datetime.now(timezone.utc),
            Usuario.rol == "experto",
            Usuario.activo.is_(True),
            Usuario.correo_verificado.is_(False),
        ).with_for_update()
    )
    if usuario is None:
        raise HTTPException(status_code=400, detail="El enlace no es válido o ha vencido. Solicita uno nuevo.")
    usuario.correo_verificado = True
    usuario.token_registro_hash = None
    usuario.token_registro_vence = None
    sesion.commit()
    return Response(status_code=204)


@router.post("/reenviar-confirmacion", status_code=204)
def reenviar_confirmacion(datos: InicioSesionSolicitud, sesion: Session = Depends(obtener_sesion)) -> Response:
    usuario = sesion.scalar(
        select(Usuario).where(Usuario.correo == datos.correo.strip().lower()).with_for_update()
    )
    if usuario is None or not usuario.activo or usuario.rol != "experto" or not verificar_contrasena(datos.contrasena, usuario.hash_contrasena):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos.")
    if usuario.correo_verificado:
        raise HTTPException(status_code=409, detail="Este correo ya está confirmado. Puedes iniciar sesión.")
    muy_reciente = sesion.scalar(select(Usuario.id).where(
        Usuario.id == usuario.id,
        Usuario.token_registro_vence > datetime.now(timezone.utc) + timedelta(minutes=59),
    ))
    if muy_reciente is not None:
        raise HTTPException(status_code=429, detail="Espera un minuto antes de solicitar otro enlace.")
    enviar_verificacion_registro(sesion, usuario)
    sesion.commit()
    return Response(status_code=204)


@router.post("/iniciar-sesion", response_model=UsuarioSesionRespuesta)
def iniciar_sesion(
    solicitud: InicioSesionSolicitud,
    respuesta: Response,
    sesion: Session = Depends(obtener_sesion),
) -> UsuarioSesionRespuesta:
    validar_configuracion_sesion()
    usuario = autenticar_usuario(
        sesion, str(solicitud.correo), solicitud.contrasena
    )
    token = crear_token_sesion(
        usuario.id,
        validar_configuracion_sesion(),
        configuracion.duracion_sesion_segundos,
        usuario.version_sesion,
    )
    respuesta.set_cookie(
        key=NOMBRE_COOKIE_SESION,
        value=token,
        max_age=configuracion.duracion_sesion_segundos,
        httponly=True,
        secure=configuracion.cookie_segura,
        samesite="lax",
        path="/",
    )
    return UsuarioSesionRespuesta(
        usuario_id=usuario.id,
        correo=usuario.correo,
        rol=usuario.rol,
    )


@router.get("/sesion", response_model=UsuarioSesionRespuesta)
def consultar_sesion(
    usuario: Usuario = Depends(obtener_usuario_actual),
    sesion: Session = Depends(obtener_sesion),
) -> UsuarioSesionRespuesta:
    partes_nombre = [usuario.nombres, usuario.apellidos]
    nombre_completo = " ".join(
        parte.strip() for parte in partes_nombre if parte and parte.strip()
    ) or None
    return UsuarioSesionRespuesta(
        usuario_id=usuario.id,
        correo=usuario.correo,
        rol=usuario.rol,
        nombre_completo=nombre_completo,
    )


@router.post("/cerrar-sesion", status_code=status.HTTP_204_NO_CONTENT)
def cerrar_sesion(respuesta: Response) -> Response:
    respuesta.delete_cookie(
        key=NOMBRE_COOKIE_SESION,
        path="/",
        httponly=True,
        secure=configuracion.cookie_segura,
        samesite="lax",
    )
    respuesta.status_code = status.HTTP_204_NO_CONTENT
    return respuesta
