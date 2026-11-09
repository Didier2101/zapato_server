from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modelos.curso import Curso
from app.modelos.progreso_curso import ProgresoCurso


def listar_cursos(sesion: Session, *, publicados: bool = False) -> list[Curso]:
    consulta = select(Curso).order_by(Curso.creado_en.desc())
    if publicados:
        consulta = consulta.where(Curso.estado == "publicado")
    return list(sesion.scalars(consulta).all())


def buscar_curso(sesion: Session, curso_id: UUID) -> Curso | None:
    return sesion.get(Curso, curso_id)


def buscar_progreso(
    sesion: Session, perfil_experto_id: UUID, curso_id: UUID
) -> ProgresoCurso | None:
    consulta = select(ProgresoCurso).where(
        ProgresoCurso.perfil_experto_id == perfil_experto_id,
        ProgresoCurso.curso_id == curso_id,
    )
    return sesion.scalar(consulta)


def listar_progresos(
    sesion: Session, perfil_experto_id: UUID
) -> list[ProgresoCurso]:
    consulta = select(ProgresoCurso).where(
        ProgresoCurso.perfil_experto_id == perfil_experto_id
    )
    return list(sesion.scalars(consulta).all())


def reiniciar_progresos_curso(sesion: Session, curso_id: UUID) -> None:
    sesion.execute(
        delete(ProgresoCurso).where(ProgresoCurso.curso_id == curso_id)
    )
