import os
import sys
from uuid import uuid4

from sqlalchemy import select

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.base_datos.conexion import FabricaSesiones
from app.modelos.usuario import Usuario
from app.nucleo.seguridad import hashear_contrasena


def main() -> None:
    correo = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    contrasena = os.environ.get("ADMIN_INITIAL_PASSWORD", "")
    if not correo or not contrasena:
        raise SystemExit(
            "Define ADMIN_EMAIL y ADMIN_INITIAL_PASSWORD para crear el administrador."
        )
    if len(contrasena) < 12:
        raise SystemExit("La contraseña inicial debe tener al menos 12 caracteres.")

    with FabricaSesiones.begin() as sesion:
        usuario = sesion.scalar(select(Usuario).where(Usuario.correo == correo))
        if usuario is None:
            usuario = Usuario(
                id=uuid4(),
                correo=correo,
                hash_contrasena=hashear_contrasena(contrasena),
                rol="administrador",
                activo=True,
            )
            sesion.add(usuario)
            accion = "creado"
        else:
            usuario.hash_contrasena = hashear_contrasena(contrasena)
            usuario.rol = "administrador"
            usuario.activo = True
            accion = "actualizado"

    print(f"Administrador {accion}: {correo}")


if __name__ == "__main__":
    main()
