"""Categorías de la lista de descargas, como las de IDM (sin Qt).

    Todas las descargas   12
    Sin terminar           3     <- por estado
    Terminadas             9
    Vídeo                  5     <- por tipo de archivo
    Música                 2
    ...

Cada descarga cae en UNA categoría de tipo, según su extensión (reutilizamos la tabla
del capturador) o, si la baja yt-dlp, según la calidad elegida (MP3 -> Música).
"""
from functools import lru_cache
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

from descargador.historial import Descarga
from descargador.motor.capturador import TIPO_DE_EXTENSION
from descargador.motor.descarga import es_sitio_de_video
from descargador.idioma import N_

# Categorías especiales (por estado). Las claves son internas; los textos, lo que se ve.
TODAS, SIN_TERMINAR, TERMINADAS = "todas", "sin_terminar", "terminadas"
POR_ESTADO = {TODAS: N_("Todas las descargas"), SIN_TERMINAR: N_("Sin terminar"),
              TERMINADAS: N_("Terminadas")}

# Categorías por tipo, en el orden en que se muestran.
# (Son claves internas Y el texto que se ve: N_ las marca para traducirlas al mostrarlas.)
POR_TIPO = [N_("Vídeo"), N_("Música"), N_("Documentos"), N_("Programas"), N_("Comprimidos"),
            N_("Imágenes"), N_("Otros")]

# Tipo de archivo del capturador -> categoría de la lista.
_DE_TIPO = {"Vídeo": "Vídeo", "Audio": "Música", "Documento": "Documentos",
            "Subtítulo": "Documentos", "Ejecutable": "Programas",
            "Comprimido": "Comprimidos", "Imagen": "Imágenes"}


def categoria_de(d: Descarga) -> str:
    """La categoría de tipo de una descarga."""
    if not d.directo and _es_de_yt_dlp(d):
        return "Música" if d.formato in ("mp3", "propio_audio") else "Vídeo"
    # Archivo normal: por la extensión del nombre (o del enlace, si aún no hay nombre).
    for texto in (d.nombre, unquote(urlparse(d.url).path)):
        extension = PurePosixPath(texto).suffix.lower().lstrip(".")
        if extension in TIPO_DE_EXTENSION:
            return _DE_TIPO.get(TIPO_DE_EXTENSION[extension], "Otros")
    return "Otros"


def pertenece(d: Descarga, categoria: str) -> bool:
    """¿Se ve esta descarga cuando está elegida la categoría `categoria`?"""
    if categoria == TODAS:
        return True
    if categoria == TERMINADAS:
        return d.estado == "completada"
    if categoria == SIN_TERMINAR:
        return d.estado != "completada"
    return categoria_de(d) == categoria


def _es_de_yt_dlp(d: Descarga) -> bool:
    if d.es_video is not None:
        return d.es_video      # lo normal: se apuntó al añadir la descarga
    return _es_sitio_de_video(d.url)


@lru_cache(maxsize=4096)
def _es_sitio_de_video(url: str) -> bool:
    """Solo para descargas antiguas sin "es_video". Preguntarle a yt-dlp cuesta ~2 ms
    (recorre ~1800 extractores); lru_cache recuerda la respuesta de cada enlace, así que
    cada uno se calcula una sola vez aunque recontemos las categorías mil veces."""
    return es_sitio_de_video(url)
