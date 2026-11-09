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
from app.esquemas.experto import (
    CredencialExpertoRespuesta,
    DisponibilidadExpertoSolicitud,
    DatosPerfilExpertoSolicitud,
    OportunidadExpertoRespuesta,
    PerfilExpertoRespuesta,
    RecomendacionesExpertoRespuesta,
    RegistroCuentaExpertoSolicitud,
)
from app.esquemas.cursos import (
    CursoExpertoRespuesta,
    EvaluacionCursoRespuesta,
    EvaluarCursoSolicitud,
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
                seleccionada=coincidencia.estado == "empresa_selecciono",
                estimacion=calcular_estimacion(valor, configuracion_comercial)[1] if (valor := calcular_valor_estimado(perfil, necesidad)) is not None else None,
            )
            for coincidencia, necesidad in oportunidades
        ],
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
            )
            for documento in repositorio_expertos.listar_credenciales(
                sesion, perfil.id
            )
        ],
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
