import re
from functools import lru_cache
from uuid import uuid4

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.nucleo.configuracion import configuracion

_CLAVE = re.compile(r"^(?:documentos/[0-9a-f]{32}\.pdf|fotos/[0-9a-f]{32}\.jpg)$")
BUCKET = configuracion.almacenamiento_bucket


@lru_cache(maxsize=1)
def cliente():
    if not configuracion.almacenamiento_acceso or not configuracion.almacenamiento_secreto:
        raise RuntimeError("Configura las credenciales del almacenamiento privado.")
    return boto3.client(
        "s3",
        endpoint_url=configuracion.almacenamiento_url,
        aws_access_key_id=configuracion.almacenamiento_acceso,
        aws_secret_access_key=configuracion.almacenamiento_secreto,
        region_name="us-east-1",
        config=Config(signature_version="s3v4", retries={"max_attempts": 2}),
    )


def preparar_bucket() -> None:
    try:
        cliente().head_bucket(Bucket=BUCKET)
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        cliente().create_bucket(Bucket=BUCKET)


def nueva_clave(tipo: str) -> str:
    if tipo == "documento":
        return f"documentos/{uuid4().hex}.pdf"
    if tipo == "foto":
        return f"fotos/{uuid4().hex}.jpg"
    raise ValueError("Tipo de archivo no válido.")


def guardar(clave: str, contenido: bytes, tipo_contenido: str) -> None:
    if not _CLAVE.fullmatch(clave):
        raise ValueError("Clave de almacenamiento no válida.")
    cliente().put_object(Bucket=BUCKET, Key=clave, Body=contenido, ContentType=tipo_contenido)


def leer(clave: str) -> bytes:
    if not _CLAVE.fullmatch(clave):
        raise FileNotFoundError("Archivo no encontrado.")
    try:
        respuesta = cliente().get_object(Bucket=BUCKET, Key=clave)
    except ClientError as error:
        if error.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
            raise FileNotFoundError("Archivo no encontrado.") from error
        raise
    cuerpo = respuesta["Body"]
    try:
        return cuerpo.read()
    finally:
        cuerpo.close()


def eliminar(clave: str) -> None:
    if not _CLAVE.fullmatch(clave):
        raise ValueError("Clave de almacenamiento no válida.")
    cliente().delete_object(Bucket=BUCKET, Key=clave)
