import logging
import smtplib
import ssl
from email.message import EmailMessage

from fastapi import HTTPException

from app.nucleo.configuracion import configuracion

logger = logging.getLogger(__name__)


def enviar_correo(destinatario: str, asunto: str, contenido: str) -> None:
    if not configuracion.smtp_host or not configuracion.smtp_remitente:
        raise HTTPException(status_code=503, detail="El servicio de correo aún no está configurado.")
    if not configuracion.smtp_starttls and configuracion.smtp_host not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=503, detail="El servidor de correo debe usar STARTTLS.")
    mensaje = EmailMessage()
    mensaje["Subject"] = asunto
    mensaje["From"] = configuracion.smtp_remitente
    mensaje["To"] = destinatario
    mensaje.set_content(contenido)
    try:
        with smtplib.SMTP(configuracion.smtp_host, configuracion.smtp_puerto, timeout=10) as smtp:
            if configuracion.smtp_starttls:
                smtp.starttls(context=ssl.create_default_context())
            if configuracion.smtp_usuario:
                smtp.login(configuracion.smtp_usuario, configuracion.smtp_contrasena)
            smtp.send_message(mensaje)
    except (OSError, smtplib.SMTPException) as error:
        logger.exception("No se pudo enviar el correo.")
        raise HTTPException(status_code=503, detail="No se pudo enviar el correo. Inténtalo más tarde.") from error
