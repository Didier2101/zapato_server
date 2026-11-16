from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, field_validator
from typing_extensions import Annotated


class CrearValoracionSolicitud(BaseModel):
    coincidencia_id: UUID
    calidad_trabajo: int = Field(ge=1, le=5)
    cumplimiento: int = Field(ge=1, le=5)
    comunicacion: int = Field(ge=1, le=5)
    profesionalismo: int = Field(ge=1, le=5)
    volveria_a_contratar: bool
    comentario: str | None = Field(default=None, max_length=1000)

    @field_validator("comentario")
    @classmethod
    def limpiar_comentario(cls, valor: str | None) -> str | None:
        return valor.strip() or None if valor is not None else None


class ResenaPublica(BaseModel):
    comentario: str
    promedio: float
    volveria_a_contratar: bool
    creado_en: datetime


class ResumenCalificacionesExperto(BaseModel):
    promedio: float | None
    cantidad: int
    calidad_trabajo: float | None
    cumplimiento: float | None
    comunicacion: float | None
    profesionalismo: float | None
    porcentaje_recontratacion: float | None
    resenas: list[ResenaPublica] = Field(default_factory=list)


class ValoracionCreadaRespuesta(BaseModel):
    id: UUID
    comentario_estado: str
    creado_en: datetime


class ComentarioPendienteRespuesta(BaseModel):
    id: UUID
    experto: str
    titulo_necesidad: str
    empresa: str
    promedio: float
    volveria_a_contratar: bool
    comentario: str
    creado_en: datetime


class DecisionComentarioSolicitud(BaseModel):
    aprobado: bool


class DecisionComentarioRespuesta(BaseModel):
    id: UUID
    comentario_estado: str


class ReporteTrabajoSolicitud(BaseModel):
    motivo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)
    ]


class TrabajoCompletadoExpertoRespuesta(BaseModel):
    coincidencia_id: UUID
    titulo: str
    completado_en: datetime
    calificar_desde: datetime
    estado_disputa: str | None
    motivo_disputa: str | None
    puede_reportar: bool


class DisputaCompletadoPendienteRespuesta(BaseModel):
    coincidencia_id: UUID
    experto: str
    titulo_necesidad: str
    empresa: str
    motivo: str
    reportado_en: datetime


class DecisionDisputaSolicitud(BaseModel):
    trabajo_completado: bool


class DecisionDisputaRespuesta(BaseModel):
    coincidencia_id: UUID
    estado_disputa: Literal["aceptada", "rechazada"]
