from uuid import UUID

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class PerfilEmpresa(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "perfiles_empresa"

    usuario_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("usuarios.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    razon_social: Mapped[str | None] = mapped_column(String(200))
    nit: Mapped[str | None] = mapped_column(String(20), unique=True)
    sector: Mapped[str | None] = mapped_column(String(120))
    ciudad: Mapped[str | None] = mapped_column(String(120))
    direccion: Mapped[str | None] = mapped_column(String(300))
    nombre_contacto: Mapped[str | None] = mapped_column(String(160))
    telefono_contacto: Mapped[str | None] = mapped_column(String(20))
