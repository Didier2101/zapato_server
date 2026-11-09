from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Configuracion(BaseSettings):
    nombre_aplicacion: str = Field(
        default="Zapatero a tu zapato API", validation_alias="APP_NAME"
    )
    prefijo_api_v1: str = Field(default="/api/v1", validation_alias="API_V1_PREFIX")
    url_base_datos: str = Field(
        default="postgresql+psycopg://postgres:postgres@localhost:5432/zapatero",
        validation_alias="DATABASE_URL",
    )
    origen_frontend: str = Field(
        default="http://localhost:3000", validation_alias="FRONTEND_ORIGIN"
    )
    secreto_sesion: str = Field(default="", validation_alias="SESSION_SECRET")
    duracion_sesion_segundos: int = Field(
        default=28800, validation_alias="SESSION_DURATION_SECONDS"
    )
    cookie_segura: bool = Field(default=False, validation_alias="COOKIE_SECURE")
    smtp_host: str = Field(default="", validation_alias="SMTP_HOST")
    smtp_puerto: int = Field(default=1025, validation_alias="SMTP_PORT")
    smtp_remitente: str = Field(default="", validation_alias="SMTP_FROM")
    smtp_usuario: str = Field(default="", validation_alias="SMTP_USER")
    smtp_contrasena: str = Field(default="", validation_alias="SMTP_PASSWORD")
    smtp_starttls: bool = Field(default=False, validation_alias="SMTP_STARTTLS")
    directorio_documentos_privados: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2]
        / "private_storage"
        / "credentials",
        validation_alias="PRIVATE_DOCUMENTS_DIR",
    )
    almacenamiento_url: str = Field(default="http://127.0.0.1:9000", validation_alias="STORAGE_URL")
    almacenamiento_acceso: str = Field(default="", validation_alias="STORAGE_ACCESS_KEY")
    almacenamiento_secreto: str = Field(default="", validation_alias="STORAGE_SECRET_KEY")
    almacenamiento_bucket: str = Field(default="zapatero-privado", validation_alias="STORAGE_BUCKET")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


configuracion = Configuracion()
