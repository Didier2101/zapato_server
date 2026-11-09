import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.servicios.correo import enviar_correo


def enviar_verificacion_registro(sesion: Session, usuario: Usuario) -> None:
    token = secrets.token_urlsafe(32)
    usuario.token_registro_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    usuario.token_registro_vence = datetime.now(timezone.utc) + timedelta(hours=1)
    sesion.flush()
    enlace = f"{configuracion.origen_frontend.rstrip('/')}/verificar-registro#{token}"
    enviar_correo(
        usuario.correo,
        "Confirma tu cuenta de experto",
        f"Confirma tu correo para activar el acceso a tu cuenta de experto. El enlace vence en una hora:\n\n{enlace}\n\nSi no creaste esta cuenta, ignora el mensaje.",
    )
