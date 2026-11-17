import re
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.esquemas.empresas import (
    ActualizarNecesidadSolicitud,
    BorradorPerfilEmpresaSolicitud,
    CambiarEstadoNecesidadSolicitud,
    CoincidenciaEmpresaRespuesta,
    CrearNecesidadSolicitud,
    DatosPerfilEmpresaSolicitud,
    RegistroEmpresaSolicitud,
    SeleccionarCoincidenciaSolicitud,
)
from app.modelos.coincidencia import Coincidencia
from app.modelos.consentimiento import Consentimiento
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.usuario import Usuario
from app.nucleo.seguridad import hashear_contrasena
from app.repositorios import usuarios as repositorio_usuarios
from app.servicios.matching import (
    calcular_valor_estimado,
    calcular_coincidencias,
    listar_coincidencias_elegibles,
)
from app.servicios.registro_experto import VERSION_POLITICA_DATOS
from app.servicios.solicitudes_expertos import (
    registrar_cancelacion_solicitud,
    registrar_solicitud_enviada,
)
from app.servicios.valoraciones import (
    fecha_habilitacion_calificacion,
    obtener_resumen_calificaciones,
    puede_calificar_trabajo,
    tiene_valoracion,
)


def registrar_empresa(
    sesion: Session, solicitud: RegistroEmpresaSolicitud
) -> Usuario:
    correo = str(solicitud.correo).strip().lower()
    if repositorio_usuarios.buscar_por_correo(sesion, correo) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya existe una cuenta con ese correo.",
        )
    usuario = Usuario(
        id=uuid4(),
        correo=correo,
        hash_contrasena=hashear_contrasena(solicitud.contrasena),
        rol="empresa",
        activo=True,
    )
    try:
        sesion.add(usuario)
        sesion.flush()
        sesion.add_all(
            [
                Consentimiento(
                    id=uuid4(),
                    usuario_id=usuario.id,
                    tipo="tratamiento_datos_personales",
                    version_politica=VERSION_POLITICA_DATOS,
                ),
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=usuario.id,
                    tipo_evento="empresa_creo_cuenta",
                    tipo_recurso="usuario",
                    recurso_id=usuario.id,
                ),
            ]
        )
        sesion.commit()
    except IntegrityError as error:
        sesion.rollback()
        if repositorio_usuarios.buscar_por_correo(sesion, correo) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe una cuenta con ese correo.",
            ) from error
        raise
    sesion.refresh(usuario)
    return usuario


def perfil_empresa_completo(empresa: PerfilEmpresa) -> bool:
    valores_obligatorios = (
        empresa.razon_social,
        empresa.sector,
        empresa.ciudad,
        empresa.direccion,
        empresa.nombre_contacto,
        empresa.telefono_contacto,
    )
    return (
        all(valor and valor.strip() for valor in valores_obligatorios)
        and empresa.nit is not None
        and re.fullmatch(r"\d{9,10}", empresa.nit) is not None
        and sum(caracter.isdigit() for caracter in empresa.telefono_contacto or "")
        >= 7
    )


def consultar_perfil_empresa(
    sesion: Session, usuario: Usuario
) -> PerfilEmpresa | None:
    return sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )


def guardar_perfil_empresa(
    sesion: Session,
    usuario: Usuario,
    solicitud: DatosPerfilEmpresaSolicitud,
) -> PerfilEmpresa:
    return _guardar_datos_perfil_empresa(
        sesion,
        usuario,
        solicitud.model_dump(),
        tipo_evento="empresa_actualizo_perfil",
    )


def guardar_borrador_perfil_empresa(
    sesion: Session,
    usuario: Usuario,
    solicitud: BorradorPerfilEmpresaSolicitud,
) -> PerfilEmpresa:
    return _guardar_datos_perfil_empresa(
        sesion,
        usuario,
        solicitud.model_dump(exclude_unset=True),
        tipo_evento="empresa_guardo_borrador_perfil",
    )


