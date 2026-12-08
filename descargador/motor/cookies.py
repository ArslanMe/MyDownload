"""Cookies importadas (de Cookie-Editor u otra extensión), para yt-dlp. Sin Qt.

¿Para qué? Algunas webs solo dejan ver un vídeo con la sesión iniciada: YouTube con los
vídeos con límite de edad, o cuando pregunta "confirma que no eres un bot". yt-dlp puede
leer las cookies del navegador por su cuenta (Opciones → Vídeos → "Cookies de"), pero
Chrome y Edge las cifran desde 2024 de forma que no se pueden leer desde fuera.

La salida, igual que en JDownloader: exportas las cookies con una extensión como
Cookie-Editor (botón "Export") y las importas aquí. Se aceptan los dos formatos que da:

  * Netscape ("cookies.txt"): una cookie por línea, separada por tabuladores:
        dominio  incluye_subdominios  ruta  solo_https  caduca  nombre  valor
  * JSON: una lista de objetos {"domain", "name", "value", "path", "secure",
    "hostOnly", "expirationDate", ...}.

Las guardamos SIEMPRE en formato Netscape (el que entiende yt-dlp) en
    %LOCALAPPDATA%\\Descargador\\cookies.txt
dentro de tu carpeta de usuario: es como tener la sesión iniciada en el navegador, así que
no lo compartas. "Quitar" lo borra.

Un detalle: yt-dlp REESCRIBE el archivo de cookies al terminar (por si la web las
renovó). Con varias descargas a la vez se pisarían, así que cada llamada usa su propia
copia temporal (ver copia_temporal) y el original no se toca.
"""
import json
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from http.cookiejar import LoadError, MozillaCookieJar
from pathlib import Path

from descargador.config import CARPETA_DATOS
from descargador.idioma import tr

ARCHIVO_COOKIES = CARPETA_DATOS / "cookies.txt"
MAX_TAMANO = 5 * 1024 * 1024    # un cookies.txt normal ocupa unos pocos KB

_CABECERA = "# Netscape HTTP Cookie File\n# Importadas por el Descargador. NO las compartas.\n\n"


def _ruta(archivo: Path | None) -> Path:
    # Se mira al llamar (no al definir la función): así las pruebas pueden cambiarla.
    return archivo or ARCHIVO_COOKIES


def hay_cookies(archivo: Path | None = None) -> bool:
    return _ruta(archivo).is_file()


def cuantas(archivo: Path | None = None) -> int:
    """Cuántas cookies hay importadas (0 si ninguna o si el archivo no se lee)."""
    try:
        frasco = MozillaCookieJar(str(_ruta(archivo)))
        frasco.load(ignore_discard=True, ignore_expires=True)
        return len(frasco)
    except (OSError, LoadError):
        return 0


def quitar_cookies(archivo: Path | None = None) -> None:
    _ruta(archivo).unlink(missing_ok=True)


def _linea(dominio: str, ruta: str, segura: bool, caduca: int, nombre: str, valor: str) -> str:
    # "Incluye subdominios" es TRUE cuando el dominio empieza por punto (".youtube.com").
    subdominios = "TRUE" if dominio.startswith(".") else "FALSE"
    return "\t".join([dominio, subdominios, ruta or "/", "TRUE" if segura else "FALSE",
                      str(caduca), nombre, valor])


def _de_json(datos: object) -> list[str]:
    """Las cookies del JSON de Cookie-Editor, como líneas Netscape."""
    if isinstance(datos, dict):          # algunas extensiones las meten en {"cookies": [...]}
        datos = datos.get("cookies")
    if not isinstance(datos, list):
        raise ValueError(tr("El JSON no es una lista de cookies"))
    lineas = []
    for c in datos:
        if not isinstance(c, dict) or not c.get("name") or not c.get("domain"):
            continue
        dominio = str(c["domain"])
        # hostOnly = solo ese servidor exacto. Si no, vale para los subdominios: en
        # Netscape eso se escribe con un punto delante.
        if not c.get("hostOnly", False) and not dominio.startswith("."):
            dominio = "." + dominio
        # Sin fecha de caducidad = cookie "de sesión" (muere al cerrar el navegador). yt-dlp
        # las descartaría; les damos un año para que sirvan mientras estén en el archivo.
        caduca = c.get("expirationDate") or c.get("expires")
        try:
            caduca = int(float(caduca))
        except (TypeError, ValueError):
            caduca = 0
        if caduca <= 0:
            caduca = int(time.time()) + 365 * 24 * 3600
        lineas.append(_linea(dominio, str(c.get("path") or "/"), bool(c.get("secure")),
                             caduca, str(c["name"]), str(c.get("value", ""))))
    return lineas


def _de_netscape(texto: str) -> list[str]:
    """Las líneas válidas de un cookies.txt (quitando comentarios y líneas raras)."""
    lineas = []
    for linea in texto.splitlines():
        # "#HttpOnly_" delante del dominio NO es un comentario: marca cookies HttpOnly.
        if linea.startswith("#HttpOnly_"):
            linea = linea[len("#HttpOnly_"):]
        elif not linea.strip() or linea.startswith("#"):
            continue
        partes = linea.split("\t")
        if len(partes) == 7 and partes[0] and partes[5]:
            lineas.append(linea)
    return lineas


def importar_cookies(origen: Path, destino: Path | None = None) -> int:
    """Lee un archivo exportado (Netscape o JSON), lo guarda como cookies.txt y devuelve
    cuántas cookies trae. ValueError si no se entiende o no trae ninguna."""
    if origen.stat().st_size > MAX_TAMANO:
        raise ValueError(tr("El archivo es demasiado grande para ser de cookies"))
    texto = origen.read_text(encoding="utf-8-sig", errors="replace")   # -sig: quita el BOM
    if texto.lstrip().startswith(("[", "{")):
        try:
            lineas = _de_json(json.loads(texto))
        except json.JSONDecodeError as error:
            raise ValueError(tr("JSON no válido: {error}", error=error)) from error
    else:
        lineas = _de_netscape(texto)
    if not lineas:
        raise ValueError(tr("No se encontró ninguna cookie (formatos: Netscape o JSON)"))
    destino = _ruta(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporal = destino.with_suffix(".tmp")
    temporal.write_text(_CABECERA + "\n".join(lineas) + "\n", encoding="utf-8")
    os.replace(temporal, destino)      # de golpe: nunca queda un archivo a medias
    return len(lineas)


@contextmanager
def copia_temporal(archivo: Path | None = None):
    """Una copia del cookies.txt para UNA llamada a yt-dlp; se borra al acabar.
    Uso:  with copia_temporal() as ruta: ...   (ruta es None si no hay cookies)"""
    if not hay_cookies(archivo):
        yield None
        return
    descriptor, nombre = tempfile.mkstemp(prefix="descargador-cookies-", suffix=".txt")
    os.close(descriptor)
    try:
        shutil.copyfile(_ruta(archivo), nombre)
        yield nombre
    finally:
        Path(nombre).unlink(missing_ok=True)
