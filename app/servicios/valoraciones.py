from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import Float, case, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.esquemas.valoraciones import (
    ComentarioPendienteRespuesta,
    DecisionDisputaSolicitud,
    CrearValoracionSolicitud,
    DecisionComentarioSolicitud,
    DisputaCompletadoPendienteRespuesta,
    ReporteTrabajoSolicitud,
    ResenaPublica,
    ResumenCalificacionesExperto,
    ValoracionCreadaRespuesta,
)
from app.modelos.coincidencia import Coincidencia
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.modelos.valoracion_experto import ValoracionExperto

DIAS_PLAZO_DISPUTA = 7


def fecha_habilitacion_calificacion(completado_en: datetime) -> datetime:
    fecha_utc = (
        completado_en.replace(tzinfo=UTC)
        if completado_en.tzinfo is None
        else completado_en.astimezone(UTC)
    )
    return fecha_utc + timedelta(days=DIAS_PLAZO_DISPUTA)


def puede_calificar_trabajo(
    completado_en: datetime | None,
    estado_disputa: str | None,
    *,
    ahora: datetime | None = None,
) -> bool:
    if completado_en is None or estado_disputa == "pendiente":
        return False
    instante = ahora or datetime.now(UTC)
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=UTC)
    return instante >= fecha_habilitacion_calificacion(completado_en)


def _obtener_necesidad_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
) -> Necesidad:
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil de empresa.",
        )
    necesidad = sesion.scalar(
        select(Necesidad)
        .where(
            Necesidad.id == necesidad_id,
            Necesidad.empresa_id == empresa.id,
        )
        .with_for_update()
    )
    if necesidad is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la necesidad de esta empresa.",
        )
    return necesidad


def marcar_trabajo_completado(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
) -> Necesidad:
    necesidad = _obtener_necesidad_empresa(sesion, usuario, necesidad_id)
    coincidencia = sesion.scalar(
        select(Coincidencia)
        .where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado == "empresa_selecciono",
        )
        .with_for_update()
    )
    if coincidencia is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Selecciona un experto antes de marcar el trabajo como completado.",
        )
    if coincidencia.completado_en is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este trabajo ya fue marcado como completado.",
        )

    coincidencia.completado_en = datetime.now(UTC)
    coincidencia.disputa_completado_en = None
    coincidencia.motivo_disputa = None
    coincidencia.estado_disputa = None
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="empresa_marco_trabajo_completado",
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    sesion.commit()
    sesion.refresh(necesidad)
    return necesidad


def crear_valoracion_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
    solicitud: CrearValoracionSolicitud,
) -> ValoracionCreadaRespuesta:
    necesidad = _obtener_necesidad_empresa(sesion, usuario, necesidad_id)
    coincidencia = sesion.scalar(
        select(Coincidencia)
        .where(
            Coincidencia.id == solicitud.coincidencia_id,
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado == "empresa_selecciono",
        )
        .with_for_update()
    )
    if coincidencia is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el experto seleccionado para esta necesidad.",
        )
    if coincidencia.completado_en is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo puedes calificar un trabajo marcado como completado.",
        )
    if coincidencia.estado_disputa == "pendiente":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La finalización está en revisión y no se puede calificar todavía.",
        )
    if not puede_calificar_trabajo(
        coincidencia.completado_en, coincidencia.estado_disputa
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La empresa podrá calificar el trabajo después de que termine "
                "el plazo de 7 días para reportar desacuerdos."
            ),
        )
    if sesion.scalar(
        select(ValoracionExperto.id).where(
            ValoracionExperto.coincidencia_id == coincidencia.id
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya enviaste una calificación para este trabajo.",
        )

    datos = solicitud.model_dump(exclude={"coincidencia_id"})
    valoracion = ValoracionExperto(
        id=uuid4(),
        coincidencia_id=coincidencia.id,
        **datos,
        estado_comentario="pendiente",
    )
    try:
        sesion.add(valoracion)
        sesion.flush()
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=usuario.id,
                tipo_evento="empresa_califico_experto",
                tipo_recurso="valoracion_experto",
                recurso_id=valoracion.id,
            )
        )
        sesion.commit()
    except IntegrityError as error:
        sesion.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una calificación para este trabajo.",
        ) from error
    sesion.refresh(valoracion)
    return ValoracionCreadaRespuesta(
        id=valoracion.id,
        comentario_estado=valoracion.estado_comentario,
        creado_en=valoracion.creado_en,
    )


def tiene_valoracion(sesion: Session, coincidencia_id: UUID) -> bool:
    return (
        sesion.scalar(
            select(ValoracionExperto.id).where(
                ValoracionExperto.coincidencia_id == coincidencia_id
            )
        )
        is not None
    )


