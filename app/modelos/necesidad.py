from datetime import date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    Time,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Necesidad(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "necesidades"
    __table_args__ = (
        CheckConstraint(
            "presupuesto_minimo IS NULL OR presupuesto_minimo >= 0",
            name="ck_necesidades_presupuesto_minimo_no_negativo",
        ),
        CheckConstraint(
            "presupuesto_maximo IS NULL OR presupuesto_maximo >= 0",
            name="ck_necesidades_presupuesto_maximo_no_negativo",
        ),
        CheckConstraint(
            "presupuesto_minimo IS NULL OR presupuesto_maximo IS NULL "
            "OR presupuesto_minimo <= presupuesto_maximo",
            name="ck_necesidades_rango_presupuesto",
        ),
    )

    empresa_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("perfiles_empresa.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    titulo: Mapped[str] = mapped_column(String(180), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    requisitos_obligatorios: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    certificaciones_requeridas: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    experiencia_minima: Mapped[int | None] = mapped_column(Integer)
    requiere_tarjeta_profesional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    modalidad: Mapped[str] = mapped_column(String(24), nullable=False)
    ciudad: Mapped[str | None] = mapped_column(String(120))
    fecha_inicio: Mapped[date | None] = mapped_column(Date)
    tipo_duracion: Mapped[str | None] = mapped_column(String(12))
    cantidad_duracion: Mapped[int | None] = mapped_column(Integer)
    hora_inicio: Mapped[time | None] = mapped_column(Time)
    hora_fin: Mapped[time | None] = mapped_column(Time)
    presupuesto_minimo: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    presupuesto_maximo: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    busqueda_expertos_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    estado: Mapped[str] = mapped_column(String(24), nullable=False, default="borrador")
