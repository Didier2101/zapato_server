import asyncio
import unittest
from io import BytesIO
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.dependencias import obtener_usuario_actual
from app.base_datos.base import BaseDatos
from app.base_datos.conexion import obtener_sesion
from app.main import aplicacion
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.servicios.documentos import preparar_foto


async def solicitar(ruta: str) -> tuple[int, dict[bytes, bytes], bytes]:
    mensajes = []
    entregado = False

    async def recibir():
        nonlocal entregado
        if not entregado:
            entregado = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.Event().wait()

    async def enviar(mensaje):
        mensajes.append(mensaje)

    await aplicacion(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": ruta,
            "raw_path": ruta.encode(),
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("localhost", 80),
        },
        recibir,
        enviar,
    )
    inicio = next(m for m in mensajes if m["type"] == "http.response.start")
    cuerpo = b"".join(m.get("body", b"") for m in mensajes if m["type"] == "http.response.body")
    return inicio["status"], dict(inicio["headers"]), cuerpo


class PruebasFotosPrivadas(unittest.TestCase):
    def setUp(self) -> None:
        self.motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        BaseDatos.metadata.create_all(self.motor)
        self.sesion = Session(self.motor)
        self.experto = Usuario(id=uuid4(), correo="experto@example.test", hash_contrasena="hash", rol="experto", activo=True)
        self.otro = Usuario(id=uuid4(), correo="otro@example.test", hash_contrasena="hash", rol="experto", activo=True)
        self.empresa = Usuario(id=uuid4(), correo="empresa@example.test", hash_contrasena="hash", rol="empresa", activo=True)
        self.admin = Usuario(id=uuid4(), correo="admin@example.test", hash_contrasena="hash", rol="administrador", activo=True)
        self.perfil = PerfilExperto(id=uuid4(), usuario_id=self.experto.id, foto_clave=f"fotos/{uuid4().hex}.jpg")
        self.sesion.add_all([self.experto, self.otro, self.empresa, self.admin])
        self.sesion.commit()
        self.sesion.add(self.perfil)
        self.sesion.commit()
        aplicacion.dependency_overrides[obtener_sesion] = lambda: self.sesion

    def tearDown(self) -> None:
        aplicacion.dependency_overrides.clear()
        self.sesion.close()
        self.motor.dispose()

    def test_acceso_por_rol_y_propietario(self) -> None:
        ruta_experto = "/api/v1/expertos/mi-perfil/foto"
        ruta_admin = f"/api/v1/administracion/expertos/{self.perfil.id}/foto"
        with patch("app.servicios.almacenamiento.leer", return_value=b"foto"):
            for usuario in (self.empresa, self.otro):
                aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: usuario
                self.assertEqual(asyncio.run(solicitar(ruta_admin))[0], 403)
            aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: self.empresa
            self.assertEqual(asyncio.run(solicitar(ruta_experto))[0], 403)
            aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: self.otro
            self.assertEqual(asyncio.run(solicitar(ruta_experto))[0], 404)
            aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: self.experto
            estado, cabeceras, cuerpo = asyncio.run(solicitar(ruta_experto))
            self.assertEqual((estado, cuerpo), (200, b"foto"))
            self.assertIn(b"no-store", cabeceras[b"cache-control"])
            aplicacion.dependency_overrides[obtener_usuario_actual] = lambda: self.admin
            self.assertEqual(asyncio.run(solicitar(ruta_admin))[0], 200)

            def sin_sesion():
                raise HTTPException(status_code=401)

            aplicacion.dependency_overrides[obtener_usuario_actual] = sin_sesion
            self.assertEqual(asyncio.run(solicitar(ruta_experto))[0], 401)

    def test_reprocesa_imagen_y_rechaza_contenido_invalido(self) -> None:
        archivo = BytesIO()
        Image.new("RGB", (20, 20)).save(archivo, format="PNG")
        resultado = preparar_foto(archivo.getvalue())
        with Image.open(BytesIO(resultado)) as imagen:
            self.assertEqual(imagen.format, "JPEG")
            self.assertFalse(imagen.getexif())
        for invalido in (b"", b"no es una foto", b"x" * (5 * 1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                preparar_foto(invalido)


if __name__ == "__main__":
    unittest.main()