def listar_trabajos_completados_experto(
    sesion: Session,
    experto_id: UUID,
) -> list[tuple[Coincidencia, Necesidad]]:
    filas = sesion.execute(
        select(Coincidencia, Necesidad)
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .where(
            Coincidencia.experto_id == experto_id,
            Coincidencia.completado_en.is_not(None),
            ~select(ValoracionExperto.id)
            .where(ValoracionExperto.coincidencia_id == Coincidencia.id)
            .exists(),
        )
        .order_by(Coincidencia.completado_en.desc())
    ).all()
    return [(coincidencia, necesidad) for coincidencia, necesidad in filas]


def reportar_trabajo_no_completado(
    sesion: Session,
    usuario: Usuario,
    coincidencia_id: UUID,
    solicitud: ReporteTrabajoSolicitud,
) -> Coincidencia:
    perfil = sesion.scalar(
        select(PerfilExperto).where(PerfilExperto.usuario_id == usuario.id)
    )
    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        )
    coincidencia = sesion.scalar(
        select(Coincidencia)
        .where(
            Coincidencia.id == coincidencia_id,
            Coincidencia.experto_id == perfil.id,
        )
        .with_for_update()
    )
    if coincidencia is None or coincidencia.completado_en is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró un trabajo completado para reportar.",
        )
    if coincidencia.estado_disputa is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este trabajo ya tiene un reporte resuelto o pendiente.",
        )
    if datetime.now(UTC) >= fecha_habilitacion_calificacion(
        coincidencia.completado_en
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El plazo de 7 días para reportar este trabajo ya terminó.",
        )
    if tiene_valoracion(sesion, coincidencia.id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No puedes reportar un trabajo después de enviar su calificación.",
        )

    coincidencia.disputa_completado_en = datetime.now(UTC)
    coincidencia.motivo_disputa = solicitud.motivo
    coincidencia.estado_disputa = "pendiente"
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_reporto_trabajo_no_completado",
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    sesion.commit()
    sesion.refresh(coincidencia)
    return coincidencia


def listar_disputas_completado_pendientes(
    sesion: Session,
) -> list[DisputaCompletadoPendienteRespuesta]:
    filas = sesion.execute(
        select(
            Coincidencia,
            Usuario.nombres,
            Usuario.apellidos,
            PerfilExperto.titulo_profesional,
            PerfilEmpresa.razon_social,
            Necesidad.titulo,
        )
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(Coincidencia.estado_disputa == "pendiente")
        .order_by(Coincidencia.disputa_completado_en.asc())
    ).all()
    disputas: list[DisputaCompletadoPendienteRespuesta] = []
    for (
        coincidencia,
        nombres,
        apellidos,
        titulo_profesional,
        razon_social,
        titulo_necesidad,
    ) in filas:
        if coincidencia.disputa_completado_en is None:
            continue
        disputas.append(
            DisputaCompletadoPendienteRespuesta(
                coincidencia_id=coincidencia.id,
                experto=(
                    " ".join((nombres or "", apellidos or "")).strip()
                    or titulo_profesional
                    or "Experto"
                ),
                titulo_necesidad=titulo_necesidad,
                empresa=razon_social or "Empresa",
                motivo=coincidencia.motivo_disputa or "",
                reportado_en=coincidencia.disputa_completado_en,
            )
        )
    return disputas


def obtener_resumen_calificaciones(
    sesion: Session,
    experto_id: UUID,
    *,
    limite_resenas: int = 20,
) -> ResumenCalificacionesExperto:
    expresion_promedio = (
        ValoracionExperto.calidad_trabajo
        + ValoracionExperto.cumplimiento
        + ValoracionExperto.comunicacion
        + ValoracionExperto.profesionalismo
    ) / 4.0
    fila = sesion.execute(
        select(
            func.count(ValoracionExperto.id),
            func.avg(expresion_promedio).label("promedio"),
            func.avg(ValoracionExperto.calidad_trabajo).label("calidad_trabajo"),
            func.avg(ValoracionExperto.cumplimiento).label("cumplimiento"),
            func.avg(ValoracionExperto.comunicacion).label("comunicacion"),
            func.avg(ValoracionExperto.profesionalismo).label("profesionalismo"),
            (
                func.avg(
                    cast(
                        case(
                            (ValoracionExperto.volveria_a_contratar.is_(True), 1.0),
                            else_=0.0,
                        ),
                        Float,
                    )
                )
                * 100
            ).label("porcentaje_recontratacion"),
        )
        .join(
            Coincidencia,
            Coincidencia.id == ValoracionExperto.coincidencia_id,
        )
        .where(Coincidencia.experto_id == experto_id)
    ).one()
    cantidad = int(fila[0] or 0)
    if cantidad == 0:
        return ResumenCalificacionesExperto(
            promedio=None,
            cantidad=0,
            calidad_trabajo=None,
            cumplimiento=None,
            comunicacion=None,
            profesionalismo=None,
            porcentaje_recontratacion=None,
            resenas=[],
        )

    valoraciones = sesion.scalars(
        select(ValoracionExperto)
        .join(
            Coincidencia,
            Coincidencia.id == ValoracionExperto.coincidencia_id,
        )
        .where(
            Coincidencia.experto_id == experto_id,
            ValoracionExperto.comentario.is_not(None),
            ValoracionExperto.estado_comentario == "aprobado",
        )
        .order_by(ValoracionExperto.creado_en.desc())
        .limit(limite_resenas)
    ).all()
    return ResumenCalificacionesExperto(
        promedio=_redondear(fila[1]),
        cantidad=cantidad,
        calidad_trabajo=_redondear(fila[2]),
        cumplimiento=_redondear(fila[3]),
        comunicacion=_redondear(fila[4]),
        profesionalismo=_redondear(fila[5]),
        porcentaje_recontratacion=_redondear(fila[6]),
        resenas=[
            ResenaPublica(
                comentario=valoracion.comentario or "",
                promedio=_promedio_valoracion(valoracion),
                volveria_a_contratar=valoracion.volveria_a_contratar,
                creado_en=valoracion.creado_en,
            )
            for valoracion in valoraciones
        ],
    )


