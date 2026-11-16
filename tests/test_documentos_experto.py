import asyncio
import hashlib
import unittest
from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from unittest.mock import patch

from pypdf import PdfWriter
from fastapi import HTTPException
from starlette.datastructures import Headers, UploadFile
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.esquemas.experto import (
    DatosPerfilExpertoSolicitud,
    RegistroCuentaExpertoSolicitud,
    TelefonoPerfilExpertoSolicitud,
)
from app.modelos.credencial import Credencial
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.servicios.documentos import PDFInvalidoError, validar_pdf
from app.servicios.registro_experto import (
    enviar_perfil_a_revision,
    guardar_datos_perfil_experto,
    registrar_cuenta_experto,
)
from app.api.v1.rutas.expertos import (
    actualizar_telefono_mi_perfil,
    agregar_actualizacion_perfil,
    descargar_documento_propio,
    subir_documento_experto,
)
from app.servicios import almacenamiento


class PruebasDocumentosExperto(unittest.TestCase):
    def setUp(self) -> None:
        parche_correo = patch("app.servicios.verificacion_registro.enviar_correo")
        parche_correo.start()
        self.addCleanup(parche_correo.stop)
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.almacen = TemporaryDirectory()
        self.parche_almacen = patch.object(
            configuracion, "directorio_documentos_privados", Path(self.almacen.name)
        )
        self.parche_almacen.start()
        escritor = PdfWriter()
        escritor.add_blank_page(width=72, height=72)
        archivo_pdf = BytesIO()
        escritor.write(archivo_pdf)
        self.pdf_valido = archivo_pdf.getvalue()

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()
        self.parche_almacen.stop()
        self.almacen.cleanup()

    def agregar_credencial(
        self,
        perfil_id: object,
        tipo: str,
        nombre: str | None = None,
    ) -> None:
        clave = f"{uuid4().hex}.pdf"
        Path(self.almacen.name, clave).write_bytes(self.pdf_valido)
        self.sesion.add(
            Credencial(
                id=uuid4(),
                experto_id=perfil_id,
                tipo=tipo,
                nombre_documento=nombre,
                clave_almacenamiento=clave,
                sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
                estado="pendiente",
            )
        )

    def test_registro_inicial_crea_borrador_y_bloquea_envio_incompleto(self) -> None:
        solicitud = RegistroCuentaExpertoSolicitud(
            correo="nuevo@example.com",
            contrasena="ClaveSeguraDePrueba2026",
            acepta_tratamiento_datos=True,
        )
        usuario, perfil = registrar_cuenta_experto(self.sesion, solicitud)

        self.assertTrue(usuario.activo)
        self.assertEqual(perfil.estado_verificacion, "borrador")

    def test_identificacion_se_guarda_una_sola_vez(self) -> None:
        usuario, perfil = registrar_cuenta_experto(
            self.sesion,
            RegistroCuentaExpertoSolicitud(
                correo="identidad@example.com",
                contrasena="ClaveSeguraDePrueba2026",
                acepta_tratamiento_datos=True,
            ),
        )
        with self.assertRaisesRegex(ValueError, "tipo y el número"):
            guardar_datos_perfil_experto(
                self.sesion, usuario, DatosPerfilExpertoSolicitud(tipo_documento="CC")
            )
        guardar_datos_perfil_experto(
            self.sesion, usuario,
            DatosPerfilExpertoSolicitud(tipo_documento="CC", numero_documento="12345678"),
        )
        with self.assertRaisesRegex(ValueError, "no se puede modificar"):
            guardar_datos_perfil_experto(
                self.sesion, usuario,
                DatosPerfilExpertoSolicitud(tipo_documento="CC", numero_documento="87654321"),
            )
        self.assertEqual(perfil.numero_documento, "12345678")
        with self.assertRaisesRegex(ValueError, "PDF de identificación"):
            enviar_perfil_a_revision(self.sesion, usuario)
        self.assertEqual(perfil.estado_verificacion, "borrador")

    def test_no_envia_sin_soportes_de_certificaciones_declaradas(self) -> None:
        usuario = Usuario(
            id=uuid4(),
            correo="experta@example.com",
            hash_contrasena="hash",
            rol="experto",
            activo=True,
            nombres="Ana María",
            apellidos="García López",
        )
        perfil = PerfilExperto(
            id=uuid4(),
            usuario_id=usuario.id,
            titulo_profesional="Ingeniera de alimentos",
            resumen_tecnico="Experiencia comprobada en inocuidad alimentaria.",
            sectores=["Alimentos"],
            especialidades=["HACCP"],
            certificaciones=["Auditor ISO 22000"],
            anos_experiencia=8,
            fecha_nacimiento=date(1990, 1, 1),
            nivel_academico="Profesional universitario",
            institucion_educativa="Universidad de prueba",
            programa_academico="Ingeniería de alimentos",
            anio_graduacion=2012,
            estado_verificacion="borrador",
        )
        self.sesion.add(usuario)
        self.sesion.commit()
        self.sesion.add(perfil)
        self.sesion.commit()
        self.agregar_credencial(perfil.id, "identificacion")
        self.agregar_credencial(perfil.id, "titulo")
        self.sesion.commit()

        with self.assertRaisesRegex(ValueError, "Auditor ISO 22000"):
            enviar_perfil_a_revision(self.sesion, usuario)

    def test_envia_perfil_solo_con_datos_y_soportes_completos(self) -> None:
        usuario = Usuario(
            id=uuid4(),
            correo="completa@example.com",
            hash_contrasena="hash",
            rol="experto",
            activo=True,
            nombres="Ana María",
            apellidos="García López",
        )
        perfil = PerfilExperto(
            id=uuid4(),
            usuario_id=usuario.id,
            titulo_profesional="Ingeniera de alimentos",
            resumen_tecnico="Experiencia comprobada en inocuidad alimentaria.",
            sectores=["Alimentos"],
            especialidades=["HACCP"],
            certificaciones=["Auditor ISO 22000"],
            anos_experiencia=8,
            fecha_nacimiento=date(1990, 1, 1),
            nivel_academico="Profesional universitario",
            institucion_educativa="Universidad de prueba",
            programa_academico="Ingeniería de alimentos",
            anio_graduacion=2012,
            estado_verificacion="borrador",
        )
        self.sesion.add(usuario)
        self.sesion.commit()
        self.sesion.add(perfil)
        self.sesion.commit()
        self.agregar_credencial(perfil.id, "identificacion")
        self.agregar_credencial(perfil.id, "titulo")
        self.agregar_credencial(
            perfil.id, "certificacion", "Auditor ISO 22000"
        )
        self.sesion.commit()

        with self.assertRaisesRegex(ValueError, "foto de perfil"):
            enviar_perfil_a_revision(self.sesion, usuario)
        perfil.foto_clave = f"fotos/{uuid4().hex}.jpg"
        perfil.tipo_documento = "CC"
        perfil.numero_documento = "12345678"
        self.sesion.commit()
        with patch.object(almacenamiento, "leer", return_value=b"foto"):
            with self.assertRaisesRegex(ValueError, "teléfono"):
                enviar_perfil_a_revision(self.sesion, usuario)
            perfil.telefono = "+57 300 123 4567"
            self.sesion.commit()
            enviado = enviar_perfil_a_revision(self.sesion, usuario)

        self.assertEqual(enviado.estado_verificacion, "pendiente")

    def test_rechaza_archivos_que_no_son_pdf_reales(self) -> None:
        escritor = PdfWriter()
        escritor.add_blank_page(width=72, height=72)
        archivo_pdf = BytesIO()
        escritor.write(archivo_pdf)
        contenido_pdf = archivo_pdf.getvalue()
        sha256 = validar_pdf("titulo.pdf", "application/pdf", contenido_pdf)
        self.assertEqual(len(sha256), 64)

        for nombre, tipo, contenido in (
            ("titulo.png", "application/pdf", contenido_pdf),
            ("titulo.pdf", "image/png", contenido_pdf),
            ("titulo.pdf", "application/pdf", b"texto no pdf"),
            ("titulo.pdf", "application/pdf", b"%PDF-1.7\nsin eof"),
        ):
            with self.subTest(nombre=nombre, tipo=tipo):
                with self.assertRaises(PDFInvalidoError):
                    validar_pdf(nombre, tipo, contenido)

    def test_perfil_de_borrador_no_figura_en_cola_de_aprobacion(self) -> None:
        usuario, perfil = registrar_cuenta_experto(
            self.sesion,
            RegistroCuentaExpertoSolicitud(
                correo="borrador@example.com",
                contrasena="ClaveSeguraDePrueba2026",
                acepta_tratamiento_datos=True,
            ),
        )
        pendientes = self.sesion.scalars(
            select(PerfilExperto).where(
                PerfilExperto.estado_verificacion == "pendiente"
            )
        ).all()

        self.assertEqual(perfil.estado_verificacion, "borrador")
        self.assertEqual(usuario.rol, "experto")
        self.assertEqual(pendientes, [])

    def test_subida_persiste_pdf_fuera_de_public_y_restringe_descarga_al_dueno(self) -> None:
        usuario, perfil = registrar_cuenta_experto(
            self.sesion,
            RegistroCuentaExpertoSolicitud(
                correo="subida@example.com",
                contrasena="ClaveSeguraDePrueba2026",
                acepta_tratamiento_datos=True,
            ),
        )
        contenido = self.pdf_valido

        objetos: dict[str, bytes] = {}
        def guardar(clave: str, datos: bytes, tipo: str) -> None:
            objetos[clave] = datos

        with patch.object(almacenamiento, "guardar", side_effect=guardar):
            with patch.object(almacenamiento, "leer", side_effect=lambda clave: objetos[clave]):
                respuesta = asyncio.run(
                    subir_documento_experto(
                        tipo="identificacion",
                        archivo=UploadFile(
                            file=BytesIO(contenido),
                            filename="cedula.pdf",
                            headers=Headers({"content-type": "application/pdf"}),
                        ),
                        nombre_documento=None,
                        usuario=usuario,
                        sesion=self.sesion,
                    )
                )
                credencial = self.sesion.get(Credencial, respuesta.id)
                self.assertIsNotNone(credencial)
                self.assertEqual(credencial.experto_id, perfil.id)
                self.assertEqual(credencial.estado, "pendiente")
                self.assertEqual(objetos[credencial.clave_almacenamiento], contenido)
                descarga = descargar_documento_propio(
                    respuesta.id, usuario, self.sesion
                )
                self.assertEqual(descarga.body, contenido)

                otro_usuario = Usuario(
                    id=uuid4(),
                    correo="otro@example.com",
                    hash_contrasena="hash",
                    rol="experto",
                    activo=True,
                )
                self.sesion.add(otro_usuario)
                self.sesion.commit()
                with self.assertRaises(HTTPException) as contexto:
                    descargar_documento_propio(
                        respuesta.id, otro_usuario, self.sesion
                    )
                self.assertEqual(contexto.exception.status_code, 404)

    def test_perfil_aprobado_actualiza_telefono_y_envia_credencial_adicional(self) -> None:
        usuario, perfil = registrar_cuenta_experto(
            self.sesion,
            RegistroCuentaExpertoSolicitud(
                correo="actualizacion@example.com",
                contrasena="ClaveSeguraDePrueba2026",
                acepta_tratamiento_datos=True,
            ),
        )
        perfil.estado_verificacion = "verificado"
        perfil.certificaciones = ["Certificación previa"]
        self.sesion.commit()
        objetos: dict[str, bytes] = {}

        with patch.object(
            almacenamiento,
            "guardar",
            side_effect=lambda clave, datos, tipo: objetos.__setitem__(clave, datos),
        ):
            respuesta_telefono = actualizar_telefono_mi_perfil(
                TelefonoPerfilExpertoSolicitud(telefono="+57 300 123 4567"),
                usuario,
                self.sesion,
            )
            respuesta_credencial = asyncio.run(
                agregar_actualizacion_perfil(
                    tipo="certificacion_adicional",
                    archivo=UploadFile(
                        file=BytesIO(self.pdf_valido),
                        filename="certificacion.pdf",
                        headers=Headers({"content-type": "application/pdf"}),
                    ),
                    nombre_documento="Auditor líder",
                    institucion="Entidad certificadora",
                    nivel_academico=None,
                    anio_graduacion=None,
                    emitida_el=None,
                    vence_el=None,
                    usuario=usuario,
                    sesion=self.sesion,
                )
            )

        credencial = self.sesion.get(Credencial, respuesta_credencial.id)
        self.assertEqual(respuesta_telefono.estado_verificacion, "verificado")
        self.assertEqual(respuesta_telefono.telefono, "+57 300 123 4567")
        self.assertEqual(perfil.estado_verificacion, "verificado")
        self.assertEqual(perfil.certificaciones, ["Certificación previa"])
        self.assertEqual(credencial.estado, "pendiente")
        self.assertEqual(credencial.tipo, "certificacion_adicional")
        self.assertEqual(credencial.nombre_documento, "Auditor líder")
        self.assertIn(credencial.clave_almacenamiento, objetos)


if __name__ == "__main__":
    unittest.main()
