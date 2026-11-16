from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencias import exigir_administrador
from app.base_datos.conexion import obtener_sesion
from app.esquemas.administracion import (
    DecisionExpertoRespuesta,
    ExpertoSeguimientoFilaRespuesta,
    ExpertoPendienteRespuesta,
    RechazarCredencialSolicitud,
    RechazarExpertoSolicitud,
)
from app.esquemas.autenticacion import UsuarioSesionRespuesta
from app.esquemas.cursos import CursoAdminRespuesta, CursoGuardarSolicitud
from app.esquemas.empresas import (
    CoincidenciaAdministracionRespuesta,
    NecesidadAdministracionRespuesta,
)
from app.esquemas.experto import CredencialExpertoRespuesta
from app.esquemas.comercial import ConfiguracionComercialSolicitud
from app.esquemas.valoraciones import (
    ComentarioPendienteRespuesta,
    DisputaCompletadoPendienteRespuesta,
    DecisionDisputaRespuesta,
    DecisionDisputaSolicitud,
    DecisionComentarioRespuesta,
    DecisionComentarioSolicitud,
)
from app.modelos.credencial import Credencial
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.usuario import Usuario
from app.modelos.configuracion_comercial import ConfiguracionComercial
from app.repositorios import administracion as repositorio_administracion
from app.servicios.documentos import leer_pdf_privado
from app.servicios.comercial import calcular_estimacion, obtener_configuracion
from app.servicios.notificaciones import necesidad_no_vista
from app.servicios import almacenamiento
from app.servicios.matching import (
    calcular_valor_estimado,
    listar_coincidencias_administracion,
    listar_coincidencias_elegibles,
)
from app.servicios.administracion import (
    decidir_credencial_adicional,
    decidir_experto,
    estado_ciclo_experto,
    obtener_experto_para_seguimiento,
    listar_expertos_para_seguimiento,
    listar_expertos_pendientes,
    progreso_experto,
)
from app.servicios.cursos import (
    actualizar_curso,
    crear_curso,
    despublicar_curso,
    eliminar_borrador_curso,
    listar_cursos_administracion,
    publicar_curso,
    detalle_progreso_cursos,
)
from app.servicios.valoraciones import (
    decidir_comentario,
    decidir_disputa_completado,
    listar_comentarios_pendientes,
    listar_disputas_completado_pendientes,
)

router = APIRouter(prefix="/administracion", tags=["administración"])


@router.get("/configuracion-comercial", response_model=ConfiguracionComercialSolicitud)
def consultar_configuracion_comercial(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> ConfiguracionComercialSolicitud:
    return obtener_configuracion(sesion)


@router.put("/configuracion-comercial", response_model=ConfiguracionComercialSolicitud)
def actualizar_configuracion_comercial(
    solicitud: ConfiguracionComercialSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> ConfiguracionComercialSolicitud:
    configuracion = sesion.scalar(select(ConfiguracionComercial).where(ConfiguracionComercial.id == 1).with_for_update())
    if configuracion is None:
        raise HTTPException(status_code=503, detail="No está configurado el cálculo comercial.")
    configuracion.iva = solicitud.iva
    configuracion.rangos = [rango.model_dump(mode="json") for rango in solicitud.rangos]
    sesion.flush()
    from app.servicios.matching import recalcular_coincidencias_solicitadas

    recalcular_coincidencias_solicitadas(sesion)
    sesion.add(EventoAuditoria(
        actor_id=administrador.id,
        tipo_evento="administrador_actualizo_configuracion_comercial",
        tipo_recurso="configuracion_comercial",
        detalles=f"IVA: {solicitud.iva}%; rangos configurados: {len(solicitud.rangos)}",
    ))
    sesion.commit()
    return solicitud


@router.get("/sesion", response_model=UsuarioSesionRespuesta)
def consultar_sesion_administrativa(
    usuario: Usuario = Depends(exigir_administrador),
) -> UsuarioSesionRespuesta:
    return UsuarioSesionRespuesta(
        usuario_id=usuario.id,
        correo=usuario.correo,
        rol=usuario.rol,
    )


@router.get(
    "/valoraciones/pendientes",
    response_model=list[ComentarioPendienteRespuesta],
)
def consultar_comentarios_pendientes(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[ComentarioPendienteRespuesta]:
    return listar_comentarios_pendientes(sesion)


@router.get(
    "/valoraciones/disputas",
    response_model=list[DisputaCompletadoPendienteRespuesta],
)
def consultar_disputas_completado(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[DisputaCompletadoPendienteRespuesta]:
    return listar_disputas_completado_pendientes(sesion)


@router.patch(
    "/valoraciones/disputas/{coincidencia_id}",
    response_model=DecisionDisputaRespuesta,
)
def decidir_disputa_trabajo(
    coincidencia_id: UUID,
    solicitud: DecisionDisputaSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> DecisionDisputaRespuesta:
    coincidencia = decidir_disputa_completado(
        sesion, administrador, coincidencia_id, solicitud
    )
    if coincidencia.estado_disputa not in {"aceptada", "rechazada"}:
        raise HTTPException(
            status_code=500,
            detail="No se pudo confirmar la resolución del reporte.",
        )
    return DecisionDisputaRespuesta(
        coincidencia_id=coincidencia.id,
        estado_disputa=coincidencia.estado_disputa,
    )


@router.patch(
    "/valoraciones/{valoracion_id}/comentario",
    response_model=DecisionComentarioRespuesta,
)
def decidir_comentario_valoracion(
    valoracion_id: UUID,
    solicitud: DecisionComentarioSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> DecisionComentarioRespuesta:
    valoracion = decidir_comentario(
        sesion, administrador, valoracion_id, solicitud
    )
    return DecisionComentarioRespuesta(
        id=valoracion.id,
        comentario_estado=valoracion.estado_comentario,
    )


@router.get(
    "/necesidades",
    response_model=list[NecesidadAdministracionRespuesta],
)
def consultar_necesidades_administracion(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[NecesidadAdministracionRespuesta]:
    filas = sesion.execute(
        select(Necesidad, PerfilEmpresa.razon_social, necesidad_no_vista(administrador.id))
        .join(PerfilEmpresa, PerfilEmpresa.id == Necesidad.empresa_id)
        .order_by(Necesidad.creado_en.desc())
    ).all()
    respuesta = [
        NecesidadAdministracionRespuesta(
            id=necesidad.id,
            empresa=razon_social or "Empresa sin razón social",
            titulo=necesidad.titulo,
            descripcion=necesidad.descripcion,
            requisitos_obligatorios=necesidad.requisitos_obligatorios,
            certificaciones_requeridas=necesidad.certificaciones_requeridas,
            experiencia_minima=necesidad.experiencia_minima,
            requiere_tarjeta_profesional=necesidad.requiere_tarjeta_profesional,
            presupuesto_minimo=necesidad.presupuesto_minimo,
            presupuesto_maximo=necesidad.presupuesto_maximo,
            estado=necesidad.estado,
            modalidad=necesidad.modalidad,
            ciudad=necesidad.ciudad,
            fecha_inicio=necesidad.fecha_inicio,
            tipo_duracion=necesidad.tipo_duracion,
            cantidad_duracion=necesidad.cantidad_duracion,
            hora_inicio=necesidad.hora_inicio,
            hora_fin=necesidad.hora_fin,
            creado_en=necesidad.creado_en,
            sin_ver=sin_ver,
            cantidad_coincidencias=len(
                listar_coincidencias_elegibles(sesion, necesidad)
            ),
        )
        for necesidad, razon_social, sin_ver in filas
    ]
    sesion.add(
        EventoAuditoria(
            actor_id=administrador.id,
            tipo_evento="administrador_consulto_necesidades",
            tipo_recurso="necesidades",
        )
    )
    sesion.commit()
    return respuesta


@router.get(
    "/necesidades/{necesidad_id}/coincidencias",
    response_model=list[CoincidenciaAdministracionRespuesta],
)
def consultar_coincidencias_administracion(
    necesidad_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[CoincidenciaAdministracionRespuesta]:
    necesidad = sesion.scalar(
        select(Necesidad).where(
            Necesidad.id == necesidad_id,
            Necesidad.estado == "publicada",
        )
    )
    if necesidad is None:
        raise HTTPException(
            status_code=404,
            detail="No se encontró la necesidad publicada.",
        )
    coincidencias = listar_coincidencias_administracion(sesion, necesidad.id)
    sesion.add(
        EventoAuditoria(
            actor_id=administrador.id,
            tipo_evento="administrador_consulto_coincidencias",
            tipo_recurso="necesidad",
            recurso_id=necesidad.id,
        )
    )
    sesion.commit()
    configuracion = obtener_configuracion(sesion)
    return [
        CoincidenciaAdministracionRespuesta(
            codigo_experto=perfil.id,
            coincidencia_id=coincidencia.id,
            porcentaje=coincidencia.porcentaje,
            estado=coincidencia.estado,
            justificacion=coincidencia.justificacion,
            titulo_profesional=perfil.titulo_profesional,
            resumen_tecnico=perfil.resumen_tecnico,
            sectores=perfil.sectores,
            especialidades=perfil.especialidades,
            certificaciones=perfil.certificaciones,
            anos_experiencia=perfil.anos_experiencia,
            nivel_academico=perfil.nivel_academico,
            programa_academico=perfil.programa_academico,
            valor_estimado=calcular_valor_estimado(perfil, necesidad),
            estimacion_empresa=calcular_estimacion(valor, configuracion)[0] if (valor := calcular_valor_estimado(perfil, necesidad)) is not None else None,
            estimacion_experto=calcular_estimacion(valor, configuracion)[1] if valor is not None else None,
        )
        for coincidencia, perfil, _ in coincidencias
    ]


@router.get(
    "/expertos/pendientes",
    response_model=list[ExpertoPendienteRespuesta],
)
def consultar_expertos_pendientes(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[ExpertoPendienteRespuesta]:
    expertos = listar_expertos_pendientes(sesion, administrador)
    return [
        ExpertoPendienteRespuesta(
            perfil_id=perfil.id,
            usuario_id=usuario.id,
            correo=usuario.correo,
            nombres=usuario.nombres,
            apellidos=usuario.apellidos,
            tiene_foto=bool(perfil.foto_clave),
            tipo_documento=perfil.tipo_documento,
            numero_documento=perfil.numero_documento,
            telefono=perfil.telefono,
            titulo_profesional=perfil.titulo_profesional,
            resumen_tecnico=perfil.resumen_tecnico,
            sectores=perfil.sectores,
            especialidades=perfil.especialidades,
            certificaciones=perfil.certificaciones,
            anos_experiencia=perfil.anos_experiencia,
            nivel_academico=perfil.nivel_academico,
            institucion_educativa=perfil.institucion_educativa,
            programa_academico=perfil.programa_academico,
            anio_graduacion=perfil.anio_graduacion,
            estado_verificacion=perfil.estado_verificacion,
            creado_en=perfil.creado_en,
            progreso=progreso_experto(sesion, perfil, usuario),
            cursos=detalle_progreso_cursos(sesion, perfil),
            documentos=[
                CredencialExpertoRespuesta(
                    id=documento.id,
                    tipo=documento.tipo,
                    nombre_documento=documento.nombre_documento,
                    estado=documento.estado,
                    institucion=documento.institucion,
                    nivel_academico=documento.nivel_academico,
                    anio_graduacion=documento.anio_graduacion,
                    emitida_el=documento.emitida_el,
                    vence_el=documento.vence_el,
                    observacion_revision=documento.observacion_revision,
                )
                for documento in repositorio_administracion.listar_credenciales(
                    sesion, perfil.id
                )
            ],
        )
        for perfil, usuario in expertos
    ]


@router.get(
    "/expertos/seguimiento",
    response_model=list[ExpertoSeguimientoFilaRespuesta],
)
def consultar_seguimiento_expertos(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[ExpertoSeguimientoFilaRespuesta]:
    expertos = listar_expertos_para_seguimiento(sesion, administrador)
    return [
        ExpertoSeguimientoFilaRespuesta(
            perfil_id=perfil.id,
            correo=usuario.correo,
            nombres=usuario.nombres,
            apellidos=usuario.apellidos,
            titulo_profesional=perfil.titulo_profesional,
            creado_en=perfil.creado_en,
            estado=estado_ciclo_experto(sesion, perfil),
        )
        for perfil, usuario in expertos
    ]


@router.get(
    "/expertos/{perfil_id}/seguimiento",
    response_model=ExpertoPendienteRespuesta,
)
def consultar_detalle_seguimiento_experto(
    perfil_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> ExpertoPendienteRespuesta:
    perfil, usuario = obtener_experto_para_seguimiento(
        sesion, administrador, perfil_id
    )
    return ExpertoPendienteRespuesta(
        perfil_id=perfil.id,
        usuario_id=usuario.id,
        correo=usuario.correo,
        nombres=usuario.nombres,
        apellidos=usuario.apellidos,
        tiene_foto=bool(perfil.foto_clave),
        tipo_documento=perfil.tipo_documento,
        numero_documento=perfil.numero_documento,
        telefono=perfil.telefono,
        titulo_profesional=perfil.titulo_profesional,
        resumen_tecnico=perfil.resumen_tecnico,
        sectores=perfil.sectores,
        especialidades=perfil.especialidades,
        certificaciones=perfil.certificaciones,
        anos_experiencia=perfil.anos_experiencia,
        nivel_academico=perfil.nivel_academico,
        institucion_educativa=perfil.institucion_educativa,
        programa_academico=perfil.programa_academico,
        anio_graduacion=perfil.anio_graduacion,
        estado_verificacion=perfil.estado_verificacion,
        creado_en=perfil.creado_en,
        progreso=progreso_experto(sesion, perfil, usuario),
        cursos=detalle_progreso_cursos(sesion, perfil),
        documentos=[
            CredencialExpertoRespuesta(
                id=documento.id,
                tipo=documento.tipo,
                nombre_documento=documento.nombre_documento,
                estado=documento.estado,
                institucion=documento.institucion,
                nivel_academico=documento.nivel_academico,
                anio_graduacion=documento.anio_graduacion,
                emitida_el=documento.emitida_el,
                vence_el=documento.vence_el,
                observacion_revision=documento.observacion_revision,
            )
            for documento in repositorio_administracion.listar_credenciales(
                sesion, perfil.id
            )
        ],
    )


@router.get("/cursos", response_model=list[CursoAdminRespuesta])
def consultar_cursos_administracion(
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> list[CursoAdminRespuesta]:
    cursos = listar_cursos_administracion(sesion)
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_consulto_cursos",
            tipo_recurso="curso",
        )
    )
    sesion.commit()
    return [CursoAdminRespuesta.model_validate(curso) for curso in cursos]


@router.post(
    "/cursos",
    response_model=CursoAdminRespuesta,
    status_code=201,
)
def crear_curso_administracion(
    solicitud: CursoGuardarSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CursoAdminRespuesta:
    curso = crear_curso(sesion, administrador, solicitud)
    return CursoAdminRespuesta.model_validate(curso)


@router.put("/cursos/{curso_id}", response_model=CursoAdminRespuesta)
def actualizar_curso_administracion(
    curso_id: UUID,
    solicitud: CursoGuardarSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CursoAdminRespuesta:
    curso = actualizar_curso(sesion, administrador, curso_id, solicitud)
    return CursoAdminRespuesta.model_validate(curso)


@router.post("/cursos/{curso_id}/publicar", response_model=CursoAdminRespuesta)
def publicar_curso_administracion(
    curso_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CursoAdminRespuesta:
    curso = publicar_curso(sesion, administrador, curso_id)
    return CursoAdminRespuesta.model_validate(curso)


@router.post("/cursos/{curso_id}/despublicar", response_model=CursoAdminRespuesta)
def despublicar_curso_administracion(
    curso_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CursoAdminRespuesta:
    curso = despublicar_curso(sesion, administrador, curso_id)
    return CursoAdminRespuesta.model_validate(curso)


@router.delete("/cursos/{curso_id}", status_code=204)
def eliminar_curso_administracion(
    curso_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> None:
    eliminar_borrador_curso(sesion, administrador, curso_id)


@router.get("/credenciales/{credencial_id}/archivo")
def descargar_credencial(
    credencial_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    credencial: Credencial | None = repositorio_administracion.buscar_credencial(
        sesion, credencial_id
    )
    if credencial is None:
        raise HTTPException(
            status_code=404, detail="No se encontró el documento solicitado."
        )
    try:
        contenido = leer_pdf_privado(credencial.clave_almacenamiento)
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="No se encontró el documento solicitado."
        ) from error

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=administrador.id,
            tipo_evento="administrador_descargo_credencial",
            tipo_recurso="credencial",
            recurso_id=credencial.id,
            detalles=credencial.tipo,
        )
    )
    sesion.commit()
    return Response(
        contenido,
        media_type="application/pdf",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Disposition": f'attachment; filename="documento-{credencial.id}.pdf"'},
    )


@router.get("/expertos/{perfil_id}/foto")
def consultar_foto_experto(
    perfil_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    perfil, _ = obtener_experto_para_seguimiento(sesion, administrador, perfil_id)
    if not perfil.foto_clave:
        raise HTTPException(status_code=404, detail="No se encontró la foto.")
    try:
        contenido = almacenamiento.leer(perfil.foto_clave)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="No se encontró la foto.") from error
    return Response(contenido, media_type="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post(
    "/expertos/{perfil_id}/aprobar",
    response_model=DecisionExpertoRespuesta,
)
def aprobar_experto(
    perfil_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> DecisionExpertoRespuesta:
    perfil, usuario = decidir_experto(
        sesion,
        administrador,
        perfil_id,
        aprobado=True,
    )
    return DecisionExpertoRespuesta(
        perfil_id=perfil.id,
        estado_verificacion=perfil.estado_verificacion,
        cuenta_activa=usuario.activo,
    )


@router.post(
    "/expertos/{perfil_id}/rechazar",
    response_model=DecisionExpertoRespuesta,
)
def rechazar_experto(
    perfil_id: UUID,
    solicitud: RechazarExpertoSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> DecisionExpertoRespuesta:
    perfil, usuario = decidir_experto(
        sesion,
        administrador,
        perfil_id,
        aprobado=False,
        motivo=solicitud.motivo,
    )
    return DecisionExpertoRespuesta(
        perfil_id=perfil.id,
        estado_verificacion=perfil.estado_verificacion,
        cuenta_activa=usuario.activo,
    )


@router.post(
    "/expertos/{perfil_id}/actualizaciones/{credencial_id}/aprobar",
    response_model=CredencialExpertoRespuesta,
)
def aprobar_actualizacion_experto(
    perfil_id: UUID,
    credencial_id: UUID,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CredencialExpertoRespuesta:
    credencial = decidir_credencial_adicional(
        sesion,
        administrador,
        perfil_id,
        credencial_id,
        aprobado=True,
    )
    return CredencialExpertoRespuesta(
        id=credencial.id,
        tipo=credencial.tipo,
        nombre_documento=credencial.nombre_documento,
        estado=credencial.estado,
        institucion=credencial.institucion,
        nivel_academico=credencial.nivel_academico,
        anio_graduacion=credencial.anio_graduacion,
        emitida_el=credencial.emitida_el,
        vence_el=credencial.vence_el,
        observacion_revision=credencial.observacion_revision,
    )


@router.post(
    "/expertos/{perfil_id}/actualizaciones/{credencial_id}/rechazar",
    response_model=CredencialExpertoRespuesta,
)
def rechazar_actualizacion_experto(
    perfil_id: UUID,
    credencial_id: UUID,
    solicitud: RechazarCredencialSolicitud,
    administrador: Usuario = Depends(exigir_administrador),
    sesion: Session = Depends(obtener_sesion),
) -> CredencialExpertoRespuesta:
    credencial = decidir_credencial_adicional(
        sesion,
        administrador,
        perfil_id,
        credencial_id,
        aprobado=False,
        motivo=solicitud.motivo,
    )
    return CredencialExpertoRespuesta(
        id=credencial.id,
        tipo=credencial.tipo,
        nombre_documento=credencial.nombre_documento,
        estado=credencial.estado,
        institucion=credencial.institucion,
        nivel_academico=credencial.nivel_academico,
        anio_graduacion=credencial.anio_graduacion,
        emitida_el=credencial.emitida_el,
        vence_el=credencial.vence_el,
        observacion_revision=credencial.observacion_revision,
    )