def _guardar_datos_perfil_empresa(
    sesion: Session,
    usuario: Usuario,
    datos: dict[str, str | None],
    *,
    tipo_evento: str,
) -> PerfilEmpresa:
    datos_limpios = {
        nombre: (valor.strip() or None) if valor is not None else None
        for nombre, valor in datos.items()
    }
    if "nit" in datos_limpios and datos_limpios["nit"] is not None:
        datos_limpios["nit"] = datos_limpios["nit"].replace("-", "")
    nit = datos_limpios.get("nit")
    empresa_existente = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    nit_en_uso = (
        sesion.scalar(
            select(PerfilEmpresa.id).where(
                PerfilEmpresa.nit == nit,
                PerfilEmpresa.usuario_id != usuario.id,
            )
        )
        if nit
        else None
    )
    if nit_en_uso is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El NIT ya está asociado a una empresa.",
        )

    if empresa_existente is None:
        empresa_existente = PerfilEmpresa(
            id=uuid4(),
            usuario_id=usuario.id,
            razon_social=None,
        )
        sesion.add(empresa_existente)
        if tipo_evento == "empresa_actualizo_perfil":
            tipo_evento = "empresa_completo_perfil"
    for nombre, valor in datos_limpios.items():
        setattr(empresa_existente, nombre, valor)

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento=tipo_evento,
            tipo_recurso="perfil_empresa",
            recurso_id=empresa_existente.id,
        )
    )
    try:
        sesion.commit()
    except IntegrityError as error:
        sesion.rollback()
        nit_en_uso = (
            sesion.scalar(select(PerfilEmpresa.id).where(PerfilEmpresa.nit == nit))
            if nit
            else None
        )
        if nit_en_uso is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="El NIT ya está asociado a una empresa.",
            ) from error
        raise
    sesion.refresh(empresa_existente)
    return empresa_existente


def publicar_necesidad(
    sesion: Session,
    usuario: Usuario,
    solicitud: CrearNecesidadSolicitud,
) -> Necesidad:
    if solicitud.fecha_inicio < date.today():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La fecha de inicio no puede estar en el pasado.",
        )
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completa los datos de tu empresa antes de publicar una necesidad.",
        )
    if not perfil_empresa_completo(empresa):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completa los datos de tu empresa antes de publicar una necesidad.",
        )
    necesidad = Necesidad(
        id=uuid4(),
        empresa_id=empresa.id,
        titulo=solicitud.titulo,
        descripcion=solicitud.descripcion,
        requisitos_obligatorios=solicitud.requisitos_obligatorios,
        certificaciones_requeridas=solicitud.certificaciones_requeridas,
        experiencia_minima=solicitud.experiencia_minima,
        requiere_tarjeta_profesional=solicitud.requiere_tarjeta_profesional,
        modalidad="presencial",
        ciudad=empresa.ciudad,
        fecha_inicio=solicitud.fecha_inicio,
        tipo_duracion=solicitud.tipo_duracion,
        cantidad_duracion=solicitud.cantidad_duracion,
        hora_inicio=solicitud.hora_inicio,
        hora_fin=solicitud.hora_fin,
        presupuesto_minimo=solicitud.presupuesto_minimo,
        presupuesto_maximo=solicitud.presupuesto_maximo,
        estado="publicada",
    )
    sesion.add(necesidad)
    sesion.flush()
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="empresa_publico_necesidad",
            tipo_recurso="necesidad",
            recurso_id=necesidad.id,
        )
    )
    sesion.commit()
    sesion.refresh(necesidad)
    return necesidad


def _obtener_necesidad_de_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
    *,
    bloquear: bool = False,
) -> Necesidad:
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    consulta = (
        select(Necesidad).where(
            Necesidad.id == necesidad_id,
            Necesidad.empresa_id == empresa.id,
        )
        if empresa is not None
        else None
    )
    if consulta is not None and bloquear:
        consulta = consulta.with_for_update()
    necesidad = sesion.scalar(consulta) if consulta is not None else None
    if necesidad is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la necesidad de esta empresa.",
        )
    return necesidad


