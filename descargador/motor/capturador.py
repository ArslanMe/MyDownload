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
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.error import HTTPError
from urllib.parse import unquote, urldefrag, urljoin, urlparse

from descargador.motor import archivo
from descargador.motor.descarga import (es_sitio_de_video, explicar_error, id_de_video,
                                         info_de_video)
from descargador.motor.listas import es_canal, leer_canal, leer_lista, tipo_enlace
from descargador.idioma import N_, tr

# Tipos de archivo según su extensión. Es lo que verá el usuario en la columna "Tipo".
TIPOS = {
    N_("Vídeo"): {"mp4", "mkv", "webm", "avi", "mov", "wmv", "flv", "m4v", "mpg", "mpeg", "3gp", "ts"},
    N_("Audio"): {"mp3", "m4a", "aac", "flac", "wav", "ogg", "opus", "wma"},
    N_("Documento"): {"pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp",
                  "txt", "rtf", "csv", "epub", "mobi"},
    N_("Imagen"): {"jpg", "jpeg", "png", "gif", "webp", "bmp", "svg", "ico", "tif", "tiff", "avif"},
    N_("Comprimido"): {"zip", "rar", "7z", "tar", "gz", "bz2", "xz", "zst", "iso", "cab"},
    N_("Ejecutable"): {"exe", "msi", "msix", "appx", "bat", "cmd", "apk", "dmg", "deb", "rpm",
                   "appimage", "jar"},
    N_("Subtítulo"): {"srt", "vtt", "ass", "ssa", "sub"},
}
# Al revés: extensión -> tipo ({"mp4": "Vídeo", "pdf": "Documento", ...}).
# Es un "dict comprehension": un bucle que construye un diccionario en una línea.
TIPO_DE_EXTENSION = {ext: tipo for tipo, exts in TIPOS.items() for ext in exts}
TIPO_VIDEO_WEB = N_("Vídeo web")   # p. ej. un enlace de YouTube: lo baja yt-dlp
TIPO_OTRO = N_("Otro")
TIPO_ARCHIVO = N_("Archivo")       # cualquier archivo de una Release o de una carpeta
TIPO_LISTA = N_("Lista de reproducción")   # una lista entera (de un canal): se lee al añadirla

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
    huella: str = ""                   # SHA-256 publicado (p. ej. en una Release de GitHub)
    carpeta_relativa: str = ""         # subcarpeta dentro del paquete ("Index of": su árbol)
    ya_en_lista: bool = False          # ya está en la lista de descargas (lo marca la interfaz)
    # La sesión del navegador para este enlace (la manda la extensión al capturar una
    # página): sirve para comprobarlo y, luego, para descargarlo. Solo en memoria.
    referer: str = ""
    cookies: str = ""

    @property
    def es_video_web(self) -> bool:
        return self.tipo == TIPO_VIDEO_WEB


@dataclass
class Captura:
    """El resultado de analizar un enlace: un "paquete" con su título y sus enlaces."""
    titulo: str
    enlaces: list[Enlace] = field(default_factory=list)
    es_lista: bool = False      # True si va a una subcarpeta con el título (listas, carpetas)
    # Si viene repartida en varios paquetes (las secciones de un canal): [(título, índices
    # de sus enlaces)]. None = un solo paquete (o los que salgan de agrupar volúmenes).
    grupos: list[tuple[str, list[int]]] | None = None


# --------------------------------------------------------------------------
# Fase 1: ¿qué hay en este enlace?
# --------------------------------------------------------------------------

