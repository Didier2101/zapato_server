import hashlib
from datetime import date
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.esquemas.experto import (
    DisponibilidadExpertoSolicitud,
    DatosPerfilExpertoSolicitud,
    RegistroCuentaExpertoSolicitud,
    TelefonoPerfilExpertoSolicitud,
)
from app.modelos.consentimiento import Consentimiento
from app.modelos.credencial import Credencial
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.necesidad import Necesidad
from app.modelos.usuario import Usuario
from app.servicios.documentos import TAMANO_MAXIMO_PDF, leer_pdf_privado
from app.servicios import almacenamiento
from app.servicios.matching import recalcular_coincidencias_solicitadas
from app.servicios.verificacion_registro import enviar_verificacion_registro
from app.nucleo.seguridad import hashear_contrasena
from app.repositorios import expertos as repositorio_expertos
from app.repositorios import usuarios as repositorio_usuarios

VERSION_POLITICA_DATOS = "2026-11"


def _eliminar_indice_tecnico(sesion: Session, perfil: PerfilExperto) -> None:
    indice = sesion.scalar(
        select(PerfilTecnicoIndexado).where(
            PerfilTecnicoIndexado.experto_id == perfil.id
        )
    )
    if indice is not None:
        sesion.delete(indice)


class CorreoYaRegistradoError(Exception):
    pass


class PerfilExpertoNoEncontradoError(Exception):
    pass


def registrar_cuenta_experto(
    sesion: Session, solicitud: RegistroCuentaExpertoSolicitud
) -> tuple[Usuario, PerfilExperto]:
    correo = str(solicitud.correo).strip().lower()
    if repositorio_usuarios.buscar_por_correo(sesion, correo) is not None:
        raise CorreoYaRegistradoError

    usuario = Usuario(
        id=uuid4(),
        correo=correo,
        hash_contrasena=hashear_contrasena(solicitud.contrasena),
        rol="experto",
        activo=True,
        correo_verificado=False,
    )
    perfil = PerfilExperto(
        id=uuid4(),
        usuario_id=usuario.id,
        sectores=[],
        especialidades=[],
        certificaciones=[],
        estado_verificacion="borrador",
    )
    consentimiento = Consentimiento(
        id=uuid4(),
        usuario_id=usuario.id,
        tipo="tratamiento_datos_personales",
        version_politica=VERSION_POLITICA_DATOS,
    )
    try:
        repositorio_expertos.guardar_registro(
            sesion, usuario, perfil, consentimiento
        )
        enviar_verificacion_registro(sesion, usuario)
        sesion.commit()
    except IntegrityError as error:
        sesion.rollback()
        if repositorio_usuarios.buscar_por_correo(sesion, correo) is not None:
            raise CorreoYaRegistradoError from error
        raise
    except HTTPException:
        sesion.rollback()
        raise
    return usuario, perfil


def guardar_datos_perfil_experto(
    sesion: Session,
    usuario: Usuario,
    solicitud: DatosPerfilExpertoSolicitud,
) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError
    if perfil.estado_verificacion not in {"borrador", "rechazado"}:
        raise ValueError("El perfil no se puede modificar mientras está en revisión.")

    if solicitud.tipo_documento is not None or solicitud.numero_documento is not None:
        if perfil.tipo_documento or perfil.numero_documento:
            if (solicitud.tipo_documento != perfil.tipo_documento or
                solicitud.numero_documento != perfil.numero_documento):
                raise ValueError("El documento de identidad no se puede modificar. Contacta al administrador.")
        elif not solicitud.tipo_documento or not solicitud.numero_documento:
            raise ValueError("Indica el tipo y el número de documento.")
        else:
            perfil.tipo_documento = solicitud.tipo_documento
            perfil.numero_documento = solicitud.numero_documento

    if solicitud.nombres is not None:
        usuario.nombres = solicitud.nombres
    if solicitud.apellidos is not None:
        usuario.apellidos = solicitud.apellidos
    if solicitud.telefono is not None:
        perfil.telefono = solicitud.telefono
    if solicitud.fecha_nacimiento is not None:
        perfil.fecha_nacimiento = solicitud.fecha_nacimiento
    if solicitud.titulo_profesional is not None:
        perfil.titulo_profesional = solicitud.titulo_profesional
    if solicitud.ciudad is not None:
        perfil.ciudad = solicitud.ciudad
    if solicitud.resumen_tecnico is not None:
        perfil.resumen_tecnico = solicitud.resumen_tecnico
    if solicitud.sectores is not None:
        perfil.sectores = solicitud.sectores
    if solicitud.especialidades is not None:
        perfil.especialidades = solicitud.especialidades
    if solicitud.certificaciones is not None:
        perfil.certificaciones = solicitud.certificaciones
    if solicitud.anos_experiencia is not None:
        perfil.anos_experiencia = solicitud.anos_experiencia
    if solicitud.requiere_tarjeta_profesional is not None:
        perfil.requiere_tarjeta_profesional = solicitud.requiere_tarjeta_profesional
    if solicitud.nivel_academico is not None:
        perfil.nivel_academico = solicitud.nivel_academico
    if solicitud.institucion_educativa is not None:
        perfil.institucion_educativa = solicitud.institucion_educativa
    if solicitud.programa_academico is not None:
        perfil.programa_academico = solicitud.programa_academico
    if solicitud.anio_graduacion is not None:
        perfil.anio_graduacion = solicitud.anio_graduacion
    _eliminar_indice_tecnico(sesion, perfil)
    perfil.estado_verificacion = "borrador"
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_actualizo_datos_perfil",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil


def actualizar_telefono_experto(
    sesion: Session,
    usuario: Usuario,
    solicitud: TelefonoPerfilExpertoSolicitud,
) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError
    if perfil.estado_verificacion != "verificado":
        raise ValueError("Solo puedes actualizar el teléfono directamente cuando tu perfil está aprobado.")
    if perfil.telefono == solicitud.telefono:
        return perfil

    perfil.telefono = solicitud.telefono
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_actualizo_telefono",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil


def guardar_disponibilidad_experto(
    sesion: Session,
    usuario: Usuario,
    solicitud: DisponibilidadExpertoSolicitud,
) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError

    perfil.tarifa_por_hora = solicitud.tarifa_por_hora
    perfil.tarifa_por_dia = solicitud.tarifa_por_dia
    perfil.dias_disponibles = solicitud.dias_disponibles
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_actualizo_disponibilidad",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    if perfil.estado_verificacion == "verificado" and usuario.activo:
        recalcular_coincidencias_solicitadas(sesion)
    sesion.commit()
    return perfil


def agregar_credencial(
    sesion: Session,
    usuario: Usuario,
    *,
    tipo: str,
    nombre_documento: str | None,
    clave_almacenamiento: str,
    sha256: str,
) -> Credencial:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError
    if perfil.estado_verificacion not in {"borrador", "rechazado"}:
        raise ValueError("No puedes subir documentos mientras el perfil está en revisión.")

    nombre_normalizado = (nombre_documento or "").strip().casefold()
    existentes = repositorio_expertos.listar_credenciales(sesion, perfil.id)
    credencial_existente = next(
        (
            elemento
            for elemento in existentes
            if elemento.tipo == tipo
            and (elemento.nombre_documento or "").strip().casefold()
            == nombre_normalizado
        ),
        None,
    )
    if credencial_existente is None:
        credencial = Credencial(
            id=uuid4(),
            experto_id=perfil.id,
            tipo=tipo,
            nombre_documento=nombre_documento,
            clave_almacenamiento=clave_almacenamiento,
            sha256=sha256,
            estado="pendiente",
        )
        sesion.add(credencial)
    else:
        credencial_existente.clave_almacenamiento = clave_almacenamiento
        credencial_existente.sha256 = sha256
        credencial_existente.estado = "pendiente"
        credencial = credencial_existente
    _eliminar_indice_tecnico(sesion, perfil)

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_cargo_documento",
            tipo_recurso="credencial",
            recurso_id=credencial.id,
            detalles=tipo,
        )
    )
    sesion.commit()
    return credencial


def agregar_credencial_adicional(
    sesion: Session,
    usuario: Usuario,
    *,
    tipo: Literal["certificacion_adicional", "estudio_adicional"],
    nombre_documento: str,
    institucion: str,
    clave_almacenamiento: str,
    sha256: str,
    nivel_academico: str | None = None,
    anio_graduacion: int | None = None,
    emitida_el: date | None = None,
    vence_el: date | None = None,
) -> Credencial:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError
    if perfil.estado_verificacion != "verificado":
        raise ValueError("Solo puedes agregar estudios o certificaciones con un perfil aprobado.")
    if tipo == "estudio_adicional" and (
        nivel_academico is None or anio_graduacion is None
    ):
        raise ValueError("Completa el nivel académico y el año de graduación.")
    if tipo == "certificacion_adicional" and (
        emitida_el is not None and vence_el is not None and vence_el < emitida_el
    ):
        raise ValueError("La fecha de vencimiento no puede ser anterior a la fecha de emisión.")

    nombre_normalizado = nombre_documento.strip().casefold()
    institucion_normalizada = institucion.strip().casefold()
    duplicado_pendiente = any(
        documento.tipo == tipo
        and (documento.nombre_documento or "").strip().casefold()
        == nombre_normalizado
        and (documento.institucion or "").strip().casefold()
        == institucion_normalizada
        and documento.estado == "pendiente"
        for documento in repositorio_expertos.listar_credenciales(sesion, perfil.id)
    )
    if duplicado_pendiente:
        raise ValueError("Ya tienes un elemento igual pendiente de revisión.")

    credencial = Credencial(
        id=uuid4(),
        experto_id=perfil.id,
        tipo=tipo,
        nombre_documento=nombre_documento,
        clave_almacenamiento=clave_almacenamiento,
        sha256=sha256,
        estado="pendiente",
        institucion=institucion,
        nivel_academico=nivel_academico,
        anio_graduacion=anio_graduacion,
        emitida_el=emitida_el,
        vence_el=vence_el,
    )
    sesion.add(credencial)
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_agrego_credencial_adicional",
            tipo_recurso="credencial",
            recurso_id=credencial.id,
            detalles=tipo,
        )
    )
    sesion.commit()
    return credencial


