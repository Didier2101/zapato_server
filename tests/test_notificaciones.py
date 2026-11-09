import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.api.v1.rutas.notificaciones import _consultar_contadores
from app.modelos.necesidad import Necesidad
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.solicitud_desactivacion import SolicitudDesactivacion
from app.modelos.usuario import Usuario
from app.servicios.notificaciones import (
    aprobacion_pendiente, contadores_administracion, marcar_aprobacion_vista,
    marcar_necesidad_vista,
)
from app.nucleo.seguridad import crear_token_sesion


class PruebasNotificaciones(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.admin = Usuario(id=uuid4(), correo="admin@example.com", hash_contrasena="hash", rol="administrador")
        self.otro_admin = Usuario(id=uuid4(), correo="admin2@example.com", hash_contrasena="hash", rol="administrador")
        self.empresa_usuario = Usuario(id=uuid4(), correo="empresa@example.com", hash_contrasena="hash", rol="empresa")
        self.experto = Usuario(id=uuid4(), correo="experto@example.com", hash_contrasena="hash", rol="experto")
        self.sesion.add_all([self.admin, self.otro_admin, self.empresa_usuario, self.experto])
        self.sesion.flush()
        self.empresa = PerfilEmpresa(id=uuid4(), usuario_id=self.empresa_usuario.id)
        self.perfil = PerfilExperto(id=uuid4(), usuario_id=self.experto.id, estado_verificacion="pendiente")
        self.sesion.add_all([self.empresa, self.perfil])
        self.sesion.flush()
        self.necesidad = Necesidad(
            id=uuid4(), empresa_id=self.empresa.id, titulo="Necesidad", descripcion="Descripción",
            modalidad="virtual", estado="publicada",
        )
        self.solicitud = SolicitudDesactivacion(usuario_id=self.experto.id, estado="pendiente")
        self.sesion.add_all([self.necesidad, self.solicitud])
        self.sesion.commit()

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, _registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()

    def test_contadores_lectura_individual_y_resolucion(self) -> None:
        self.assertEqual(contadores_administracion(self.sesion, self.admin.id), {
            "necesidades": 1, "revisiones": 1, "solicitudes_cuenta": 1,
        })
        marcar_necesidad_vista(self.sesion, self.admin.id, self.necesidad.id)
        marcar_necesidad_vista(self.sesion, self.admin.id, self.necesidad.id)
        self.assertEqual(contadores_administracion(self.sesion, self.admin.id)["necesidades"], 0)
        self.assertEqual(contadores_administracion(self.sesion, self.otro_admin.id)["necesidades"], 1)
        self.perfil.estado_verificacion = "verificado"
        self.solicitud.estado = "aprobada"
        self.necesidad.estado = "desactivada"
        self.sesion.commit()
        self.assertEqual(contadores_administracion(self.sesion, self.otro_admin.id), {
            "necesidades": 0, "revisiones": 0, "solicitudes_cuenta": 0,
        })

    def test_no_marca_necesidades_inexistentes_o_desactivadas(self) -> None:
        self.necesidad.estado = "desactivada"
        self.sesion.commit()
        for necesidad_id in (self.necesidad.id, uuid4()):
            with self.subTest(necesidad_id=necesidad_id), self.assertRaises(HTTPException) as error:
                marcar_necesidad_vista(self.sesion, self.admin.id, necesidad_id)
            self.assertEqual(error.exception.status_code, 404)

    def test_conexion_deja_de_enviar_al_revocar_sesion_o_desactivar_admin(self) -> None:
        secreto = "secreto-de-notificaciones-para-pruebas"
        token = crear_token_sesion(self.admin.id, secreto, 3600, self.admin.version_sesion)
        with patch("app.api.v1.rutas.notificaciones.FabricaSesiones") as fabrica:
            fabrica.return_value.__enter__.return_value = self.sesion
            self.assertIsNotNone(_consultar_contadores(token, self.admin.id, secreto))
            self.admin.version_sesion += 1
            self.sesion.flush()
            self.assertIsNone(_consultar_contadores(token, self.admin.id, secreto))
            token_nuevo = crear_token_sesion(self.admin.id, secreto, 3600, self.admin.version_sesion)
            self.admin.activo = False
            self.sesion.flush()
            self.assertIsNone(_consultar_contadores(token_nuevo, self.admin.id, secreto))

    def test_aviso_aprobacion_persistente_y_privado(self) -> None:
        self.assertIsNone(aprobacion_pendiente(self.sesion, self.experto.id))
        aprobacion = EventoAuditoria(
            id=uuid4(), actor_id=self.admin.id, tipo_evento="administrador_aprobo_experto",
            tipo_recurso="perfil_experto", recurso_id=self.perfil.id,
        )
        self.sesion.add(aprobacion)
        self.perfil.estado_verificacion = "verificado"
        self.sesion.commit()
        self.assertEqual(aprobacion_pendiente(self.sesion, self.experto.id), aprobacion.id)
        self.assertIsNone(aprobacion_pendiente(self.sesion, self.otro_admin.id))
        with self.assertRaises(HTTPException) as error:
            marcar_aprobacion_vista(self.sesion, self.otro_admin.id, aprobacion.id)
        self.assertEqual(error.exception.status_code, 404)
        marcar_aprobacion_vista(self.sesion, self.experto.id, aprobacion.id)
        marcar_aprobacion_vista(self.sesion, self.experto.id, aprobacion.id)
        self.assertIsNone(aprobacion_pendiente(self.sesion, self.experto.id))

    def test_solo_avisa_la_aprobacion_mas_reciente(self) -> None:
        ahora = datetime.now(timezone.utc)
        vieja = EventoAuditoria(
            id=uuid4(), actor_id=self.admin.id, tipo_evento="administrador_aprobo_experto",
            tipo_recurso="perfil_experto", recurso_id=self.perfil.id,
            creado_en=ahora - timedelta(days=1),
        )
        nueva = EventoAuditoria(
            id=uuid4(), actor_id=self.admin.id, tipo_evento="administrador_aprobo_experto",
            tipo_recurso="perfil_experto", recurso_id=self.perfil.id, creado_en=ahora,
        )
        self.perfil.estado_verificacion = "verificado"
        self.sesion.add_all([vieja, nueva])
        self.sesion.commit()
        self.assertEqual(aprobacion_pendiente(self.sesion, self.experto.id), nueva.id)
        marcar_aprobacion_vista(self.sesion, self.experto.id, nueva.id)
        self.assertIsNone(aprobacion_pendiente(self.sesion, self.experto.id))
        self.perfil.estado_verificacion = "pendiente"
        self.sesion.commit()
        self.assertIsNone(aprobacion_pendiente(self.sesion, self.experto.id))
