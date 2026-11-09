from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    JSON,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Coincidencia(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "coincidencias"
    __table_args__ = (
        CheckConstraint(
            "porcentaje >= 0 AND porcentaje <= 100",
            name="ck_coincidencias_porcentaje",
        ),
        UniqueConstraint(
            "necesidad_id", "experto_id", name="uq_coincidencias_necesidad_experto"
        ),
    )

    necesidad_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("necesidades.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    experto_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("perfiles_experto.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    porcentaje: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    justificacion: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    estado: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pendiente_revision"
    )
