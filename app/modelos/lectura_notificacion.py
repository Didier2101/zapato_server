from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloIdentificado


class LecturaNotificacion(ModeloIdentificado, BaseDatos):
    __tablename__ = "lecturas_notificacion"
    __table_args__ = (
        UniqueConstraint("usuario_id", "tipo", "recurso_id", name="uq_lectura_notificacion"),
    )

    usuario_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False
    )
    tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    recurso_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    leido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
