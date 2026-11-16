from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.credencial import Credencial
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.repositorios import administracion as repositorio_administracion
from app.servicios.registro_experto import (
    documentos_requeridos_faltantes,
    requisitos_expediente_faltantes,
)
from app.servicios.cursos import detalle_progreso_cursos, progreso_cursos
from app.servicios.perfil_tecnico import indexar_perfil_tecnico
from app.servicios.matching import recalcular_coincidencias_solicitadas
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from sqlalchemy import select


def progreso_experto(
    sesion: Session, perfil: PerfilExperto, usuario: Usuario
) -> dict[str, object]:
    datos_personales = bool(
        usuario.nombres and usuario.apellidos and perfil.fecha_nacimiento
    )
    if perfil.estado_verificacion in {"borrador", "rechazado"}:
        datos_personales = datos_personales and bool(perfil.telefono)
    datos_profesionales = bool(
        perfil.titulo_profesional
        and perfil.resumen_tecnico
        and len(perfil.resumen_tecnico.strip()) >= 40
        and perfil.sectores
        and perfil.especialidades
        and perfil.anos_experiencia is not None
    )
    datos_educativos = bool(
        perfil.nivel_academico
        and perfil.institucion_educativa
        and perfil.programa_academico
        and perfil.anio_graduacion is not None
    )
    documentos_completos = not documentos_requeridos_faltantes(sesion, perfil)
    if perfil.estado_verificacion in {"borrador", "rechazado"}:
        documentos_completos = documentos_completos and bool(perfil.foto_clave)

    estado_revision = {
        "pendiente": "en_revision",
        "verificado": "completado",
        "rechazado": "rechazado",
    }.get(perfil.estado_verificacion, "pendiente")
    if perfil.estado_verificacion == "borrador" and all(
        (datos_personales, datos_profesionales, datos_educativos, documentos_completos)
    ):
        estado_revision = "pendiente_envio"

    estado_cursos, detalle_cursos, _, total_cursos = progreso_cursos(sesion, perfil)
    detalles_cursos = detalle_progreso_cursos(sesion, perfil)
    if perfil.estado_verificacion == "verificado" and total_cursos:
        if any(curso["estado"] == "en_curso" for curso in detalles_cursos):
            estado_cursos = "en_curso"

    pasos = [
        {"clave": "cuenta", "titulo": "Cuenta", "estado": "completado"},
        {
            "clave": "datos_personales",
            "titulo": "Datos personales",
            "estado": "completado" if datos_personales else "pendiente",
        },
        {
            "clave": "datos_profesionales",
            "titulo": "Datos profesionales",
            "estado": "completado" if datos_profesionales else "pendiente",
        },
        {
            "clave": "datos_educativos",
            "titulo": "Datos educativos",
            "estado": "completado" if datos_educativos else "pendiente",
        },
        {
            "clave": "documentos",
            "titulo": "Documentos y foto",
            "estado": "completado" if documentos_completos else "pendiente",
        },
        {
            "clave": "revision",
            "titulo": "Aprobación administrativa",
            "estado": estado_revision,
        },
        {
            "clave": "cursos",
            "titulo": "Cursos obligatorios",
            "estado": estado_cursos,
            "detalle": detalle_cursos,
        },
    ]
    completados = sum(paso["estado"] == "completado" for paso in pasos)
    return {
        "porcentaje": round(completados * 100 / len(pasos)),
        "pasos": pasos,
        "cursos": detalles_cursos,
    }


def estado_ciclo_experto(sesion: Session, perfil: PerfilExperto) -> str:
    if perfil.estado_verificacion == "rechazado":
        return "requiere_correcciones"
    if perfil.estado_verificacion == "pendiente":
        return "en_revision"
    if perfil.estado_verificacion == "borrador":
        return "en_proceso"
    estado, _, total_completados, total_cursos = progreso_cursos(sesion, perfil)
    if estado == "completado" and total_cursos > 0:
        return "activo"
    if any(
        curso["estado"] == "en_curso"
        for curso in detalle_progreso_cursos(sesion, perfil)
    ):
        return "en_cursos"
    return "admitido"


def listar_expertos_pendientes(
    sesion: Session, administrador: Usuario
) -> list[tuple[PerfilExperto, Usuario]]:
    expertos = repositorio_administracion.listar_expertos_pendientes(sesion)
    if expertos:
        sesion.add_all(
            [
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=administrador.id,
                    tipo_evento="administrador_consulto_perfil_experto",
                    tipo_recurso="perfil_experto",
                    recurso_id=perfil.id,
                )
                for perfil, _ in expertos
            ]
        )
    else:
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=administrador.id,
                tipo_evento="administrador_consulto_cola_expertos",
                tipo_recurso="perfil_experto",
            )
        )
    sesion.commit()
    return expertos


def listar_expertos_para_seguimiento(
    sesion: Session, administrador: Usuario
) -> list[tuple[PerfilExperto, Usuario]]:
    expertos = repositorio_administracion.listar_expertos_para_seguimiento(sesion)
    if expertos:
        sesion.add_all(
            [
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=administrador.id,
                    tipo_evento="administrador_consulto_seguimiento_expertos",
                    tipo_recurso="perfil_experto",
                    recurso_id=perfil.id,
                )
                for perfil, _ in expertos
            ]
        )
    else:
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=administrador.id,
                tipo_evento="administrador_consulto_seguimiento_expertos",
                tipo_recurso="perfil_experto",
            )
        )
    sesion.commit()
    return expertos


