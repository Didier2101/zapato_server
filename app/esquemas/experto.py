from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from typing_extensions import Annotated
from app.esquemas.comercial import EstimacionExperto

TextoNoVacio = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]


class RegistroCuentaExpertoSolicitud(BaseModel):
    correo: EmailStr
    contrasena: Annotated[str, Field(min_length=12, max_length=128)]
    acepta_tratamiento_datos: Literal[True]


class DatosPerfilExpertoSolicitud(BaseModel):
    tipo_documento: Literal["CC", "CE", "PASAPORTE", "PEP", "PPT"] | None = None
    numero_documento: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=4, max_length=32, pattern=r"^[A-Za-z0-9]+$")
    ] | None = None
    nombres: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ] | None = None
    apellidos: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ] | None = None
    telefono: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=7, max_length=20, pattern=r"^[0-9+() -]+$")
    ] | None = None
    fecha_nacimiento: date | None = None
    titulo_profesional: Annotated[TextoNoVacio, Field(max_length=160)] | None = None
    ciudad: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ] | None = None
    resumen_tecnico: Annotated[
        TextoNoVacio, Field(min_length=40, max_length=4000)
    ] | None = None
    sectores: Annotated[list[TextoNoVacio], Field(max_length=12)] | None = None
    especialidades: Annotated[list[TextoNoVacio], Field(max_length=20)] | None = None
    certificaciones: Annotated[list[TextoNoVacio], Field(max_length=20)] | None = None
    anos_experiencia: Annotated[int, Field(ge=0, le=70)] | None = None
    requiere_tarjeta_profesional: bool | None = None
    nivel_academico: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)
    ] | None = None
    institucion_educativa: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)
    ] | None = None
    programa_academico: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)
    ] | None = None
    anio_graduacion: Annotated[int, Field(ge=1950, le=2100)] | None = None

    @field_validator("fecha_nacimiento")
    @classmethod
    def validar_mayoria_edad(cls, fecha: date | None) -> date | None:
        if fecha is None:
            return fecha
        hoy = date.today()
        edad = hoy.year - fecha.year - (
            (hoy.month, hoy.day) < (fecha.month, fecha.day)
        )
        if edad < 18:
            raise ValueError("Debes tener al menos 18 años para registrarte.")
        return fecha

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, telefono: str | None) -> str | None:
        if telefono is not None and sum(caracter.isdigit() for caracter in telefono) < 7:
            raise ValueError("El teléfono debe incluir al menos 7 dígitos.")
        return telefono


class TelefonoPerfilExpertoSolicitud(BaseModel):
    telefono: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=7, max_length=20, pattern=r"^[0-9+() -]+$")
    ]

    @field_validator("telefono")
    @classmethod
    def validar_telefono(cls, telefono: str) -> str:
        if sum(caracter.isdigit() for caracter in telefono) < 7:
            raise ValueError("El teléfono debe incluir al menos 7 dígitos.")
        return telefono


class DisponibilidadExpertoSolicitud(BaseModel):
    tarifa_por_hora: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    tarifa_por_dia: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    dias_disponibles: list[Annotated[int, Field(ge=0, le=6)]] = Field(
        max_length=7
    )

    @field_validator("dias_disponibles")
    @classmethod
    def validar_dias_unicos(cls, dias: list[int]) -> list[int]:
        if len(dias) != len(set(dias)):
            raise ValueError("No repitas días de disponibilidad.")
        return sorted(dias)

    @model_validator(mode="after")
    def validar_tarifas_si_disponible(self) -> "DisponibilidadExpertoSolicitud":
        if self.dias_disponibles and (
            self.tarifa_por_hora is None and self.tarifa_por_dia is None
        ):
            raise ValueError(
                "Indica al menos una tarifa antes de marcar disponibilidad."
            )
        return self


class CredencialExpertoRespuesta(BaseModel):
    id: UUID
    tipo: str
    nombre_documento: str | None
    estado: str
    institucion: str | None = None
    nivel_academico: str | None = None
    anio_graduacion: int | None = None
    emitida_el: date | None = None
    vence_el: date | None = None
    observacion_revision: str | None = None


class PerfilExpertoRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    perfil_id: UUID
    usuario_id: UUID
    correo: EmailStr
    nombres: str | None
    apellidos: str | None
    tipo_documento: str | None = None
    numero_documento: str | None = None
    telefono: str | None = None
    tiene_foto: bool = False
    fecha_nacimiento: date | None
    titulo_profesional: str | None
    ciudad: str | None
    resumen_tecnico: str | None
    sectores: list[str]
    especialidades: list[str]
    certificaciones: list[str]
    anos_experiencia: int | None
    nivel_academico: str | None
    institucion_educativa: str | None
    programa_academico: str | None
    anio_graduacion: int | None
    tarifa_por_hora: Decimal | None
    tarifa_por_dia: Decimal | None
    dias_disponibles: list[int]
    requiere_tarjeta_profesional: bool
    estado_verificacion: str
    cuenta_activa: bool
    documentos: list[CredencialExpertoRespuesta]


class OportunidadExpertoRespuesta(BaseModel):
    coincidencia_id: UUID
    necesidad_id: UUID
    titulo: str
    descripcion: str
    ciudad: str | None
    fecha_inicio: date | None
    tipo_duracion: str | None
    cantidad_duracion: int | None
    hora_inicio: time | None
    hora_fin: time | None
    requisitos_obligatorios: list[str]
    certificaciones_requeridas: list[str]
    experiencia_minima: int | None
    porcentaje: Decimal
    justificacion: list[dict[str, str]]
    seleccionada: bool
    solicitud_pendiente: bool
    solicitud_vence_en: datetime | None
    estimacion: EstimacionExperto | None


class RespuestaSolicitudExperto(BaseModel):
    coincidencia_id: UUID
    estado: str


class RecomendacionesExpertoRespuesta(BaseModel):
    habilitado: bool
    mensaje: str
    oportunidades: list[OportunidadExpertoRespuesta]
