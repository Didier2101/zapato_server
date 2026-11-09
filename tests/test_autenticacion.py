import unittest

from app.esquemas.autenticacion import InicioSesionSolicitud


class PruebasEsquemaAutenticacion(unittest.TestCase):
    def test_acepta_correo_local_para_inicio_de_sesion(self) -> None:
        solicitud = InicioSesionSolicitud(
            correo="root@zapatero.local",
            contrasena="contraseña",
        )

        self.assertEqual(solicitud.correo, "root@zapatero.local")

    def test_rechaza_identificadores_que_no_parecen_correo(self) -> None:
        for correo in ("", "correo-invalido", "root @zapatero.local"):
            with self.subTest(correo=correo):
                with self.assertRaises(ValueError):
                    InicioSesionSolicitud(correo=correo, contrasena="contraseña")


if __name__ == "__main__":
    unittest.main()