def capturar(url: str) -> Captura:
    """OJO: se conecta a internet; desde la interfaz, llamarla en otro hilo."""
    # Una Release de GitHub: sus archivos vienen de la API, con tamaño y huella.
    if (release := _RELEASE_GITHUB.match(url)) is not None:
        return _capturar_release(*release.groups())
    # Un canal entero: un paquete por sección (Vídeos, Shorts, Directos, Listas).
    if es_canal(url):
        return _capturar_canal(url)
    # Listas (y pestañas concretas de un canal): reutilizamos lo que ya hace listas.py.
    if tipo_enlace(url) == "lista":
        lista = leer_lista(url)
        return Captura(lista.titulo,
                       [_enlace_video(e.url, e.titulo) for e in lista.entradas],
                       es_lista=lista.es_lista)

    # Un vídeo de una web conocida: no hace falta conectarse para saber qué es.
    if es_sitio_de_video(url):
        return Captura(url, [_enlace_video(url, url)])

    # (Importado aquí y no arriba: paginas.py usa este módulo, y al revés daría un ciclo.)
    from descargador.motor import paginas
    try:
        respuesta = archivo.abrir(url)
    except HTTPError as error:
        if paginas.es_comprobacion_cloudflare(error):
            raise paginas.error_cloudflare() from error
        raise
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
    if _ES_LISTADO.match(lector.titulo):
        # La página que un servidor genera para una carpeta ("Index of /pub/"): no es una
        # página normal, sino el contenido de la carpeta. La recorremos entera.
        return _capturar_carpeta(url_final, lector)
    base = urljoin(url_final, lector.base) if lector.base else url_final
    # urljoin convierte enlaces relativos en absolutos:
    #   base "https://web.com/descargas/" + "app.exe"  -> "https://web.com/descargas/app.exe"
    #   base "https://web.com/descargas/" + "/doc.pdf" -> "https://web.com/doc.pdf"
    absolutos = [urljoin(base, bruto.strip()) for bruto in lector.enlaces]
    # El archivo del botón "Descargar" (en MediaFire puede no verse como enlace normal).
    if (directo := paginas.enlace_directo(url_final, html)) is not None:
        absolutos.insert(0, directo)
    return capturar_enlaces(lector.titulo.strip() or urlparse(url_final).netloc, absolutos)


def capturar_enlaces(titulo: str, urls: list[str]) -> Captura:
    """Un paquete con los enlaces descargables de una lista YA sacada de una página (la
    que lee capturar(), o la que manda la extensión del navegador, que ve la página tal
    cual la tienes abierta). NO se conecta a nada: solo mira cada enlace."""
    enlaces, vistos = [], set()
    for url in urls:
        # urldefrag quita el "#seccion" del final, que no cambia el archivo.
        absoluto = urldefrag(url.strip())[0]
        if not absoluto.startswith(("http://", "https://")):
            continue  # mailto:, javascript:...
        enlace = _clasificar(absoluto)
        if enlace is None or _es_navegacion(absoluto):
            continue
        # Para los vídeos, la "identidad" es el id del vídeo (embed y watch son el
        # mismo); para los archivos, el propio enlace.
        clave = id_de_video(absoluto) if enlace.es_video_web else absoluto
        if clave in vistos:
            continue
        vistos.add(clave)
        enlaces.append(enlace)
    return Captura(titulo, enlaces)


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


# --------------------------------------------------------------------------
# Releases de GitHub
# --------------------------------------------------------------------------

API_GITHUB = "https://api.github.com"
# github.com/<dueño>/<repo>/releases/tag/<etiqueta>   o   .../releases/latest
# (?:...) agrupa sin "capturar"; los (...) normales sí se capturan: dueño, repo, etiqueta.
_RELEASE_GITHUB = re.compile(
    r"^https?://github\.com/([^/]+)/([^/]+)/releases/(?:tag/([^/?#]+)|latest)/?(?:[?#].*)?$")


