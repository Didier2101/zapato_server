from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.nucleo.configuracion import configuracion

motor = create_engine(
    configuracion.url_base_datos,
    pool_pre_ping=True,
)
FabricaSesiones = sessionmaker(
    bind=motor,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def obtener_sesion() -> Generator[Session, None, None]:
    sesion = FabricaSesiones()
    try:
        yield sesion
    finally:
        sesion.close()
