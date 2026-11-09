from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloIdentificado


class SolicitudDesactivacion(ModeloIdentificado, BaseDatos):
    __tablename__ = "solicitudes_desactivacion"
    __table_args__ = (
        CheckConstraint("estado IN ('pendiente', 'aprobada', 'rechazada')", name="ck_solicitud_desactivacion_estado"),
    )

    usuario_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("usuarios.id"), nullable=False, unique=True)
    estado: Mapped[str] = mapped_column(String(20), nullable=False, default="pendiente")
    motivo: Mapped[str | None] = mapped_column(String(40))
    detalle_motivo: Mapped[str | None] = mapped_column(String(1000))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    revisado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    administrador_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("usuarios.id"))
