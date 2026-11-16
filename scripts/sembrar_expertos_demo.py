"""Crea perfiles sintéticos de matching exclusivamente en una base local."""

import argparse
import secrets
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base_datos.conexion import FabricaSesiones
from app.modelos.consentimiento import Consentimiento
from app.modelos.curso import Curso
from app.modelos.evento_auditoria import EventoAuditoria
from app.modelos.necesidad import Necesidad
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.progreso_curso import ProgresoCurso
from app.modelos.usuario import Usuario
from app.nucleo.configuracion import configuracion
from app.nucleo.seguridad import hashear_contrasena
from app.servicios.matching import calcular_coincidencias
from app.servicios.perfil_tecnico import indexar_perfil_tecnico

CIUDAD_DEMO = "Bogotá"
SECTORES_DEMO = (
    {
        "slug": "alimentos",
        "correo": "experto-demo-alimentos@example.test",
        "nombres": "Experto Demo",
        "apellidos": "Alimentos",
        "titulo": "Especialista demo en ingeniería de alimentos",
        "sector": "Alimentos y bebidas",
        "especialidades": ["HACCP", "inocuidad", "BPM", "auditorías sanitarias"],
        "certificaciones": ["HACCP", "BPM"],
        "resumen": (
            "Perfil sintético de demostración. Experiencia demostrativa en "
            "inocuidad alimentaria, implementación HACCP, BPM y auditorías "
            "sanitarias en plantas de alimentos."
        ),
    },
    {
        "slug": "agroindustria",
        "correo": "experto-demo-agroindustria@example.test",
        "nombres": "Experto Demo",
        "apellidos": "Agroindustria",
        "titulo": "Especialista demo en procesos agroindustriales",
        "sector": "Agroindustria",
        "especialidades": [
            "procesamiento de frutas",
            "BPM",
            "inocuidad",
            "control de procesos",
        ],
        "certificaciones": ["BPM", "ISO 22000"],
        "resumen": (
            "Perfil sintético de demostración. Experiencia demostrativa en "
            "procesamiento de frutas, control de procesos, BPM e inocuidad "
            "para operaciones agroindustriales."
        ),
    },
    {
        "slug": "manufactura",
        "correo": "experto-demo-manufactura@example.test",
        "nombres": "Experto Demo",
        "apellidos": "Manufactura",
        "titulo": "Especialista demo en calidad de manufactura",
        "sector": "Manufactura industrial",
        "especialidades": [
            "ISO 9001",
            "gestión de calidad",
            "estandarización de procesos",
            "auditorías internas",
        ],
        "certificaciones": ["ISO 9001", "ISO 14001"],
        "resumen": (
            "Perfil sintético de demostración. Experiencia demostrativa en "
            "sistemas de gestión ISO 9001, estandarización de procesos y "
            "preparación para auditorías internas en manufactura."
        ),
    },
    {
        "slug": "laboratorio",
        "correo": "experto-demo-laboratorio@example.test",
        "nombres": "Experto Demo",
        "apellidos": "Laboratorio",
        "titulo": "Especialista demo en gestión de laboratorios",
        "sector": "Laboratorios y control de calidad",
        "especialidades": [
            "ISO/IEC 17025",
            "control de calidad",
            "validación de métodos",
            "auditorías de laboratorio",
        ],
        "certificaciones": ["ISO/IEC 17025", "ISO 9001"],
        "resumen": (
            "Perfil sintético de demostración. Experiencia demostrativa en "
            "sistemas de calidad para laboratorios, ISO/IEC 17025, validación "
            "de métodos y preparación para auditorías."
        ),
    },
    {
        "slug": "farmaceutica-cosmetica",
        "correo": "experto-demo-farmaceutica@example.test",
        "nombres": "Experto Demo",
        "apellidos": "Farmacéutica y Cosmética",
        "titulo": "Especialista demo en BPM farmacéuticas y cosméticas",
        "sector": "Farmacéutica y cosmética",
        "especialidades": [
            "BPM farmacéuticas",
            "BPM cosméticas",
            "validación de procesos",
            "control de calidad",
        ],
        "certificaciones": ["BPM Farmacéutica", "BPM Cosmética"],
        "resumen": (
            "Perfil sintético de demostración. Experiencia demostrativa en "
            "buenas prácticas de manufactura farmacéutica y cosmética, "
            "validación de procesos y control de calidad."
        ),
    },
)

