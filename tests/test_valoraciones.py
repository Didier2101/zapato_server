import unittest
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.esquemas.valoraciones import (
    CrearValoracionSolicitud,
    DecisionDisputaSolicitud,
    DecisionComentarioSolicitud,
    ReporteTrabajoSolicitud,
)
from app.modelos.coincidencia import Coincidencia
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.servicios.valoraciones import (
    crear_valoracion_empresa,
    decidir_comentario,
    decidir_disputa_completado,
    listar_trabajos_completados_experto,
    marcar_trabajo_completado,
    obtener_resumen_calificaciones,
    reportar_trabajo_no_completado,
)


class PruebasValoracionesExperto(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.usuario_empresa = self._usuario("empresa", "empresa@example.com")
        self.sesion.add(self.usuario_empresa)
        self.sesion.commit()
        self.empresa = PerfilEmpresa(
            id=uuid4(),
            usuario_id=self.usuario_empresa.id,
            razon_social="Empresa de prueba",
        )
        self.usuario_experto = self._usuario("experto", "experto@example.com")
        self.sesion.add(self.usuario_experto)
        self.sesion.commit()
        self.experto = PerfilExperto(
            id=uuid4(),
            usuario_id=self.usuario_experto.id,
            estado_verificacion="verificado",
        )
        self.sesion.add_all([self.empresa, self.experto])
        self.sesion.commit()
        self.necesidad = Necesidad(
            id=uuid4(),
            empresa_id=self.empresa.id,
            titulo="Consultoría técnica",
            descripcion="Se requiere apoyo de un experto para una consultoría.",
            modalidad="presencial",
            estado="publicada",
        )
        self.sesion.add(self.necesidad)
        self.sesion.commit()
        self.coincidencia = self._coincidencia(self.necesidad, self.experto)
        self.sesion.add(self.coincidencia)
        self.sesion.commit()
        self.administrador = self._usuario("administrador", "admin@example.com")
        self.sesion.add(self.administrador)
        self.sesion.commit()

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def _usuario(self, rol: str, correo: str) -> Usuario:
        return Usuario(
            id=uuid4(),
            correo=correo,
            hash_contrasena="hash",
            rol=rol,
            activo=True,
        )

    def _coincidencia(
        self,
        necesidad: Necesidad,
        experto: PerfilExperto,
        estado: str = "empresa_selecciono",
    ) -> Coincidencia:
        return Coincidencia(
            id=uuid4(),
            necesidad_id=necesidad.id,
            experto_id=experto.id,
            porcentaje=Decimal("90.00"),
            justificacion=[],
            estado=estado,
        )

    def _solicitud(
        self,
        coincidencia: Coincidencia,
        *,
        calidad: int = 5,
        comentario: str | None = "  Excelente trabajo.  ",
        recontrataria: bool = True,
    ) -> CrearValoracionSolicitud:
        return CrearValoracionSolicitud(
            coincidencia_id=coincidencia.id,
            calidad_trabajo=calidad,
            cumplimiento=4,
            comunicacion=5,
            profesionalismo=4,
            volveria_a_contratar=recontrataria,
            comentario=comentario,
        )

    def _esperar_plazo_calificacion(self) -> None:
        self.coincidencia.completado_en = datetime.now(UTC) - timedelta(
            days=7, seconds=1
        )
        self.sesion.commit()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()

    def test_solo_admite_calificacion_despues_de_completar_y_una_vez(self) -> None:
        with self.assertRaises(HTTPException) as error:
            crear_valoracion_empresa(
                self.sesion,
                self.usuario_empresa,
                self.necesidad.id,
                self._solicitud(self.coincidencia),
            )
        self.assertEqual(error.exception.status_code, 409)

        marcar_trabajo_completado(
            self.sesion, self.usuario_empresa, self.necesidad.id
        )
        with self.assertRaises(HTTPException) as error:
            crear_valoracion_empresa(
                self.sesion,
                self.usuario_empresa,
                self.necesidad.id,
                self._solicitud(self.coincidencia),
            )
        self.assertEqual(error.exception.status_code, 409)
        self._esperar_plazo_calificacion()
        valoracion = crear_valoracion_empresa(
            self.sesion,
            self.usuario_empresa,
            self.necesidad.id,
            self._solicitud(self.coincidencia),
        )
        self.assertEqual(valoracion.comentario_estado, "pendiente")

        with self.assertRaises(HTTPException) as error:
            crear_valoracion_empresa(
                self.sesion,
                self.usuario_empresa,
                self.necesidad.id,
                self._solicitud(self.coincidencia),
            )
        self.assertEqual(error.exception.status_code, 409)

    def test_no_permite_completar_sin_experto_seleccionado(self) -> None:
        self.coincidencia.estado = "pendiente_revision"
        self.sesion.commit()

        with self.assertRaises(HTTPException) as error:
            marcar_trabajo_completado(
                self.sesion, self.usuario_empresa, self.necesidad.id
            )
        self.assertEqual(error.exception.status_code, 409)

    def test_calcula_promedio_y_solo_publica_comentarios_aprobados(self) -> None:
        marcar_trabajo_completado(
            self.sesion, self.usuario_empresa, self.necesidad.id
        )
        self._esperar_plazo_calificacion()
        valoracion = crear_valoracion_empresa(
            self.sesion,
            self.usuario_empresa,
            self.necesidad.id,
            self._solicitud(self.coincidencia),
        )
        resumen = obtener_resumen_calificaciones(self.sesion, self.experto.id)
        self.assertEqual(resumen.cantidad, 1)
        self.assertEqual(resumen.promedio, 4.5)
        self.assertEqual(resumen.porcentaje_recontratacion, 100.0)
        self.assertEqual(resumen.resenas, [])

        decidir_comentario(
            self.sesion,
            self.administrador,
            valoracion.id,
            DecisionComentarioSolicitud(aprobado=True),
        )
        resumen = obtener_resumen_calificaciones(self.sesion, self.experto.id)
        self.assertEqual(len(resumen.resenas), 1)
        self.assertEqual(resumen.resenas[0].comentario, "Excelente trabajo.")

    def test_no_permite_a_otra_empresa_completar_necesidad(self) -> None:
        otra_empresa = self._usuario("empresa", "otra@example.com")
        self.sesion.add(otra_empresa)
        self.sesion.commit()

        with self.assertRaises(HTTPException) as error:
            marcar_trabajo_completado(
                self.sesion, otra_empresa, self.necesidad.id
            )
        self.assertEqual(error.exception.status_code, 404)

    def test_disputa_bloquea_calificacion_hasta_resolucion_administrativa(self) -> None:
        marcar_trabajo_completado(
            self.sesion, self.usuario_empresa, self.necesidad.id
        )
        trabajo = listar_trabajos_completados_experto(
            self.sesion, self.experto.id
        )[0][0]
        reportar_trabajo_no_completado(
            self.sesion,
            self.usuario_experto,
            trabajo.id,
            ReporteTrabajoSolicitud(motivo="El servicio todavía no ha terminado."),
        )

        with self.assertRaises(HTTPException) as error:
            crear_valoracion_empresa(
                self.sesion,
                self.usuario_empresa,
                self.necesidad.id,
                self._solicitud(self.coincidencia),
            )
        self.assertEqual(error.exception.status_code, 409)

        resuelta = decidir_disputa_completado(
            self.sesion,
            self.administrador,
            trabajo.id,
            DecisionDisputaSolicitud(trabajo_completado=False),
        )
        self.assertEqual(resuelta.estado_disputa, "aceptada")
        self.assertIsNone(resuelta.completado_en)

        marcar_trabajo_completado(
            self.sesion, self.usuario_empresa, self.necesidad.id
        )
        self._esperar_plazo_calificacion()
        valoracion = crear_valoracion_empresa(
            self.sesion,
            self.usuario_empresa,
            self.necesidad.id,
            self._solicitud(self.coincidencia),
        )
        self.assertEqual(valoracion.comentario_estado, "pendiente")

    def test_experto_no_puede_reportar_despues_de_siete_dias(self) -> None:
        marcar_trabajo_completado(
            self.sesion, self.usuario_empresa, self.necesidad.id
        )
        self._esperar_plazo_calificacion()
        with self.assertRaises(HTTPException) as error:
            reportar_trabajo_no_completado(
                self.sesion,
                self.usuario_experto,
                self.coincidencia.id,
                ReporteTrabajoSolicitud(motivo="El servicio todavía no ha terminado."),
            )
        self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
