from typing import Any

from sqlalchemy import CheckConstraint, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class Curso(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "cursos"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('borrador', 'publicado')",
            name="ck_cursos_estado_valido",
        ),
    )

    titulo: Mapped[str] = mapped_column(String(160), nullable=False)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    lecciones: Mapped[list[dict[str, str]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    preguntas: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    estado: Mapped[str] = mapped_column(
        String(16), nullable=False, default="borrador"
    )
