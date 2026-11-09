from fastapi import APIRouter

from app.api.v1.rutas import (
    administracion,
    autenticacion,
    cuenta,
    empresas,
    expertos,
    notificaciones,
    salud,
)

router_api_v1 = APIRouter()
router_api_v1.include_router(salud.router)
router_api_v1.include_router(autenticacion.router)
router_api_v1.include_router(cuenta.router)
router_api_v1.include_router(administracion.router)
router_api_v1.include_router(expertos.router)
router_api_v1.include_router(notificaciones.router)
router_api_v1.include_router(empresas.router)
