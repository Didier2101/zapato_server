from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class ProgresoCurso(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "progresos_curso"
    __table_args__ = (
        UniqueConstraint(
            "perfil_experto_id",
            "curso_id",
            name="uq_progresos_curso_experto_curso",
        ),
        CheckConstraint("intentos >= 0", name="ck_progresos_curso_intentos_no_negativos"),
        CheckConstraint(
            "puntaje IS NULL OR (puntaje >= 0 AND puntaje <= 100)",
            name="ck_progresos_curso_puntaje_valido",
        ),
    )

    perfil_experto_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("perfiles_experto.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    curso_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cursos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    intentos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    puntaje: Mapped[int | None] = mapped_column(Integer)
    completado: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completado_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
