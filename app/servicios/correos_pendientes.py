import logging
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.correo_pendiente import CorreoPendiente
from app.servicios.correo import enviar_correo

logger = logging.getLogger(__name__)


def encolar_correo(
    sesion: Session, destinatario: str, asunto: str, contenido: str
) -> None:
    sesion.add(
        CorreoPendiente(
            destinatario=destinatario,
            asunto=asunto,
            contenido=contenido,
        )
    )


def procesar_correos_pendientes(
    sesion: Session, ahora: datetime | None = None, limite: int = 20
) -> int:
    momento = ahora or datetime.now(UTC)
    correos = sesion.scalars(
        select(CorreoPendiente)
        .where(
            CorreoPendiente.enviado_en.is_(None),
            CorreoPendiente.proximo_intento_en <= momento,
        )
        .order_by(CorreoPendiente.proximo_intento_en, CorreoPendiente.id)
        .limit(limite)
        .with_for_update(skip_locked=True)
    ).all()
    enviados = 0
    for correo in correos:
        try:
            enviar_correo(correo.destinatario, correo.asunto, correo.contenido)
        except HTTPException as error:
            correo.intentos += 1
            correo.ultimo_error = str(error.detail)[:1000]
            espera = min(60 * (2 ** min(correo.intentos - 1, 6)), 3600)
            correo.proximo_intento_en = momento + timedelta(seconds=espera)
            logger.exception(
                "No se pudo enviar el correo pendiente %s; se reintentará.",
                correo.id,
            )
        else:
            correo.enviado_en = momento
            correo.ultimo_error = None
            enviados += 1
    sesion.commit()
    return enviados
