from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.base_datos.base import BaseDatos, ModeloConFechas, ModeloIdentificado


class ValoracionExperto(ModeloIdentificado, ModeloConFechas, BaseDatos):
    __tablename__ = "valoraciones_experto"
    __table_args__ = (
        CheckConstraint(
            "calidad_trabajo BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_calidad_trabajo",
        ),
        CheckConstraint(
            "cumplimiento BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_cumplimiento",
        ),
        CheckConstraint(
            "comunicacion BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_comunicacion",
        ),
        CheckConstraint(
            "profesionalismo BETWEEN 1 AND 5",
            name="ck_valoraciones_experto_profesionalismo",
        ),
        CheckConstraint(
            "estado_comentario IN ('pendiente', 'aprobado', 'rechazado')",
            name="ck_valoraciones_experto_estado_comentario",
        ),
        UniqueConstraint(
            "coincidencia_id",
            name="uq_valoraciones_experto_coincidencia",
        ),
    )

    coincidencia_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("coincidencias.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    calidad_trabajo: Mapped[int] = mapped_column(Integer, nullable=False)
    cumplimiento: Mapped[int] = mapped_column(Integer, nullable=False)
    comunicacion: Mapped[int] = mapped_column(Integer, nullable=False)
    profesionalismo: Mapped[int] = mapped_column(Integer, nullable=False)
    volveria_a_contratar: Mapped[bool] = mapped_column(Boolean, nullable=False)
    comentario: Mapped[str | None] = mapped_column(Text)
    estado_comentario: Mapped[str] = mapped_column(
        String(16), nullable=False, default="pendiente"
    )