def _capturar_release(dueno: str, repo: str, etiqueta: str | None) -> Captura:
    """Los archivos de una Release, con su tamaño y su huella SHA-256 (la API de GitHub
    la publica): al descargarlos se comprobará que llegan íntegros."""
    ruta = f"tags/{etiqueta}" if etiqueta else "latest"
    respuesta = archivo.abrir(f"{API_GITHUB}/repos/{dueno}/{repo}/releases/{ruta}",
                              cabeceras={"Accept": "application/vnd.github+json"})
    with respuesta:
        datos = json.load(respuesta)
    enlaces = []
    for a in datos.get("assets") or []:
        enlace = _enlace_archivo(a["browser_download_url"])
        enlace.nombre = a.get("name") or enlace.nombre
        enlace.tamano = a.get("size")
        enlace.disponible = True          # la API lo acaba de listar: no hace falta comprobarlo
        digest = a.get("digest") or ""
        if digest.startswith("sha256:"):
            enlace.huella = digest.removeprefix("sha256:")
        if enlace.tipo == TIPO_OTRO:
            enlace.tipo = TIPO_ARCHIVO    # en una Release todo es descargable, aunque sea raro
        enlaces.append(enlace)
    titulo = f"{repo} {datos.get('tag_name') or etiqueta or ''}".strip()
    return Captura(titulo, enlaces)


# --------------------------------------------------------------------------
# Carpetas de un servidor ("Index of /pub/")
# --------------------------------------------------------------------------

# El título que ponen Apache, nginx, IIS o el servidor de Python a estas páginas.
_ES_LISTADO = re.compile(r"^\s*(Index of|Directory listing for)\s", re.IGNORECASE)
MAX_NIVELES = 3      # subcarpetas de subcarpetas... como mucho 3 niveles por debajo
MAX_CARPETAS = 100   # y como mucho 100 carpetas leídas: no recorremos un servidor entero


def _capturar_carpeta(url: str, lector: "_LectorDeEnlaces") -> Captura:
    """Todos los archivos de la carpeta y de sus subcarpetas, recordando en qué subcarpeta
    está cada uno (carpeta_relativa) para descargarlos con el mismo árbol."""
    raiz = url if url.endswith("/") else url + "/"
    enlaces: list[Enlace] = []
    pendientes = [(raiz, lector, 0)]          # (carpeta, su HTML ya leído o None, nivel)
    leidas = 0
    while pendientes and leidas < MAX_CARPETAS:
        carpeta, leido, nivel = pendientes.pop(0)
        if leido is None:
            try:
                with archivo.abrir(carpeta) as respuesta:
                    leido = _LectorDeEnlaces()
                    leido.feed(respuesta.read(MAX_HTML).decode("utf-8", errors="replace"))
            except OSError:
                continue          # una subcarpeta que no se deja leer: seguimos con el resto
        leidas += 1
        relativa = unquote(carpeta[len(raiz):]).rstrip("/")
        for bruto in leido.enlaces:
            absoluto = urldefrag(urljoin(carpeta, bruto.strip()))[0]
            # Solo lo que está DENTRO de esta carpeta: ni "../" (la de arriba), ni otros
            # sitios, ni los enlaces para ordenar la tabla ("?C=N;O=D" en Apache).
            if not absoluto.startswith(carpeta) or absoluto == carpeta or "?" in absoluto:
                continue
            if absoluto.endswith("/"):
                if nivel < MAX_NIVELES:
                    pendientes.append((absoluto, None, nivel + 1))
                continue
            enlace = _enlace_archivo(absoluto)
            if enlace.tipo == TIPO_OTRO:
                enlace.tipo = TIPO_ARCHIVO   # en una carpeta, todo archivo es descargable
            enlace.carpeta_relativa = relativa
            if relativa:
                enlace.nombre = f"{relativa}/{enlace.nombre}"   # se ve en qué subcarpeta está
            enlaces.append(enlace)
    nombre = unquote(PurePosixPath(urlparse(raiz).path).name) or urlparse(raiz).netloc
    return Captura(nombre, enlaces, es_lista=True)


# --------------------------------------------------------------------------
# Volúmenes de un archivo partido
# --------------------------------------------------------------------------

