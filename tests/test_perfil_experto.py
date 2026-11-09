import unittest
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.api.dependencias import exigir_experto
from app.api.v1.rutas.expertos import consultar_mi_perfil
from app.base_datos.base import BaseDatos
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.servicios.registro_experto import (
    PerfilExpertoNoEncontradoError,
    consultar_perfil_experto,
)


class PruebasPerfilExperto(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.experto = Usuario(
            id=uuid4(),
            correo="experto@example.com",
            hash_contrasena="hash",
            rol="experto",
            activo=True,
            nombres="Ana María",
            apellidos="García López",
        )
        self.perfil = PerfilExperto(
            id=uuid4(),
            usuario_id=self.experto.id,
            titulo_profesional="Ingeniera de alimentos",
            resumen_tecnico="Especialista en inocuidad y calidad alimentaria.",
            sectores=["Alimentos"],
            especialidades=["HACCP"],
            certificaciones=["Auditor interno ISO 22000"],
            anos_experiencia=8,
            fecha_nacimiento=None,
            estado_verificacion="verificado",
        )
        self.sesion.add(self.experto)
        self.sesion.commit()
        self.sesion.add(self.perfil)
        self.sesion.commit()

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()

    def test_consulta_su_perfil_privado_y_audita(self) -> None:
        respuesta = consultar_mi_perfil(self.experto, self.sesion)
        eventos = self.sesion.scalars(select(EventoAuditoria)).all()

        self.assertEqual(respuesta.perfil_id, self.perfil.id)
        self.assertEqual(respuesta.correo, self.experto.correo)
        self.assertEqual(respuesta.nombres, self.experto.nombres)
        self.assertEqual(respuesta.apellidos, self.experto.apellidos)
        self.assertEqual(respuesta.estado_verificacion, "verificado")
        self.assertEqual(respuesta.fecha_nacimiento, None)
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0].actor_id, self.experto.id)
        self.assertEqual(eventos[0].recurso_id, self.perfil.id)
        self.assertEqual(eventos[0].tipo_evento, "experto_consulto_su_perfil")

    def test_rechaza_acceso_de_otro_rol(self) -> None:
        administrador = Usuario(
            id=uuid4(),
            correo="admin@example.com",
            hash_contrasena="hash",
            rol="administrador",
            activo=True,
        )

        with self.assertRaises(HTTPException) as contexto:
            exigir_experto(administrador)

        self.assertEqual(contexto.exception.status_code, 403)

    def test_informa_cuando_no_existe_el_perfil(self) -> None:
        usuario_sin_perfil = Usuario(
            id=uuid4(),
            correo="sinperfil@example.com",
            hash_contrasena="hash",
            rol="experto",
            activo=True,
        )
        self.sesion.add(usuario_sin_perfil)
        self.sesion.commit()

        with self.assertRaises(PerfilExpertoNoEncontradoError):
            consultar_perfil_experto(self.sesion, usuario_sin_perfil)

    def test_sesion_devuelve_el_nombre_completo_del_experto(self) -> None:
        from app.api.v1.rutas.autenticacion import consultar_sesion

        respuesta = consultar_sesion(self.experto, self.sesion)

        self.assertEqual(respuesta.nombre_completo, "Ana María García López")

if __name__ == "__main__":
    unittest.main()
