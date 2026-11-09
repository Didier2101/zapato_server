import hashlib
import re
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError
from PIL import Image, ImageOps, UnidentifiedImageError

from app.nucleo.configuracion import configuracion
from app.servicios import almacenamiento

TAMANO_MAXIMO_PDF = 10 * 1024 * 1024
TAMANO_MAXIMO_FOTO = 5 * 1024 * 1024
_CLAVE_PDF_VALIDA = re.compile(r"^[0-9a-f]{32}\.pdf$")


class PDFInvalidoError(ValueError):
    pass


def validar_pdf(
    nombre_archivo: str | None,
    tipo_contenido: str | None,
    contenido: bytes,
) -> str:
    if not nombre_archivo or Path(nombre_archivo).suffix.lower() != ".pdf":
        raise PDFInvalidoError("El archivo debe tener extensión .pdf.")
    if tipo_contenido != "application/pdf":
        raise PDFInvalidoError("El archivo debe ser un PDF.")
    if not contenido or len(contenido) > TAMANO_MAXIMO_PDF:
        raise PDFInvalidoError("El PDF debe pesar entre 1 byte y 10 MB.")
    if not contenido.startswith(b"%PDF-"):
        raise PDFInvalidoError("El contenido del archivo no corresponde a un PDF.")
    if b"%%EOF" not in contenido[-1024:]:
        raise PDFInvalidoError("El PDF está incompleto o dañado.")
    try:
        lector = PdfReader(BytesIO(contenido), strict=True)
        if lector.is_encrypted or not lector.pages:
            raise PDFInvalidoError("El PDF está cifrado o no contiene páginas.")
        catalogo = lector.trailer["/Root"]
        if any(clave in catalogo for clave in ("/OpenAction", "/AA", "/AcroForm")):
            raise PDFInvalidoError("El PDF contiene acciones o formularios no permitidos.")
        nombres = catalogo.get("/Names")
        if nombres and any(
            clave in nombres.get_object()
            for clave in ("/JavaScript", "/EmbeddedFiles")
        ):
            raise PDFInvalidoError("El PDF contiene contenido activo o adjuntos.")
        for pagina in lector.pages:
            if "/AA" in pagina:
                raise PDFInvalidoError(
                    "El PDF contiene acciones o formularios no permitidos."
                )
            for anotacion in pagina.get("/Annots", []):
                objeto_anotacion = anotacion.get_object()
                if "/AA" in objeto_anotacion:
                    raise PDFInvalidoError(
                        "El PDF contiene acciones no permitidas."
                    )
                accion = objeto_anotacion.get("/A")
                if accion and accion.get("/S") in {
                    "/JavaScript",
                    "/Launch",
                    "/GoToR",
                    "/GoToE",
                    "/SubmitForm",
                    "/ImportData",
                    "/URI",
                }:
                    raise PDFInvalidoError(
                        "El PDF contiene enlaces o acciones no permitidos."
                    )
    except PDFInvalidoError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as error:
        raise PDFInvalidoError("El archivo PDF está dañado o no es válido.") from error
    return hashlib.sha256(contenido).hexdigest()


def guardar_pdf_privado(contenido: bytes) -> str:
    clave = almacenamiento.nueva_clave("documento")
    almacenamiento.guardar(clave, contenido, "application/pdf")
    return clave


def ruta_pdf_privado(clave: str) -> Path:
    if not _CLAVE_PDF_VALIDA.fullmatch(clave):
        raise FileNotFoundError("No se encontró el documento solicitado.")
    ruta = configuracion.directorio_documentos_privados / clave
    if not ruta.is_file():
        raise FileNotFoundError("No se encontró el documento solicitado.")
    return ruta


def leer_pdf_privado(clave: str) -> bytes:
    if _CLAVE_PDF_VALIDA.fullmatch(clave):
        return ruta_pdf_privado(clave).read_bytes()
    return almacenamiento.leer(clave)


def eliminar_pdf_privado(clave: str) -> None:
    if _CLAVE_PDF_VALIDA.fullmatch(clave):
        ruta_pdf_privado(clave).unlink(missing_ok=True)
    else:
        almacenamiento.eliminar(clave)


def preparar_foto(contenido: bytes) -> bytes:
    if not contenido or len(contenido) > TAMANO_MAXIMO_FOTO:
        raise ValueError("La foto debe pesar entre 1 byte y 5 MB.")
    try:
        with Image.open(BytesIO(contenido)) as imagen:
            if imagen.format not in {"JPEG", "PNG", "WEBP"}:
                raise ValueError("La foto debe ser JPEG, PNG o WebP.")
            if imagen.width * imagen.height > 20_000_000:
                raise ValueError("La foto excede el tamaño permitido.")
            imagen = ImageOps.exif_transpose(imagen)
            imagen.thumbnail((1200, 1200))
            salida = BytesIO()
            imagen.convert("RGB").save(salida, format="JPEG", quality=85)
            return salida.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("La imagen está dañada o no es válida.") from error
