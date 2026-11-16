from datetime import date
from uuid import UUID

from sqlalchemy import Date, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Credencial(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "credenciales"

    experto_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("perfiles_experto.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tipo: Mapped[str] = mapped_column(String(80), nullable=False)
    nombre_documento: Mapped[str | None] = mapped_column(String(160))
    clave_almacenamiento: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str | None] = mapped_column(String(64))
    estado: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pendiente"
    )
    institucion: Mapped[str | None] = mapped_column(String(180))
    nivel_academico: Mapped[str | None] = mapped_column(String(80))
    anio_graduacion: Mapped[int | None] = mapped_column(Integer)
    observacion_revision: Mapped[str | None] = mapped_column(String(1000))
    emitida_el: Mapped[date | None] = mapped_column(Date)
    vence_el: Mapped[date | None] = mapped_column(Date)
