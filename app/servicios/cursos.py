from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.esquemas.cursos import (
    CursoGuardarSolicitud,
    EvaluarCursoSolicitud,
    LeccionCursoSolicitud,
)
from app.modelos.curso import Curso
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.progreso_curso import ProgresoCurso
from app.modelos.usuario import Usuario
from app.repositorios import cursos as repositorio_cursos
from app.repositorios import expertos as repositorio_expertos

UMBRAL_APROBACION = 80
CANTIDAD_MINIMA_PREGUNTAS = 3


def _datos_contenido(solicitud: CursoGuardarSolicitud) -> dict[str, object]:
    return {
        "titulo": solicitud.titulo,
        "descripcion": solicitud.descripcion,
        "lecciones": [leccion.model_dump() for leccion in solicitud.lecciones],
        "preguntas": [pregunta.model_dump() for pregunta in solicitud.preguntas],
    }


def listar_cursos_administracion(sesion: Session) -> list[Curso]:
    return repositorio_cursos.listar_cursos(sesion)


def crear_curso(
    sesion: Session,
    administrador: Usuario,
    solicitud: CursoGuardarSolicitud,
) -> Curso:
    curso = Curso(**_datos_contenido(solicitud), estado="borrador")
    sesion.add(curso)
    sesion.flush()
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_creo_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
        )
    )
    sesion.commit()
    sesion.refresh(curso)
    return curso


def actualizar_curso(
    sesion: Session,
    administrador: Usuario,
    curso_id: UUID,
    solicitud: CursoGuardarSolicitud,
) -> Curso:
    curso = repositorio_cursos.buscar_curso(sesion, curso_id)
    if curso is None:
        raise HTTPException(status_code=404, detail="No se encontró el curso.")
    if curso.estado != "borrador":
        raise HTTPException(
            status_code=409,
            detail="Despublica el curso antes de modificar su contenido.",
        )
    contenido = _datos_contenido(solicitud)
    contenido_anterior = {
        "titulo": curso.titulo,
        "descripcion": curso.descripcion,
        "lecciones": [LeccionCursoSolicitud.model_validate(leccion).model_dump() for leccion in curso.lecciones],
        "preguntas": curso.preguntas,
    }
    if contenido_anterior != contenido:
        repositorio_cursos.reiniciar_progresos_curso(sesion, curso.id)
    for campo, valor in contenido.items():
        setattr(curso, campo, valor)
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_actualizo_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
        )
    )
    sesion.commit()
    sesion.refresh(curso)
    return curso


def publicar_curso(
    sesion: Session, administrador: Usuario, curso_id: UUID
) -> Curso:
    curso = repositorio_cursos.buscar_curso(sesion, curso_id)
    if curso is None:
        raise HTTPException(status_code=404, detail="No se encontró el curso.")
    if curso.estado != "borrador":
        raise HTTPException(status_code=409, detail="El curso ya está publicado.")
    if not curso.lecciones:
        raise HTTPException(
            status_code=409, detail="Agrega al menos una lección antes de publicar."
        )
    if len(curso.preguntas) < CANTIDAD_MINIMA_PREGUNTAS:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Agrega al menos {CANTIDAD_MINIMA_PREGUNTAS} preguntas "
                "antes de publicar."
            ),
        )

    curso.estado = "publicado"
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_publico_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
        )
    )
    sesion.commit()
    sesion.refresh(curso)
    return curso


def despublicar_curso(
    sesion: Session, administrador: Usuario, curso_id: UUID
) -> Curso:
    curso = repositorio_cursos.buscar_curso(sesion, curso_id)
    if curso is None:
        raise HTTPException(status_code=404, detail="No se encontró el curso.")
    if curso.estado != "publicado":
        raise HTTPException(status_code=409, detail="El curso ya es un borrador.")

    curso.estado = "borrador"
    repositorio_cursos.reiniciar_progresos_curso(sesion, curso.id)
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_despublico_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
        )
    )
    sesion.commit()
    sesion.refresh(curso)
    return curso


def eliminar_borrador_curso(
    sesion: Session, administrador: Usuario, curso_id: UUID
) -> None:
    curso = repositorio_cursos.buscar_curso(sesion, curso_id)
    if curso is None:
        raise HTTPException(status_code=404, detail="No se encontró el curso.")
    if curso.estado != "borrador":
        raise HTTPException(
            status_code=409,
            detail="Despublica el curso antes de eliminarlo.",
        )
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_elimino_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
        )
    )
    sesion.delete(curso)
    sesion.commit()


def progreso_cursos(
    sesion: Session, perfil: PerfilExperto
) -> tuple[str, str, int, int]:
    cursos = repositorio_cursos.listar_cursos(sesion, publicados=True)
    if perfil.estado_verificacion != "verificado":
        return "bloqueado", "Pendiente de aprobación del perfil", 0, len(cursos)
    if not cursos:
        return "pendiente", "Aún no hay cursos obligatorios publicados", 0, 0

    progresos = repositorio_cursos.listar_progresos(sesion, perfil.id)
    completados_ids = {
        progreso.curso_id for progreso in progresos if progreso.completado
    }
    completados = sum(curso.id in completados_ids for curso in cursos)
    estado = "completado" if completados == len(cursos) else "pendiente"
    detalle = f"{completados} de {len(cursos)} cursos obligatorios completados"
    return estado, detalle, completados, len(cursos)


def experto_habilitado_para_empresas(
    sesion: Session, perfil: PerfilExperto
) -> bool:
    estado, _, completados, total = progreso_cursos(sesion, perfil)
    return estado == "completado" and total > 0 and completados == total