def obtener_necesidad_empresa(
    sesion: Session, usuario: Usuario, necesidad_id: UUID
) -> Necesidad:
    return _obtener_necesidad_de_empresa(sesion, usuario, necesidad_id)


def actualizar_necesidad_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
    solicitud: ActualizarNecesidadSolicitud,
) -> Necesidad:
    necesidad = _obtener_necesidad_de_empresa(
        sesion, usuario, necesidad_id, bloquear=True
    )
    seleccionada = sesion.scalar(
        select(Coincidencia.id).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("empresa_selecciono", "pendiente_aceptacion")),
        )
    )
    if seleccionada is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cancela primero la selección del especialista para poder editar "
                "esta necesidad."
            ),
        )
    if solicitud.fecha_inicio < date.today() and (
        necesidad.estado == "publicada"
        or solicitud.fecha_inicio != necesidad.fecha_inicio
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "La fecha de inicio debe ser futura para una necesidad publicada "
                "o si cambias la fecha."
            ),
        )

    empresa = sesion.get(PerfilEmpresa, necesidad.empresa_id)
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil de empresa.",
        )
    datos = solicitud.model_dump()
    for nombre, valor in datos.items():
        setattr(necesidad, nombre, valor)
    necesidad.ciudad = empresa.ciudad
    necesidad.busqueda_expertos_en = None
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="empresa_actualizo_necesidad",
            tipo_recurso="necesidad",
            recurso_id=necesidad.id,
        )
    )
    sesion.commit()
    sesion.refresh(necesidad)
    return necesidad


def cambiar_estado_necesidad_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
    solicitud: CambiarEstadoNecesidadSolicitud,
) -> Necesidad:
    necesidad = _obtener_necesidad_de_empresa(
        sesion, usuario, necesidad_id, bloquear=True
    )
    estado_nuevo = "publicada" if solicitud.activa else "desactivada"
    if necesidad.estado != estado_nuevo:
        necesidad.estado = estado_nuevo
        if not solicitud.activa:
            solicitud_pendiente = sesion.scalar(
                select(Coincidencia).where(
                    Coincidencia.necesidad_id == necesidad.id,
                    Coincidencia.estado == "pendiente_aceptacion",
                )
            )
            if solicitud_pendiente is not None:
                experto = sesion.get(
                    PerfilExperto, solicitud_pendiente.experto_id
                )
                experto_usuario = (
                    sesion.get(Usuario, experto.usuario_id)
                    if experto is not None
                    else None
                )
                solicitud_pendiente.estado = "pendiente_revision"
                solicitud_pendiente.solicitud_enviada_en = None
                if experto_usuario is not None:
                    registrar_cancelacion_solicitud(
                        sesion,
                        usuario,
                        necesidad,
                        solicitud_pendiente,
                        experto_usuario,
                    )
        if solicitud.activa and necesidad.busqueda_expertos_en is not None:
            calcular_coincidencias(sesion, necesidad)
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=usuario.id,
                tipo_evento=(
                    "empresa_activo_necesidad"
                    if solicitud.activa
                    else "empresa_desactivo_necesidad"
                ),
                tipo_recurso="necesidad",
                recurso_id=necesidad.id,
            )
        )
        sesion.commit()
        sesion.refresh(necesidad)
    return necesidad


def buscar_expertos_necesidad_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
) -> Necesidad:
    necesidad = _obtener_necesidad_de_empresa(
        sesion, usuario, necesidad_id, bloquear=True
    )
    if necesidad.estado != "publicada":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Activa la necesidad antes de buscar expertos.",
        )
    if sesion.scalar(
        select(Coincidencia.id).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("empresa_selecciono", "pendiente_aceptacion")),
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya seleccionaste un experto para esta necesidad.",
        )

    necesidad.busqueda_expertos_en = datetime.now(UTC)
    calcular_coincidencias(sesion, necesidad)
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="empresa_busco_expertos_para_necesidad",
            tipo_recurso="necesidad",
            recurso_id=necesidad.id,
        )
    )
    sesion.commit()
    sesion.refresh(necesidad)
    return necesidad


