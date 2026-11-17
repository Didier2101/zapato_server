import asyncio
import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi.middleware.cors import CORSMiddleware
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1.router import router_api_v1
from app.base_datos.conexion import FabricaSesiones
from app.nucleo.configuracion import configuracion
from app.servicios.correos_pendientes import procesar_correos_pendientes
from app.servicios.solicitudes_expertos import expirar_solicitudes_expertos

logger = logging.getLogger(__name__)


def _procesar_notificaciones_pendientes() -> None:
    with FabricaSesiones() as sesion:
        expirar_solicitudes_expertos(sesion)
        procesar_correos_pendientes(sesion)


@asynccontextmanager
async def ciclo_notificaciones(_: FastAPI) -> AsyncIterator[None]:
    async def trabajador() -> None:
        while True:
            try:
                await asyncio.to_thread(_procesar_notificaciones_pendientes)
            except Exception:
                logger.exception("No se pudieron procesar solicitudes y correos pendientes.")
            await asyncio.sleep(15)

    tarea = asyncio.create_task(trabajador())
    try:
        yield
    finally:
        tarea.cancel()
        try:
            await tarea
        except asyncio.CancelledError:
            pass


aplicacion = FastAPI(title=configuracion.nombre_aplicacion, lifespan=ciclo_notificaciones)
aplicacion.add_middleware(
    CORSMiddleware,
    allow_origins=[configuracion.origen_frontend],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Content-Type"],
)
aplicacion.include_router(router_api_v1, prefix=configuracion.prefijo_api_v1)


@aplicacion.middleware("http")
async def limitar_tamano_carga_documento(solicitud: Request, siguiente):
    if (
        solicitud.method == "POST"
        and solicitud.url.path.endswith(
            ("/expertos/mi-perfil/documentos", "/expertos/mi-perfil/foto")
        )
    ):
        content_length = solicitud.headers.get("content-length")
        es_foto = solicitud.url.path.endswith("/foto")
        limite_carga = (6 if es_foto else 11) * 1024 * 1024
        if (
            content_length is None
            or not content_length.isdecimal()
            or int(content_length) > limite_carga
        ):
            return JSONResponse(
                status_code=413,
                content={
                    "detail": (
                        "La carga debe incluir una foto de máximo 5 MB."
                        if es_foto
                        else "La carga debe incluir un único PDF de máximo 10 MB."
                    )
                },
            )
    return await siguiente(solicitud)
