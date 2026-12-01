"""Listas de reproducción (sin Qt).

Idea: en vez de pedirle a yt-dlp "descarga la lista" (bajaría los vídeos uno tras otro
dentro de UNA sola descarga, sin que podamos cancelarlos por separado), le pedimos
solo el ÍNDICE de la lista: título y enlace de cada vídeo. Luego la interfaz mete
cada vídeo en la cola como una descarga normal.
"""
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from yt_dlp import YoutubeDL
from yt_dlp.utils import sanitize_filename

from descargador.motor.descarga import _opciones_comunes, con_o_sin_cookies


@dataclass
class Entrada:
    url: str
    titulo: str


@dataclass
class Lista:
    titulo: str
    entradas: list[Entrada]
    es_lista: bool = True   # False si el enlace resultó ser un solo vídeo


def tipo_enlace(url: str) -> str:
    """Mira solo el TEXTO del enlace (sin conectarse) y devuelve:

    - "lista":          una lista o un canal       (youtube.com/playlist?list=..., /@canal)
    - "video_en_lista": un vídeo abierto desde una lista (watch?v=...&list=...)
    - "video":          cualquier otra cosa

    urlparse divide el enlace en partes; parse_qs convierte "?v=abc&list=xyz"
    en el diccionario {"v": ["abc"], "list": ["xyz"]}.
    """
    partes = urlparse(url)
    host = partes.netloc.lower()
    if "youtube.com" not in host and "youtu.be" not in host:
        return "video"

    consulta = parse_qs(partes.query)
    ruta = partes.path
    es_video = "v" in consulta or "youtu.be" in host or ruta.startswith("/shorts/")
    if "list" in consulta:
        return "video_en_lista" if es_video else "lista"
    if ruta.startswith(("/playlist", "/@", "/channel/", "/c/", "/user/")):
        return "lista"
    return "video"


def leer_lista(url: str) -> Lista:
    """Devuelve el índice de la lista SIN descargar ningún vídeo.

    extract_flat="in_playlist" le dice a yt-dlp: "de los elementos de la lista, dame
    solo lo básico (enlace y título), no analices cada vídeo". Por eso tarda segundos
    aunque la lista tenga cientos de vídeos.

    OJO: bloquea mientras consulta YouTube; desde la interfaz, llamarla en otro hilo.
    """
    def preguntar(opciones: dict) -> dict:
        with YoutubeDL(opciones) as ydl:
            return ydl.extract_info(url, download=False)
    info = con_o_sin_cookies(preguntar, {**_opciones_comunes(), "extract_flat": "in_playlist"})

    if info.get("_type") != "playlist":
        # Resultó ser un solo vídeo: lo devolvemos como una lista de uno.
        titulo = info.get("title") or url
        return Lista(titulo, [Entrada(url, titulo)], es_lista=False)

    entradas = list(_aplanar(info.get("entries") or []))
    return Lista(info.get("title") or "Lista", entradas)


def _aplanar(elementos):
    """Recorre los elementos de una lista y "produce" (yield) solo los vídeos.

    Un canal sin pestaña (youtube.com/@canal) devuelve sus pestañas -Vídeos, Shorts...-
    como listas DENTRO de la lista. Si un elemento es a su vez una lista, la función se
    llama a sí misma sobre él (recursión) hasta llegar a los vídeos.

    "yield" convierte la función en un GENERADOR: va entregando los vídeos de uno en
    uno, sin tener que juntarlos antes en una lista intermedia.
    """
    for e in elementos:
        if not e:                  # yt-dlp pone None en los huecos que no pudo leer
            continue
        if e.get("_type") == "playlist":
            yield from _aplanar(e.get("entries") or [])
            continue
        enlace = e.get("url") or e.get("webpage_url")
        if not enlace:
            continue
        titulo = e.get("title") or enlace
        # Los vídeos privados o borrados siguen en la lista pero no se pueden bajar.
        if titulo in ("[Private video]", "[Deleted video]"):
            continue
        yield Entrada(enlace, titulo)


def carpeta_para_lista(carpeta: Path, titulo_lista: str) -> Path:
    """Los vídeos de una lista van a una subcarpeta con su nombre.

    sanitize_filename (de yt-dlp) quita los caracteres que Windows no admite en un
    nombre de carpeta, como : ? * " < > |  — p. ej. "Música: lo mejor?" -> "Música： lo mejor？".
    """
    return carpeta / sanitize_filename(titulo_lista)