def listar_necesidades_empresa(
    sesion: Session, usuario: Usuario
) -> list[Necesidad]:
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Completa los datos de tu empresa antes de consultar necesidades.",
        )
    return list(
        sesion.scalars(
            select(Necesidad)
            .where(Necesidad.empresa_id == empresa.id)
            .order_by(Necesidad.creado_en.desc())
        ).all()
    )


def listar_coincidencias_empresa(
    sesion: Session, usuario: Usuario, necesidad_id: UUID
) -> list[CoincidenciaEmpresaRespuesta]:
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil de empresa.",
        )
    necesidad = sesion.scalar(
        select(Necesidad).where(
            Necesidad.id == necesidad_id,
            Necesidad.empresa_id == empresa.id,
        )
    )
    if necesidad is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la necesidad publicada.",
        )

    elegibles = (
        listar_coincidencias_elegibles(sesion, necesidad)
        if necesidad.busqueda_expertos_en is not None
        else []
    )
    seleccionada = sesion.execute(
        select(Coincidencia, PerfilExperto, PerfilTecnicoIndexado)
        .join(PerfilExperto, PerfilExperto.id == Coincidencia.experto_id)
        .outerjoin(
            PerfilTecnicoIndexado,
            PerfilTecnicoIndexado.experto_id == PerfilExperto.id,
        )
        .where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("empresa_selecciono", "pendiente_aceptacion")),
        )
    ).first()
    if seleccionada is not None:
        elegibles = [seleccionada]
    else:
        elegibles = elegibles[:3]

    from app.servicios.comercial import calcular_estimacion, obtener_configuracion

    configuracion = obtener_configuracion(sesion)
    respuesta = [
        CoincidenciaEmpresaRespuesta(
            coincidencia_id=coincidencia.id,
            porcentaje=coincidencia.porcentaje,
            justificacion=[motivo for motivo in coincidencia.justificacion if motivo["tipo"] != "tarifa"],
            titulo_profesional="Especialista compatible",
            resumen_tecnico=(
                indice.hoja_vida.get("resumen_tecnico")
                if indice is not None
                and isinstance(indice.hoja_vida.get("resumen_tecnico"), str)
                else None
            ),
            sectores=perfil.sectores or [],
            especialidades=perfil.especialidades or [],
            certificaciones=perfil.certificaciones or [],
            anos_experiencia=perfil.anos_experiencia,
            nivel_academico=None,
            programa_academico=None,
            valor_estimado=calcular_valor_estimado(perfil, necesidad),
            estimacion=calcular_estimacion(valor, configuracion)[0] if (valor := calcular_valor_estimado(perfil, necesidad)) is not None else None,
            seleccionada=coincidencia.estado in ("empresa_selecciono", "pendiente_aceptacion"),
            solicitud_pendiente=coincidencia.estado == "pendiente_aceptacion",
            solicitud_vence_en=(
                coincidencia.solicitud_enviada_en + timedelta(hours=48)
                if coincidencia.estado == "pendiente_aceptacion"
                and coincidencia.solicitud_enviada_en is not None
                else None
            ),
            servicio_completado=coincidencia.completado_en is not None,
            calificar_desde=(
                fecha_habilitacion_calificacion(coincidencia.completado_en)
                if coincidencia.completado_en is not None
                else None
            ),
            calificacion_habilitada=puede_calificar_trabajo(
                coincidencia.completado_en, coincidencia.estado_disputa
            ),
            estado_disputa=coincidencia.estado_disputa,
            valoracion_realizada=tiene_valoracion(sesion, coincidencia.id),
            calificaciones=obtener_resumen_calificaciones(
                sesion, perfil.id, limite_resenas=3
            ),
        )
        for coincidencia, perfil, indice in elegibles
    ]
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="empresa_consulto_coincidencias",
            tipo_recurso="necesidad",
            recurso_id=necesidad.id,
        )
    )
    sesion.commit()
    return respuesta