# Las formas habituales de partir un archivo en volúmenes. Cada patrón da la "base"
# (lo común a todas las partes) y el número de la parte.
_VOLUMENES = [
    re.compile(r"^(?P<base>.+)\.part(?P<n>\d+)\.rar$", re.IGNORECASE),        # x.part1.rar
    re.compile(r"^(?P<base>.+\.(?:7z|zip|rar|tar))\.(?P<n>\d{3})$", re.IGNORECASE),  # x.7z.001
    re.compile(r"^(?P<base>.+)\.r(?P<n>\d{2})$", re.IGNORECASE),               # x.r00 (+ x.rar)
    re.compile(r"^(?P<base>.+)\.z(?P<n>\d{2})$", re.IGNORECASE),               # x.z01 (+ x.zip)
]


def _volumen(nombre: str) -> tuple[str, int] | None:
    """("peli", 2) para "peli.part2.rar"; None si no es parte de un archivo partido."""
    for patron in _VOLUMENES:
        if (m := patron.match(nombre)) is not None:
            return m["base"], int(m["n"])
    return None


def agrupar_volumenes(enlaces: list[Enlace]) -> tuple[list[tuple[str, list[int]]], list[int]]:
    """Separa los archivos partidos en volúmenes de los demás. Trabaja con POSICIONES
    (índices) para que la interfaz sepa qué fila es cuál.

    Devuelve ([(nombre del grupo, índices de sus partes en orden), ...], índices del resto).
    Solo cuenta como grupo si hay al menos 2 partes. Los esquemas antiguos (x.rar + x.r00,
    x.zip + x.z01) incluyen también el x.rar / x.zip, que es la primera parte."""
    grupos: dict[str, list[tuple[int, int]]] = {}
    for i, e in enumerate(enlaces):
        if (v := _volumen(PurePosixPath(e.nombre).name)) is not None:
            base, numero = v
            grupos.setdefault(base.lower(), []).append((numero, i))
    # x.rar es la parte "-1" de x.r00, x.r01...; x.zip es la última de x.z01, x.z02...
    for i, e in enumerate(enlaces):
        ruta = PurePosixPath(e.nombre)
        clave = str(ruta.with_suffix("")).lower()
        if ruta.suffix.lower() in (".rar", ".zip") and clave in grupos and \
                not any(j == i for _, j in grupos[clave]):
            grupos[clave].append((-1 if ruta.suffix.lower() == ".rar" else 10**6, i))
    resultado, usados = [], set()
    for partes in grupos.values():
        if len(partes) < 2:
            continue
        partes.sort()
        indices = [i for _, i in partes]
        usados.update(indices)
        base = PurePosixPath(enlaces[indices[0]].nombre).name
        nombre = _volumen(base)[0] if _volumen(base) else PurePosixPath(base).stem
        resultado.append((f"{nombre} ({len(indices)} partes)", indices))
    resto = [i for i in range(len(enlaces)) if i not in usados]
    return resultado, resto


def _capturar_canal(url: str) -> Captura:
    """Las secciones de un canal como paquetes. Los vídeos de cada sección irán a la
    subcarpeta "Canal/Sección"; cada lista de reproducción es UNA fila: al añadirla a
    descargas se leen sus vídeos (y van a "Canal/Nombre de la lista")."""
    canal = leer_canal(url)
    enlaces, grupos = [], []
    for seccion in canal.secciones:
        nombre = tr(seccion.titulo)
        indices = []
        for entrada in seccion.entradas:
            if seccion.son_listas:
                enlace = Enlace(url=entrada.url, nombre=entrada.titulo or entrada.url, tipo=TIPO_LISTA,
                                servidor=_servidor(entrada.url), disponible=True)
            else:
                enlace = _enlace_video(entrada.url, entrada.titulo)
                enlace.carpeta_relativa = nombre
            indices.append(len(enlaces))
            enlaces.append(enlace)
        grupos.append((f"{canal.titulo} · {nombre} ({len(indices)})", indices))
    return Captura(canal.titulo, enlaces, es_lista=True, grupos=grupos)


