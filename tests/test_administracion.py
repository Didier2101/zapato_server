import unittest
import hashlib
from datetime import date
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from unittest.mock import patch

from fastapi import HTTPException
from pypdf import PdfWriter
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.credencial import Credencial
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.servicios.administracion import (
    decidir_credencial_adicional,
    decidir_experto,
    listar_expertos_para_seguimiento,
    listar_expertos_pendientes,
    progreso_experto,
)


class PruebasRevisionAdministrativa(unittest.TestCase):
    def setUp(self) -> None:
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
        self.administrador = Usuario(
            id=uuid4(),
            correo="admin@example.com",
            hash_contrasena="hash",
            rol="administrador",
            activo=True,
        )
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
            resumen_tecnico="Experiencia técnica en inocuidad alimentaria.",
            sectores=["Alimentos"],
            especialidades=["HACCP"],
            certificaciones=["Auditor interno"],
            anos_experiencia=8,
            fecha_nacimiento=date(1990, 1, 1),
            nivel_academico="Profesional universitario",
            institucion_educativa="Universidad de prueba",
            programa_academico="Ingeniería de alimentos",
            anio_graduacion=2012,
            estado_verificacion="pendiente",
        )
        self.sesion.add_all([self.administrador, self.experto])
        self.sesion.commit()
        self.sesion.add(self.perfil)
        self.sesion.commit()
        self.sesion.add_all(
            [
                Credencial(
                    id=uuid4(),
                    experto_id=self.perfil.id,
                    tipo="identificacion",
                    clave_almacenamiento=self.guardar_pdf(),
                    sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
                    estado="pendiente",
                ),
                Credencial(
                    id=uuid4(),
                    experto_id=self.perfil.id,
                    tipo="titulo",
                    clave_almacenamiento=self.guardar_pdf(),
                    sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
                    estado="pendiente",
                ),
                Credencial(
                    id=uuid4(),
                    experto_id=self.perfil.id,
                    tipo="certificacion",
                    nombre_documento="Auditor interno",
                    clave_almacenamiento=self.guardar_pdf(),
                    sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
                    estado="pendiente",
                ),
            ]
        )
        self.sesion.commit()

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

    def guardar_pdf(self) -> str:
        clave = f"{uuid4().hex}.pdf"
        Path(self.almacen.name, clave).write_bytes(self.pdf_valido)
        return clave

    def test_lista_perfiles_pendientes_y_audita_su_consulta(self) -> None:
        pendientes = listar_expertos_pendientes(self.sesion, self.administrador)
        eventos = self.sesion.scalars(select(EventoAuditoria)).all()

        self.assertEqual(len(pendientes), 1)
        self.assertEqual(pendientes[0][1].correo, self.experto.correo)
        self.assertEqual(eventos[0].actor_id, self.administrador.id)
        self.assertEqual(eventos[0].recurso_id, self.perfil.id)

    def test_seguimiento_incluye_perfiles_y_muestra_hitos(self) -> None:
        perfil = self.perfil
        perfil.estado_verificacion = "borrador"
        self.experto.nombres = None
        self.sesion.commit()

        expertos = listar_expertos_para_seguimiento(
            self.sesion, self.administrador
        )
        progreso = progreso_experto(self.sesion, perfil, self.experto)
        eventos = self.sesion.scalars(select(EventoAuditoria)).all()

        self.assertEqual(len(expertos), 1)
        self.assertEqual(progreso["porcentaje"], 43)
        self.assertEqual(
            [paso["estado"] for paso in progreso["pasos"]],
            [
                "completado",
                "pendiente",
                "completado",
                "completado",
                "pendiente",
                "pendiente",
                "bloqueado",
            ],
        )
        self.assertEqual(eventos[0].recurso_id, perfil.id)

    def test_cursos_solo_se_habilitan_despues_de_aprobacion(self) -> None:
        progreso_borrador = progreso_experto(
            self.sesion, self.perfil, self.experto
        )
        self.perfil.estado_verificacion = "verificado"
        progreso_aprobado = progreso_experto(self.sesion, self.perfil, self.experto)

        self.assertEqual(progreso_borrador["pasos"][-1]["estado"], "bloqueado")
        self.assertEqual(progreso_aprobado["pasos"][-1]["estado"], "pendiente")

    def test_aprobar_verifica_perfil_activa_cuenta_y_registra_decision(self) -> None:
        perfil, usuario = decidir_experto(
            self.sesion,
            self.administrador,
            self.perfil.id,
            aprobado=True,
        )
        evento = self.sesion.scalar(select(EventoAuditoria))

        self.assertEqual(perfil.estado_verificacion, "verificado")
        self.assertTrue(usuario.activo)
        self.assertEqual(evento.tipo_evento, "administrador_aprobo_experto")
        credenciales = self.sesion.scalars(select(Credencial)).all()
        self.assertTrue(all(c.estado == "verificado" for c in credenciales))

    def test_aprobar_nueva_certificacion_mantiene_perfil_activo_y_actualiza_indice(self) -> None:
        self.perfil.estado_verificacion = "verificado"
        credencial = Credencial(
            id=uuid4(),
            experto_id=self.perfil.id,
            tipo="certificacion_adicional",
            nombre_documento="Auditor líder",
            institucion="Entidad certificadora",
            clave_almacenamiento=self.guardar_pdf(),
            sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
            estado="pendiente",
        )
        self.sesion.add(credencial)
        self.sesion.commit()

        resultado = decidir_credencial_adicional(
            self.sesion,
            self.administrador,
            self.perfil.id,
            credencial.id,
            aprobado=True,
        )

        indice = self.sesion.scalar(
            select(PerfilTecnicoIndexado).where(
                PerfilTecnicoIndexado.experto_id == self.perfil.id
            )
        )
        self.assertEqual(resultado.estado, "verificado")
        self.assertEqual(self.perfil.estado_verificacion, "verificado")
        self.assertIn("Auditor líder", self.perfil.certificaciones)
        self.assertIsNotNone(indice)
        self.assertIn("Auditor líder", indice.hoja_vida["certificaciones"])

    def test_rechazar_actualizacion_conserva_perfil_y_guarda_el_motivo(self) -> None:
        self.perfil.estado_verificacion = "verificado"
        credencial = Credencial(
            id=uuid4(),
            experto_id=self.perfil.id,
            tipo="estudio_adicional",
            nombre_documento="Diplomado en calidad",
            institucion="Universidad de prueba",
            nivel_academico="Diplomado",
            anio_graduacion=2025,
            clave_almacenamiento=self.guardar_pdf(),
            sha256=hashlib.sha256(self.pdf_valido).hexdigest(),
            estado="pendiente",
        )
        self.sesion.add(credencial)
        self.sesion.commit()
        motivo = "El documento no permite verificar la institución."

        resultado = decidir_credencial_adicional(
            self.sesion,
            self.administrador,
            self.perfil.id,
            credencial.id,
            aprobado=False,
            motivo=motivo,
        )

        self.assertEqual(resultado.estado, "rechazado")
        self.assertEqual(resultado.observacion_revision, motivo)
        self.assertEqual(self.perfil.estado_verificacion, "verificado")

    def test_rechazar_desactiva_cuenta_y_audita_motivo(self) -> None:
        motivo = "No cumple la experiencia requerida."
        perfil, usuario = decidir_experto(
            self.sesion,
            self.administrador,
            self.perfil.id,
            aprobado=False,
            motivo=motivo,
        )
        evento = self.sesion.scalar(select(EventoAuditoria))

        self.assertEqual(perfil.estado_verificacion, "rechazado")
        self.assertTrue(usuario.activo)
        self.assertEqual(evento.tipo_evento, "administrador_rechazo_experto")
        self.assertEqual(evento.detalles, motivo)

    def test_no_aprueba_si_un_documento_falta(self) -> None:
        credencial = self.sesion.scalar(select(Credencial))
        self.assertIsNotNone(credencial)
        Path(self.almacen.name, credencial.clave_almacenamiento).unlink()

        with self.assertRaises(HTTPException) as contexto:
            decidir_experto(
                self.sesion,
                self.administrador,
                self.perfil.id,
                aprobado=True,
            )

        self.assertEqual(contexto.exception.status_code, 409)
        self.assertEqual(self.perfil.estado_verificacion, "pendiente")
        self.assertTrue(self.experto.activo)

    def test_no_permite_decidir_un_perfil_ya_revisado(self) -> None:
        decidir_experto(
            self.sesion,
            self.administrador,
            self.perfil.id,
            aprobado=True,
        )

        with self.assertRaises(HTTPException) as contexto:
            decidir_experto(
                self.sesion,
                self.administrador,
                self.perfil.id,
                aprobado=False,
                motivo="Cambio de decisión no autorizado.",
            )

        self.assertEqual(contexto.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
