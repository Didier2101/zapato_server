from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos.credencial import Credencial
from app.modelos.consentimiento import Consentimiento
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario


def guardar_registro(
    sesion: Session,
    usuario: Usuario,
    perfil: PerfilExperto,
    consentimiento: Consentimiento,
) -> None:
    sesion.add(usuario)
    sesion.flush()
    sesion.add_all([perfil, consentimiento])
    sesion.flush()


def buscar_perfil_por_usuario(
    sesion: Session, usuario: Usuario
) -> PerfilExperto | None:
    consulta = select(PerfilExperto).where(PerfilExperto.usuario_id == usuario.id)
    return sesion.scalar(consulta)


def listar_credenciales(
    sesion: Session, perfil_id: object
) -> list[Credencial]:
    consulta = (
        select(Credencial)
        .where(Credencial.experto_id == perfil_id)
        .order_by(Credencial.creado_en.asc())
    )
    return list(sesion.scalars(consulta).all())


def buscar_credencial(
    sesion: Session, credencial_id: object
) -> Credencial | None:
    return sesion.get(Credencial, credencial_id)