def detalle_progreso_cursos(
    sesion: Session, perfil: PerfilExperto
) -> list[dict[str, object]]:
    cursos = repositorio_cursos.listar_cursos(sesion, publicados=True)
    progresos = {
        progreso.curso_id: progreso
        for progreso in repositorio_cursos.listar_progresos(sesion, perfil.id)
    }
    resultado = []
    for curso in cursos:
        progreso = progresos.get(curso.id)
        if perfil.estado_verificacion != "verificado":
            estado = "bloqueado"
        elif progreso is None:
            estado = "pendiente"
        elif progreso.completado:
            estado = "completado"
        elif progreso.intentos:
            estado = "en_curso"
        else:
            estado = "pendiente"
        resultado.append(
            {
                "curso_id": curso.id,
                "titulo": curso.titulo,
                "estado": estado,
                "intentos": progreso.intentos if progreso else 0,
                "puntaje": progreso.puntaje if progreso else None,
                "completado_en": progreso.completado_en if progreso else None,
            }
        )
    return resultado


def _perfil_experto(sesion: Session, usuario: Usuario) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(status_code=404, detail="No se encontró el perfil experto.")
    if perfil.estado_verificacion != "verificado":
        raise HTTPException(
            status_code=403,
            detail="Los cursos se habilitan después de aprobar el perfil.",
        )
    return perfil


def listar_cursos_experto(
    sesion: Session, usuario: Usuario
) -> tuple[PerfilExperto, list[dict[str, object]]]:
    perfil = _perfil_experto(sesion, usuario)
    cursos = repositorio_cursos.listar_cursos(sesion, publicados=True)
    progresos = {
        progreso.curso_id: progreso
        for progreso in repositorio_cursos.listar_progresos(sesion, perfil.id)
    }
    resultado = []
    for curso in cursos:
        progreso = progresos.get(curso.id)
        resultado.append(
            {
                "id": curso.id,
                "titulo": curso.titulo,
                "descripcion": curso.descripcion,
                "lecciones": curso.lecciones,
                "preguntas": [
                    {
                        "pregunta": pregunta["pregunta"],
                        "opciones": pregunta["opciones"],
                    }
                    for pregunta in curso.preguntas
                ],
                "intentos": progreso.intentos if progreso else 0,
                "puntaje": progreso.puntaje if progreso else None,
                "completado": progreso.completado if progreso else False,
                "umbral_aprobacion": UMBRAL_APROBACION,
            }
        )
    return perfil, resultado


def evaluar_curso(
    sesion: Session,
    usuario: Usuario,
    curso_id: UUID,
    solicitud: EvaluarCursoSolicitud,
) -> dict[str, object]:
    perfil = _perfil_experto(sesion, usuario)
    curso = repositorio_cursos.buscar_curso(sesion, curso_id)
    if curso is None or curso.estado != "publicado":
        raise HTTPException(status_code=404, detail="No se encontró el curso.")
    if len(solicitud.respuestas) != len(curso.preguntas):
        raise HTTPException(
            status_code=422,
            detail="Responde todas las preguntas de la evaluación.",
        )
    for respuesta, pregunta in zip(
        solicitud.respuestas, curso.preguntas, strict=True
    ):
        if respuesta < 0 or respuesta >= len(pregunta["opciones"]):
            raise HTTPException(
                status_code=422,
                detail="Una respuesta seleccionada no es válida.",
            )

    progreso = repositorio_cursos.buscar_progreso(sesion, perfil.id, curso.id)
    if progreso is not None and progreso.completado:
        raise HTTPException(status_code=409, detail="Ya completaste este curso.")
    aciertos = sum(
        respuesta == pregunta["respuesta_correcta"]
        for respuesta, pregunta in zip(
            solicitud.respuestas, curso.preguntas, strict=True
        )
    )
    puntaje = round(aciertos * 100 / len(curso.preguntas))
    aprobada = puntaje >= UMBRAL_APROBACION
    if progreso is None:
        progreso = ProgresoCurso(
            perfil_experto_id=perfil.id,
            curso_id=curso.id,
            intentos=0,
        )
        sesion.add(progreso)
    progreso.intentos += 1
    progreso.puntaje = puntaje
    progreso.completado = aprobada
    if aprobada:
        progreso.completado_en = datetime.now(UTC)

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_presento_evaluacion_curso",
            tipo_recurso="curso",
            recurso_id=curso.id,
            detalles=f"Puntaje: {puntaje}; aprobado: {aprobada}",
        )
    )
    sesion.flush()
    _, _, cursos_completados, cursos_totales = progreso_cursos(sesion, perfil)
    if (
        aprobada
        and perfil.estado_verificacion == "verificado"
        and usuario.activo
        and cursos_totales > 0
        and cursos_completados == cursos_totales
    ):
        from app.servicios.matching import calcular_coincidencias

        necesidades_publicadas = sesion.scalars(
            select(Necesidad).where(Necesidad.estado == "publicada")
        ).all()
        for necesidad in necesidades_publicadas:
            calcular_coincidencias(sesion, necesidad)
    sesion.commit()
    return {
        "curso_id": curso.id,
        "puntaje": puntaje,
        "umbral_aprobacion": UMBRAL_APROBACION,
        "aprobada": aprobada,
        "intentos": progreso.intentos,
        "cursos_completados": cursos_completados,
        "cursos_totales": cursos_totales,
    }
