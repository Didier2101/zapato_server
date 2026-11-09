from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ForeignKey, JSON, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloIdentificado


class PerfilTecnicoIndexado(ModeloIdentificado, BaseDatos):
    __tablename__ = "perfiles_tecnicos_indexados"

    experto_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("perfiles_experto.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    hoja_vida: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    terminos: Mapped[dict[str, int]] = mapped_column(JSON, nullable=False)
    documentos_tecnicos_indizados: Mapped[int] = mapped_column(
        nullable=False, default=0
    )
    version_vectorizador: Mapped[str] = mapped_column(
        String(40), nullable=False, default="tfidf-es-v1"
    )
    generado_en: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )
