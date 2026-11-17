from datetime import date
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from botocore.exceptions import BotoCoreError, ClientError

from app.api.dependencias import exigir_experto
from app.base_datos.conexion import obtener_sesion
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.esquemas.experto import (
    CredencialExpertoRespuesta,
    DisponibilidadExpertoSolicitud,
    DatosPerfilExpertoSolicitud,
    OportunidadExpertoRespuesta,
    PerfilExpertoRespuesta,
    RecomendacionesExpertoRespuesta,
    RespuestaSolicitudExperto,
    RegistroCuentaExpertoSolicitud,
    TelefonoPerfilExpertoSolicitud,
)
from app.esquemas.cursos import (
    CursoExpertoRespuesta,
    EvaluacionCursoRespuesta,
    EvaluarCursoSolicitud,
)
from app.esquemas.valoraciones import (
    ReporteTrabajoSolicitud,
    ResumenCalificacionesExperto,
    TrabajoCompletadoExpertoRespuesta,
)
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.repositorios import expertos as repositorio_expertos
from app.servicios.documentos import (
    PDFInvalidoError,
    TAMANO_MAXIMO_PDF,
    TAMANO_MAXIMO_FOTO,
    eliminar_pdf_privado,
    guardar_pdf_privado,
    leer_pdf_privado,
    preparar_foto,
    validar_pdf,
)
from app.servicios import almacenamiento
from app.servicios.cursos import (
    evaluar_curso,
    listar_cursos_experto,
    progreso_cursos,
)
from app.servicios.registro_experto import (
    CorreoYaRegistradoError,
    PerfilExpertoNoEncontradoError,
    actualizar_telefono_experto,
    agregar_credencial_adicional,
    agregar_credencial,
    consultar_perfil_experto,
    enviar_perfil_a_revision,
    guardar_disponibilidad_experto,
    guardar_datos_perfil_experto,
    requisitos_envio_faltantes,
    registrar_cuenta_experto,
)
from app.servicios.matching import (
    anonimizar_texto_necesidad,
    calcular_valor_estimado,
    listar_recomendaciones_experto,
)
from app.servicios.comercial import calcular_estimacion, obtener_configuracion
from app.servicios.valoraciones import (
    fecha_habilitacion_calificacion,
    listar_trabajos_completados_experto,
    obtener_resumen_calificaciones,
    puede_calificar_trabajo,
    reportar_trabajo_no_completado,
)
from app.servicios.solicitudes_expertos import (
    responder_solicitud_experto,
    vence_solicitud,
)

router = APIRouter(prefix="/expertos", tags=["expertos"])


@router.get(
    "/oportunidades",
    response_model=RecomendacionesExpertoRespuesta,
)
def consultar_oportunidades_experto(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> RecomendacionesExpertoRespuesta:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        )
    if not usuario.activo:
        return RecomendacionesExpertoRespuesta(
            habilitado=False,
            mensaje="Tu cuenta está inactiva y no puede recibir oportunidades.",
            oportunidades=[],
        )
    if perfil.estado_verificacion != "verificado":
        return RecomendacionesExpertoRespuesta(
            habilitado=False,
            mensaje="Tu perfil debe ser aprobado antes de recibir oportunidades.",
            oportunidades=[],
        )
    estado_cursos, detalle_cursos, completados, total = progreso_cursos(
        sesion, perfil
    )
    if estado_cursos != "completado" or total == 0 or completados != total:
        return RecomendacionesExpertoRespuesta(
            habilitado=False,
            mensaje=detalle_cursos,
            oportunidades=[],
        )
    if not perfil.dias_disponibles:
        return RecomendacionesExpertoRespuesta(
            habilitado=False,
            mensaje="Configura al menos un día disponible para recibir oportunidades.",
            oportunidades=[],
        )

    oportunidades = listar_recomendaciones_experto(sesion, perfil)
    configuracion_comercial = obtener_configuracion(sesion)
    return RecomendacionesExpertoRespuesta(
        habilitado=True,
        mensaje=(
            "Aún no hay necesidades compatibles publicadas."
            if not oportunidades
            else f"Encontramos {len(oportunidades)} oportunidades compatibles."
        ),
        oportunidades=[
            OportunidadExpertoRespuesta(
                necesidad_id=necesidad.id,
                titulo=anonimizar_texto_necesidad(
                    sesion, necesidad, necesidad.titulo
                ),
                descripcion=anonimizar_texto_necesidad(
                    sesion, necesidad, necesidad.descripcion
                ),
                ciudad=necesidad.ciudad,
                fecha_inicio=necesidad.fecha_inicio,
                tipo_duracion=necesidad.tipo_duracion,
                cantidad_duracion=necesidad.cantidad_duracion,
                hora_inicio=necesidad.hora_inicio,
                hora_fin=necesidad.hora_fin,
                requisitos_obligatorios=[
                    anonimizar_texto_necesidad(sesion, necesidad, requisito)
                    for requisito in necesidad.requisitos_obligatorios or []
                ],
                certificaciones_requeridas=[
                    anonimizar_texto_necesidad(sesion, necesidad, requisito)
                    for requisito in necesidad.certificaciones_requeridas or []
                ],
                experiencia_minima=necesidad.experiencia_minima,
                porcentaje=coincidencia.porcentaje,
                justificacion=[
                    {
                        "tipo": motivo["tipo"],
                        "detalle": anonimizar_texto_necesidad(
                            sesion, necesidad, motivo["detalle"]
                        ),
                    }
                    for motivo in coincidencia.justificacion
                    if motivo["tipo"] != "tarifa"
                ],
                coincidencia_id=coincidencia.id,
                seleccionada=coincidencia.estado == "empresa_selecciono",
                solicitud_pendiente=coincidencia.estado == "pendiente_aceptacion",
                solicitud_vence_en=(
                    vence_solicitud(coincidencia)
                    if coincidencia.estado == "pendiente_aceptacion"
                    else None
                ),
                estimacion=calcular_estimacion(valor, configuracion_comercial)[1] if (valor := calcular_valor_estimado(perfil, necesidad)) is not None else None,
            )
            for coincidencia, necesidad in oportunidades
        ],
    )


@router.post(
    "/oportunidades/{coincidencia_id}/aceptar",
    response_model=RespuestaSolicitudExperto,
)
def aceptar_solicitud_empresa(
    coincidencia_id: UUID,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> RespuestaSolicitudExperto:
    coincidencia = responder_solicitud_experto(
        sesion, usuario, coincidencia_id, aceptar=True
    )
    return RespuestaSolicitudExperto(
        coincidencia_id=coincidencia.id,
        estado=coincidencia.estado,
    )


@router.post(
    "/oportunidades/{coincidencia_id}/rechazar",
    response_model=RespuestaSolicitudExperto,
)
def rechazar_solicitud_empresa(
    coincidencia_id: UUID,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> RespuestaSolicitudExperto:
    coincidencia = responder_solicitud_experto(
        sesion, usuario, coincidencia_id, aceptar=False
    )
    return RespuestaSolicitudExperto(
        coincidencia_id=coincidencia.id,
        estado=coincidencia.estado,
    )


@router.get("/cursos", response_model=list[CursoExpertoRespuesta])
def consultar_cursos_experto(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> list[CursoExpertoRespuesta]:
    _, cursos = listar_cursos_experto(sesion, usuario)
    return [CursoExpertoRespuesta.model_validate(curso) for curso in cursos]


@router.post(
    "/cursos/{curso_id}/evaluar",
    response_model=EvaluacionCursoRespuesta,
)
def presentar_evaluacion_curso(
    curso_id: UUID,
    solicitud: EvaluarCursoSolicitud,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> EvaluacionCursoRespuesta:
    resultado = evaluar_curso(sesion, usuario, curso_id, solicitud)
    return EvaluacionCursoRespuesta.model_validate(resultado)


@router.post(
    "/cuenta",
    status_code=status.HTTP_201_CREATED,
)
def crear_cuenta_experto(
    solicitud: RegistroCuentaExpertoSolicitud,
    sesion: Session = Depends(obtener_sesion),
) -> dict[str, str]:
    try:
        registrar_cuenta_experto(sesion, solicitud)
    except CorreoYaRegistradoError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta con ese correo.",
        ) from error

    return {"mensaje": "Revisa tu correo y confirma tu cuenta antes de iniciar sesión."}


@router.get("/mi-perfil/requisitos")
def requisitos_mi_perfil(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> dict[str, object]:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(status_code=404, detail="No se encontró el perfil del experto.")
    if perfil.estado_verificacion not in {"borrador", "rechazado"}:
        return {"estado": perfil.estado_verificacion, "faltantes": []}
    faltantes = requisitos_envio_faltantes(sesion, usuario, perfil)
    return {"estado": perfil.estado_verificacion, "faltantes": faltantes}


@router.get("/mi-perfil", response_model=PerfilExpertoRespuesta)
def consultar_mi_perfil(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    try:
        perfil: PerfilExperto = consultar_perfil_experto(sesion, usuario)
    except PerfilExpertoNoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        ) from error

    return PerfilExpertoRespuesta(
        perfil_id=perfil.id,
        usuario_id=usuario.id,
        correo=usuario.correo,
        nombres=usuario.nombres,
        apellidos=usuario.apellidos,
        tipo_documento=perfil.tipo_documento,
        numero_documento=perfil.numero_documento,
        telefono=perfil.telefono,
        tiene_foto=bool(perfil.foto_clave),
        fecha_nacimiento=perfil.fecha_nacimiento,
        titulo_profesional=perfil.titulo_profesional,
        ciudad=perfil.ciudad,
        resumen_tecnico=perfil.resumen_tecnico,
        sectores=perfil.sectores,
        especialidades=perfil.especialidades,
        certificaciones=perfil.certificaciones,
        anos_experiencia=perfil.anos_experiencia,
        nivel_academico=perfil.nivel_academico,
        institucion_educativa=perfil.institucion_educativa,
        programa_academico=perfil.programa_academico,
        anio_graduacion=perfil.anio_graduacion,
        tarifa_por_hora=perfil.tarifa_por_hora,
        tarifa_por_dia=perfil.tarifa_por_dia,
        dias_disponibles=perfil.dias_disponibles or [],
        requiere_tarjeta_profesional=perfil.requiere_tarjeta_profesional,
        estado_verificacion=perfil.estado_verificacion,
        cuenta_activa=usuario.activo,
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
            for documento in repositorio_expertos.listar_credenciales(
                sesion, perfil.id
            )
        ],
    )


@router.get(
    "/mi-perfil/valoraciones",
    response_model=ResumenCalificacionesExperto,
)
def consultar_mis_valoraciones(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> ResumenCalificacionesExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        )
    return obtener_resumen_calificaciones(sesion, perfil.id)


@router.get(
    "/mi-perfil/trabajos-completados",
    response_model=list[TrabajoCompletadoExpertoRespuesta],
)
def consultar_trabajos_completados(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> list[TrabajoCompletadoExpertoRespuesta]:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        )
    trabajos: list[TrabajoCompletadoExpertoRespuesta] = []
    for coincidencia, necesidad in listar_trabajos_completados_experto(
        sesion, perfil.id
    ):
        if coincidencia.completado_en is None:
            continue
        trabajos.append(
            TrabajoCompletadoExpertoRespuesta(
                coincidencia_id=coincidencia.id,
                titulo=anonimizar_texto_necesidad(
                    sesion, necesidad, necesidad.titulo
                ),
                completado_en=coincidencia.completado_en,
                calificar_desde=fecha_habilitacion_calificacion(
                    coincidencia.completado_en
                ),
                estado_disputa=coincidencia.estado_disputa,
                motivo_disputa=coincidencia.motivo_disputa,
                puede_reportar=(
                    coincidencia.estado_disputa is None
                    and not puede_calificar_trabajo(
                        coincidencia.completado_en, coincidencia.estado_disputa
                    )
                ),
            )
        )
    return trabajos


@router.post(
    "/mi-perfil/trabajos-completados/{coincidencia_id}/disputar",
    response_model=TrabajoCompletadoExpertoRespuesta,
)
def reportar_trabajo_completado(
    coincidencia_id: UUID,
    solicitud: ReporteTrabajoSolicitud,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> TrabajoCompletadoExpertoRespuesta:
    coincidencia = reportar_trabajo_no_completado(
        sesion, usuario, coincidencia_id, solicitud
    )
    necesidad = sesion.get(Necesidad, coincidencia.necesidad_id)
    if necesidad is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la necesidad asociada.",
        )
    if coincidencia.completado_en is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El trabajo dejó de estar marcado como completado.",
        )
    return TrabajoCompletadoExpertoRespuesta(
        coincidencia_id=coincidencia.id,
        titulo=anonimizar_texto_necesidad(sesion, necesidad, necesidad.titulo),
        completado_en=coincidencia.completado_en,
        calificar_desde=fecha_habilitacion_calificacion(coincidencia.completado_en),
        estado_disputa=coincidencia.estado_disputa,
        motivo_disputa=coincidencia.motivo_disputa,
        puede_reportar=False,
    )


@router.post("/mi-perfil/datos", response_model=PerfilExpertoRespuesta)
def guardar_datos_mi_perfil(
    solicitud: DatosPerfilExpertoSolicitud,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    try:
        guardar_datos_perfil_experto(sesion, usuario, solicitud)
    except PerfilExpertoNoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error

    return consultar_mi_perfil(usuario, sesion)


@router.post("/mi-perfil/contacto", response_model=PerfilExpertoRespuesta)
def actualizar_telefono_mi_perfil(
    solicitud: TelefonoPerfilExpertoSolicitud,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    try:
        actualizar_telefono_experto(sesion, usuario, solicitud)
    except PerfilExpertoNoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error
    return consultar_mi_perfil(usuario, sesion)


@router.put("/mi-perfil/disponibilidad", response_model=PerfilExpertoRespuesta)
def actualizar_disponibilidad_mi_perfil(
    solicitud: DisponibilidadExpertoSolicitud,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    try:
        guardar_disponibilidad_experto(sesion, usuario, solicitud)
    except PerfilExpertoNoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        ) from error
    return consultar_mi_perfil(usuario, sesion)


@router.post(
    "/mi-perfil/actualizaciones",
    response_model=CredencialExpertoRespuesta,
)
async def agregar_actualizacion_perfil(
    tipo: Literal["certificacion_adicional", "estudio_adicional"] = Form(),
    archivo: UploadFile = File(),
    nombre_documento: str = Form(),
    institucion: str = Form(),
    nivel_academico: str | None = Form(default=None),
    anio_graduacion: int | None = Form(default=None),
    emitida_el: date | None = Form(default=None),
    vence_el: date | None = Form(default=None),
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> CredencialExpertoRespuesta:
    nombre = nombre_documento.strip()
    entidad = institucion.strip()
    if not nombre or len(nombre) > 160:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El nombre es obligatorio y no puede superar 160 caracteres.",
        )
    if not entidad or len(entidad) > 180:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La institución es obligatoria y no puede superar 180 caracteres.",
        )
    nivel = (nivel_academico or "").strip() or None
    if tipo == "estudio_adicional":
        if nivel is None or len(nivel) > 80:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica un nivel académico de máximo 80 caracteres.",
            )
        if anio_graduacion is None or not 1950 <= anio_graduacion <= date.today().year + 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Indica un año de graduación válido.",
            )
    if (
        tipo == "certificacion_adicional"
        and emitida_el is not None
        and vence_el is not None
        and vence_el < emitida_el
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha de vencimiento no puede ser anterior a la fecha de emisión.",
        )

    contenido = await archivo.read(TAMANO_MAXIMO_PDF + 1)
    try:
        sha256 = validar_pdf(archivo.filename, archivo.content_type, contenido)
    except PDFInvalidoError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    clave = guardar_pdf_privado(contenido)
    try:
        credencial = agregar_credencial_adicional(
            sesion,
            usuario,
            tipo=tipo,
            nombre_documento=nombre,
            institucion=entidad,
            clave_almacenamiento=clave,
            sha256=sha256,
            nivel_academico=nivel,
            anio_graduacion=anio_graduacion,
            emitida_el=emitida_el,
            vence_el=vence_el,
        )
    except ValueError as error:
        eliminar_pdf_privado(clave)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error
    except (PerfilExpertoNoEncontradoError, SQLAlchemyError):
        eliminar_pdf_privado(clave)
        raise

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


@router.post("/mi-perfil/documentos", response_model=CredencialExpertoRespuesta)
async def subir_documento_experto(
    tipo: Literal[
        "identificacion", "titulo", "certificacion", "tarjeta_profesional"
    ] = Form(),
    archivo: UploadFile = File(),
    nombre_documento: str | None = Form(default=None),
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> CredencialExpertoRespuesta:
    nombre = (nombre_documento or "").strip() or None
    if tipo == "certificacion" and not nombre:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Indica el nombre de la certificación que respalda este PDF.",
        )
    if tipo != "certificacion" and nombre:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El nombre del documento solo se indica para certificaciones.",
        )
    if nombre and len(nombre) > 160:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El nombre del documento no puede superar 160 caracteres.",
        )

    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        )
    if tipo == "certificacion" and nombre.casefold() not in {
        certificacion.strip().casefold() for certificacion in perfil.certificaciones
    }:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Primero guarda esa certificación en tus datos profesionales.",
        )

    contenido = await archivo.read(TAMANO_MAXIMO_PDF + 1)
    try:
        sha256 = validar_pdf(archivo.filename, archivo.content_type, contenido)
    except PDFInvalidoError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(error),
        ) from error

    existente = next(
        (
            documento
            for documento in repositorio_expertos.listar_credenciales(
                sesion, perfil.id
            )
            if documento.tipo == tipo
            and (documento.nombre_documento or "").strip().casefold()
            == (nombre or "").casefold()
        ),
        None,
    )
    clave_anterior = existente.clave_almacenamiento if existente else None
    clave = guardar_pdf_privado(contenido)
    try:
        credencial = agregar_credencial(
            sesion,
            usuario,
            tipo=tipo,
            nombre_documento=nombre,
            clave_almacenamiento=clave,
            sha256=sha256,
        )
    except ValueError as error:
        eliminar_pdf_privado(clave)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error
    except (PerfilExpertoNoEncontradoError, SQLAlchemyError):
        eliminar_pdf_privado(clave)
        raise

    if clave_anterior and clave_anterior != clave and clave_anterior.startswith("documentos/"):
        try:
            eliminar_pdf_privado(clave_anterior)
        except (OSError, BotoCoreError, ClientError):
            import logging

            logging.getLogger(__name__).exception(
                "No se pudo eliminar el archivo reemplazado de credencial %s",
                credencial.id,
            )

    return CredencialExpertoRespuesta(
        id=credencial.id,
        tipo=credencial.tipo,
        nombre_documento=credencial.nombre_documento,
        estado=credencial.estado,
    )


@router.get("/mi-perfil/documentos/{credencial_id}/archivo")
def descargar_documento_propio(
    credencial_id: UUID,
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    credencial = repositorio_expertos.buscar_credencial(sesion, credencial_id)
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if credencial is None or perfil is None or credencial.experto_id != perfil.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el documento solicitado.",
        )
    try:
        contenido = leer_pdf_privado(credencial.clave_almacenamiento)
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el documento solicitado.",
        ) from error
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_descargo_credencial",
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


@router.post("/mi-perfil/foto", response_model=PerfilExpertoRespuesta)
async def subir_foto_experto(
    archivo: UploadFile = File(),
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise HTTPException(status_code=404, detail="No se encontró el perfil del experto.")
    try:
        contenido = preparar_foto(await archivo.read(TAMANO_MAXIMO_FOTO + 1))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    clave = almacenamiento.nueva_clave("foto")
    almacenamiento.guardar(clave, contenido, "image/jpeg")
    anterior = perfil.foto_clave
    perfil.foto_clave = clave
    try:
        sesion.add(EventoAuditoria(id=uuid4(), actor_id=usuario.id, tipo_evento="experto_actualizo_foto", tipo_recurso="perfil_experto", recurso_id=perfil.id))
        sesion.commit()
    except SQLAlchemyError:
        sesion.rollback()
        almacenamiento.eliminar(clave)
        raise
    if anterior:
        try:
            almacenamiento.eliminar(anterior)
        except (BotoCoreError, ClientError):
            import logging
            logging.getLogger(__name__).exception("No se pudo eliminar la foto anterior del perfil %s", perfil.id)
    return consultar_mi_perfil(usuario, sesion)


@router.get("/mi-perfil/foto")
def consultar_foto_propia(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> Response:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None or not perfil.foto_clave:
        raise HTTPException(status_code=404, detail="No se encontró la foto.")
    try:
        contenido = almacenamiento.leer(perfil.foto_clave)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="No se encontró la foto.") from error
    return Response(contenido, media_type="image/jpeg", headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/mi-perfil/enviar-revision", response_model=PerfilExpertoRespuesta)
def enviar_mi_perfil_a_revision(
    usuario: Usuario = Depends(exigir_experto),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilExpertoRespuesta:
    try:
        enviar_perfil_a_revision(sesion, usuario)
    except PerfilExpertoNoEncontradoError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil del experto.",
        ) from error
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(error)
        ) from error
    return consultar_mi_perfil(usuario, sesion)
