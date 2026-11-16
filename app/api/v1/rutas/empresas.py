from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencias import NOMBRE_COOKIE_SESION, exigir_empresa
from app.base_datos.conexion import obtener_sesion
from app.esquemas.autenticacion import UsuarioSesionRespuesta
from app.esquemas.empresas import (
    ActualizarNecesidadSolicitud,
    BorradorPerfilEmpresaSolicitud,
    CambiarEstadoNecesidadSolicitud,
    CoincidenciaEmpresaRespuesta,
    CrearNecesidadSolicitud,
    DatosPerfilEmpresaSolicitud,
    NecesidadRespuesta,
    PerfilEmpresaRespuesta,
    RegistroEmpresaSolicitud,
    SeleccionarCoincidenciaSolicitud,
    SeleccionCoincidenciaRespuesta,
)
from app.esquemas.valoraciones import (
    CrearValoracionSolicitud,
    ValoracionCreadaRespuesta,
)
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.coincidencia import Coincidencia
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import crear_token_sesion
from app.servicios.autenticacion import validar_configuracion_sesion
from app.servicios.matching import listar_coincidencias_elegibles
from app.servicios.empresas import (
    consultar_perfil_empresa,
    guardar_borrador_perfil_empresa,
    guardar_perfil_empresa,
    listar_necesidades_empresa,
    listar_coincidencias_empresa,
    obtener_necesidad_empresa,
    perfil_empresa_completo,
    publicar_necesidad,
    registrar_empresa,
    actualizar_necesidad_empresa,
    cambiar_estado_necesidad_empresa,
    cancelar_seleccion_coincidencia_empresa,
    buscar_expertos_necesidad_empresa,
    seleccionar_coincidencia_empresa,
)
from app.servicios.valoraciones import (
    crear_valoracion_empresa,
    marcar_trabajo_completado,
)

router = APIRouter(prefix="/empresas", tags=["empresas"])


@router.post(
    "/cuenta",
    response_model=UsuarioSesionRespuesta,
    status_code=status.HTTP_201_CREATED,
)
def crear_cuenta_empresa(
    solicitud: RegistroEmpresaSolicitud,
    respuesta: Response,
    sesion: Session = Depends(obtener_sesion),
) -> UsuarioSesionRespuesta:
    secreto = validar_configuracion_sesion()
    usuario = registrar_empresa(sesion, solicitud)
    token = crear_token_sesion(
        usuario.id, secreto, configuracion.duracion_sesion_segundos
    )
    respuesta.set_cookie(
        key=NOMBRE_COOKIE_SESION,
        value=token,
        max_age=configuracion.duracion_sesion_segundos,
        httponly=True,
        secure=configuracion.cookie_segura,
        samesite="lax",
        path="/",
    )
    return UsuarioSesionRespuesta(
        usuario_id=usuario.id,
        correo=usuario.correo,
        rol=usuario.rol,
    )


