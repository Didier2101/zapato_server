import unittest
from uuid import uuid4

from app.nucleo.seguridad import (
    crear_token_sesion,
    hashear_contrasena,
    validar_token_sesion,
    verificar_contrasena,
)


class PruebasSeguridad(unittest.TestCase):
    def test_hash_verifica_solo_la_contrasena_correcta(self) -> None:
        hash_guardado = hashear_contrasena("UnaClaveSeguraParaPruebas2026")

        self.assertTrue(
            verificar_contrasena("UnaClaveSeguraParaPruebas2026", hash_guardado)
        )
        self.assertFalse(verificar_contrasena("incorrecta", hash_guardado))
        self.assertFalse(verificar_contrasena("cualquiera", "hash-invalido"))

    def test_token_firmado_devuelve_el_usuario_y_rechaza_firma_falsa(self) -> None:
        usuario_id = uuid4()
        token = crear_token_sesion(usuario_id, "secreto-de-prueba-" * 3, 300)

        self.assertEqual(
            validar_token_sesion(token, "secreto-de-prueba-" * 3), usuario_id
        )
        self.assertIsNone(validar_token_sesion(token, "secreto-distinto-" * 3))


if __name__ == "__main__":
    unittest.main()
