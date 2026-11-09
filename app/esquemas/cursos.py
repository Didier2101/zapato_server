from datetime import datetime
from uuid import UUID
import re
from urllib.parse import parse_qs, urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from typing_extensions import Annotated

TextoCurso = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]


class LeccionCursoSolicitud(BaseModel):
    titulo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)
    ]
    contenido: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=10000)
    ]
    video_url: str | None = None

    @field_validator("video_url")
    @classmethod
    def validar_video_youtube(cls, valor: str | None) -> str | None:
        if valor is None or not valor.strip():
            return None
        valor = valor.strip()
        if len(valor) > 500:
            raise ValueError("El enlace de YouTube es demasiado largo.")
        try:
            url = urlsplit(valor)
            host = url.hostname
            puerto = url.port
        except ValueError as error:
            raise ValueError("El enlace de YouTube no es válido.") from error
        parametros = parse_qs(url.query)
        if url.scheme != "https" or puerto is not None or url.username or url.password:
            raise ValueError("Usa un enlace HTTPS válido de YouTube.")
        if host in {"youtube.com", "www.youtube.com", "m.youtube.com"} and url.path == "/watch":
            video = parametros.get("v", [""])[0]
        elif host == "youtu.be":
            video = url.path.removeprefix("/")
        else:
            raise ValueError("Usa un enlace de video de YouTube.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            raise ValueError("El identificador del video de YouTube no es válido.")
        tiempos = parametros.get("t", parametros.get("start", []))
        if tiempos and not re.fullmatch(r"\d+s?", tiempos[0]):
            raise ValueError("El tiempo inicial debe estar indicado en segundos.")
        return valor


class PreguntaCursoSolicitud(BaseModel):
    pregunta: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=500)
    ]
    opciones: list[TextoCurso] = Field(min_length=2, max_length=5)
    respuesta_correcta: int = Field(ge=0, le=4)

    @model_validator(mode="after")
    def validar_respuesta_correcta(self) -> "PreguntaCursoSolicitud":
        if self.respuesta_correcta >= len(self.opciones):
            raise ValueError("La respuesta correcta debe corresponder a una opción.")
        return self


class CursoGuardarSolicitud(BaseModel):
    titulo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)
    ]
    descripcion: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=2000)
    ]
    lecciones: list[LeccionCursoSolicitud] = Field(default_factory=list, max_length=30)
    preguntas: list[PreguntaCursoSolicitud] = Field(
        default_factory=list, max_length=50
    )


class LeccionCursoRespuesta(BaseModel):
    titulo: str
    contenido: str
    video_url: str | None = None


class PreguntaCursoAdminRespuesta(PreguntaCursoSolicitud):
    pass


class PreguntaCursoExpertoRespuesta(BaseModel):
    pregunta: str
    opciones: list[str]


class CursoAdminRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    titulo: str
    descripcion: str
    lecciones: list[LeccionCursoRespuesta]
    preguntas: list[PreguntaCursoAdminRespuesta]
    estado: str
    creado_en: datetime


class CursoExpertoRespuesta(BaseModel):
    id: UUID
    titulo: str
    descripcion: str
    lecciones: list[LeccionCursoRespuesta]
    preguntas: list[PreguntaCursoExpertoRespuesta]
    intentos: int
    puntaje: int | None
    completado: bool
    umbral_aprobacion: int = 80


class EvaluarCursoSolicitud(BaseModel):
    respuestas: list[int] = Field(min_length=1, max_length=50)


class EvaluacionCursoRespuesta(BaseModel):
    curso_id: UUID
    puntaje: int
    umbral_aprobacion: int = 80
    aprobada: bool
    intentos: int
    cursos_completados: int
    cursos_totales: int
