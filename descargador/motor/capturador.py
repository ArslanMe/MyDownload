"""Capturador de enlaces, como el de JDownloader (sin Qt).

Dos fases:
  1. capturar(url): mira qué hay en el enlace.
       - Vídeo o lista de una web que yt-dlp conoce -> sus vídeos.
       - Enlace directo a un archivo                 -> ese archivo.
       - Página web                                  -> todos los archivos y vídeos que
                                                        enlaza (lee su HTML).
  2. comprobar(enlace): pregunta al servidor el tamaño y si el archivo sigue en línea,
     SIN descargarlo (petición HEAD). La interfaz lo hace con muchos a la vez.
"""
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.error import HTTPError
from urllib.parse import unquote, urldefrag, urljoin, urlparse

from descargador.motor import archivo
from descargador.motor.descarga import es_sitio_de_video, id_de_video, info_de_video
from descargador.motor.listas import leer_lista, tipo_enlace

# Tipos de archivo según su extensión. Es lo que verá el usuario en la columna "Tipo".
TIPOS = {
    "Vídeo": {"mp4", "mkv", "webm", "avi", "mov", "wmv", "flv", "m4v", "mpg", "mpeg", "3gp", "ts"},
    "Audio": {"mp3", "m4a", "aac", "flac", "wav", "ogg", "opus", "wma"},
    "Documento": {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp",
                  "txt", "rtf", "csv", "epub", "mobi"},
    "Imagen": {"jpg", "jpeg", "png", "gif", "webp", "bmp", "svg", "ico", "tif", "tiff", "avif"},
    "Comprimido": {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "zst", "iso", "cab"},
    "Ejecutable": {"exe", "msi", "msix", "appx", "bat", "cmd", "apk", "dmg", "deb", "rpm",
                   "appimage", "jar"},
    "Subtítulo": {"srt", "vtt", "ass", "ssa", "sub"},
}
# Al revés: extensión -> tipo ({"mp4": "Vídeo", "pdf": "Documento", ...}).
# Es un "dict comprehension": un bucle que construye un diccionario en una línea.
TIPO_DE_EXTENSION = {ext: tipo for tipo, exts in TIPOS.items() for ext in exts}
TIPO_VIDEO_WEB = "Vídeo web"   # p. ej. un enlace de YouTube: lo baja yt-dlp
TIPO_OTRO = "Otro"

MAX_HTML = 5 * 1024 * 1024     # no leemos páginas de más de 5 MB
TIEMPO_COMPROBACION = 15       # segundos de espera por cada comprobación


@dataclass
class Enlace:
    url: str
    nombre: str
    tipo: str
    servidor: str
    tamano: int | None = None          # bytes; None = desconocido
    disponible: bool | None = None     # True en línea, False fuera de línea, None sin comprobar
    detalle: str = ""                  # p. ej. el error si está fuera de línea

    @property
    def es_video_web(self) -> bool:
        return self.tipo == TIPO_VIDEO_WEB


@dataclass
class Captura:
    """El resultado de analizar un enlace: un "paquete" con su título y sus enlaces."""
    titulo: str
    enlaces: list[Enlace] = field(default_factory=list)
    es_lista: bool = False      # True si es una lista de reproducción (irá a una subcarpeta)


# --------------------------------------------------------------------------
# Fase 1: ¿qué hay en este enlace?
# --------------------------------------------------------------------------

def capturar(url: str) -> Captura:
    """OJO: se conecta a internet; desde la interfaz, llamarla en otro hilo."""
    # Listas y canales de YouTube: reutilizamos lo que ya hace listas.py.
    if tipo_enlace(url) == "lista":
        lista = leer_lista(url)
        return Captura(lista.titulo,
                       [_enlace_video(e.url, e.titulo) for e in lista.entradas],
                       es_lista=lista.es_lista)

    # Un vídeo de una web conocida: no hace falta conectarse para saber qué es.
    if es_sitio_de_video(url):
        return Captura(url, [_enlace_video(url, url)])

    respuesta = archivo.abrir(url)
    with respuesta:
        if not archivo.es_pagina_web(respuesta):
            # Enlace directo a un archivo: un paquete con ese único archivo, que ya
            # podemos dar por comprobado porque acabamos de recibir sus cabeceras.
            enlace = _enlace_archivo(respuesta.url)
            _rellenar_con_cabeceras(enlace, respuesta)
            return Captura(enlace.nombre, [enlace])

        # Página web: leemos su HTML y buscamos enlaces dentro.
        codificacion = respuesta.headers.get_content_charset() or "utf-8"
        html = respuesta.read(MAX_HTML).decode(codificacion, errors="replace")
        url_final = respuesta.url          # tras redirecciones: base para enlaces relativos

    lector = _LectorDeEnlaces()
    lector.feed(html)
    base = urljoin(url_final, lector.base) if lector.base else url_final

    enlaces, vistos = [], set()
    for bruto in lector.enlaces:
        # urljoin convierte enlaces relativos en absolutos:
        #   base "https://web.com/descargas/" + "app.exe"  -> "https://web.com/descargas/app.exe"
        #   base "https://web.com/descargas/" + "/doc.pdf" -> "https://web.com/doc.pdf"
        # urldefrag quita el "#seccion" del final, que no cambia el archivo.
        absoluto = urldefrag(urljoin(base, bruto.strip()))[0]
        if not absoluto.startswith(("http://", "https://")):
            continue  # mailto:, javascript:...
        enlace = _clasificar(absoluto)
        if enlace is None:
            continue
        # Para los vídeos, la "identidad" es el id del vídeo (embed y watch son el
        # mismo); para los archivos, el propio enlace.
        clave = id_de_video(absoluto) if enlace.es_video_web else absoluto
        if clave in vistos:
            continue
        vistos.add(clave)
        enlaces.append(enlace)

    return Captura(lector.titulo.strip() or urlparse(url_final).netloc, enlaces)


