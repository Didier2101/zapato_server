import re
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
    model_validator,
)
from typing_extensions import Annotated
from app.esquemas.comercial import EstimacionEmpresa, EstimacionExperto
from app.esquemas.valoraciones import ResumenCalificacionesExperto


class RegistroEmpresaSolicitud(BaseModel):
    correo: EmailStr
    contrasena: Annotated[str, Field(min_length=12, max_length=128)]
    acepta_tratamiento_datos: Literal[True]


class DatosPerfilEmpresaSolicitud(BaseModel):
    razon_social: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
    ]
    nit: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=9,
            max_length=11,
            pattern=r"^\d{9}(-?\d)?$",
        ),
    ]
    sector: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    ciudad: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)
    ]
    direccion: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=300)
    ]
    nombre_contacto: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)
    ]
    telefono_contacto: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=7,
            max_length=20,
            pattern=r"^[0-9+() -]+$",
        ),
    ]

    @model_validator(mode="after")
    def validar_nit(self) -> "DatosPerfilEmpresaSolicitud":
        if not re.fullmatch(r"\d{9}(?:-?\d)?", self.nit):
            raise ValueError(
                "El NIT debe tener 9 dígitos y el dígito de verificación opcional."
            )
        if sum(caracter.isdigit() for caracter in self.telefono_contacto) < 7:
            raise ValueError("El teléfono de contacto debe incluir al menos 7 dígitos.")
        return self


class BorradorPerfilEmpresaSolicitud(BaseModel):
    razon_social: str | None = Field(default=None, max_length=200)
    nit: str | None = Field(default=None, max_length=11)
    sector: str | None = Field(default=None, max_length=120)
    ciudad: str | None = Field(default=None, max_length=120)
    direccion: str | None = Field(default=None, max_length=300)
    nombre_contacto: str | None = Field(default=None, max_length=160)
    telefono_contacto: str | None = Field(default=None, max_length=20)


class PerfilEmpresaRespuesta(BaseModel):
    perfil_id: UUID | None
    perfil_completo: bool
    razon_social: str | None = None
    nit: str | None = None
    sector: str | None = None
    ciudad: str | None = None
    direccion: str | None = None
    nombre_contacto: str | None = None
    telefono_contacto: str | None = None


class CrearNecesidadSolicitud(BaseModel):
    titulo: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=180)
    ]
    descripcion: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=20, max_length=10000)
    ]
    requisitos_obligatorios: list[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=300),
        ]
    ] = Field(default_factory=list, max_length=20)
    modalidad: Literal["presencial"] = "presencial"
    certificaciones_requeridas: list[
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=160),
        ]
    ] = Field(default_factory=list, max_length=20)
    experiencia_minima: int | None = Field(default=None, ge=0, le=70)
    requiere_tarjeta_profesional: bool = False
    fecha_inicio: date
    tipo_duracion: Literal["horas", "dias"]
    cantidad_duracion: int = Field(ge=1, le=720)
    hora_inicio: time
    hora_fin: time | None = None
    presupuesto_minimo: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )
    presupuesto_maximo: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )

    @model_validator(mode="after")
    def validar_rango_presupuesto(self) -> "CrearNecesidadSolicitud":
        if self.presupuesto_minimo is not None and self.presupuesto_maximo is not None:
            if self.presupuesto_minimo > self.presupuesto_maximo:
                raise ValueError("El presupuesto mínimo no puede superar el máximo.")
        if self.tipo_duracion == "horas":
            if self.cantidad_duracion > 24:
                raise ValueError("La duración por horas no puede superar 24 horas.")
            if self.hora_fin is not None:
                raise ValueError(
                    "Cuando la duración se indica en horas, no indiques una hora de fin."
                )
        elif self.hora_fin is None or self.hora_inicio == self.hora_fin:
            raise ValueError(
                "Indica un horario de inicio y fin diferente para cada día."
            )
        return self


class ActualizarNecesidadSolicitud(CrearNecesidadSolicitud):
    pass


class CambiarEstadoNecesidadSolicitud(BaseModel):
    activa: bool


class NecesidadRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    titulo: str
    estado: str
    modalidad: str
    ciudad: str | None
    fecha_inicio: date | None
    tipo_duracion: str | None
    cantidad_duracion: int | None
    hora_inicio: time | None
    hora_fin: time | None
    descripcion: str | None = None
    requisitos_obligatorios: list[str] = Field(default_factory=list)
    certificaciones_requeridas: list[str] = Field(default_factory=list)
    experiencia_minima: int | None = None
    requiere_tarjeta_profesional: bool = False
    presupuesto_minimo: Decimal | None = None
    presupuesto_maximo: Decimal | None = None
    busqueda_expertos_en: datetime | None = None
    creado_en: datetime
    cantidad_coincidencias: int


class CoincidenciaEmpresaRespuesta(BaseModel):
    coincidencia_id: UUID
    porcentaje: Decimal
    justificacion: list[dict[str, str]]
    titulo_profesional: str | None
    resumen_tecnico: str | None
    sectores: list[str]
    especialidades: list[str]
    certificaciones: list[str]
    anos_experiencia: int | None
    nivel_academico: str | None
    programa_academico: str | None
    valor_estimado: Decimal | None
    estimacion: EstimacionEmpresa | None
    seleccionada: bool
    solicitud_pendiente: bool
    solicitud_vence_en: datetime | None
    servicio_completado: bool
    calificar_desde: datetime | None
    calificacion_habilitada: bool
    estado_disputa: str | None
    valoracion_realizada: bool
    calificaciones: ResumenCalificacionesExperto


class SeleccionarCoincidenciaSolicitud(BaseModel):
    coincidencia_id: UUID


class SeleccionCoincidenciaRespuesta(BaseModel):
    coincidencia_id: UUID
    estado: str


class NecesidadAdministracionRespuesta(BaseModel):
    id: UUID
    empresa: str
    titulo: str
    descripcion: str
    requisitos_obligatorios: list[str]
    certificaciones_requeridas: list[str]
    experiencia_minima: int | None
    requiere_tarjeta_profesional: bool
    presupuesto_minimo: Decimal | None
    presupuesto_maximo: Decimal | None
    estado: str
    modalidad: str
    ciudad: str | None
    fecha_inicio: date | None
    tipo_duracion: str | None
    cantidad_duracion: int | None
    hora_inicio: time | None
    hora_fin: time | None
    creado_en: datetime
    cantidad_coincidencias: int
    sin_ver: bool


class CoincidenciaAdministracionRespuesta(BaseModel):
    codigo_experto: UUID
    coincidencia_id: UUID
    porcentaje: Decimal
    estado: str
    justificacion: list[dict[str, str]]
    titulo_profesional: str | None
    resumen_tecnico: str | None
    sectores: list[str]
    especialidades: list[str]
    certificaciones: list[str]
    anos_experiencia: int | None
    nivel_academico: str | None
    programa_academico: str | None
    valor_estimado: Decimal | None
    estimacion_empresa: EstimacionEmpresa | None
    estimacion_experto: EstimacionExperto | None