def cancelar_seleccion_coincidencia_empresa(
    sesion: Session, usuario: Usuario, necesidad_id: UUID
) -> Necesidad:
    necesidad = _obtener_necesidad_de_empresa(
        sesion, usuario, necesidad_id, bloquear=True
    )
    seleccionada = sesion.scalar(
        select(Coincidencia).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("empresa_selecciono", "pendiente_aceptacion")),
        )
    )
    if seleccionada is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Esta necesidad no tiene una selección que cancelar.",
        )
    if seleccionada.completado_en is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No puedes cancelar la selección después de completar el trabajo.",
        )
    experto = sesion.get(PerfilExperto, seleccionada.experto_id)
    experto_usuario = sesion.get(Usuario, experto.usuario_id) if experto else None
    seleccionada.estado = "pendiente_revision"
    seleccionada.solicitud_enviada_en = None
    otras_selecciones = sesion.scalars(
        select(Coincidencia).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("no_seleccionado", "no_elegible")),
        )
    ).all()
    for coincidencia in otras_selecciones:
        coincidencia.estado = "pendiente_revision"
    if (
        necesidad.estado == "publicada"
        and necesidad.busqueda_expertos_en is not None
    ):
        calcular_coincidencias(sesion, necesidad)
    if experto_usuario is not None:
        registrar_cancelacion_solicitud(
            sesion,
            usuario,
            necesidad,
            seleccionada,
            experto_usuario,
        )
    else:
        sesion.add(
            EventoAuditoria(
                id=uuid4(),
                actor_id=usuario.id,
                tipo_evento="empresa_cancelo_seleccion_coincidencia",
                tipo_recurso="necesidad",
                recurso_id=necesidad.id,
            )
        )
    sesion.commit()
    sesion.refresh(necesidad)
    return necesidad


def seleccionar_coincidencia_empresa(
    sesion: Session,
    usuario: Usuario,
    necesidad_id: UUID,
    solicitud: SeleccionarCoincidenciaSolicitud,
) -> Coincidencia:
    empresa = sesion.scalar(
        select(PerfilEmpresa).where(PerfilEmpresa.usuario_id == usuario.id)
    )
    if empresa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró el perfil de empresa.",
        )
    necesidad = sesion.scalar(
        select(Necesidad).where(
            Necesidad.id == necesidad_id,
            Necesidad.empresa_id == empresa.id,
            Necesidad.estado == "publicada",
        ).with_for_update()
    )
    if necesidad is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la necesidad publicada.",
        )
    if necesidad.busqueda_expertos_en is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Busca expertos compatibles antes de seleccionar una opción.",
        )

    ya_seleccionada = sesion.scalar(
        select(Coincidencia.id).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado.in_(("empresa_selecciono", "pendiente_aceptacion")),
        )
    )
    if ya_seleccionada is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ya seleccionaste un experto para esta necesidad.",
        )

    elegibles = listar_coincidencias_elegibles(sesion, necesidad, limite=3)
    elegida = next(
        (
            coincidencia
            for coincidencia, _, _ in elegibles
            if coincidencia.id == solicitud.coincidencia_id
        ),
        None,
    )
    if elegida is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La opción ya no está disponible. Actualiza la lista de candidatos.",
        )

    experto_elegido: PerfilExperto | None = None
    for coincidencia, perfil, _ in elegibles:
        coincidencia.estado = (
            "pendiente_aceptacion"
            if coincidencia.id == elegida.id
            else "no_seleccionado"
        )
        if coincidencia.id == elegida.id:
            experto_elegido = perfil
    usuario_experto = (
        sesion.get(Usuario, experto_elegido.usuario_id)
        if experto_elegido is not None
        else None
    )
    if usuario_experto is None:
        sesion.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No se encontró la cuenta del experto.",
        )
    registrar_solicitud_enviada(
        sesion,
        usuario,
        empresa,
        necesidad,
        elegida,
        usuario_experto,
    )
    sesion.commit()
    sesion.refresh(elegida)
    return elegida
