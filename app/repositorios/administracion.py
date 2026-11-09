from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.credencial import Credencial
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario


def listar_expertos_pendientes(
    sesion: Session,
) -> list[tuple[PerfilExperto, Usuario]]:
    consulta = (
        select(PerfilExperto, Usuario)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(
            PerfilExperto.estado_verificacion == "pendiente",
            Usuario.rol == "experto",
        )
        .order_by(PerfilExperto.creado_en.asc())
    )
    return list(sesion.execute(consulta).all())


def listar_expertos_para_seguimiento(
    sesion: Session,
) -> list[tuple[PerfilExperto, Usuario]]:
    consulta = (
        select(PerfilExperto, Usuario)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(Usuario.rol == "experto")
        .order_by(PerfilExperto.creado_en.desc())
    )
    return list(sesion.execute(consulta).all())


def buscar_experto(
    sesion: Session, perfil_id: UUID
) -> tuple[PerfilExperto, Usuario] | None:
    consulta = (
        select(PerfilExperto, Usuario)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(PerfilExperto.id == perfil_id, Usuario.rol == "experto")
        .with_for_update()
    )
    resultado = sesion.execute(consulta).one_or_none()
    return resultado


def buscar_experto_para_seguimiento(
    sesion: Session, perfil_id: UUID
) -> tuple[PerfilExperto, Usuario] | None:
    consulta = (
        select(PerfilExperto, Usuario)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(PerfilExperto.id == perfil_id, Usuario.rol == "experto")
    )
    return sesion.execute(consulta).one_or_none()


def buscar_credencial(sesion: Session, credencial_id: UUID) -> Credencial | None:
    return sesion.get(Credencial, credencial_id)


def listar_credenciales(sesion: Session, perfil_id: UUID) -> list[Credencial]:
    consulta = (
        select(Credencial)
        .where(Credencial.experto_id == perfil_id)
        .order_by(Credencial.creado_en.asc())
    )
    return list(sesion.scalars(consulta).all())
