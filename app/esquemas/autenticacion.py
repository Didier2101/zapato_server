from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class InicioSesionSolicitud(BaseModel):
    correo: str = Field(
        min_length=3,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    contrasena: str = Field(min_length=1, max_length=128)


class UsuarioSesionRespuesta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    usuario_id: UUID
    correo: str
    rol: str
    nombre_completo: str | None = None
