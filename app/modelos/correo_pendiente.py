from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloIdentificado


class CorreoPendiente(ModeloIdentificado, BaseDatos):
    __tablename__ = "correos_pendientes"

    destinatario: Mapped[str] = mapped_column(String(320), nullable=False)
    asunto: Mapped[str] = mapped_column(String(998), nullable=False)
    contenido: Mapped[str] = mapped_column(Text, nullable=False)
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    proximo_intento_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    enviado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ultimo_error: Mapped[str | None] = mapped_column(String(1000))
