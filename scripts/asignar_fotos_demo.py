"""Asigna una imagen ilustrativa de Unsplash solo a perfiles demo locales."""

import argparse
import sys
from pathlib import Path
from urllib.request import urlopen

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sembrar_expertos_demo import (
    EXPERTOS_ALIMENTOS_DEMO,
    SECTORES_DEMO,
    exigir_base_local,
)

from app.base_datos.conexion import FabricaSesiones
from app.modelos.perfil_experto import PerfilExperto
from app.modelos.usuario import Usuario
from app.servicios import almacenamiento
from app.servicios.documentos import TAMANO_MAXIMO_FOTO, preparar_foto

URL_FOTO = "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=400"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirmar-datos-demo", action="store_true")
    argumentos = parser.parse_args()
    exigir_base_local()
    if not argumentos.confirmar_datos_demo:
        parser.error("Agrega --confirmar-datos-demo para actualizar los perfiles demo.")
    correos = [item["correo"] for item in (*SECTORES_DEMO, *EXPERTOS_ALIMENTOS_DEMO)]
    with FabricaSesiones() as sesion:
        perfiles = sesion.scalars(
            select(PerfilExperto)
            .join(Usuario, Usuario.id == PerfilExperto.usuario_id)
            .where(Usuario.correo.in_(correos), PerfilExperto.foto_clave.is_(None))
        ).all()
        perfiles = [
            perfil for perfil in perfiles
            if perfil.resumen_tecnico and "sintético" in perfil.resumen_tecnico.casefold()
        ]
        if not perfiles:
            print("No hay perfiles demo sin foto.")
            return
        with urlopen(URL_FOTO, timeout=20) as respuesta:
            imagen = preparar_foto(respuesta.read(TAMANO_MAXIMO_FOTO + 1))
        almacenamiento.preparar_bucket()
        for perfil in perfiles:
            clave = almacenamiento.nueva_clave("foto")
            almacenamiento.guardar(clave, imagen, "image/jpeg")
            perfil.foto_clave = clave
            sesion.commit()
        print(f"Fotos ilustrativas asignadas a {len(perfiles)} perfiles demo.")


if __name__ == "__main__":
    main()
