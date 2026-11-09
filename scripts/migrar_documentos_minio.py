"""Copia documentos locales a MinIO sin eliminar sus originales."""

import hashlib
import re
import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.base_datos.conexion import FabricaSesiones
from app.modelos.credencial import Credencial
from app.servicios import almacenamiento
from app.servicios.documentos import TAMANO_MAXIMO_PDF, ruta_pdf_privado


def main() -> None:
    almacenamiento.preparar_bucket()
    migrados = 0
    with FabricaSesiones() as sesion:
        ids = sesion.scalars(select(Credencial.id)).all()
        for credencial_id in ids:
            credencial = sesion.scalar(
                select(Credencial)
                .where(Credencial.id == credencial_id)
                .with_for_update()
            )
            if credencial is None:
                sesion.rollback()
                continue
            clave_anterior = credencial.clave_almacenamiento
            if not re.fullmatch(r"[0-9a-f]{32}\.pdf", clave_anterior):
                if not re.fullmatch(r"documentos/[0-9a-f]{32}\.pdf", clave_anterior):
                    raise ValueError(f"Clave no reconocida en credencial {credencial.id}.")
                digest = hashlib.sha256(almacenamiento.leer(clave_anterior)).hexdigest()
                if digest != credencial.sha256:
                    raise ValueError(f"Integridad inválida en credencial {credencial.id}.")
                sesion.rollback()
                continue
            contenido = ruta_pdf_privado(clave_anterior).read_bytes()
            digest = hashlib.sha256(contenido).hexdigest()
            if len(contenido) > TAMANO_MAXIMO_PDF or digest != credencial.sha256:
                raise ValueError(f"Integridad inválida en credencial {credencial.id}; no se migró.")
            clave = almacenamiento.nueva_clave("documento")
            almacenamiento.guardar(clave, contenido, "application/pdf")
            if hashlib.sha256(almacenamiento.leer(clave)).hexdigest() != digest:
                almacenamiento.eliminar(clave)
                raise ValueError(f"La copia de credencial {credencial.id} no coincide.")
            credencial.clave_almacenamiento = clave
            sesion.commit()
            migrados += 1
    print(f"Documentos migrados: {migrados}. Los originales se conservaron.")


if __name__ == "__main__":
    main()
