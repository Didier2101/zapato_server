import unittest
from datetime import date, datetime, time, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.esquemas.cursos import (
    CursoGuardarSolicitud,
    EvaluarCursoSolicitud,
    LeccionCursoSolicitud,
)
from app.modelos.coincidencia import Coincidencia
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.servicios.cursos import (
    crear_curso,
    despublicar_curso,
    evaluar_curso,
    experto_habilitado_para_empresas,
    listar_cursos_experto,
    progreso_cursos,
    publicar_curso,
)
from app.servicios.administracion import estado_ciclo_experto


class PruebasCursosObligatorios(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.administrador = Usuario(
            id=uuid4(),
            correo="admin@example.com",
            hash_contrasena="hash",
            rol="administrador",
        )
        self.experto = Usuario(
            id=uuid4(),
            correo="experto@example.com",
            hash_contrasena="hash",
            rol="experto",
            nombres="Ana",
            apellidos="García",
        )
        self.perfil = PerfilExperto(
            id=uuid4(),
            usuario_id=self.experto.id,
            fecha_nacimiento=date(1990, 1, 1),
            estado_verificacion="verificado",
        )
        self.sesion.add_all([self.administrador, self.experto])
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

    def crear_curso(self, *, preguntas: int = 3):
        return CursoGuardarSolicitud(
            titulo="Confidencialidad en consultoría",
            descripcion="Protección de información durante un servicio profesional.",
            lecciones=[
                {
                    "titulo": "Principios básicos",
                    "contenido": "Protege los documentos del cliente y limita su uso al servicio acordado.",
                }
            ],
            preguntas=[
                {
                    "pregunta": f"Pregunta de prueba número {indice + 1}",
                    "opciones": ["Respuesta correcta", "Respuesta incorrecta"],
                    "respuesta_correcta": 0,
                }
                for indice in range(preguntas)
            ],
        )

    def test_video_de_youtube_valida_enlace_y_permite_ausencia(self) -> None:
        datos = {"titulo": "Video de inducción", "contenido": "Información de la plataforma."}
        self.assertIsNone(LeccionCursoSolicitud(**datos).video_url)
        url = "https://www.youtube.com/watch?v=jzpp-sLP-gI&t=15s"
        self.assertEqual(LeccionCursoSolicitud(**datos, video_url=url).video_url, url)
        for invalido in ("https://youtube.com.ejemplo.com/watch?v=jzpp-sLP-gI", "javascript:alert(1)", "https://youtu.be/corto"):
            with self.subTest(url=invalido), self.assertRaises(ValueError):
                LeccionCursoSolicitud(**datos, video_url=invalido)

    def curso_publicado(self):
        curso = crear_curso(
            self.sesion, self.administrador, self.crear_curso()
        )
        return publicar_curso(self.sesion, self.administrador, curso.id)

    def test_publicacion_exige_leccion_y_tres_preguntas(self) -> None:
        curso = crear_curso(
            self.sesion, self.administrador, self.crear_curso(preguntas=2)
        )

        with self.assertRaises(HTTPException) as contexto:
            publicar_curso(self.sesion, self.administrador, curso.id)

        self.assertEqual(contexto.exception.status_code, 409)
        self.assertEqual(curso.estado, "borrador")

    def test_experto_solo_ve_cursos_despues_de_aprobacion(self) -> None:
        self.perfil.estado_verificacion = "pendiente"
        self.sesion.commit()

        with self.assertRaises(HTTPException) as contexto:
            listar_cursos_experto(self.sesion, self.experto)

        self.assertEqual(contexto.exception.status_code, 403)
        self.assertEqual(
            estado_ciclo_experto(self.sesion, self.perfil), "en_revision"
        )

    def test_evaluacion_aprobada_habilita_al_experto_y_no_expone_respuestas(self) -> None:
        curso = self.curso_publicado()
        self.assertEqual(
            estado_ciclo_experto(self.sesion, self.perfil), "admitido"
        )
        perfil, cursos = listar_cursos_experto(self.sesion, self.experto)
        resultado_reprobado = evaluar_curso(
            self.sesion,
            self.experto,
            curso.id,
            EvaluarCursoSolicitud(respuestas=[1, 1, 1]),
        )
        self.assertFalse(resultado_reprobado["aprobada"])
        self.assertEqual(
            estado_ciclo_experto(self.sesion, self.perfil), "en_cursos"
        )
        self.assertFalse(experto_habilitado_para_empresas(self.sesion, perfil))

        resultado_aprobado = evaluar_curso(
            self.sesion,
            self.experto,
            curso.id,
            EvaluarCursoSolicitud(respuestas=[0, 0, 0]),
        )

        self.assertEqual(len(cursos), 1)
        self.assertNotIn("respuesta_correcta", cursos[0]["preguntas"][0])
        self.assertTrue(resultado_aprobado["aprobada"])
        self.assertTrue(experto_habilitado_para_empresas(self.sesion, perfil))
        self.assertEqual(estado_ciclo_experto(self.sesion, perfil), "activo")
        estado, detalle, completados, total = progreso_cursos(
            self.sesion, perfil
        )
        self.assertEqual((estado, detalle, completados, total), (
            "completado",
            "1 de 1 cursos obligatorios completados",
            1,
            1,
        ))

    def test_despublicar_reinicia_progreso_y_bloquea_visibilidad(self) -> None:
        curso = self.curso_publicado()
        evaluar_curso(
            self.sesion,
            self.experto,
            curso.id,
            EvaluarCursoSolicitud(respuestas=[0, 0, 0]),
        )
        self.assertTrue(experto_habilitado_para_empresas(self.sesion, self.perfil))

        despublicar_curso(self.sesion, self.administrador, curso.id)

        estado, detalle, completados, total = progreso_cursos(
            self.sesion, self.perfil
        )
        self.assertEqual((estado, detalle, completados, total), (
            "pendiente",
            "Aún no hay cursos obligatorios publicados",
            0,
            0,
        ))
        self.assertFalse(experto_habilitado_para_empresas(self.sesion, self.perfil))

    def test_todos_los_cursos_publicados_son_requisito_de_visibilidad(self) -> None:
        primer_curso = self.curso_publicado()
        evaluar_curso(
            self.sesion,
            self.experto,
            primer_curso.id,
            EvaluarCursoSolicitud(respuestas=[0, 0, 0]),
        )
        self.assertTrue(experto_habilitado_para_empresas(self.sesion, self.perfil))

        segundo_curso = crear_curso(
            self.sesion, self.administrador, self.crear_curso()
        )
        publicar_curso(self.sesion, self.administrador, segundo_curso.id)

        estado, detalle, completados, total = progreso_cursos(
            self.sesion, self.perfil
        )
        self.assertEqual((estado, detalle, completados, total), (
            "pendiente",
            "1 de 2 cursos obligatorios completados",
            1,
            2,
        ))
        self.assertFalse(experto_habilitado_para_empresas(self.sesion, self.perfil))

    def test_completar_ultimo_curso_recalcula_necesidades_busquedas_solicitadas(self) -> None:
        self.perfil.titulo_profesional = "Ingeniera de alimentos"
        self.perfil.ciudad = "Cali"
        self.perfil.resumen_tecnico = (
            "Especialista en inocuidad alimentaria, HACCP y calidad de producción."
        )
        self.perfil.sectores = ["Alimentos"]
        self.perfil.especialidades = ["HACCP", "inocuidad alimentaria"]
        self.perfil.certificaciones = ["HACCP"]
        self.perfil.anos_experiencia = 8
        self.perfil.tarifa_por_hora = 100000
        fecha_inicio = date.today() + timedelta(days=1)
        self.perfil.dias_disponibles = [fecha_inicio.weekday()]
        empresa = PerfilEmpresa(
            id=uuid4(),
            usuario_id=self.administrador.id,
            razon_social="Empresa de prueba",
            nit="9001234567",
            sector="Alimentos",
            ciudad="Cali",
        )
        necesidad = Necesidad(
            id=uuid4(),
            empresa_id=empresa.id,
            titulo="Asesoría en HACCP e inocuidad",
            descripcion=(
                "Se requiere asesoría de inocuidad alimentaria y HACCP "
                "para fortalecer la calidad de producción."
            ),
            requisitos_obligatorios=[],
            certificaciones_requeridas=[],
            requiere_tarjeta_profesional=False,
            modalidad="presencial",
            ciudad="Cali",
            fecha_inicio=fecha_inicio,
            tipo_duracion="horas",
            cantidad_duracion=2,
            hora_inicio=time(9, 0),
            estado="publicada",
            busqueda_expertos_en=datetime.now(timezone.utc),
        )
        self.sesion.add(empresa)
        self.sesion.commit()
        self.sesion.add(necesidad)
        self.sesion.commit()
        curso = self.curso_publicado()

        from app.servicios.matching import calcular_coincidencias

        self.assertEqual(calcular_coincidencias(self.sesion, necesidad), [])

        evaluar_curso(
            self.sesion,
            self.experto,
            curso.id,
            EvaluarCursoSolicitud(respuestas=[0, 0, 0]),
        )

        coincidencia = self.sesion.scalar(
            select(Coincidencia).where(
                Coincidencia.necesidad_id == necesidad.id,
                Coincidencia.experto_id == self.perfil.id,
            )
        )

        self.assertIsNotNone(coincidencia)
        if coincidencia is None:
            self.fail("Completar el curso debía crear una recomendación.")
        self.assertGreaterEqual(coincidencia.porcentaje, 15)


if __name__ == "__main__":
    unittest.main()
