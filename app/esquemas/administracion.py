from datetime import datetime
from uuid import UUID

from typing import Literal

from pydantic import BaseModel, ConfigDict, StringConstraints
from typing_extensions import Annotated

from app.esquemas.experto import CredencialExpertoRespuesta


class PasoProgresoExpertoRespuesta(BaseModel):
    clave: str
    titulo: str
    estado: Literal[
        "completado",
        "pendiente",
        "pendiente_envio",
        "en_revision",
        "rechazado",
        "bloqueado",
        "en_curso",
    ]
    detalle: str | None = None


class ProgresoExpertoRespuesta(BaseModel):
    porcentaje: int
    pasos: list[PasoProgresoExpertoRespuesta]


class CursoProgresoExpertoRespuesta(BaseModel):
    curso_id: UUID
    titulo: str
    estado: Literal["bloqueado", "pendiente", "en_curso", "completado"]
    intentos: int
    puntaje: int | None
    completado_en: datetime | None


class ExpertoSeguimientoFilaRespuesta(BaseModel):
    perfil_id: UUID
    correo: str
    nombres: str | None
    apellidos: str | None
    titulo_profesional: str | None
    creado_en: datetime
    estado: Literal[
        "en_proceso",
        "en_revision",
        "admitido",
        "en_cursos",
        "activo",
        "requiere_correcciones",
    ]


class ExpertoPendienteRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    perfil_id: UUID
    usuario_id: UUID
    correo: str
    nombres: str | None
    apellidos: str | None
    tipo_documento: str | None = None
    numero_documento: str | None = None
    telefono: str | None = None
    tiene_foto: bool = False
    titulo_profesional: str | None
    resumen_tecnico: str | None
    sectores: list[str]
    especialidades: list[str]
    certificaciones: list[str]
    anos_experiencia: int | None
    nivel_academico: str | None
    institucion_educativa: str | None
    programa_academico: str | None
    anio_graduacion: int | None
    estado_verificacion: str
    creado_en: datetime
    documentos: list[CredencialExpertoRespuesta]
    progreso: ProgresoExpertoRespuesta
    cursos: list[CursoProgresoExpertoRespuesta]


class RechazarExpertoSolicitud(BaseModel):
    motivo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)
    ]


class RechazarCredencialSolicitud(BaseModel):
    motivo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)
    ]


class DecisionExpertoRespuesta(BaseModel):
    perfil_id: UUID
    estado_verificacion: str
    cuenta_activa: bool
