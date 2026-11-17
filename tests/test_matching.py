import unittest
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session

from app.base_datos.base import BaseDatos
from app.esquemas.empresas import (
    CrearNecesidadSolicitud,
    SeleccionarCoincidenciaSolicitud,
)
from app.modelos.coincidencia import Coincidencia
from app.modelos.configuracion_comercial import ConfiguracionComercial
from app.modelos.credencial import Credencial
from app.modelos.curso import Curso
from app.modelos.correo_pendiente import CorreoPendiente
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_empresa import PerfilEmpresa
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.perfil_tecnico_indexado import PerfilTecnicoIndexado
from app.modelos.progreso_curso import ProgresoCurso
from app.modelos.usuario import Usuario
from app.servicios.matching import (
    anonimizar_texto_necesidad,
    calcular_coincidencias,
    calcular_valor_estimado,
    listar_coincidencias_elegibles,
    listar_recomendaciones_experto,
)
from app.servicios.empresas import (
    buscar_expertos_necesidad_empresa,
    publicar_necesidad,
    seleccionar_coincidencia_empresa,
)
from app.servicios.solicitudes_expertos import (
    expirar_solicitudes_expertos,
    responder_solicitud_experto,
)
from app.servicios.perfil_tecnico import indexar_perfil_tecnico


