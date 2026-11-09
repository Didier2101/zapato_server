from decimal import Decimal

from sqlalchemy import CheckConstraint, Integer, JSON, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas


class ConfiguracionComercial(ModeloConFechas, BaseDatos):
    __tablename__ = "configuracion_comercial"
    __table_args__ = (CheckConstraint("id = 1", name="ck_configuracion_comercial_unica"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    iva: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    rangos: Mapped[list[dict[str, str]]] = mapped_column(JSON, nullable=False)
