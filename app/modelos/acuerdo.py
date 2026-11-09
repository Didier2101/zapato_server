from decimal import Decimal
from uuid import UUID

from sqlalchemy import ForeignKey, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Acuerdo(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "acuerdos"

    coincidencia_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("coincidencias.id", ondelete="RESTRICT"),
        nullable=False,
        unique=True,
    )
    alcance: Mapped[str] = mapped_column(Text, nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    porcentaje_comision: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False
    )
    estado: Mapped[str] = mapped_column(String(24), nullable=False, default="borrador")