EXPERTOS_ALIMENTOS_DEMO = (
    {
        "slug": "alimentos-camila-restrepo",
        "correo": "camila.restrepo.demo@example.test",
        "nombres": "Camila Andrea",
        "apellidos": "Restrepo Ospina",
        "titulo": "Ingeniera de alimentos · especialista en inocuidad",
        "sector": "Alimentos y bebidas",
        "especialidades": [
            "HACCP",
            "análisis de peligros",
            "control de alérgenos",
            "BPM",
            "saneamiento de plantas",
        ],
        "certificaciones": ["HACCP", "BPM", "ISO 22000"],
        "anos_experiencia": 12,
        "fecha_nacimiento": date(1987, 4, 18),
        "nivel_academico": "Profesional universitaria (dato sintético)",
        "institucion_educativa": "Universidad Demo de Ciencias Aplicadas",
        "programa_academico": "Ingeniería de Alimentos (formación demo)",
        "anio_graduacion": 2011,
        "resumen": (
            "Perfil sintético para pruebas. Doce años de experiencia ficticia "
            "en plantas de alimentos, análisis de peligros, planes HACCP, "
            "control de alérgenos, BPM y saneamiento. Puede diagnosticar "
            "brechas de inocuidad y acompañar la implementación de sistemas "
            "HACCP, procedimientos y registros para auditorías internas."
        ),
    },
    {
        "slug": "alimentos-juan-mendez",
        "correo": "juan.mendez.demo@example.test",
        "nombres": "Juan Pablo",
        "apellidos": "Méndez Arango",
        "titulo": "Microbiólogo · especialista en inocuidad alimentaria",
        "sector": "Alimentos y bebidas",
        "especialidades": [
            "HACCP",
            "microbiología de alimentos",
            "monitoreo ambiental",
            "vida útil",
            "BPM",
        ],
        "certificaciones": ["HACCP", "BPM", "ISO 22000"],
        "anos_experiencia": 9,
        "fecha_nacimiento": date(1990, 9, 7),
        "nivel_academico": "Profesional universitario (dato sintético)",
        "institucion_educativa": "Instituto Demo de Ciencias Alimentarias",
        "programa_academico": "Microbiología (formación demo)",
        "anio_graduacion": 2014,
        "resumen": (
            "Perfil sintético para pruebas. Nueve años de experiencia ficticia "
            "en microbiología de alimentos, monitoreo ambiental, análisis "
            "microbiológicos, determinación de vida útil y HACCP. Puede "
            "diagnosticar brechas de inocuidad en plantas de alimentos y "
            "acompañar la implementación HACCP, procedimientos, registros "
            "y preparación para auditorías internas."
        ),
    },
    {
        "slug": "alimentos-laura-cardenas",
        "correo": "laura.cardenas.demo@example.test",
        "nombres": "Laura Isabel",
        "apellidos": "Cárdenas Muñoz",
        "titulo": "Ingeniera química · especialista en calidad e inocuidad",
        "sector": "Alimentos y bebidas",
        "especialidades": [
            "HACCP",
            "validación de limpieza",
            "trazabilidad",
            "control de calidad",
            "acciones correctivas",
        ],
        "certificaciones": ["HACCP", "BPM"],
        "anos_experiencia": 7,
        "fecha_nacimiento": date(1993, 2, 22),
        "nivel_academico": "Profesional universitaria (dato sintético)",
        "institucion_educativa": "Universidad Demo de Ingeniería",
        "programa_academico": "Ingeniería Química (formación demo)",
        "anio_graduacion": 2017,
        "resumen": (
            "Perfil sintético para pruebas. Siete años de experiencia ficticia "
            "en industria de alimentos, validación de limpieza, trazabilidad, "
            "control de calidad y acciones correctivas bajo HACCP y BPM. "
            "Puede diagnosticar brechas de inocuidad en plantas de alimentos, "
            "implementar sistemas HACCP y preparar procedimientos y registros "
            "para auditorías internas."
        ),
    },
    {
        "slug": "alimentos-andres-rojas",
        "correo": "andres.rojas.demo@example.test",
        "nombres": "Andrés Felipe",
        "apellidos": "Rojas Gil",
        "titulo": "Ingeniero de alimentos · especialista en procesos",
        "sector": "Alimentos y bebidas",
        "especialidades": [
            "HACCP",
            "control de procesos",
            "cadena de frío",
            "gestión de proveedores",
            "BPM",
        ],
        "certificaciones": ["HACCP", "BPM"],
        "anos_experiencia": 5,
        "fecha_nacimiento": date(1995, 11, 3),
        "nivel_academico": "Profesional universitario (dato sintético)",
        "institucion_educativa": "Centro Demo de Tecnología Industrial",
        "programa_academico": "Ingeniería de Alimentos (formación demo)",
        "anio_graduacion": 2019,
        "resumen": (
            "Perfil sintético para pruebas. Cinco años de experiencia ficticia "
            "en control de procesos, cadena de frío, evaluación de proveedores, "
            "BPM e implementación de controles HACCP. Puede diagnosticar "
            "brechas de inocuidad en plantas de alimentos, apoyar la "
            "implementación del sistema, documentar procedimientos y registros "
            "para auditorías internas."
        ),
    },
    {
        "slug": "alimentos-mariana-velez",
        "correo": "mariana.velez.demo@example.test",
        "nombres": "Mariana José",
        "apellidos": "Vélez Duarte",
        "titulo": "Ingeniera industrial · auditora de sistemas de inocuidad",
        "sector": "Alimentos y bebidas",
        "especialidades": [
            "HACCP",
            "auditorías internas",
            "gestión de no conformidades",
            "ISO 22000",
            "mejora de procesos",
        ],
        "certificaciones": ["HACCP", "BPM", "ISO 22000"],
        "anos_experiencia": 15,
        "fecha_nacimiento": date(1984, 6, 14),
        "nivel_academico": "Profesional universitaria (dato sintético)",
        "institucion_educativa": "Universidad Demo de Gestión y Procesos",
        "programa_academico": "Ingeniería Industrial (formación demo)",
        "anio_graduacion": 2008,
        "resumen": (
            "Perfil sintético para pruebas. Quince años de experiencia ficticia "
            "en auditorías de plantas de alimentos, implementación HACCP, "
            "gestión de no conformidades, ISO 22000 y mejora continua."
            " Puede diagnosticar brechas de inocuidad, preparar procedimientos "
            "y registros, e implementar sistemas HACCP para auditorías internas."
        ),
    },
)


