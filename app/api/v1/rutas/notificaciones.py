import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.dependencias import (
    NOMBRE_COOKIE_SESION,
    exigir_administrador,
    exigir_empresa,
    exigir_experto,
)
from app.base_datos.conexion import FabricaSesiones, obtener_sesion
from app.modelos.usuario import Usuario
from app.nucleo.seguridad import validar_token_sesion
from app.servicios.autenticacion import validar_configuracion_sesion
from app.servicios.notificaciones import (
    aprobacion_pendiente, contadores_administracion, marcar_aprobacion_vista,
    marcar_necesidad_vista, marcar_respuesta_empresa_vista,
    marcar_solicitud_experto_vista, respuestas_empresa_no_leidas,
    solicitudes_experto_no_leidas,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/notificaciones", tags=["notificaciones"])


def _consultar_contadores(
    token: str, usuario_id: UUID, secreto: str
) -> dict[str, object] | None:
    with FabricaSesiones() as sesion:
        usuario = sesion.get(Usuario, usuario_id)
        if (
            usuario is None or not usuario.activo or usuario.rol != "administrador"
            or validar_token_sesion(token, secreto, usuario.version_sesion) != usuario_id
        ):
            return None
        return contadores_administracion(sesion, usuario_id)


def _consultar_experto(token: str, usuario_id: UUID, secreto: str) -> dict[str, object] | None:
    with FabricaSesiones() as sesion:
        usuario = sesion.get(Usuario, usuario_id)
        if (
            usuario is None or not usuario.activo or usuario.rol != "experto"
            or not usuario.correo_verificado
            or validar_token_sesion(token, secreto, usuario.version_sesion) != usuario_id
        ):
            return None
        evento_id = aprobacion_pendiente(sesion, usuario_id)
        return {
            "perfil_aprobado": str(evento_id) if evento_id else None,
            "solicitudes": solicitudes_experto_no_leidas(sesion, usuario_id),
        }


def _consultar_empresa(
    token: str, usuario_id: UUID, secreto: str
) -> dict[str, object] | None:
    with FabricaSesiones() as sesion:
        usuario = sesion.get(Usuario, usuario_id)
        if (
            usuario is None or not usuario.activo or usuario.rol != "empresa"
            or validar_token_sesion(token, secreto, usuario.version_sesion) != usuario_id
        ):
            return None
        return {
            "respuestas_solicitud": respuestas_empresa_no_leidas(sesion, usuario_id)
        }


def _flujo_eventos(
    solicitud: Request,
    usuario_id: UUID,
    consultar: Callable[[str, UUID, str], dict[str, object] | None],
) -> StreamingResponse:
    token = solicitud.cookies.get(NOMBRE_COOKIE_SESION, "")
    secreto = validar_configuracion_sesion()

    async def emitir() -> AsyncIterator[str]:
        anterior: dict[str, object] | None = None
        while not await solicitud.is_disconnected():
            try:
                resultado = await asyncio.to_thread(consultar, token, usuario_id, secreto)
            except Exception:
                logger.exception("No se pudieron consultar las notificaciones.")
                yield 'event: fallo\ndata: {"mensaje":"No se pudieron actualizar las notificaciones."}\n\n'
                return
            if resultado is None:
                yield 'event: sesion-expirada\ndata: {}\n\n'
                return
            if resultado != anterior:
                yield f"data: {json.dumps(resultado)}\n\n"
                anterior = resultado
            else:
                yield ": conectado\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(
        emitir(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/administracion/eventos")
async def eventos_administracion(
    solicitud: Request,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> StreamingResponse:
    usuario_id = administrador.id
    sesion.close()
    return _flujo_eventos(solicitud, usuario_id, _consultar_contadores)


@router.get("/experto/eventos")
async def eventos_experto(
    solicitud: Request,
    experto: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> StreamingResponse:
    usuario_id = experto.id
    sesion.close()
    return _flujo_eventos(solicitud, usuario_id, _consultar_experto)


@router.get("/empresa/eventos")
async def eventos_empresa(
    solicitud: Request,
    empresa: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> StreamingResponse:
    usuario_id = empresa.id
    sesion.close()
    return _flujo_eventos(solicitud, usuario_id, _consultar_empresa)


@router.post("/experto/aprobaciones/{evento_id}/lectura", status_code=status.HTTP_204_NO_CONTENT)
def registrar_lectura_aprobacion(
    evento_id: UUID,
    experto: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    marcar_aprobacion_vista(sesion, experto.id, evento_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/experto/solicitudes/{evento_id}/lectura",
    status_code=status.HTTP_204_NO_CONTENT,
)
def registrar_lectura_solicitud_experto(
    evento_id: UUID,
    experto: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    marcar_solicitud_experto_vista(sesion, experto.id, evento_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/empresa/respuestas-solicitud/{evento_id}/lectura",
    status_code=status.HTTP_204_NO_CONTENT,
)
def registrar_lectura_respuesta_empresa(
    evento_id: UUID,
    empresa: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    marcar_respuesta_empresa_vista(sesion, empresa.id, evento_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/administracion/necesidades/{necesidad_id}/lectura", status_code=status.HTTP_204_NO_CONTENT)
def registrar_lectura_necesidad(
    necesidad_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    marcar_necesidad_vista(sesion, administrador.id, necesidad_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