class _LectorDeEnlaces(HTMLParser):
    """HTMLParser (de la biblioteca estándar) lee el HTML etiqueta a etiqueta y llama
    a nuestros métodos. Nosotros solo apuntamos los atributos que llevan enlaces."""

    # etiqueta -> atributos que nos interesan
    ATRIBUTOS = {"a": ("href",), "img": ("src",), "source": ("src",), "video": ("src",),
                 "audio": ("src",), "track": ("src",), "iframe": ("src",), "embed": ("src",)}

    def __init__(self) -> None:
        super().__init__()
        self.enlaces: list[str] = []
        self.titulo = ""
        self.base = ""
        self._dentro_de_title = False

    def handle_starttag(self, etiqueta, atributos):
        # atributos llega como lista de pares: [("href", "app.exe"), ("class", "btn")]
        valores = dict(atributos)
        if etiqueta == "base" and valores.get("href"):
            self.base = valores["href"]   # <base href="..."> cambia la base de los relativos
        elif etiqueta == "title":
            self._dentro_de_title = True
        for nombre in self.ATRIBUTOS.get(etiqueta, ()):
            if valores.get(nombre):
                self.enlaces.append(valores[nombre])

    def handle_endtag(self, etiqueta):
        if etiqueta == "title":
            self._dentro_de_title = False

    def handle_data(self, texto):
        if self._dentro_de_title:
            self.titulo += texto


def _clasificar(url: str) -> Enlace | None:
    """Decide si un enlace de la página merece aparecer. Nos quedamos con:
      - vídeos de webs que yt-dlp conoce (p. ej. un YouTube incrustado);
      - enlaces cuya extensión es de un tipo de archivo conocido.
    Lo demás (otras páginas, el menú de la web...) se ignora: si no, una página normal
    nos daría cientos de enlaces inútiles."""
    if es_sitio_de_video(url):
        return _enlace_video(url, url)
    enlace = _enlace_archivo(url)
    return enlace if enlace.tipo != TIPO_OTRO else None


def _enlace_video(url: str, titulo: str) -> Enlace:
    return Enlace(url=url, nombre=titulo, tipo=TIPO_VIDEO_WEB, servidor=_servidor(url))


def _enlace_archivo(url: str) -> Enlace:
    # PurePosixPath sirve para trocear la ruta del enlace: ".../setup.EXE" -> sufijo ".EXE"
    ruta = PurePosixPath(unquote(urlparse(url).path))
    extension = ruta.suffix.lower().lstrip(".")
    return Enlace(url=url, nombre=ruta.name or url, servidor=_servidor(url),
                  tipo=TIPO_DE_EXTENSION.get(extension, TIPO_OTRO))


def _servidor(url: str) -> str:
    host = urlparse(url).hostname or ""
    return host.removeprefix("www.")


def capturar_varios(urls: list[str]) -> Captura:
    """Varios enlaces de golpe (p. ej. un texto copiado con 10 enlaces): los analiza uno
    a uno y junta todo en UN paquete. Si uno falla, aparece como "Fuera de línea" con
    su error, en vez de estropear los demás."""
    enlaces, vistos = [], set()
    for url in urls:
        try:
            encontrados = capturar(url).enlaces
        except Exception as error:  # noqa: BLE001 - lo mostramos en su fila
            mensaje = str(error).replace("ERROR: ", "").strip() or type(error).__name__
            encontrados = [Enlace(url, url, TIPO_OTRO, _servidor(url), disponible=False,
                                  detalle=mensaje.splitlines()[0])]
        for enlace in encontrados:
            clave = (id_de_video(enlace.url) if enlace.es_video_web else None) or enlace.url
            if clave not in vistos:
                vistos.add(clave)
                enlaces.append(enlace)
    return Captura(f"{len(urls)} enlaces", enlaces)


# Un enlace dentro de un texto: empieza por http(s):// y sigue hasta un espacio,
# comillas o < >. [^...] significa "cualquier carácter EXCEPTO estos".
_PATRON_URL = re.compile(r"""https?://[^\s<>"'`]+""")