@router.get("/mi-perfil", response_model=PerfilEmpresaRespuesta)
def consultar_mi_perfil_empresa(
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilEmpresaRespuesta:
    perfil = consultar_perfil_empresa(sesion, usuario)
    return respuesta_perfil_empresa(perfil)


@router.put("/mi-perfil", response_model=PerfilEmpresaRespuesta)
def guardar_mi_perfil_empresa(
    solicitud: DatosPerfilEmpresaSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilEmpresaRespuesta:
    perfil = guardar_perfil_empresa(sesion, usuario, solicitud)
    return respuesta_perfil_empresa(perfil)


@router.put("/mi-perfil/borrador", response_model=PerfilEmpresaRespuesta)
def guardar_borrador_mi_perfil_empresa(
    solicitud: BorradorPerfilEmpresaSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> PerfilEmpresaRespuesta:
    perfil = guardar_borrador_perfil_empresa(sesion, usuario, solicitud)
    return respuesta_perfil_empresa(perfil)


@router.post(
    "/necesidades",
    response_model=NecesidadRespuesta,
    status_code=status.HTTP_201_CREATED,
)
def crear_necesidad_empresa(
    solicitud: CrearNecesidadSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = publicar_necesidad(sesion, usuario, solicitud)
    return respuesta_necesidad(sesion, necesidad)


@router.get("/necesidades", response_model=list[NecesidadRespuesta])
def consultar_necesidades_empresa(
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> list[NecesidadRespuesta]:
    return [
        respuesta_necesidad(sesion, necesidad)
        for necesidad in listar_necesidades_empresa(sesion, usuario)
    ]


@router.get(
    "/necesidades/{necesidad_id}",
    response_model=NecesidadRespuesta,
)
def consultar_detalle_necesidad_empresa(
    necesidad_id: UUID,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    return respuesta_necesidad(
        sesion, obtener_necesidad_empresa(sesion, usuario, necesidad_id)
    )


@router.put(
    "/necesidades/{necesidad_id}",
    response_model=NecesidadRespuesta,
)
def editar_necesidad_empresa(
    necesidad_id: UUID,
    solicitud: ActualizarNecesidadSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = actualizar_necesidad_empresa(
        sesion, usuario, necesidad_id, solicitud
    )
    return respuesta_necesidad(sesion, necesidad)


@router.put(
    "/necesidades/{necesidad_id}/estado",
    response_model=NecesidadRespuesta,
)
def cambiar_estado_publicacion_necesidad_empresa(
    necesidad_id: UUID,
    solicitud: CambiarEstadoNecesidadSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = cambiar_estado_necesidad_empresa(
        sesion, usuario, necesidad_id, solicitud
    )
    return respuesta_necesidad(sesion, necesidad)


@router.post(
    "/necesidades/{necesidad_id}/seleccion/cancelar",
    response_model=NecesidadRespuesta,
)
def cancelar_seleccion_empresa(
    necesidad_id: UUID,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = cancelar_seleccion_coincidencia_empresa(
        sesion, usuario, necesidad_id
    )
    return respuesta_necesidad(sesion, necesidad)


@router.get(
    "/necesidades/{necesidad_id}/coincidencias",
    response_model=list[CoincidenciaEmpresaRespuesta],
)
def consultar_coincidencias_empresa(
    necesidad_id: UUID,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> list[CoincidenciaEmpresaRespuesta]:
    return listar_coincidencias_empresa(sesion, usuario, necesidad_id)


@router.post(
    "/necesidades/{necesidad_id}/buscar-expertos",
    response_model=NecesidadRespuesta,
)
def buscar_expertos_para_necesidad_empresa(
    necesidad_id: UUID,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = buscar_expertos_necesidad_empresa(
        sesion, usuario, necesidad_id
    )
    return respuesta_necesidad(sesion, necesidad)


@router.post(
    "/necesidades/{necesidad_id}/seleccion",
    response_model=SeleccionCoincidenciaRespuesta,
)
def seleccionar_experto_para_necesidad(
    necesidad_id: UUID,
    solicitud: SeleccionarCoincidenciaSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> SeleccionCoincidenciaRespuesta:
    coincidencia = seleccionar_coincidencia_empresa(
        sesion, usuario, necesidad_id, solicitud
    )
    return SeleccionCoincidenciaRespuesta(
        coincidencia_id=coincidencia.id,
        estado=coincidencia.estado,
    )


@router.post(
    "/necesidades/{necesidad_id}/completar",
    response_model=NecesidadRespuesta,
)
def completar_trabajo_empresa(
    necesidad_id: UUID,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> NecesidadRespuesta:
    necesidad = marcar_trabajo_completado(sesion, usuario, necesidad_id)
    return respuesta_necesidad(sesion, necesidad)


@router.post(
    "/necesidades/{necesidad_id}/valoraciones",
    response_model=ValoracionCreadaRespuesta,
    status_code=status.HTTP_201_CREATED,
)
def valorar_experto_empresa(
    necesidad_id: UUID,
    solicitud: CrearValoracionSolicitud,
    usuario: Usuario = Depends(exigir_empresa),
    sesion: Session = Depends(obtener_sesion),
) -> ValoracionCreadaRespuesta:
    return crear_valoracion_empresa(
        sesion, usuario, necesidad_id, solicitud
    )


def respuesta_necesidad(
    sesion: Session, necesidad: Necesidad
) -> NecesidadRespuesta:
    cantidad_coincidencias = (
        len(listar_coincidencias_elegibles(sesion, necesidad))
        if necesidad.busqueda_expertos_en is not None
        else 0
    )
    if sesion.scalar(
        select(Coincidencia.id).where(
            Coincidencia.necesidad_id == necesidad.id,
            Coincidencia.estado == "empresa_selecciono",
        )
    ):
        cantidad_coincidencias = max(cantidad_coincidencias, 1)
    return NecesidadRespuesta(
        id=necesidad.id,
        titulo=necesidad.titulo,
        estado=necesidad.estado,
        modalidad=necesidad.modalidad,
        ciudad=necesidad.ciudad,
        fecha_inicio=necesidad.fecha_inicio,
        tipo_duracion=necesidad.tipo_duracion,
        cantidad_duracion=necesidad.cantidad_duracion,
        hora_inicio=necesidad.hora_inicio,
        hora_fin=necesidad.hora_fin,
        descripcion=necesidad.descripcion,
        requisitos_obligatorios=necesidad.requisitos_obligatorios or [],
        certificaciones_requeridas=necesidad.certificaciones_requeridas or [],
        experiencia_minima=necesidad.experiencia_minima,
        requiere_tarjeta_profesional=necesidad.requiere_tarjeta_profesional,
        presupuesto_minimo=necesidad.presupuesto_minimo,
        presupuesto_maximo=necesidad.presupuesto_maximo,
        busqueda_expertos_en=necesidad.busqueda_expertos_en,
        creado_en=necesidad.creado_en,
        cantidad_coincidencias=cantidad_coincidencias,
    )


def respuesta_perfil_empresa(
    perfil: PerfilEmpresa | None,
) -> PerfilEmpresaRespuesta:
    if perfil is None:
        return PerfilEmpresaRespuesta(perfil_id=None, perfil_completo=False)
    return PerfilEmpresaRespuesta(
        perfil_id=perfil.id,
        perfil_completo=perfil_empresa_completo(perfil),
        razon_social=perfil.razon_social,
        nit=perfil.nit,
        sector=perfil.sector,
        ciudad=perfil.ciudad,
        direccion=perfil.direccion,
        nombre_contacto=perfil.nombre_contacto,
        telefono_contacto=perfil.telefono_contacto,
    )
