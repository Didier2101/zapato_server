import base64
import hashlib
import hmac
import json
import secrets
import time
from uuid import UUID


def hashear_contrasena(contrasena: str) -> str:
    sal = secrets.token_bytes(16)
    derivado = hashlib.scrypt(
        contrasena.encode("utf-8"),
        salt=sal,
        n=2**14,
        r=8,
        p=1,
        dklen=64,
    )
    sal_codificada = base64.urlsafe_b64encode(sal).decode("ascii")
    derivado_codificado = base64.urlsafe_b64encode(derivado).decode("ascii")
    return f"scrypt$16384$8$1${sal_codificada}${derivado_codificado}"


def verificar_contrasena(contrasena: str, hash_guardado: str) -> bool:
    try:
        algoritmo, n, r, p, sal_codificada, hash_codificado = hash_guardado.split("$")
        if (algoritmo, n, r, p) != ("scrypt", "16384", "8", "1"):
            return False
        sal = base64.urlsafe_b64decode(sal_codificada.encode("ascii"))
        hash_esperado = base64.urlsafe_b64decode(hash_codificado.encode("ascii"))
        hash_calculado = hashlib.scrypt(
            contrasena.encode("utf-8"),
            salt=sal,
            n=2**14,
            r=8,
            p=1,
            dklen=len(hash_esperado),
        )
    except (ValueError, TypeError, UnicodeError):
        return False
    return hmac.compare_digest(hash_calculado, hash_esperado)


def crear_token_sesion(
    usuario_id: UUID, secreto: str, duracion_segundos: int, version: int = 0
) -> str:
    contenido = json.dumps(
        {"sub": str(usuario_id), "exp": int(time.time()) + duracion_segundos, "version": version},
        separators=(",", ":"),
    ).encode("utf-8")
    carga = base64.urlsafe_b64encode(contenido).rstrip(b"=")
    firma = hmac.new(secreto.encode("utf-8"), carga, hashlib.sha256).digest()
    firma_codificada = base64.urlsafe_b64encode(firma).rstrip(b"=")
    return f"{carga.decode('ascii')}.{firma_codificada.decode('ascii')}"


def validar_token_sesion(token: str, secreto: str, version: int | None = None) -> UUID | None:
    try:
        carga_codificada, firma_codificada = token.split(".", maxsplit=1)
        firma_recibida = base64.urlsafe_b64decode(
            firma_codificada + "=" * (-len(firma_codificada) % 4)
        )
        firma_esperada = hmac.new(
            secreto.encode("utf-8"),
            carga_codificada.encode("ascii"),
            hashlib.sha256,
        ).digest()
        if not hmac.compare_digest(firma_recibida, firma_esperada):
            return None

        contenido = base64.urlsafe_b64decode(
            carga_codificada + "=" * (-len(carga_codificada) % 4)
        )
        carga = json.loads(contenido)
        if not isinstance(carga, dict) or int(carga["exp"]) <= int(time.time()):
            return None
        if version is not None and carga.get("version", 0) != version:
            return None
        return UUID(carga["sub"])
    except (ValueError, TypeError, KeyError, UnicodeError, json.JSONDecodeError):
        return None