def listar_comentarios_pendientes(
    sesion: Session,
) -> list[ComentarioPendienteRespuesta]:
    filas = sesion.execute(
        select(
            ValoracionExperto,
            Usuario.nombres,
            Usuario.apellidos,
            PerfilExperto.titulo_profesional,
            PerfilEmpresa.razon_social,
            Necesidad.titulo,
        )
        .join(
            Coincidencia,
            Coincidencia.id == ValoracionExperto.coincidencia_id,
        )
        .join(Necesidad, Necesidad.id == Coincidencia.necesidad_id)
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
        .where(
            ValoracionExperto.comentario.is_not(None),
            ValoracionExperto.estado_comentario == "pendiente",
        )
        .order_by(ValoracionExperto.creado_en.asc())
    ).all()
    return [
        ComentarioPendienteRespuesta(
            id=valoracion.id,
            experto=(
                " ".join((nombres or "", apellidos or "")).strip()
                or titulo_profesional
                or "Experto"
            ),
            titulo_necesidad=titulo_necesidad,
            empresa=razon_social or "Empresa verificada",
            promedio=_promedio_valoracion(valoracion),
            volveria_a_contratar=valoracion.volveria_a_contratar,
            comentario=valoracion.comentario or "",
            creado_en=valoracion.creado_en,
        )
        for (
            valoracion,
            nombres,
            apellidos,
            titulo_profesional,
            razon_social,
            titulo_necesidad,
        ) in filas
    ]


def decidir_comentario(
    sesion: Session,
    administrador: Usuario,
    valoracion_id: UUID,
    solicitud: DecisionComentarioSolicitud,
) -> ValoracionExperto:
    valoracion = sesion.get(ValoracionExperto, valoracion_id)
    if valoracion is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el comentario.",
        )
    if valoracion.comentario is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta calificación no contiene un comentario para revisar.",
        )
    if valoracion.estado_comentario != "pendiente":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este comentario ya fue revisado.",
        )

    valoracion.estado_comentario = "aprobado" if solicitud.aprobado else "rechazado"
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento=(
                "administrador_aprobo_comentario_valoracion"
                if solicitud.aprobado
                else "administrador_rechazo_comentario_valoracion"
            ),
            tipo_recurso="valoracion_experto",
            recurso_id=valoracion.id,
        )
    )
    sesion.commit()
    sesion.refresh(valoracion)
    return valoracion


def decidir_disputa_completado(
    sesion: Session,
    administrador: Usuario,
    coincidencia_id: UUID,
    solicitud: DecisionDisputaSolicitud,
) -> Coincidencia:
    coincidencia = sesion.scalar(
        select(Coincidencia)
        .where(
            Coincidencia.id == coincidencia_id,
            Coincidencia.estado_disputa == "pendiente",
        )
        .with_for_update()
    )
    if coincidencia is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró un reporte pendiente para este trabajo.",
        )

    coincidencia.estado_disputa = (
        "rechazada" if solicitud.trabajo_completado else "aceptada"
    )
    if not solicitud.trabajo_completado:
        coincidencia.completado_en = None
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento=(
                "administrador_confirmo_trabajo_completado"
                if solicitud.trabajo_completado
                else "administrador_anulo_trabajo_completado"
            ),
            tipo_recurso="coincidencia",
            recurso_id=coincidencia.id,
        )
    )
    sesion.commit()
    sesion.refresh(coincidencia)
    return coincidencia


def _promedio_valoracion(valoracion: ValoracionExperto) -> float:
    return round(
        (
            valoracion.calidad_trabajo
            + valoracion.cumplimiento
            + valoracion.comunicacion
            + valoracion.profesionalismo
        )
        / 4,
        1,
    )


def _redondear(valor: object) -> float | None:
    if valor is None:
        return None
    return round(float(valor), 1)
