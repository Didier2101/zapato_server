import unittest
from unittest.mock import patch
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.api.v1.rutas.expertos import crear_cuenta_experto
from app.api.v1.rutas.autenticacion import confirmar_registro, reenviar_confirmacion
from app.esquemas.autenticacion import InicioSesionSolicitud
from app.esquemas.cuenta import ConfirmarCorreo
from app.esquemas.experto import (
    DatosPerfilExpertoSolicitud,
    RegistroCuentaExpertoSolicitud,
    TelefonoPerfilExpertoSolicitud,
)
from app.modelos.consentimiento import Consentimiento
from app.modelos.credencial import Credencial
from app.servicios.autenticacion import autenticar_usuario
from app.servicios.registro_experto import (
    CorreoYaRegistradoError,
    actualizar_telefono_experto,
    agregar_credencial_adicional,
    guardar_datos_perfil_experto,
    registrar_cuenta_experto,
)


class PruebasRegistroExperto(unittest.TestCase):
    def setUp(self) -> None:
        parche_correo = patch("app.servicios.verificacion_registro.enviar_correo")
        self.correo_simulado = parche_correo.start()
        self.addCleanup(parche_correo.stop)
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.solicitud = RegistroCuentaExpertoSolicitud(
            correo="experta@example.com",
            contrasena="ClaveSeguraDePrueba2026",
            acepta_tratamiento_datos=True,
        )

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()

    def test_crea_cuenta_activa_y_perfil_en_borrador(self) -> None:
        usuario, perfil = registrar_cuenta_experto(self.sesion, self.solicitud)

        self.assertEqual(usuario.rol, "experto")
        self.assertTrue(usuario.activo)
        self.assertFalse(usuario.correo_verificado)
        self.assertIsNone(usuario.nombres)
        self.assertNotEqual(usuario.hash_contrasena, self.solicitud.contrasena)
        self.assertTrue(usuario.hash_contrasena.startswith("scrypt$"))
        self.assertEqual(perfil.usuario_id, usuario.id)
        self.assertEqual(perfil.estado_verificacion, "borrador")
        self.assertEqual(perfil.sectores, [])
        consentimiento = self.sesion.scalar(
            select(Consentimiento).where(Consentimiento.usuario_id == usuario.id)
        )
        self.assertIsNotNone(consentimiento)
        self.assertEqual(consentimiento.tipo, "tratamiento_datos_personales")

    def test_registro_confirma_correo_antes_de_iniciar_sesion(self) -> None:
        resultado = crear_cuenta_experto(self.solicitud, self.sesion)
        self.assertIn("confirma", resultado["mensaje"])
        self.assertEqual(self.correo_simulado.call_count, 1)
        contenido = self.correo_simulado.call_args.args[2]
        token = contenido.split("/verificar-registro#", 1)[1].split()[0]
        with self.assertRaises(HTTPException) as error:
            autenticar_usuario(self.sesion, str(self.solicitud.correo), self.solicitud.contrasena)
        self.assertEqual(error.exception.status_code, 403)
        confirmar_registro(ConfirmarCorreo(token=token), self.sesion)
        usuario = autenticar_usuario(self.sesion, str(self.solicitud.correo), self.solicitud.contrasena)
        self.assertTrue(usuario.correo_verificado)
        with self.assertRaises(HTTPException):
            confirmar_registro(ConfirmarCorreo(token=token), self.sesion)

    def test_enlace_vencido_y_reenvio(self) -> None:
        usuario, _ = registrar_cuenta_experto(self.sesion, self.solicitud)
        token = self.correo_simulado.call_args.args[2].split("/verificar-registro#", 1)[1].split()[0]
        usuario.token_registro_vence = datetime.now(timezone.utc) - timedelta(minutes=1)
        self.sesion.commit()
        with self.assertRaises(HTTPException):
            confirmar_registro(ConfirmarCorreo(token=token), self.sesion)
        reenviar_confirmacion(InicioSesionSolicitud(correo=str(self.solicitud.correo), contrasena=self.solicitud.contrasena), self.sesion)
        nuevo = self.correo_simulado.call_args.args[2].split("/verificar-registro#", 1)[1].split()[0]
        self.assertNotEqual(token, nuevo)
        with self.assertRaises(HTTPException):
            confirmar_registro(ConfirmarCorreo(token=token), self.sesion)
        confirmar_registro(ConfirmarCorreo(token=nuevo), self.sesion)

    def test_fallo_correo_no_deja_cuenta_creada(self) -> None:
        self.correo_simulado.side_effect = HTTPException(status_code=503, detail="Error de correo")
        with self.assertRaises(HTTPException):
            registrar_cuenta_experto(self.sesion, self.solicitud)
        from app.modelos.usuario import Usuario
        self.assertIsNone(self.sesion.scalar(select(Usuario).where(Usuario.correo == str(self.solicitud.correo))))

    def test_reenvio_exige_contrasena_y_espera(self) -> None:
        registrar_cuenta_experto(self.sesion, self.solicitud)
        with self.assertRaises(HTTPException) as error:
            reenviar_confirmacion(InicioSesionSolicitud(correo=str(self.solicitud.correo), contrasena="incorrecta"), self.sesion)
        self.assertEqual(error.exception.status_code, 401)
        with self.assertRaises(HTTPException) as error:
            reenviar_confirmacion(InicioSesionSolicitud(correo=str(self.solicitud.correo), contrasena=self.solicitud.contrasena), self.sesion)
        self.assertEqual(error.exception.status_code, 429)
        self.assertEqual(self.correo_simulado.call_count, 1)

    def test_rechaza_correo_ya_registrado(self) -> None:
        registrar_cuenta_experto(self.sesion, self.solicitud)

        with self.assertRaises(CorreoYaRegistradoError):
            registrar_cuenta_experto(self.sesion, self.solicitud)

    def test_esquema_rechaza_registro_sin_consentimiento(self) -> None:
        datos = self.solicitud.model_dump()
        datos["acepta_tratamiento_datos"] = False

        with self.assertRaises(ValueError):
            RegistroCuentaExpertoSolicitud.model_validate(datos)

    def test_datos_perfil_exigen_mayoria_de_edad(self) -> None:
        datos = {
            "nombres": "Ana María",
            "apellidos": "García López",
            "fecha_nacimiento": "2009-01-01",
            "titulo_profesional": "Ingeniera de alimentos",
            "resumen_tecnico": (
                "Experiencia en sistemas de inocuidad y calidad en alimentos."
            ),
            "sectores": ["Alimentos"],
            "especialidades": ["HACCP"],
            "certificaciones": [],
            "anos_experiencia": 0,
            "requiere_tarjeta_profesional": False,
        }

        with self.assertRaisesRegex(ValueError, "al menos 18 años"):
            DatosPerfilExpertoSolicitud.model_validate(datos)

    def test_telefono_exige_formato_y_al_menos_siete_digitos(self) -> None:
        for telefono in ["123-45", "123456a", "123456789012345678901", "++()   "]:
            with self.subTest(telefono=telefono), self.assertRaises(ValueError):
                DatosPerfilExpertoSolicitud(telefono=telefono)
        self.assertEqual(
            DatosPerfilExpertoSolicitud(telefono=" +57 (300) 123-4567 ").telefono,
            "+57 (300) 123-4567",
        )

    def test_persiste_fases_personales_profesionales_y_educativas_por_separado(self) -> None:
        usuario, perfil = registrar_cuenta_experto(self.sesion, self.solicitud)

        guardar_datos_perfil_experto(
            self.sesion,
            usuario,
            DatosPerfilExpertoSolicitud(
                nombres="Ana María",
                apellidos="García López",
                telefono="+57 300 123 4567",
                fecha_nacimiento="1990-01-01",
            ),
        )
        self.assertEqual(usuario.nombres, "Ana María")
        self.assertEqual(perfil.telefono, "+57 300 123 4567")
        self.assertIsNone(perfil.titulo_profesional)

        guardar_datos_perfil_experto(
            self.sesion,
            usuario,
            DatosPerfilExpertoSolicitud(
                titulo_profesional="Ingeniera de alimentos",
                resumen_tecnico=(
                    "Experiencia profesional en calidad e inocuidad alimentaria."
                ),
                sectores=["Alimentos"],
                especialidades=["HACCP"],
                certificaciones=[],
                anos_experiencia=8,
                requiere_tarjeta_profesional=False,
            ),
        )
        self.assertEqual(perfil.titulo_profesional, "Ingeniera de alimentos")
        self.assertIsNone(perfil.nivel_academico)

        guardar_datos_perfil_experto(
            self.sesion,
            usuario,
            DatosPerfilExpertoSolicitud(
                nivel_academico="Profesional universitario",
                programa_academico="Ingeniería de alimentos",
                institucion_educativa="Universidad de prueba",
                anio_graduacion=2012,
            ),
        )
        self.assertEqual(perfil.institucion_educativa, "Universidad de prueba")
        self.assertEqual(perfil.anio_graduacion, 2012)

    def test_perfil_aprobado_actualiza_telefono_sin_perder_verificacion(self) -> None:
        usuario, perfil = registrar_cuenta_experto(self.sesion, self.solicitud)
        perfil.estado_verificacion = "verificado"
        self.sesion.commit()

        actualizado = actualizar_telefono_experto(
            self.sesion,
            usuario,
            TelefonoPerfilExpertoSolicitud(telefono="+57 300 123 4567"),
        )

        self.assertEqual(actualizado.telefono, "+57 300 123 4567")
        self.assertEqual(actualizado.estado_verificacion, "verificado")

    def test_perfil_aprobado_agrega_certificacion_pendiente_sin_reemplazar_anteriores(self) -> None:
        usuario, perfil = registrar_cuenta_experto(self.sesion, self.solicitud)
        perfil.estado_verificacion = "verificado"
        perfil.certificaciones = ["Certificación previa"]
        self.sesion.commit()

        credencial = agregar_credencial_adicional(
            self.sesion,
            usuario,
            tipo="certificacion_adicional",
            nombre_documento="Auditor interno",
            institucion="Entidad certificadora",
            clave_almacenamiento="documentos/nueva.pdf",
            sha256="a" * 64,
        )

        self.assertEqual(credencial.estado, "pendiente")
        self.assertEqual(credencial.institucion, "Entidad certificadora")
        self.assertEqual(perfil.estado_verificacion, "verificado")
        self.assertEqual(perfil.certificaciones, ["Certificación previa"])
        self.assertEqual(
            self.sesion.scalars(select(Credencial)).all(),
            [credencial],
        )

    def test_perfil_aprobado_agrega_estudio_con_metadatos_sin_reemplazar_formacion(self) -> None:
        usuario, perfil = registrar_cuenta_experto(self.sesion, self.solicitud)
        perfil.estado_verificacion = "verificado"
        perfil.programa_academico = "Carrera anterior"
        perfil.institucion_educativa = "Institución anterior"
        perfil.anio_graduacion = 2010
        self.sesion.commit()

        credencial = agregar_credencial_adicional(
            self.sesion,
            usuario,
            tipo="estudio_adicional",
            nombre_documento="Especialización en inocuidad",
            institucion="Universidad nueva",
            clave_almacenamiento="documentos/estudio.pdf",
            sha256="b" * 64,
            nivel_academico="Especialización",
            anio_graduacion=2025,
        )

        self.assertEqual(credencial.estado, "pendiente")
        self.assertEqual(credencial.nivel_academico, "Especialización")
        self.assertEqual(credencial.anio_graduacion, 2025)
        self.assertEqual(perfil.programa_academico, "Carrera anterior")
        self.assertEqual(perfil.estado_verificacion, "verificado")


if __name__ == "__main__":
    unittest.main()
