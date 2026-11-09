from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.base_datos.conexion import obtener_sesion
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import validar_token_sesion
from app.servicios.autenticacion import validar_configuracion_sesion

NOMBRE_COOKIE_SESION = "zapatero_sesion"


def obtener_usuario_actual(
    solicitud: Request,
    sesion: Session = Depends(obtener_sesion),
) -> Usuario:
    token = solicitud.cookies.get(NOMBRE_COOKIE_SESION)
    secreto = validar_configuracion_sesion()
    usuario_id = validar_token_sesion(token or "", secreto)
    if usuario_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no es válida o expiró.",
        )

    usuario = sesion.get(Usuario, usuario_id)
    if usuario is None or not usuario.activo or (usuario.rol == "experto" and not usuario.correo_verificado) or validar_token_sesion(token or "", secreto, usuario.version_sesion) is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no es válida o expiró.",
        )
    return usuario


def exigir_administrador(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> Usuario:
    if usuario.rol != "administrador":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere una cuenta administradora.",
        )
    return usuario


def exigir_experto(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> Usuario:
    if usuario.rol != "experto":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere una cuenta de experto.",
        )
    return usuario


def exigir_empresa(
    usuario: Usuario = Depends(obtener_usuario_actual),
) -> Usuario:
    if usuario.rol != "empresa":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere una cuenta de empresa.",
        )
    return usuario