def _sesion(enlace: Enlace) -> "archivo.Sesion":
    return archivo.Sesion(enlace.referer, enlace.cookies)


def _es_navegacion(url: str) -> bool:
    """¿Es un enlace del MENÚ de una web de vídeo, no un vídeo? En YouTube, yt-dlp "sabe
    leer" casi cualquier dirección (la portada, las suscripciones, un canal...), pero en
    una página capturada solo interesan los vídeos y las listas de reproducción."""
    clave = (id_de_video(url) or "").split(":", 1)[0]
    if not clave.startswith("Youtube") or clave == "Youtube":
        return False                     # no es YouTube, o es un vídeo de verdad
    return not (clave == "YoutubeTab" and "list=" in url)    # una lista sí interesa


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
    """Texto de disponibilidad para agrupar en el panel Vistas (en español: la interfaz
    lo traduce al mostrarlo, con tr())."""
    if enlace.ya_en_lista:
        return N_("Ya en tu lista")
    if enlace.disponible is None:
        # Con detalle: se intentó y no se pudo saber (ver _comprobar_video).
        return N_("No comprobado") if enlace.detalle else N_("Sin comprobar")
    return N_("En línea") if enlace.disponible else N_("Fuera de línea")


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
    sesion = _sesion(enlace)
    try:
        try:
            respuesta = archivo.abrir(enlace.url, "HEAD", TIEMPO_COMPROBACION, sesion=sesion)
        except HTTPError as error:
            if error.code not in (403, 405, 501):
                raise
            respuesta = archivo.abrir(enlace.url, "GET", TIEMPO_COMPROBACION, sesion=sesion)
        with respuesta:
            _rellenar_con_cabeceras(enlace, respuesta)
    except HTTPError as error:
        enlace.disponible, enlace.detalle = False, tr("Error {codigo}: {motivo}",
                                                      codigo=error.code, motivo=error.reason)
    except OSError as error:  # sin conexión, nombre de servidor que no existe, tiempo agotado...
        enlace.disponible, enlace.detalle = False, str(getattr(error, "reason", error))
    return enlace


_NO_EXISTE = re.compile(
    r"(?i)video unavailable|private video|video is private|has been removed|no longer available"
    r"|does not exist|this video is not available|HTTP Error 404|account .*terminated")


def _comprobar_video(enlace: Enlace) -> Enlace:
    """Para un vídeo, yt-dlp nos dice si existe y su título. El tamaño no lo damos:
    depende de la calidad que se elija al descargar.

    Solo lo hacemos con vídeos sueltos (sin título todavía). Los de una lista ya traen
    título, y analizar 2000 vídeos uno a uno tardaría muchísimo."""
    if enlace.nombre != enlace.url:
        return enlace
    try:
        info = info_de_video(enlace.url, procesar=False, sesion=_sesion(enlace))
    except Exception as error:  # noqa: BLE001 - yt-dlp lanza varios tipos de error
        enlace.detalle = str(error).replace("ERROR: ", "").strip().splitlines()[0]
        # con_o_sin_cookies ya cambia los "inicia sesión" por una explicación, salvo si el
        # error llega por otro camino: lo explicamos aquí también.
        if (explicacion := explicar_error(enlace.detalle)) and explicacion not in enlace.detalle:
            enlace.detalle = f"{explicacion} ({enlace.detalle})"
        # "Fuera de línea" SOLO si el vídeo de verdad no está (borrado, privado...). Otros
        # fallos (YouTube pide "confirma que no eres un bot", sin conexión, no se pudieron
        # leer las cookies del navegador...) no dicen nada del vídeo: queda "No
        # comprobado", marcado para descargar, y el motivo se ve al pasar el ratón.
        enlace.disponible = False if _NO_EXISTE.search(enlace.detalle) else None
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
