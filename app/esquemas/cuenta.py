from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


class CambioContrasena(BaseModel):
    contrasena_actual: str = Field(min_length=1, max_length=128)
    contrasena_nueva: str = Field(min_length=12, max_length=128)
    confirmar_contrasena: str = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def validar_contrasenas(self):
        if not self.contrasena_nueva.strip() or self.contrasena_nueva != self.confirmar_contrasena:
            raise ValueError("La nueva contraseña debe ser válida y coincidir con la confirmación.")
        return self


class CambioCorreo(BaseModel):
    correo: EmailStr
    contrasena_actual: str = Field(min_length=1, max_length=128)

    @field_validator("correo")
    @classmethod
    def validar_longitud(cls, valor: EmailStr) -> EmailStr:
        if len(valor) > 254:
            raise ValueError("El correo no puede superar 254 caracteres.")
        return valor


class ConfirmarCorreo(BaseModel):
    token: str = Field(min_length=40, max_length=128)


class EstadoSolicitud(BaseModel):
    estado: Literal["pendiente", "aprobada", "rechazada"] | None


MotivoDesactivacion = Literal[
    "no_necesito_servicio",
    "falta_oportunidades",
    "dificultad_uso",
    "privacidad",
    "otro",
]


class SolicitudDesactivacionDatos(BaseModel):
    motivo: MotivoDesactivacion
    detalle_motivo: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validar_detalle(self):
        detalle = self.detalle_motivo.strip() if self.detalle_motivo else None
        if self.motivo == "otro" and not detalle:
            raise ValueError("Describe el motivo cuando seleccionas otro.")
        self.detalle_motivo = detalle if self.motivo == "otro" else None
        return self


class SolicitudAdmin(BaseModel):
    id: UUID
    usuario_id: UUID
    correo: str
    nombres: str | None
    apellidos: str | None
    creado_en: datetime
    motivo: MotivoDesactivacion | None
    detalle_motivo: str | None


class DecisionSolicitud(BaseModel):
    decision: Literal["aprobar", "rechazar"]
