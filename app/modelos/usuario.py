from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Usuario(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint(
            "rol IN ('experto', 'empresa', 'administrador')",
            name="ck_usuarios_rol_valido",
        ),
    )

    correo: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    hash_contrasena: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False)
    activo: Mapped[bool] = mapped_column(nullable=False, default=True)
    nombres: Mapped[str | None] = mapped_column(String(100))
    apellidos: Mapped[str | None] = mapped_column(String(100))
    version_sesion: Mapped[int] = mapped_column(nullable=False, default=0, server_default=text("0"))
    correo_pendiente: Mapped[str | None] = mapped_column(String(320))
    token_correo_hash: Mapped[str | None] = mapped_column(String(64))
    token_correo_vence: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correo_verificado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    token_registro_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    token_registro_vence: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
