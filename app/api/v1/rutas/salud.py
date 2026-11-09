from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.base_datos.conexion import obtener_sesion

router = APIRouter(tags=["salud"])


@router.get("/salud")
def consultar_salud() -> dict[str, str]:
    return {"estado": "disponible"}


@router.get("/salud/listo")
def consultar_disponibilidad(
    sesion: Session = Depends(obtener_sesion),
) -> dict[str, str]:
    sesion.execute(text("SELECT 1"))
    return {"estado": "listo", "base_datos": "disponible"}