def extraer_enlaces(texto: str) -> list[str]:
    """Saca todos los enlaces de un texto, sin repetir y en orden.

    Quita la puntuación que suele quedar pegada al final cuando el enlace va dentro
    de una frase: "mira https://web.com/app.exe." -> "https://web.com/app.exe".
    """
    enlaces = []
    for url in _PATRON_URL.findall(texto):
        url = url.rstrip(".,;:!?)]}")
        if url not in enlaces:
            enlaces.append(url)
    return enlaces


def parece_descargable(url: str) -> bool:
    """¿Merece la pena capturar este enlace AUTOMÁTICAMENTE (desde el portapapeles)?

    Sí: vídeos y listas de webs que yt-dlp conoce, y enlaces a archivos de tipo
    conocido. No: cualquier otra página (una noticia, un buscador...). Si no, cada
    enlace que copiaras para otra cosa acabaría en el capturador. Solo mira el texto
    del enlace: no se conecta a nada.
    """
    if tipo_enlace(url) != "video" or es_sitio_de_video(url):
        return True
    return _enlace_archivo(url).tipo != TIPO_OTRO


def estado_de(enlace: Enlace) -> str:
    """Texto de disponibilidad para agrupar en el panel Vistas."""
    if enlace.disponible is None:
        return "Sin comprobar"
    return "En línea" if enlace.disponible else "Fuera de línea"


# --------------------------------------------------------------------------
# Fase 2: tamaño y disponibilidad (sin descargar)
# --------------------------------------------------------------------------

def comprobar(enlace: Enlace) -> Enlace:
    """Rellena tamaño y disponibilidad preguntando SOLO las cabeceras (HEAD).

    Algunos servidores no aceptan HEAD (responden 405 o 403). Entonces pedimos con GET
    pero cerramos la conexión nada más recibir las cabeceras: el archivo no llega a bajar.
    """
    if enlace.es_video_web:
        return _comprobar_video(enlace)
    try:
        try:
            respuesta = archivo.abrir(enlace.url, "HEAD", TIEMPO_COMPROBACION)
        except HTTPError as error:
            if error.code not in (403, 405, 501):
                raise
            respuesta = archivo.abrir(enlace.url, "GET", TIEMPO_COMPROBACION)
        with respuesta:
            _rellenar_con_cabeceras(enlace, respuesta)
    except HTTPError as error:
        enlace.disponible, enlace.detalle = False, f"Error {error.code}: {error.reason}"
    except OSError as error:  # sin conexión, nombre de servidor que no existe, tiempo agotado...
        enlace.disponible, enlace.detalle = False, str(getattr(error, "reason", error))
    return enlace


def _comprobar_video(enlace: Enlace) -> Enlace:
    """Para un vídeo, yt-dlp nos dice si existe y su título. El tamaño no lo damos:
    depende de la calidad que se elija al descargar.

    Solo lo hacemos con vídeos sueltos (sin título todavía). Los de una lista ya traen
    título, y analizar 2000 vídeos uno a uno tardaría muchísimo."""
    if enlace.nombre != enlace.url:
        return enlace
    try:
        info = info_de_video(enlace.url)
    except Exception as error:  # noqa: BLE001 - yt-dlp lanza varios tipos de error
        enlace.disponible = False
        enlace.detalle = str(error).replace("ERROR: ", "").strip().splitlines()[0]
    else:
        enlace.disponible = True
        enlace.nombre = info.get("title") or enlace.nombre
    return enlace


def _rellenar_con_cabeceras(enlace: Enlace, respuesta) -> None:
    enlace.disponible = True
    longitud = respuesta.headers.get("Content-Length")
    enlace.tamano = int(longitud) if longitud and longitud.isdigit() else None
    # El servidor puede proponer un nombre mejor (Content-Disposition) que el del enlace.
    nombre = archivo.nombre_de_archivo(respuesta)
    if nombre and nombre != "descarga":
        enlace.nombre = nombre
    if enlace.tipo == TIPO_OTRO:
        # Sin extensión reconocible: lo deducimos del nombre nuevo o del Content-Type
        # (p. ej. "application/pdf" -> "pdf", "image/png" -> "png").
        extension = PurePosixPath(enlace.nombre).suffix.lower().lstrip(".")
        if extension not in TIPO_DE_EXTENSION:
            extension = respuesta.headers.get_content_subtype()
        enlace.tipo = TIPO_DE_EXTENSION.get(extension, TIPO_OTRO)


def formatear_tamano(bytes_: int | None) -> str:
    """1536000 -> '1.5 MB'. Usamos 1024 como Windows, no 1000."""
    if bytes_ is None:
        return "—"
    valor = float(bytes_)
    for unidad in ("B", "KB", "MB", "GB"):
        if valor < 1024:
            return f"{valor:.0f} {unidad}" if unidad == "B" else f"{valor:.1f} {unidad}"
        valor /= 1024
    return f"{valor:.1f} TB"