def obtener_experto_para_seguimiento(
    sesion: Session, administrador: Usuario, perfil_id: UUID
) -> tuple[PerfilExperto, Usuario]:
    resultado = repositorio_administracion.buscar_experto_para_seguimiento(
        sesion, perfil_id
    )
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil experto.",
        )
    perfil, usuario = resultado
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_consulto_detalle_seguimiento_experto",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil, usuario


def decidir_experto(
    sesion: Session,
    administrador: Usuario,
    perfil_id: UUID,
    *,
    aprobado: bool,
    motivo: str | None = None,
) -> tuple[PerfilExperto, Usuario]:
    resultado = repositorio_administracion.buscar_experto(sesion, perfil_id)
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil experto.",
        )

    perfil, usuario = resultado
    usuario = sesion.execute(
        select(Usuario).where(Usuario.id == usuario.id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    desactivada_por_solicitud = sesion.scalar(
        select(SolicitudDesactivacion.id).where(
            SolicitudDesactivacion.usuario_id == usuario.id,
            SolicitudDesactivacion.estado == "aprobada",
        )
    )
    if not usuario.activo and desactivada_por_solicitud:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="No se puede revisar un perfil con la cuenta desactivada por solicitud.")
    if perfil.estado_verificacion != "pendiente":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este perfil ya fue revisado.",
        )

    if aprobado:
        faltantes = requisitos_expediente_faltantes(sesion, usuario, perfil)
        if faltantes:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No se puede aprobar un expediente incompleto: "
                    + "; ".join(faltantes)
                ),
            )

    perfil.estado_verificacion = "verificado" if aprobado else "rechazado"
    usuario.activo = True
    if aprobado:
        for credencial in repositorio_administracion.listar_credenciales(
            sesion, perfil.id
        ):
            credencial.estado = "verificado"
        indexar_perfil_tecnico(sesion, perfil, usuario)
        recalcular_coincidencias_solicitadas(sesion)
    else:
        indice = sesion.scalar(
            select(PerfilTecnicoIndexado).where(
                PerfilTecnicoIndexado.experto_id == perfil.id
            )
        )
        if indice is not None:
            sesion.delete(indice)
    evento = EventoAuditoria(
        id=uuid4(),
        actor_id=administrador.id,
        tipo_evento=(
            "administrador_aprobo_experto"
            if aprobado
            else "administrador_rechazo_experto"
        ),
        tipo_recurso="perfil_experto",
        recurso_id=perfil.id,
        detalles=None if aprobado else motivo,
    )
    sesion.add(evento)
    sesion.commit()
    return perfil, usuario


def decidir_credencial_adicional(
    sesion: Session,
    administrador: Usuario,
    perfil_id: UUID,
    credencial_id: UUID,
    *,
    aprobado: bool,
    motivo: str | None = None,
) -> Credencial:
    resultado = repositorio_administracion.buscar_experto(sesion, perfil_id)
    if resultado is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil experto.",
        )
    perfil, usuario = resultado
    credencial = repositorio_administracion.buscar_credencial(sesion, credencial_id)
    if credencial is None or credencial.experto_id != perfil.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la actualización solicitada.",
        )
    if credencial.tipo not in {"certificacion_adicional", "estudio_adicional"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este documento no admite una revisión individual.",
        )
    if perfil.estado_verificacion != "verificado" or credencial.estado != "pendiente":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta actualización ya fue revisada o el perfil no está aprobado.",
        )
    nombre_certificacion = (credencial.nombre_documento or "").strip()
    certificaciones_existentes = {
        elemento.strip().casefold() for elemento in perfil.certificaciones
    }
    if (
        aprobado
        and credencial.tipo == "certificacion_adicional"
        and nombre_certificacion
        and nombre_certificacion.casefold() not in certificaciones_existentes
        and len(perfil.certificaciones) >= 20
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El perfil ya alcanzó el máximo de 20 certificaciones.",
        )

    if aprobado:
        credencial.estado = "verificado"
        credencial.observacion_revision = None
        if credencial.tipo == "certificacion_adicional":
            if (
                nombre_certificacion
                and nombre_certificacion.casefold() not in certificaciones_existentes
            ):
                perfil.certificaciones = [
                    *perfil.certificaciones,
                    nombre_certificacion,
                ]
        indexar_perfil_tecnico(sesion, perfil, usuario)
        recalcular_coincidencias_solicitadas(sesion)
    else:
        credencial.estado = "rechazado"
        credencial.observacion_revision = motivo

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento=(
                "administrador_aprobo_actualizacion_experto"
                if aprobado
                else "administrador_rechazo_actualizacion_experto"
            ),
            tipo_recurso="credencial",
            recurso_id=credencial.id,
            detalles=None if aprobado else motivo,
        )
    )
    sesion.commit()
    return credencial