class PruebasMotorMatching(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite:///:memory:")
        event.listen(self.motor, "connect", self._habilitar_claves_foraneas)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.empresa_usuario = Usuario(
            id=uuid4(),
            correo="empresa@example.com",
            hash_contrasena="hash",
            rol="empresa",
            activo=True,
        )
        self.empresa = PerfilEmpresa(
            id=uuid4(),
            usuario_id=self.empresa_usuario.id,
            razon_social="Empresa de prueba",
            nit="900123456-7",
            ciudad="Cali",
        )
        self.curso = Curso(
            id=uuid4(),
            titulo="Curso obligatorio",
            descripcion="Curso de prueba",
            lecciones=[],
            preguntas=[],
            estado="publicado",
        )
        self.sesion.add(self.empresa_usuario)
        self.sesion.commit()
        self.sesion.add_all([
            self.empresa,
            self.curso,
            ConfiguracionComercial(
                id=1,
                iva=Decimal("19"),
                rangos=[{"desde": "0", "porcentaje_empresa": "10", "porcentaje_experto": "10"}],
            ),
        ])
        self.sesion.commit()

    @staticmethod
    def _habilitar_claves_foraneas(conexion: object, registro: object) -> None:
        cursor = conexion.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def tearDown(self) -> None:
        self.sesion.close()
        self.motor.dispose()

    def agregar_experto(
        self,
        *,
        correo: str,
        ciudad: str,
        anos: int,
        completar_cursos: bool,
        tarjeta: bool = True,
    ) -> PerfilExperto:
        usuario = Usuario(
            id=uuid4(),
            correo=correo,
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
            ciudad=ciudad,
            resumen_tecnico=(
                "Especialista en inocuidad alimentaria, HACCP e implementación "
                "de sistemas de calidad para plantas de producción."
            ),
            sectores=["Alimentos"],
            especialidades=["HACCP", "inocuidad alimentaria"],
            certificaciones=["HACCP"],
            anos_experiencia=anos,
            estado_verificacion="verificado",
        )
        self.sesion.add(usuario)
        self.sesion.commit()
        self.sesion.add(perfil)
        self.sesion.commit()
        if completar_cursos:
            self.sesion.add(
                ProgresoCurso(
                    id=uuid4(),
                    perfil_experto_id=perfil.id,
                    curso_id=self.curso.id,
                    completado=True,
                    intentos=1,
                    puntaje=100,
                    completado_en=datetime.now(timezone.utc),
                )
            )
        if tarjeta:
            self.sesion.add(
                Credencial(
                    id=uuid4(),
                    experto_id=perfil.id,
                    tipo="tarjeta_profesional",
                    clave_almacenamiento=f"{uuid4().hex}.pdf",
                    estado="verificado",
                    vence_el=None,
                )
            )
        self.sesion.add(
            Credencial(
                id=uuid4(),
                experto_id=perfil.id,
                tipo="certificacion",
                nombre_documento="HACCP",
                clave_almacenamiento=f"{uuid4().hex}.pdf",
                estado="verificado",
                vence_el=None,
            )
        )
        self.sesion.add(
            PerfilTecnicoIndexado(
                id=uuid4(),
                experto_id=perfil.id,
                hoja_vida={
                    "titulo_profesional": perfil.titulo_profesional,
                    "resumen_tecnico": perfil.resumen_tecnico,
                    "sectores": perfil.sectores,
                    "especialidades": perfil.especialidades,
                    "certificaciones": perfil.certificaciones,
                },
                terminos={
                    "ingeniera": 1,
                    "alimentos": 3,
                    "inocuidad": 2,
                    "haccp": 2,
                    "calidad": 2,
                    "produccion": 1,
                    "sistemas": 1,
                },
                documentos_tecnicos_indizados=0,
            )
        )
        self.sesion.commit()
        return perfil

    def necesidad(
        self,
        *,
        anos_minimos: int = 5,
        requiere_tarjeta: bool = True,
        ciudad: str = "Cali",
    ) -> Necesidad:
        necesidad = Necesidad(
            id=uuid4(),
            empresa_id=self.empresa.id,
            titulo="Consultoría de inocuidad y HACCP",
            descripcion=(
                "Se requiere asesoría para implementar HACCP, controlar riesgos "
                "de inocuidad alimentaria y fortalecer la calidad de producción."
            ),
            requisitos_obligatorios=["Experiencia en plantas de alimentos"],
            certificaciones_requeridas=["HACCP"],
            experiencia_minima=anos_minimos,
            requiere_tarjeta_profesional=requiere_tarjeta,
            modalidad="presencial",
            ciudad=ciudad,
            estado="publicada",
        )
        self.sesion.add(necesidad)
        self.sesion.commit()
        return necesidad

    def test_rankea_solo_expertos_habilitados_que_cumplen_filtros(self) -> None:
        elegible = self.agregar_experto(
            correo="elegible@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        self.agregar_experto(
            correo="otra-ciudad@example.com",
            ciudad="Bogotá",
            anos=10,
            completar_cursos=True,
        )
        self.agregar_experto(
            correo="pocos-anos@example.com",
            ciudad="Cali",
            anos=2,
            completar_cursos=True,
        )
        self.agregar_experto(
            correo="cursos-incompletos@example.com",
            ciudad="Cali",
            anos=10,
            completar_cursos=False,
        )

        coincidencias = calcular_coincidencias(
            self.sesion, self.necesidad()
        )

        self.assertEqual(len(coincidencias), 1)
        self.assertEqual(coincidencias[0].experto_id, elegible.id)
        self.assertGreaterEqual(coincidencias[0].porcentaje, 15)
        self.assertEqual(coincidencias[0].estado, "pendiente_revision")
        self.assertEqual(
            {elemento["tipo"] for elemento in coincidencias[0].justificacion},
            {"similitud_textual", "experiencia", "certificaciones"},
        )

    def test_empresa_inicia_la_busqueda_de_expertos_manualmente(self) -> None:
        experto = self.agregar_experto(
            correo="busqueda-manual@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)

        self.assertIsNone(necesidad.busqueda_expertos_en)
        self.assertEqual(listar_coincidencias_elegibles(self.sesion, necesidad), [])

        actualizada = buscar_expertos_necesidad_empresa(
            self.sesion, self.empresa_usuario, necesidad.id
        )

        self.assertIsNotNone(actualizada.busqueda_expertos_en)
        coincidencias = listar_coincidencias_elegibles(self.sesion, actualizada)
        self.assertEqual(len(coincidencias), 1)
        self.assertEqual(coincidencias[0][1].id, experto.id)

    def test_seleccion_envia_solicitud_pendiente_y_encola_correo_al_experto(self) -> None:
        experto = self.agregar_experto(
            correo="solicitud@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad = buscar_expertos_necesidad_empresa(
            self.sesion, self.empresa_usuario, necesidad.id
        )
        candidato = listar_coincidencias_elegibles(self.sesion, necesidad)[0][0]

        seleccionada = seleccionar_coincidencia_empresa(
            self.sesion,
            self.empresa_usuario,
            necesidad.id,
            SeleccionarCoincidenciaSolicitud(coincidencia_id=candidato.id),
        )

        correo = self.sesion.scalar(select(CorreoPendiente))
        evento = self.sesion.scalar(
            select(EventoAuditoria).where(
                EventoAuditoria.tipo_evento == "empresa_solicito_experto",
                EventoAuditoria.recurso_id == candidato.id,
            )
        )
        self.assertEqual(seleccionada.estado, "pendiente_aceptacion")
        self.assertIsNotNone(seleccionada.solicitud_enviada_en)
        self.assertEqual(correo.destinatario, "solicitud@example.com")
        self.assertIn("48 horas", correo.contenido)
        self.assertIsNotNone(evento)
        self.assertEqual(candidato.experto_id, experto.id)

    def test_experto_acepta_y_empresa_recibe_notificacion_por_correo(self) -> None:
        experto = self.agregar_experto(
            correo="acepta@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad = buscar_expertos_necesidad_empresa(
            self.sesion, self.empresa_usuario, necesidad.id
        )
        candidato = listar_coincidencias_elegibles(self.sesion, necesidad)[0][0]
        seleccionada = seleccionar_coincidencia_empresa(
            self.sesion,
            self.empresa_usuario,
            necesidad.id,
            SeleccionarCoincidenciaSolicitud(coincidencia_id=candidato.id),
        )
        usuario_experto = self.sesion.get(Usuario, experto.usuario_id)

        respuesta = responder_solicitud_experto(
            self.sesion,
            usuario_experto,
            seleccionada.id,
            aceptar=True,
        )

        correo_empresa = self.sesion.scalar(
            select(CorreoPendiente).where(
                CorreoPendiente.destinatario == self.empresa_usuario.correo
            )
        )
        self.assertEqual(respuesta.estado, "empresa_selecciono")
        self.assertIsNotNone(correo_empresa)
        self.assertIn("aceptó", correo_empresa.asunto)
        self.assertEqual(
            self.sesion.scalar(
                select(EventoAuditoria.tipo_evento).where(
                    EventoAuditoria.recurso_id == seleccionada.id,
                    EventoAuditoria.tipo_evento == "experto_acepto_solicitud",
                )
            ),
            "experto_acepto_solicitud",
        )

    def test_solicitud_vencida_libera_necesidad_y_notifica_a_empresa(self) -> None:
        experto = self.agregar_experto(
            correo="vence@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad = buscar_expertos_necesidad_empresa(
            self.sesion, self.empresa_usuario, necesidad.id
        )
        candidato = listar_coincidencias_elegibles(self.sesion, necesidad)[0][0]
        seleccionada = seleccionar_coincidencia_empresa(
            self.sesion,
            self.empresa_usuario,
            necesidad.id,
            SeleccionarCoincidenciaSolicitud(coincidencia_id=candidato.id),
        )
        momento_vencido = datetime.now(timezone.utc) + timedelta(hours=49)

        expiradas = expirar_solicitudes_expertos(self.sesion, momento_vencido)

        self.assertEqual(expiradas, 1)
        self.assertEqual(seleccionada.estado, "no_seleccionado")
        self.assertEqual(
            self.sesion.scalar(
                select(CorreoPendiente.destinatario).where(
                    CorreoPendiente.asunto == "La solicitud venció"
                )
            ),
            self.empresa_usuario.correo,
        )
        self.assertEqual(experto.id, seleccionada.experto_id)

    def test_publicar_necesidad_no_inicia_automaticamente_el_matching(self) -> None:
        experto = self.agregar_experto(
            correo="publicacion-manual@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        fecha_inicio = date.today() + timedelta(days=1)
        experto.dias_disponibles = [fecha_inicio.weekday()]
        experto.tarifa_por_hora = Decimal("100000")
        self.empresa.razon_social = "Empresa de prueba"
        self.empresa.nit = "9001234567"
        self.empresa.sector = "Alimentos"
        self.empresa.direccion = "Calle 10 # 20-30"
        self.empresa.nombre_contacto = "María Pérez"
        self.empresa.telefono_contacto = "+57 300 123 4567"
        self.sesion.commit()

        necesidad = publicar_necesidad(
            self.sesion,
            self.empresa_usuario,
            CrearNecesidadSolicitud(
                titulo="Consultoría de inocuidad y HACCP",
                descripcion=(
                    "Se requiere asesoría para implementar HACCP y fortalecer "
                    "la inocuidad alimentaria."
                ),
                fecha_inicio=fecha_inicio,
                tipo_duracion="horas",
                cantidad_duracion=2,
                hora_inicio=time(9, 0),
            ),
        )

        self.assertIsNone(necesidad.busqueda_expertos_en)
        self.assertEqual(
            listar_coincidencias_elegibles(self.sesion, necesidad), []
        )
        self.assertEqual(
            self.sesion.scalars(
                select(Coincidencia).where(
                    Coincidencia.necesidad_id == necesidad.id
                )
            ).all(),
            [],
        )

    def test_certificacion_adicional_habilita_requisito_solo_despues_de_aprobacion(self) -> None:
        experto = self.agregar_experto(
            correo="certificacion-adicional@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad.certificaciones_requeridas = ["ISO 27001"]
        credencial = Credencial(
            id=uuid4(),
            experto_id=experto.id,
            tipo="certificacion_adicional",
            nombre_documento="ISO 27001",
            clave_almacenamiento=f"{uuid4().hex}.pdf",
            estado="pendiente",
        )
        self.sesion.add(credencial)
        self.sesion.commit()

        self.assertEqual(calcular_coincidencias(self.sesion, necesidad), [])

        credencial.estado = "verificado"
        self.sesion.commit()
        coincidencias = calcular_coincidencias(self.sesion, necesidad)

        self.assertEqual(len(coincidencias), 1)
        self.assertEqual(coincidencias[0].experto_id, experto.id)

    def test_excluye_tarjeta_profesional_vencida_o_ausente(self) -> None:
        experto = self.agregar_experto(
            correo="sin-tarjeta@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
            tarjeta=False,
        )
        self.sesion.add(
            Credencial(
                id=uuid4(),
                experto_id=experto.id,
                tipo="tarjeta_profesional",
                clave_almacenamiento=f"{uuid4().hex}.pdf",
                estado="verificado",
                vence_el=date(2020, 1, 1),
            )
        )
        self.sesion.commit()

        coincidencias = calcular_coincidencias(
            self.sesion, self.necesidad()
        )

        self.assertEqual(coincidencias, [])

    def test_sin_presupuesto_no_exige_tarifa_para_recomendar(self) -> None:
        experto = self.agregar_experto(
            correo="sin-tarifa@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        experto.tarifa_por_hora = None
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad.certificaciones_requeridas = []
        fecha_inicio = date.today() + timedelta(days=1)
        experto.dias_disponibles = [fecha_inicio.weekday()]
        necesidad.fecha_inicio = fecha_inicio
        necesidad.tipo_duracion = "horas"
        necesidad.cantidad_duracion = 2
        necesidad.hora_inicio = time(9, 0)
        self.sesion.commit()

        coincidencias = calcular_coincidencias(self.sesion, necesidad)

        self.assertEqual(len(coincidencias), 1)
        self.assertIsNone(calcular_valor_estimado(experto, necesidad))
        self.assertGreaterEqual(coincidencias[0].porcentaje, 15)

        necesidad.presupuesto_maximo = 100000
        self.sesion.commit()
        self.assertEqual(calcular_coincidencias(self.sesion, necesidad), [])

    def test_presupuesto_compara_total_con_cargo_e_iva(self) -> None:
        experto = self.agregar_experto(
            correo="tarifa@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        fecha_inicio = date.today() + timedelta(days=1)
        experto.dias_disponibles = [fecha_inicio.weekday()]
        experto.tarifa_por_hora = Decimal("120000")
        necesidad.fecha_inicio = fecha_inicio
        necesidad.tipo_duracion = "horas"
        necesidad.cantidad_duracion = 2
        necesidad.hora_inicio = time(9, 0)
        necesidad.presupuesto_maximo = Decimal("268559")
        self.sesion.commit()

        self.assertEqual(calcular_coincidencias(self.sesion, necesidad), [])
        necesidad.presupuesto_maximo = Decimal("268560")
        self.sesion.commit()
        self.assertEqual(len(calcular_coincidencias(self.sesion, necesidad)), 1)

    def test_lista_solo_oportunidades_publicadas_y_no_descartadas(self) -> None:
        experto = self.agregar_experto(
            correo="oportunidad@example.com",
            ciudad="Cali",
            anos=8,
            completar_cursos=True,
        )
        necesidad = self.necesidad(requiere_tarjeta=False)
        necesidad.busqueda_expertos_en = datetime.now(timezone.utc)
        necesidad.certificaciones_requeridas = []
        coincidencia = Coincidencia(
            id=uuid4(),
            necesidad_id=necesidad.id,
            experto_id=experto.id,
            porcentaje=Decimal("84.50"),
            justificacion=[],
            estado="pendiente_revision",
        )
        self.sesion.add(coincidencia)
        self.sesion.commit()

        oportunidades = listar_recomendaciones_experto(self.sesion, experto)

        self.assertEqual(len(oportunidades), 1)
        self.assertEqual(oportunidades[0][0].id, coincidencia.id)
        coincidencia.estado = "no_seleccionado"
        self.sesion.commit()
        self.assertEqual(
            listar_recomendaciones_experto(self.sesion, experto), []
        )

    def test_anonimiza_datos_empresariales_en_texto_de_oportunidad(self) -> None:
        self.empresa.nombre_contacto = "María Pérez"
        self.empresa.telefono_contacto = "+57 300 123 4567"
        self.empresa.direccion = "Calle 10 # 20-30"
        self.sesion.commit()
        necesidad = self.necesidad()
        texto = (
            "Empresa de prueba, NIT 900123456-7; contactar a María Pérez "
            "en maria@empresa.test, teléfono +57 300 123 4567, "
            "Calle 10 # 20-30."
        )

        texto_anonimo = anonimizar_texto_necesidad(
            self.sesion, necesidad, texto
        )

        for dato_privado in (
            "Empresa de prueba",
            "900123456-7",
            "María Pérez",
            "maria@empresa.test",
            "300 123 4567",
            "Calle 10 # 20-30",
        ):
            self.assertNotIn(dato_privado, texto_anonimo)

    def test_indexado_no_guarda_datos_personales_del_perfil(self) -> None:
        usuario = Usuario(
            id=uuid4(),
            correo="ana@example.com",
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
            resumen_tecnico=(
                "Ana María García López, ana@example.com, teléfono +57 300 123 4567. "
                "Experta en HACCP e inocuidad alimentaria."
            ),
            sectores=["Alimentos"],
            especialidades=["HACCP"],
            certificaciones=["HACCP"],
            anos_experiencia=8,
            estado_verificacion="verificado",
        )
        self.sesion.add(usuario)
        self.sesion.commit()
        self.sesion.add(perfil)
        self.sesion.commit()

        indice = indexar_perfil_tecnico(self.sesion, perfil, usuario)

        self.assertNotIn("Ana María", indice.hoja_vida["resumen_tecnico"])
        self.assertNotIn("ana@example.com", indice.hoja_vida["resumen_tecnico"])
        self.assertNotIn("300 123 4567", indice.hoja_vida["resumen_tecnico"])
        self.assertIn("haccp", indice.terminos)


if __name__ == "__main__":
    unittest.main()
