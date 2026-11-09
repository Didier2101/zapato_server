from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.usuario import Usuario


def buscar_por_correo(sesion: Session, correo: str) -> Usuario | None:
    return sesion.scalar(select(Usuario).where(Usuario.correo == correo))