def exigir_base_local() -> None:
    host = urlparse(configuracion.url_base_datos).hostname
    if host not in {"localhost", "127.0.0.1", "::1"}:
        raise SystemExit(
            "Protección: los expertos demo solo se pueden insertar en PostgreSQL local."
        )


def crear_curso_demo(sesion) -> Curso:
    curso = Curso(
        titulo="[DEMO] Inducción para pruebas de matching",
        descripcion=(
            "Curso sintético exclusivo para habilitar perfiles demo en desarrollo. "
            "No acredita formación ni certificaciones reales."
        ),
        lecciones=[
            {
                "titulo": "Lección de demostración",
                "contenido": "Contenido simulado para el entorno local.",
            }
        ],
        preguntas=[
            {
                "pregunta": f"Pregunta demo {indice}",
                "opciones": ["Opción A", "Opción B"],
                "respuesta_correcta": 0,
            }
            for indice in range(1, 4)
        ],
        estado="publicado",
    )
    sesion.add(curso)
    sesion.flush()
    return curso


def sembrar_expertos_demo() -> tuple[int, int, int, str]:
    creados = 0
    actualizados = 0
    perfiles_por_necesidad = 0
    with FabricaSesiones() as sesion, sesion.begin():
        necesidades = sesion.scalars(
            select(Necesidad)
            .where(Necesidad.estado == "publicada")
            .order_by(Necesidad.creado_en.desc())
        ).all()
        ciudad_demo = next(
            (necesidad.ciudad for necesidad in necesidades if necesidad.ciudad),
            CIUDAD_DEMO,
        )
        cursos = list(
            sesion.scalars(
                select(Curso).where(Curso.estado == "publicado")
            ).all()
        )
        if not cursos:
            cursos = [crear_curso_demo(sesion)]

        for datos in (*SECTORES_DEMO, *EXPERTOS_ALIMENTOS_DEMO):
            usuario = sesion.scalar(
                select(Usuario).where(Usuario.correo == datos["correo"])
            )
            if usuario is None:
                usuario = Usuario(
                    correo=datos["correo"],
                    hash_contrasena=hashear_contrasena(secrets.token_urlsafe(32)),
                    rol="experto",
                    activo=True,
                    nombres=datos["nombres"],
                    apellidos=datos["apellidos"],
                )
                sesion.add(usuario)
                sesion.flush()
                sesion.add(
                    Consentimiento(
                        usuario_id=usuario.id,
                        tipo="tratamiento_datos",
                        version_politica="demo-sintetico-v1",
                    )
                )
                creados += 1
            else:
                usuario.activo = True
                usuario.nombres = datos["nombres"]
                usuario.apellidos = datos["apellidos"]
                actualizados += 1

            perfil = sesion.scalar(
                select(PerfilExperto).where(
                    PerfilExperto.usuario_id == usuario.id
                )
            )
            if perfil is None:
                perfil = PerfilExperto(
                    usuario_id=usuario.id,
                    titulo_profesional=datos["titulo"],
                    ciudad=ciudad_demo,
                    resumen_tecnico=datos["resumen"],
                    sectores=[datos["sector"]],
                    especialidades=datos["especialidades"],
                    certificaciones=datos["certificaciones"],
                    anos_experiencia=datos.get("anos_experiencia", 8),
                    fecha_nacimiento=datos.get(
                        "fecha_nacimiento", date(1990, 1, 1)
                    ),
                    nivel_academico=datos.get(
                        "nivel_academico", "Perfil sintético de demostración"
                    ),
                    institucion_educativa=datos.get(
                        "institucion_educativa", "No aplica: perfil de demostración"
                    ),
                    programa_academico=datos.get(
                        "programa_academico", "No aplica: perfil de demostración"
                    ),
                    anio_graduacion=datos.get("anio_graduacion", 2024),
                    tarifa_por_hora=Decimal("50000"),
                    tarifa_por_dia=Decimal("300000"),
                    dias_disponibles=list(range(7)),
                    estado_verificacion="verificado",
                )
                sesion.add(perfil)
                sesion.flush()
            else:
                perfil.titulo_profesional = datos["titulo"]
                perfil.ciudad = ciudad_demo
                perfil.resumen_tecnico = datos["resumen"]
                perfil.sectores = [datos["sector"]]
                perfil.especialidades = datos["especialidades"]
                perfil.certificaciones = datos["certificaciones"]
                perfil.anos_experiencia = datos.get("anos_experiencia", 8)
                perfil.fecha_nacimiento = datos.get(
                    "fecha_nacimiento", date(1990, 1, 1)
                )
                perfil.nivel_academico = datos.get(
                    "nivel_academico", "Perfil sintético de demostración"
                )
                perfil.institucion_educativa = datos.get(
                    "institucion_educativa", "No aplica: perfil de demostración"
                )
                perfil.programa_academico = datos.get(
                    "programa_academico", "No aplica: perfil de demostración"
                )
                perfil.anio_graduacion = datos.get("anio_graduacion", 2024)
                perfil.tarifa_por_hora = Decimal("50000")
                perfil.tarifa_por_dia = Decimal("300000")
                perfil.dias_disponibles = list(range(7))
                perfil.estado_verificacion = "verificado"

            for curso in cursos:
                progreso = sesion.scalar(
                    select(ProgresoCurso).where(
                        ProgresoCurso.perfil_experto_id == perfil.id,
                        ProgresoCurso.curso_id == curso.id,
                    )
                )
                if progreso is None:
                    sesion.add(
                        ProgresoCurso(
                            perfil_experto_id=perfil.id,
                            curso_id=curso.id,
                            intentos=1,
                            puntaje=100,
                            completado=True,
                            completado_en=datetime.now(UTC),
                        )
                    )
                else:
                    progreso.intentos = max(progreso.intentos, 1)
                    progreso.puntaje = 100
                    progreso.completado = True
                    progreso.completado_en = progreso.completado_en or datetime.now(UTC)

            sesion.add(
                EventoAuditoria(
                    id=uuid4(),
                    actor_id=None,
                    tipo_evento="seed_experto_demo",
                    tipo_recurso="perfil_experto",
                    recurso_id=perfil.id,
                    detalles=(
                        "Perfil sintético de desarrollo; no representa validación "
                        "documental ni certificaciones reales."
                    ),
                )
            )
            indexar_perfil_tecnico(sesion, perfil, usuario)

        sesion.flush()
        for necesidad in necesidades:
            if necesidad.busqueda_expertos_en is not None:
                perfiles_por_necesidad += len(
                    calcular_coincidencias(sesion, necesidad)
                )

    return creados, actualizados, perfiles_por_necesidad, ciudad_demo


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Crea cinco perfiles expertos sintéticos, uno por sector."
    )
    parser.add_argument(
        "--confirmar-datos-demo",
        action="store_true",
        help="Confirma la escritura de perfiles sintéticos en la base local.",
    )
    argumentos = parser.parse_args()
    exigir_base_local()
    if not argumentos.confirmar_datos_demo:
        parser.error("Agrega --confirmar-datos-demo para insertar los perfiles.")

    creados, actualizados, coincidencias, ciudad = sembrar_expertos_demo()
    print(
        f"Perfiles demo listos en {ciudad}: "
        f"{creados} creados, {actualizados} actualizados."
    )
    print(f"Coincidencias calculadas en necesidades publicadas: {coincidencias}.")
    print(
        "Son datos sintéticos, sin documentos ni certificaciones reales; "
        "no uses este script en producción."
    )


if __name__ == "__main__":
    main()
