import unittest
from uuid import UUID

from sqlalchemy import Uuid

from app.base_datos.base import BaseDatos
from app.main import aplicacion
from app.modelos import (
    Acuerdo,
    Coincidencia,
    CorreoPendiente,
    Credencial,
    Curso,
    EventoAuditoria,
    Necesidad,
    PerfilEmpresa,
    PerfilExperto,
    PerfilTecnicoIndexado,
    ProgresoCurso,
    Usuario,
    ValoracionExperto,
)


class PruebasIdentificadores(unittest.TestCase):
    def test_todos_los_modelos_tienen_claves_primarias_uuid(self) -> None:
        modelos = (
            Acuerdo,
            Coincidencia,
            CorreoPendiente,
            Credencial,
            Curso,
            EventoAuditoria,
            Necesidad,
            PerfilEmpresa,
            PerfilExperto,
            PerfilTecnicoIndexado,
            ProgresoCurso,
            Usuario,
            ValoracionExperto,
        )

        for modelo in modelos:
            with self.subTest(modelo=modelo.__name__):
                columna_id = modelo.__table__.c.id
                self.assertIsInstance(columna_id.type, Uuid)
                self.assertTrue(columna_id.type.as_uuid)
                self.assertIsInstance(columna_id.default.arg(None), UUID)

    def test_base_registra_las_diecisiete_tablas_del_mvp(self) -> None:
        self.assertEqual(len(BaseDatos.metadata.tables), 17)

    def test_api_expone_rutas_de_salud_versionadas(self) -> None:
        esquema_api = aplicacion.openapi()
        rutas = esquema_api["paths"]
        self.assertIn("/api/v1/salud", rutas)
        self.assertIn("/api/v1/salud/listo", rutas)
        self.assertIn("/api/v1/autenticacion/iniciar-sesion", rutas)
        self.assertIn("/api/v1/administracion/sesion", rutas)
        self.assertIn("/api/v1/administracion/cursos", rutas)
        self.assertIn("/api/v1/administracion/expertos/seguimiento", rutas)
        self.assertIn("/api/v1/administracion/expertos/{perfil_id}/seguimiento", rutas)
        self.assertIn("/api/v1/administracion/cursos/{curso_id}/publicar", rutas)
        oportunidad = esquema_api["components"]["schemas"][
            "OportunidadExpertoRespuesta"
        ]
        self.assertIn("coincidencia_id", oportunidad["required"])
        self.assertIn("/api/v1/expertos/cursos", rutas)
        self.assertIn("/api/v1/expertos/cursos/{curso_id}/evaluar", rutas)
        self.assertIn("/api/v1/empresas/cuenta", rutas)
        self.assertIn("/api/v1/empresas/mi-perfil", rutas)
        self.assertIn("/api/v1/empresas/necesidades", rutas)
        self.assertIn("/api/v1/empresas/necesidades/{necesidad_id}/completar", rutas)
        self.assertIn("/api/v1/empresas/necesidades/{necesidad_id}/valoraciones", rutas)
        self.assertIn("/api/v1/expertos/mi-perfil/valoraciones", rutas)
        self.assertIn("/api/v1/administracion/valoraciones/pendientes", rutas)
        self.assertIn(
            "/api/v1/administracion/necesidades/{necesidad_id}/coincidencias",
            rutas,
        )


if __name__ == "__main__":
    unittest.main()