def documentos_requeridos_faltantes(
    sesion: Session, perfil: PerfilExperto
) -> list[str]:
    documentos_validos = []
    faltantes: list[str] = []
    for documento in repositorio_expertos.listar_credenciales(sesion, perfil.id):
        if not documento.sha256 or len(documento.sha256) != 64:
            faltantes.append(
                f"PDF no disponible: {documento.nombre_documento or documento.tipo}"
            )
            continue
        try:
            contenido = leer_pdf_privado(documento.clave_almacenamiento)
            if len(contenido) > TAMANO_MAXIMO_PDF:
                raise FileNotFoundError
            hash_archivo = hashlib.sha256(contenido).hexdigest()
        except FileNotFoundError:
            faltantes.append(
                f"PDF no disponible: {documento.nombre_documento or documento.tipo}"
            )
            continue
        if hash_archivo != documento.sha256:
            faltantes.append(
                f"PDF modificado: {documento.nombre_documento or documento.tipo}"
            )
            continue
        documentos_validos.append(documento)

    tipos = {documento.tipo for documento in documentos_validos}
    if "identificacion" not in tipos:
        faltantes.append("PDF de identificación")
    if "titulo" not in tipos:
        faltantes.append("PDF de título o acta de grado")
    if perfil.requiere_tarjeta_profesional and "tarjeta_profesional" not in tipos:
        faltantes.append("PDF de tarjeta profesional")

    certificaciones_cargadas = {
        (documento.nombre_documento or "").strip().casefold()
        for documento in documentos_validos
        if documento.tipo == "certificacion"
    }
    for certificacion in perfil.certificaciones:
        if certificacion.strip().casefold() not in certificaciones_cargadas:
            faltantes.append(f"PDF de certificación: {certificacion}")

    return faltantes


def requisitos_expediente_faltantes(
    sesion: Session, usuario: Usuario, perfil: PerfilExperto
) -> list[str]:
    faltantes = documentos_requeridos_faltantes(sesion, perfil)
    if not usuario.nombres or not usuario.apellidos:
        faltantes.append("nombres y apellidos")
    if not perfil.fecha_nacimiento:
        faltantes.append("fecha de nacimiento")
    if not perfil.titulo_profesional:
        faltantes.append("título profesional")
    if not perfil.resumen_tecnico or len(perfil.resumen_tecnico.strip()) < 40:
        faltantes.append("resumen técnico")
    if not perfil.sectores:
        faltantes.append("sectores")
    if not perfil.especialidades:
        faltantes.append("especialidades")
    if perfil.anos_experiencia is None:
        faltantes.append("años de experiencia")
    if not perfil.nivel_academico:
        faltantes.append("nivel educativo")
    if not perfil.institucion_educativa:
        faltantes.append("institución educativa")
    if not perfil.programa_academico:
        faltantes.append("programa académico")
    if perfil.anio_graduacion is None:
        faltantes.append("año de graduación")
    return faltantes


def requisitos_envio_faltantes(sesion: Session, usuario: Usuario, perfil: PerfilExperto) -> list[str]:
    faltantes = requisitos_expediente_faltantes(sesion, usuario, perfil)
    if not perfil.telefono:
        faltantes.append("teléfono")
    if not perfil.tipo_documento or not perfil.numero_documento:
        faltantes.append("tipo y número de documento de identidad")
    if not perfil.foto_clave:
        faltantes.append("foto de perfil")
    else:
        try:
            almacenamiento.leer(perfil.foto_clave)
        except FileNotFoundError:
            faltantes.append("foto de perfil no disponible")
    return faltantes


def enviar_perfil_a_revision(sesion: Session, usuario: Usuario) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError
    if perfil.estado_verificacion not in {"borrador", "rechazado"}:
        raise ValueError("El perfil ya está enviado o fue aprobado.")

    faltantes = requisitos_envio_faltantes(sesion, usuario, perfil)
    if faltantes:
        raise ValueError("Completa los datos y documentos: " + "; ".join(faltantes))

    perfil.estado_verificacion = "pendiente"
    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_envio_perfil_a_revision",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil


def consultar_perfil_experto(sesion: Session, usuario: Usuario) -> PerfilExperto:
    perfil = repositorio_expertos.buscar_perfil_por_usuario(sesion, usuario)
    if perfil is None:
        raise PerfilExpertoNoEncontradoError

    sesion.add(
        EventoAuditoria(
            id=uuid4(),
            actor_id=usuario.id,
            tipo_evento="experto_consulto_su_perfil",
            tipo_recurso="perfil_experto",
            recurso_id=perfil.id,
        )
    )
    sesion.commit()
    return perfil
