from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.base_datos.base import BaseDatos
from app.modelos import (  # noqa: F401
    Acuerdo,
    Coincidencia,
    Consentimiento,
    ConfiguracionComercial,
    CorreoPendiente,
    Credencial,
    Curso,
    EventoAuditoria,
    LecturaNotificacion,
    Necesidad,
    PerfilEmpresa,
    PerfilExperto,
    ProgresoCurso,
    Usuario,
    SolicitudDesactivacion,
)
from app.nucleo.configuracion import configuracion

config = context.config
config.set_main_option("sqlalchemy.url", configuracion.url_base_datos)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = BaseDatos.metadata


def ejecutar_migraciones_offline() -> None:
    context.configure(
        url=configuracion.url_base_datos,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def ejecutar_migraciones_online() -> None:
    configuracion_motor = config.get_section(config.config_ini_section, {})
    motor = engine_from_config(
        configuracion_motor,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with motor.connect() as conexion:
        context.configure(
            connection=conexion,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    ejecutar_migraciones_offline()
else:
    ejecutar_migraciones_online()
