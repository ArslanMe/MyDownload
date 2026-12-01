"""Páginas de descarga: encontrar el archivo detrás de un botón "Descargar" (sin Qt).

Muchas webs de archivos (MediaFire y similares) no dan el enlace directo: dan una
PÁGINA con un botón "Download". Si pegas esa página, lo que hay que bajar es el archivo
al que apunta el botón. Este módulo lo busca en el HTML:

  1. Webs conocidas, con su regla exacta:
       MediaFire: <a id="downloadButton" href="https://download1503.mediafire.com/...">
       (a veces el enlace va "escondido" en base64 en data-scrambled-url).
  2. Cualquier otra web: el enlace que PARECE el botón de descarga:
       - lleva el atributo "download" (<a href="..." download>), o
       - su texto, id, clase o descripción dicen "download" / "descargar",
     y apunta a un archivo de un tipo conocido (.zip, .rar, .exe, .pdf...). Así no
     confundimos el botón con "Descargar la app" o con el menú de la web.

Además, algunas webs están detrás de Cloudflare, que a veces pide comprobar que eres
una persona (una página "Just a moment..." que necesita JavaScript). Un programa no
puede pasar esa comprobación; es_comprobacion_cloudflare() lo detecta para explicarlo.
"""
import base64
import binascii
import re
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urldefrag, urljoin, urlparse

from descargador.idioma import tr

_PALABRAS = re.compile(r"download|descarg", re.IGNORECASE)


class _LectorDeBotones(HTMLParser):
    """Guarda cada <a> con sus atributos y su texto: [(atributos, texto), ...]."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.enlaces: list[tuple[dict[str, str], str]] = []
        self._actual: tuple[dict[str, str], list[str]] | None = None

    def handle_starttag(self, etiqueta, atributos):
        if etiqueta == "a":
            self._actual = ({k: v or "" for k, v in atributos}, [])

    def handle_data(self, datos):
        if self._actual is not None:
            self._actual[1].append(datos)

    def handle_endtag(self, etiqueta):
        if etiqueta == "a" and self._actual is not None:
            atributos, texto = self._actual
            self.enlaces.append((atributos, " ".join("".join(texto).split())))
            self._actual = None


def _absoluto(base: str, enlace: str) -> str | None:
    if not enlace:
        return None
    absoluto = urldefrag(urljoin(base, enlace.strip()))[0]
    return absoluto if absoluto.startswith(("http://", "https://")) else None


def _de_mediafire(url: str, enlaces) -> str | None:
    for atributos, _ in enlaces:
        if atributos.get("id") != "downloadButton":
            continue
        if (directo := _absoluto(url, atributos.get("href", ""))) is not None:
            return directo
        escondido = atributos.get("data-scrambled-url", "")
        try:
            return _absoluto(url, base64.b64decode(escondido).decode("utf-8"))
        except (binascii.Error, ValueError):
            return None
    return None


def _boton_de_descarga(url: str, enlaces) -> str | None:
    # Importado aquí: capturador -> descarga -> paginas -> capturador sería un ciclo.
    from descargador.motor.capturador import TIPO_OTRO, _enlace_archivo
    candidatos = []
    for atributos, texto in enlaces:
        absoluto = _absoluto(url, atributos.get("href", ""))
        if absoluto is None or absoluto == urldefrag(url)[0]:
            continue
        descripcion = " ".join([texto, atributos.get("id", ""), atributos.get("class", ""),
                                atributos.get("aria-label", ""), atributos.get("title", "")])
        con_atributo = "download" in atributos
        if not (con_atributo or _PALABRAS.search(descripcion)):
            continue
        if _enlace_archivo(absoluto).tipo == TIPO_OTRO and not con_atributo:
            continue    # "Descargar" que lleva a otra página, no a un archivo
        # Primero los que llevan el atributo "download" (lo más claro); luego en orden.
        candidatos.append((0 if con_atributo else 1, len(candidatos), absoluto))
    return min(candidatos)[2] if candidatos else None


def _es_mediafire(url: str) -> bool:
    servidor = (urlparse(url).hostname or "").lower()
    return servidor == "mediafire.com" or servidor.endswith(".mediafire.com")


def enlace_directo(url: str, html: str) -> str | None:
    """El enlace del archivo que se descarga desde esta página, o None si no se ve."""
    lector = _LectorDeBotones()
    lector.feed(html)
    if _es_mediafire(url):
        if (directo := _de_mediafire(url, lector.enlaces)) is not None:
            return directo
    return _boton_de_descarga(url, lector.enlaces)


def es_comprobacion_cloudflare(error: HTTPError) -> bool:
    """¿Es la página de Cloudflare que pide comprobar que eres una persona?"""
    cabeceras = error.headers or {}
    return error.code in (403, 429, 503) and (
        cabeceras.get("cf-mitigated", "").lower() == "challenge"
        or "cloudflare" in cabeceras.get("Server", "").lower())


def error_cloudflare() -> ValueError:
    return ValueError(tr(
        "La web pide comprobar en el navegador que eres una persona (Cloudflare). Ábrela en "
        "el navegador (botón derecho → «Abrir en el navegador») y descárgala desde allí con "
        "la extensión: botón derecho sobre el botón de descarga → «Descargar enlace con el "
        "Descargador»"))
