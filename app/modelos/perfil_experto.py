from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class PerfilExperto(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "perfiles_experto"

    usuario_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    titulo_profesional: Mapped[str | None] = mapped_column(String(160))
    foto_clave: Mapped[str | None] = mapped_column(String(500))
    tipo_documento: Mapped[str | None] = mapped_column(String(32))
    numero_documento: Mapped[str | None] = mapped_column(String(32))
    telefono: Mapped[str | None] = mapped_column(String(20))
    ciudad: Mapped[str | None] = mapped_column(String(120))
    resumen_tecnico: Mapped[str | None] = mapped_column(String(4000))
    sectores: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    especialidades: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    certificaciones: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=list
    )
    anos_experiencia: Mapped[int | None] = mapped_column(Integer)
    fecha_nacimiento: Mapped[date | None] = mapped_column(Date)
    nivel_academico: Mapped[str | None] = mapped_column(String(80))
    institucion_educativa: Mapped[str | None] = mapped_column(String(180))
    programa_academico: Mapped[str | None] = mapped_column(String(180))
    anio_graduacion: Mapped[int | None] = mapped_column(Integer)
    tarifa_por_hora: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    tarifa_por_dia: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    dias_disponibles: Mapped[list[int]] = mapped_column(
        JSON, nullable=False, default=list, server_default=text("'[]'")
    )
    requiere_tarjeta_profesional: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    estado_verificacion: Mapped[str] = mapped_column(
        String(24), nullable=False, default="borrador"
    )
