from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import verificar_contrasena
from app.repositorios.usuarios import buscar_por_correo


def autenticar_usuario(
    sesion: Session, correo: str, contrasena: str
) -> Usuario:
    usuario = buscar_por_correo(sesion, correo.strip().lower())
    if (
        usuario is None
        or not usuario.activo
        or not verificar_contrasena(contrasena, usuario.hash_contrasena)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Correo o contraseña incorrectos.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    if usuario.rol == "experto" and not usuario.correo_verificado:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Confirma tu correo antes de iniciar sesión. Puedes solicitar otro enlace desde el registro.")
    return usuario


def validar_configuracion_sesion() -> str:
    secreto = configuracion.secreto_sesion
    if len(secreto) < 32:
        raise RuntimeError(
            "SESSION_SECRET debe configurarse con al menos 32 caracteres aleatorios."
        )
    return secreto
