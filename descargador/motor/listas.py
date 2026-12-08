"""Listas de reproducción (sin Qt).

Idea: en vez de pedirle a yt-dlp "descarga la lista" (bajaría los vídeos uno tras otro
dentro de UNA sola descarga, sin que podamos cancelarlos por separado), le pedimos
solo el ÍNDICE de la lista: título y enlace de cada vídeo. Luego la interfaz mete
cada vídeo en la cola como una descarga normal.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from yt_dlp import YoutubeDL
from yt_dlp.utils import sanitize_filename

from descargador.motor.descarga import _opciones_comunes, con_o_sin_cookies
from descargador.idioma import N_, tr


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
    info = _indice(url)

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


def _indice(url: str) -> dict:
    """El índice "plano" de una lista, un canal o una pestaña de canal (ver leer_lista)."""
    def preguntar(opciones: dict) -> dict:
        with YoutubeDL(opciones) as ydl:
            return ydl.extract_info(url, download=False)
    return con_o_sin_cookies(preguntar, {**_opciones_comunes(), "extract_flat": "in_playlist"})


# --------------------------------------------------------------------------------------
# Canales: sus vídeos, shorts, directos y listas, cada cosa en su sitio
# --------------------------------------------------------------------------------------

# Un canal: youtube.com/@nombre, /channel/UC..., /c/nombre o /user/nombre, SIN pestaña
# (si el enlace ya es una pestaña concreta, p. ej. /@nombre/videos, es una lista normal).
_CANAL = re.compile(r"^https?://(?:www\.|m\.)?youtube\.com/(@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+)"
                    r"(?:/(?:featured|home))?/?(?:[?#].*)?$", re.IGNORECASE)

# Las pestañas que miramos, en este orden: (final del enlace, nombre de la sección).
SECCIONES = [("videos", N_("Vídeos")), ("shorts", N_("Shorts")), ("streams", N_("Directos")),
             ("playlists", N_("Listas de reproducción"))]


@dataclass
class Seccion:
    titulo: str                     # "Vídeos", "Shorts"... (en español: tr() al mostrarlo)
    entradas: list[Entrada] = field(default_factory=list)
    son_listas: bool = False        # True en "Listas de reproducción": cada entrada es una lista


@dataclass
class Canal:
    titulo: str
    secciones: list[Seccion]


def es_canal(url: str) -> bool:
    return _CANAL.match(url.strip()) is not None


def leer_canal(url: str) -> Canal:
    """Las secciones de un canal, cada una con su índice. Una sección que el canal no
    tiene (muchos no tienen Shorts o Directos) simplemente no aparece.

    OJO: varias consultas a YouTube (una por pestaña); desde la interfaz, en otro hilo."""
    base = "https://www.youtube.com/" + _CANAL.match(url.strip()).group(1)
    titulo, secciones = "", []
    for pestana, nombre in SECCIONES:
        try:
            info = _indice(f"{base}/{pestana}")
        except Exception:  # noqa: BLE001 - "este canal no tiene pestaña de shorts", etc.
            continue
        titulo = titulo or info.get("channel") or info.get("uploader") or ""
        if pestana == "playlists":
            # Aquí cada elemento es una LISTA (no un vídeo): la guardamos tal cual.
            listas = [Entrada(e.get("url") or e.get("webpage_url"), e.get("title") or "")
                      for e in info.get("entries") or [] if e and (e.get("url") or e.get("webpage_url"))]
            if listas:
                secciones.append(Seccion(nombre, listas, son_listas=True))
            continue
        entradas = list(_aplanar(info.get("entries") or []))
        if entradas:
            secciones.append(Seccion(nombre, entradas))
    if not secciones:
        raise ValueError(tr("No se encontró nada que descargar en este canal"))
    return Canal(titulo or base.rsplit("/", 1)[-1], secciones)


def carpeta_para_lista(carpeta: Path, titulo_lista: str) -> Path:
    """Los vídeos de una lista van a una subcarpeta con su nombre.

    sanitize_filename (de yt-dlp) quita los caracteres que Windows no admite en un
    nombre de carpeta, como : ? * " < > |  — p. ej. "Música: lo mejor?" -> "Música： lo mejor？".
    """
    return carpeta / sanitize_filename(titulo_lista)
