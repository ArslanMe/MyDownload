"""Motor de descarga: decide CÓMO bajar cada enlace y lo baja.

  - Webs de vídeo que yt-dlp conoce (YouTube, Vimeo, TikTok, X...)  -> yt-dlp
  - Enlaces directos a archivos (.exe, .pdf, .zip, imágenes...)      -> archivo.py
  - Otras páginas web: yt-dlp intenta encontrar un vídeo incrustado.

REGLA DE ORO: el motor NO importa nada de Qt/PySide6. Separar "qué se hace" (motor)
de "cómo se ve" (interfaz) hace el código más fácil de entender y de probar: el
motor se puede usar y probar desde un script, sin abrir ninguna ventana.
La interfaz se entera del progreso a través de una función "callback" que le pasamos.
"""
import hashlib
import math
import json
import re
import time
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from typing import Callable

from urllib.error import HTTPError

from yt_dlp import YoutubeDL
from yt_dlp.extractor import gen_extractor_classes

from descargador.motor import archivo, cookies, huellas, paginas
from descargador.motor.limitador import LIMITADOR
from descargador.idioma import N_, tr


@dataclass
class Progreso:
    """Lo que la interfaz necesita saber, ya "traducido" desde el diccionario de yt-dlp.

    Así la interfaz no depende de los nombres internos de yt-dlp ("downloaded_bytes",
    "total_bytes_estimate"...). Si yt-dlp los cambia, solo hay que tocar este archivo.
    """
    estado: str                 # "descargando", "procesando" o "aviso" (el aviso, en "parte")
    titulo: str
    parte: str                  # "vídeo", "audio" o "" (cuando viene todo junto)
    porcentaje: float | None    # 0-100, o None si no se sabe el tamaño total
    velocidad: float | None     # bytes por segundo, o None si aún no se conoce
    directo: bool = False       # True = archivo normal (no vídeo): la calidad no aplica
    conexiones: int = 0         # conexiones recibiendo datos a la vez (archivos normales)
    total: int | None = None    # tamaño en bytes (de la parte que se baja ahora), si se sabe
    eta: float | None = None    # segundos que faltan, si se pueden calcular
    # Archivos con varias conexiones: foto de los trozos, ((inicio, fin, hecho, ocupado), ...)
    # para la ventana de progreso. None si no se baja por trozos.
    trozos: tuple | None = None


# Tipo del callback: recibe un Progreso y no devuelve nada.
CallbackProgreso = Callable[[Progreso], None]


@dataclass(frozen=True)  # frozen = inmutable: un Formato no cambia una vez creado
class Formato:
    """Una opción del selector de calidad."""
    id: str          # clave fija para guardar la preferencia ("720p", "mp3"...)
    nombre: str      # lo que ve el usuario
    selector: str    # la "receta" de yt-dlp para elegir qué archivos bajar
    solo_audio: bool = False


def _video(altura: int) -> str:
    """Construye el selector para "vídeo de como mucho `altura` píxeles", en MP4.

    Se lee de izquierda a derecha; la barra "/" significa "si no hay, prueba lo siguiente":
      1. bv*[...][ext=mp4]+ba[ext=m4a]  mejor vídeo MP4 + mejor audio M4A (se unen con FFmpeg)
      2. b[...][ext=mp4]                un único archivo MP4 que ya traiga vídeo y audio
      3. bv*[...]+ba / b[...]           lo que haya, aunque no sea MP4 (si hay que unir
                                        vídeo y audio, el resultado sí será MP4)

    "height<=?720": el "?" significa "o altura desconocida". Sin él, en webs que no
    informan la altura no se encontraría NINGÚN formato y la descarga fallaría.
    """
    h = f"[height<=?{altura}]"
    return f"bv*{h}[ext=mp4]+ba[ext=m4a]/b{h}[ext=mp4]/bv*{h}+ba/b{h}"


# La lista que verá el usuario, en este orden. Para añadir una opción basta con
# añadir una línea aquí: la interfaz la mostrará sola.
FORMATOS = [
    Formato("mejor", N_("Mejor calidad"), "bv*+ba/b"),
    Formato("1080p", N_("Vídeo 1080p"), _video(1080)),
    Formato("720p", N_("Vídeo 720p"), _video(720)),
    Formato("480p", N_("Vídeo 480p"), _video(480)),
    Formato("360p", N_("Vídeo 360p"), _video(360)),
    Formato("mp3", N_("Solo audio (MP3)"), "ba/b", solo_audio=True),
]
FORMATO_POR_DEFECTO = "720p"  # lo que hacía prueba_motor.py


@dataclass
class OpcionesVideo:
    """Ajustes de las descargas de vídeo que se eligen en Opciones. Hay UNA instancia
    para todo el programa (OPCIONES_VIDEO, como el LIMITADOR): la interfaz la cambia y
    todas las llamadas a yt-dlp la leen."""
    navegador: str = ""               # cookies de este navegador ("" = ninguno)
    subtitulos: bool = False
    idiomas: str = "es,en"            # idiomas de los subtítulos, separados por comas
    incrustar_subtitulos: bool = True  # dentro del MP4 (si no, como .srt al lado)
    caratula: bool = True             # miniatura y datos (título, autor...) dentro del archivo


OPCIONES_VIDEO = OpcionesVideo()

# Navegadores de los que yt-dlp sabe leer las cookies. Clave para yt-dlp -> texto visible.
NAVEGADORES = {"": N_("Ninguno"), "firefox": "Firefox", "chrome": "Chrome", "edge": "Edge",
               "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi"}


def _opciones_comunes() -> dict:
    """Lo que llevan TODAS las llamadas a yt-dlp (descargar, leer listas, ver formatos).

    cookiesfrombrowser: yt-dlp lee las cookies del navegador, es decir, tu sesión
    iniciada en YouTube. Así puede bajar vídeos con restricción de edad, privados a los
    que tienes acceso o de miembros, y YouTube pide menos veces "confirma que no eres un
    bot". Las cookies se leen en tu equipo; no se envían a ningún sitio más que a la
    propia web, como haría el navegador.
    """
    opciones = {"quiet": True}
    if OPCIONES_VIDEO.navegador:
        opciones["cookiesfrombrowser"] = (OPCIONES_VIDEO.navegador,)
    return opciones


def _postprocesadores(formato: Formato, ov: OpcionesVideo) -> tuple[dict, list[dict]]:
    """Las opciones de subtítulos y los "postprocesadores" (pasos con FFmpeg tras bajar).

    Devuelve (opciones extra para yt-dlp, lista de postprocesadores). Es una función pura
    para poder probar cada combinación sin descargar nada.

    El orden importa: los marcados "before_dl" se hacen antes de bajar el vídeo (sobre
    los subtítulos y la miniatura, que se bajan primero); el resto, al final y en el
    orden de la lista: convertir a MP3, incrustar subtítulos, datos, carátula.
    """
    extra, pasos = {}, []
    if ov.subtitulos and not formato.solo_audio:
        extra["writesubtitles"] = True
        extra["writeautomaticsub"] = True    # los automáticos si no hay de verdad
        extra["subtitleslangs"] = [i.strip() for i in ov.idiomas.split(",") if i.strip()]
        if not ov.incrustar_subtitulos:
            # Sueltos junto al vídeo, en .srt (el formato que entiende cualquier reproductor).
            pasos.append({"key": "FFmpegSubtitlesConvertor", "format": "srt", "when": "before_dl"})
    if ov.caratula:
        extra["writethumbnail"] = True
        # YouTube da las miniaturas en .webp, que un MP3 no admite como carátula: a .jpg.
        pasos.append({"key": "FFmpegThumbnailsConvertor", "format": "jpg", "when": "before_dl"})
    if formato.solo_audio:
        pasos.append({"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                      "preferredquality": "192"})
    elif ov.subtitulos and ov.incrustar_subtitulos:
        # Dentro del MP4 como pista de subtítulos que se activa en el reproductor.
        pasos.append({"key": "FFmpegEmbedSubtitle", "already_have_subtitle": False})
    if ov.caratula or formato.solo_audio:
        pasos.append({"key": "FFmpegMetadata", "add_metadata": True})   # título, autor...
    if ov.caratula:
        # already_have_thumbnail=False: tras incrustarla, borra el .jpg suelto.
        pasos.append({"key": "EmbedThumbnail", "already_have_thumbnail": False})
    return extra, pasos


def buscar_formato(id_formato: str) -> Formato:
    """Devuelve el Formato con ese id, o el de por defecto si no existe
    (por ejemplo, si guardamos uno que en una versión nueva hemos quitado)."""
    for formato in FORMATOS:
        if formato.id == id_formato:
            return formato
    return buscar_formato(FORMATO_POR_DEFECTO)


def descargar(url: str, carpeta: Path, formato: Formato,
              al_progresar: CallbackProgreso | None = None,
              conexiones: int = archivo.CONEXIONES_POR_DEFECTO,
              huella_esperada: str = "", sesion: archivo.Sesion = archivo.SIN_SESION) -> Path | None:
    """Descarga `url` en `carpeta` y devuelve la ruta del archivo final (o None si no se
    pudo saber). Punto de entrada único: decide el motor y lo usa.

    `huella_esperada`: si se conoce la suma SHA-256 (u otra) del archivo, se comprueba al
    terminar y, si no coincide, se lanza un error (ver _verificar).

    `conexiones`: cuántas conexiones a la vez usar con archivos normales, si el servidor
    lo permite (los vídeos los gestiona yt-dlp a su manera).

    `sesion`: Referer y cookies del navegador (los manda la extensión), para archivos que
    solo se descargan con la sesión iniciada. Ver archivo.Sesion.

    OJO: BLOQUEA hasta que la descarga termina (y puede conectarse a internet para
    decidir). Desde una interfaz gráfica hay que llamarla en otro hilo.
    """
    avisar = al_progresar or (lambda p: None)  # si no nos pasan callback, uno que no hace nada

    if not es_sitio_de_video(url):
        # No es una web de vídeo conocida: nos conectamos y miramos QUÉ nos devuelve.
        respuesta = _abrir(url, sesion)
        if archivo.es_pagina_web(respuesta) and (directo := _boton_de_la_pagina(respuesta)):
            # Una página de descarga (MediaFire...): bajamos el archivo de su botón, con
            # la página como Referer (algunas webs lo exigen). Las cookies de la página
            # solo siguen si el archivo está en el MISMO servidor (ver Sesion.para).
            sesion = archivo.Sesion(respuesta.url, sesion.cookies).para(respuesta.url, directo)
            url, respuesta = directo, _abrir(directo, sesion)
        if not archivo.es_pagina_web(respuesta):
            # Es un archivo: lo bajamos nosotros, con varias conexiones si se puede.
            def traducir(nombre, hecho, total, velocidad, activas, trozos):
                porcentaje = hecho * 100 / total if total else None
                eta = (total - hecho) / velocidad if total and velocidad else None
                avisar(Progreso("descargando", nombre, "", porcentaje, velocidad,
                                directo=True, conexiones=activas, total=total, eta=eta,
                                trozos=trozos))
            ruta = archivo.descargar(url, respuesta, carpeta, traducir, conexiones, sesion)
            return _verificar(ruta, huella_esperada, avisar)
        respuesta.close()  # es una página: cerramos y dejamos que yt-dlp la analice

    try:
        ruta = _descargar_con_yt_dlp(url, carpeta, formato, avisar, sesion=sesion)
    except Exception as error:
        if "Unsupported URL" in str(error):
            # Mensaje de yt-dlp poco claro para el usuario: lo traducimos.
            raise ValueError(tr("Es una página web sin vídeo. Para ver los archivos que contiene, "
                                "usa la pestaña «Capturador de enlaces»")) from error
        raise
    return _verificar(ruta, huella_esperada, avisar)


def _abrir(url: str, sesion: archivo.Sesion):
    """archivo.abrir, pero con un mensaje claro si Cloudflare pide comprobar que eres una
    persona (eso no se arregla reintentando: ver paginas.py)."""
    for intento in range(1, 7):
        try:
            return archivo.abrir(url, sesion=sesion)
        except HTTPError as error:
            if paginas.es_comprobacion_cloudflare(error):
                raise paginas.error_cloudflare() from error
            # "Ocupado" (503/429): el servidor no quiere más conexiones nuestras AHORA
            # (otras descargas suyas siguen abiertas). Esperamos un poco y volvemos.
            if error.code not in (429, 503) or intento == 6:
                raise
            time.sleep(2)


def _boton_de_la_pagina(respuesta) -> str | None:
    """Lee la página (sin cerrarla si no hay botón: yt-dlp la volverá a pedir) y devuelve
    el enlace de su botón de descarga, si lo tiene."""
    codificacion = respuesta.headers.get_content_charset() or "utf-8"
    html = respuesta.read(5 * 1024 * 1024).decode(codificacion, errors="replace")
    respuesta.close()
    return paginas.enlace_directo(respuesta.url, html)


NO_COINCIDE = N_("La suma de comprobación no coincide")


def _verificar(ruta: Path | None, esperada: str, avisar: CallbackProgreso) -> Path | None:
    """Si sabemos qué huella debe tener el archivo, la calculamos y comparamos.

    Si no coincide, el archivo llegó dañado o no es el que se publicó (incluso podría
    haber sido manipulado): lanzamos un error para que la descarga quede en "Error". No
    lo borramos: el usuario decide. NO_COINCIDE está entre los errores definitivos, así
    que no se reintenta solo (repetir la descarga daría el mismo archivo)."""
    if not esperada or ruta is None or not ruta.is_file():
        return ruta

    def progreso(leido, total):
        avisar(Progreso("procesando", ruta.name, "", leido * 100 / total if total else None,
                        None, directo=True))

    if not huellas.coincide(ruta, esperada, progreso):
        raise ValueError(tr("{no_coincide}: el archivo puede estar dañado o no ser el publicado",
                            no_coincide=tr(NO_COINCIDE)))
    return ruta


# Errores que NO se arreglan reintentando: el enlace no existe, no tenemos permiso, el
# vídeo es privado o se ha borrado... Reintentar solo haría perder el tiempo.
# (?i) = sin distinguir mayúsculas. 408 (tiempo agotado) y 429 (demasiadas peticiones)
# sí son temporales, por eso la expresión los excluye.
_DEFINITIVOS = re.compile(
    r"(?i)HTTP Error 4(?!08|29)\d\d|página web sin vídeo|Unsupported URL|Video unavailable"
    r"|suma de comprobación no coincide"
    r"|Private video|video is private|has been removed|no longer available|Ya existe"
    # Los mismos mensajes nuestros, con el programa en inglés (ver recursos/idiomas/en.json).
    r"|web page with no video|checksum does not match|already exists"
    r"|Cloudflare"
    # Límite de edad: reintentar no sirve, hace falta tu sesión (ver explicar_error).
    r"|confirm your age|límite de edad|age-restricted")


def es_error_definitivo(mensaje: str) -> bool:
    """¿Es un error que no se arregla solo? Los demás (cortes, servidor caído, tiempo
    agotado, error 5xx...) suelen ser pasajeros y merece la pena reintentarlos."""
    return bool(_DEFINITIVOS.search(mensaje))


@cache  # el resultado se calcula una vez y se recuerda en las siguientes llamadas
def _extractores_de_sitios() -> list:
    """yt-dlp trae ~1800 "extractores", uno por web (YouTube, Vimeo, TikTok...).
    Quitamos el "Generic", que acepta CUALQUIER enlace y no nos sirve para decidir."""
    return [e for e in gen_extractor_classes() if e.ie_key() != "Generic"]


def es_sitio_de_video(url: str) -> bool:
    """¿Conoce yt-dlp esta web? Solo mira el texto del enlace (no se conecta), así
    que es instantáneo: cada extractor comprueba si el enlace encaja con su patrón."""
    return any(e.suitable(url) for e in _extractores_de_sitios())


@lru_cache(maxsize=8192)   # recuerda la respuesta de cada enlace (cuesta ~2 ms calcularla)
def id_de_video(url: str) -> str | None:
    """Identificador único de un vídeo, sea cual sea la forma del enlace.

    youtube.com/watch?v=abc, youtu.be/abc y youtube.com/embed/abc son el MISMO vídeo:
    los tres dan "Youtube:abc". Sirve para no mostrar el mismo vídeo dos veces.
    """
    for extractor in _extractores_de_sitios():
        if extractor.suitable(url):
            return f"{extractor.ie_key()}:{extractor.get_temp_id(url)}"
    return None


def info_de_video(url: str, procesar: bool = True,
                  sesion: archivo.Sesion = archivo.SIN_SESION) -> dict:
    """Pregunta a yt-dlp por un vídeo SIN descargarlo: título, duración, etc.
    Lanza una excepción si el vídeo no existe o no está disponible.

    procesar=False: solo lo que dice la web, sin elegir formato. Basta para saber si el
    vídeo existe y su título (lo usa el capturador), y se evitan errores de formato que
    no significan que el vídeo no exista."""
    def preguntar(opciones: dict) -> dict:
        with YoutubeDL(opciones) as ydl:
            return ydl.extract_info(url, download=False, process=procesar)
    opciones = {**_opciones_comunes(), "noplaylist": True, "skip_download": True}
    if cabeceras := _cabeceras_de_sesion(sesion):
        opciones["http_headers"] = cabeceras
    return con_o_sin_cookies(preguntar, opciones)


def _cabeceras_de_sesion(sesion: archivo.Sesion) -> dict:
    """La sesión del navegador (de la extensión) como cabeceras para yt-dlp. yt-dlp
    convierte la cabecera Cookie en cookies de ESE dominio: no las manda a otros."""
    cabeceras = {"Referer": sesion.referer} if sesion.referer else {}
    if sesion.cookies:
        cabeceras["Cookie"] = sesion.cookies
    return cabeceras


# Errores al LEER las cookies del navegador. Pasa mucho con Chrome y Edge en Windows:
# desde 2024 las cifran de una forma que yt-dlp no puede leer. (No confundir con el aviso
# anti-bots de YouTube, que también nombra "--cookies-from-browser".)
_ERROR_COOKIES = re.compile(
    r"(?i)cookie database|decrypt with DPAPI|failed to (?:load|decrypt) cookies"
    r"|could not find \w+ cookies|cookies? (?:file|database).*(?:locked|permission)")


def es_error_de_cookies(error: Exception) -> bool:
    return bool(_ERROR_COOKIES.search(str(error)))


def con_o_sin_cookies(funcion: Callable[[dict], object], opciones: dict,
                      al_avisar: Callable[[str], None] | None = None):
    """funcion(opciones), y si falla al leer las cookies del navegador, otra vez sin
    ellas: mejor bajar sin tu sesión (casi siempre funciona) que no bajar nada.

    Si importaste cookies (Opciones → Vídeos → "Importar cookies…"), yt-dlp también las
    usa ("cookiefile"), cada llamada con su propia copia: ver motor/cookies.py.

    Si aun así la web pide iniciar sesión (límite de edad, "no eres un bot"), cambiamos
    el error de yt-dlp por uno que explica qué hacer (ver explicar_error)."""
    with cookies.copia_temporal() as archivo_cookies:
        if archivo_cookies:
            opciones = {**opciones, "cookiefile": archivo_cookies}
        try:
            try:
                return funcion(opciones)
            except Exception as error:
                if "cookiesfrombrowser" not in opciones or not es_error_de_cookies(error):
                    raise
                if al_avisar:
                    al_avisar(tr("Sin la sesión del navegador: {motivo}", motivo=_motivo(error)))
                return funcion({k: v for k, v in opciones.items() if k != "cookiesfrombrowser"})
        except Exception as error:
            explicacion = explicar_error(str(error))
            if explicacion is None:
                raise
            # "from error": el error original queda enlazado (se ve en los registros).
            raise RuntimeError(f"{explicacion} ({_motivo(error)})") from error


# Cuando la web pide tu sesión. yt-dlp dice, p. ej.: "Sign in to confirm your age. This
# video may be inappropriate for some users." o "Sign in to confirm you're not a bot".
_ERROR_EDAD = re.compile(r"(?i)confirm your age|age[- ]restricted|inappropriate for some users")
_ERROR_BOT = re.compile(r"(?i)confirm you.?re not a bot")
_ERROR_SESION = re.compile(r"(?i)sign in to view|members[- ]only|join this channel|login required")

_COMO_DAR_SESION = N_("Importa tus cookies (Opciones → Vídeos → «Importar cookies…») o "
                      "captura el enlace con la extensión del navegador.")


def explicar_error(mensaje: str) -> str | None:
    """Si el error es porque la web pide iniciar sesión, una explicación en tu idioma de
    qué pasa y qué hacer. None si es otro tipo de error."""
    if _ERROR_EDAD.search(mensaje):
        motivo = tr("El vídeo tiene límite de edad: hace falta tu sesión iniciada.")
    elif _ERROR_BOT.search(mensaje):
        motivo = tr("YouTube pide confirmar que no eres un bot: hace falta tu sesión iniciada.")
    elif _ERROR_SESION.search(mensaje):
        motivo = tr("Este vídeo solo se ve con la sesión iniciada.")
    else:
        return None
    return f"{motivo} {tr(_COMO_DAR_SESION)}"


@dataclass
class FormatoDisponible:
    """Un formato concreto que ofrece la web para un vídeo (lo que lista "Formatos…")."""
    id: str
    tipo: str              # "Vídeo + audio", "Solo vídeo" o "Solo audio"
    altura: int            # 0 si es solo audio
    fps: float | None
    codecs: str            # p. ej. "avc1 + mp4a"
    contenedor: str        # mp4, webm, m4a...
    tamano: int | None     # bytes (exacto o aproximado), si la web lo dice
    bitrate: float | None  # kbit/s

    @property
    def resolucion(self) -> str:
        if not self.altura:
            return "—"
        fps = f"{self.fps:g}" if self.fps and self.fps > 30 else ""
        return f"{self.altura}p{fps}"


def listar_formatos(url: str) -> tuple[str, list[FormatoDisponible]]:
    """Título del vídeo y sus formatos, del mejor al peor. No descarga nada."""
    info = info_de_video(url)
    formatos = []
    for f in info.get("formats") or []:
        video = f.get("vcodec") not in (None, "none")
        audio = f.get("acodec") not in (None, "none")
        if not video and not audio:
            continue   # "storyboards" (miniaturas de la barra de tiempo) y similares
        codecs = " + ".join(c.split(".")[0] for c in (f.get("vcodec"), f.get("acodec"))
                            if c and c != "none")
        formatos.append(FormatoDisponible(
            id=str(f["format_id"]),
            # Claves en español (formato_elegido las compara); el diálogo las traduce.
            tipo=N_("Vídeo + audio") if video and audio else (N_("Solo vídeo") if video else N_("Solo audio")),
            altura=f.get("height") or 0 if video else 0,
            fps=f.get("fps"),
            codecs=codecs,
            contenedor=f.get("ext") or "",
            tamano=f.get("filesize") or f.get("filesize_approx"),
            bitrate=f.get("tbr"),
        ))
    # Primero los de más resolución; a igualdad, más bitrate. -x: ordenar al revés.
    formatos.sort(key=lambda f: (-f.altura, -(f.bitrate or 0)))
    return info.get("title") or url, formatos


def formato_elegido(f: FormatoDisponible) -> Formato:
    """Convierte un formato concreto en un Formato descargable.

    Un formato "Solo vídeo" no tiene sonido: le añadimos el mejor audio (preferimos
    M4A para que el MP4 resultante sea compatible con cualquier reproductor)."""
    if f.tipo == "Solo vídeo":
        selector = f"{f.id}+bestaudio[ext=m4a]/{f.id}+bestaudio"
        nombre = tr("{resolucion} {codecs} (+ mejor audio)", resolucion=f.resolucion, codecs=f.codecs)
    else:
        selector = f.id
        nombre = (f"{f.resolucion} {f.codecs}" if f.altura
                  else tr("Audio {codecs} ({contenedor})", codecs=f.codecs, contenedor=f.contenedor))
    return Formato("propio_audio" if f.tipo == "Solo audio" else "propio_video",
                   nombre.strip(), selector)


def _descargar_con_yt_dlp(url: str, carpeta: Path, formato: Formato,
                          al_progresar: CallbackProgreso,
                          info_prefabricada: dict | None = None,
                          sesion: archivo.Sesion = archivo.SIN_SESION) -> Path | None:
    """Descarga con yt-dlp, con la calidad indicada por `formato`.

    Es la misma lógica que prueba_motor.py, pero convertida en función:
    - ya no usa input() ni print(): quien la llame decide qué hacer con el progreso.
    - Si algo falla (o el callback lanza una excepción para cancelar), CONSERVAMOS lo
      bajado: al reintentar, yt-dlp ve el ".part" y pide al servidor solo lo que falta
      (y una parte ya completa, p. ej. el vídeo sin el audio, ni la vuelve a pedir).

    Para poder borrar esos restos si el usuario quita la descarga de la lista, vamos
    apuntando sus nombres en un archivo de notas (ver _notas_yt_dlp).
    """
    # Archivos que ESTA descarga ha ido escribiendo. Solo apuntamos los que aparecen con
    # estado "downloading": si un vídeo ya estaba descargado de antes, yt-dlp solo manda
    # "finished" y nunca lo apuntamos, así que jamás borraremos algo que ya tenías.
    # Al reanudar empezamos con lo apuntado la vez anterior.
    notas = _notas_yt_dlp(url, carpeta)
    archivos_temporales: set[Path] = set(_leer_notas(notas))
    # Bytes ya contados por el limitador, por archivo (vídeo y audio van por separado).
    contados: dict[str, int] = {}

    def hook(d: dict) -> None:
        if d["status"] == "downloading":
            nuevos_archivos = {Path(d[c]) for c in ("tmpfilename", "filename") if d.get(c)}
            if not nuevos_archivos <= archivos_temporales:   # "<=" en conjuntos: ¿subconjunto?
                archivos_temporales.update(nuevos_archivos)
                _escribir_notas(notas, archivos_temporales)
            # Limitador de velocidad: yt-dlp no conoce nuestro "cubo de fichas", pero
            # este hook se ejecuta en SU hilo de descarga tras cada bloque. Si aquí
            # esperamos, yt-dlp espera: así frenamos también los vídeos.
            clave = d.get("tmpfilename") or d.get("filename") or ""
            bajados = d.get("downloaded_bytes") or 0
            nuevos = bajados - contados.get(clave, 0)
            contados[clave] = bajados
            if nuevos > 0:
                LIMITADOR.consumir(nuevos)
        progreso = _traducir(d)
        if progreso is not None:
            al_progresar(progreso)

    opciones = {
        **_opciones_comunes(),     # "**" mete aquí todas las claves de ese diccionario
        "outtmpl": str(carpeta / "%(title)s.%(ext)s"),
        "format": formato.selector,
        # Si el enlace es "watch?v=...&list=...", bajar SOLO ese vídeo. Las listas las
        # trocea antes la interfaz (ver listas.py) en una descarga por vídeo.
        "noplaylist": True,
        "progress_hooks": [hook],
        "noprogress": True,   # que yt-dlp no pinte su propia barra: ya tenemos la nuestra
    }
    # La sesión del navegador (de la extensión): ver _cabeceras_de_sesion.
    if cabeceras := _cabeceras_de_sesion(sesion):
        opciones["http_headers"] = cabeceras
    if LIMITADOR.velocidad > 0:
        # Con límite, bloques pequeños y fijos: yt-dlp los agranda solo hasta varios MB,
        # y el freno del hook llegaría "a golpes" (4 MB, espera de 4 s, 4 MB...).
        opciones["buffersize"] = LIMITADOR.bloque_recomendado(1024 * 1024)
        opciones["noresizebuffer"] = True
    # Los "postprocesadores" son pasos que yt-dlp ejecuta con FFmpeg alrededor de la
    # descarga: convertir a MP3, incrustar subtítulos y carátula... (ver _postprocesadores)
    extra, pasos = _postprocesadores(formato, OPCIONES_VIDEO)
    opciones.update(extra)
    opciones["postprocessors"] = pasos
    if not formato.solo_audio:
        # Si hubo que unir vídeo y audio (o el vídeo no era MP4), el resultado será MP4.
        opciones["merge_output_format"] = "mp4"
    if opciones.get("writesubtitles"):
        # Un segundo entre subtítulo y subtítulo: YouTube corta (error 429) a quien pide
        # muchos seguidos, sobre todo los automáticos traducidos.
        opciones["sleep_interval_subtitles"] = 1
    def ejecutar(opciones_: dict) -> dict:
        return _ejecutar_yt_dlp(opciones_, url, info_prefabricada)

    def avisar(texto: str) -> None:
        al_progresar(Progreso("aviso", "", texto, None, None))   # la interfaz lo muestra

    try:
        info = con_o_sin_cookies(ejecutar, opciones, avisar)
    except Exception as error:
        if not (opciones.get("writesubtitles") and _ERROR_SUBTITULOS.search(str(error))):
            raise
        # Fallaron SOLO los subtítulos (p. ej. YouTube no deja bajar los automáticos
        # traducidos). Mejor el vídeo sin subtítulos que nada: repetimos sin ellos y lo
        # avisamos (la interfaz lo muestra en la fila).
        avisar(tr("Sin subtítulos: {motivo}", motivo=_motivo(error)))
        _quitar_subtitulos(opciones)
        info = con_o_sin_cookies(ejecutar, opciones, avisar)
    ruta = None
    descargas = (info or {}).get("requested_downloads") or []
    if descargas and descargas[0].get("filepath"):
        ruta = Path(descargas[0]["filepath"])
    # Terminado: yt-dlp ya ha borrado sus temporales al unir vídeo y audio. Las notas
    # ya no hacen falta.
    notas.unlink(missing_ok=True)
    return ruta


# "Unable to download video subtitles for 'es': HTTP Error 429", o un fallo al
# incrustarlos con FFmpeg ("EmbedSubtitle", "Embedding subtitles"...).
_ERROR_SUBTITULOS = re.compile(r"(?i)subtitle")


def _ejecutar_yt_dlp(opciones: dict, url: str, info_prefabricada: dict | None) -> dict:
    with YoutubeDL(opciones) as ydl:
        # extract_info(download=True) descarga igual que download(), pero además devuelve
        # la información del vídeo, que incluye la ruta del archivo final (tras unir,
        # convertir...). La necesitamos para "Abrir archivo".
        if info_prefabricada is None:
            return ydl.extract_info(url, download=True)
        # Solo para las pruebas: la información del vídeo (con subtítulos y miniatura)
        # ya hecha a mano, sin preguntar a ninguna web. yt-dlp la procesa igual.
        return ydl.process_ie_result(info_prefabricada, download=True)


def _quitar_subtitulos(opciones: dict) -> None:
    for clave in ("writesubtitles", "writeautomaticsub", "subtitleslangs", "sleep_interval_subtitles"):
        opciones.pop(clave, None)
    opciones["postprocessors"] = [p for p in opciones.get("postprocessors", [])
                                  if p["key"] not in ("FFmpegEmbedSubtitle", "FFmpegSubtitlesConvertor")]


def _motivo(error: Exception) -> str:
    """La última parte útil de un error de yt-dlp: "HTTP Error 429: Too Many Requests"."""
    texto = str(error).replace("ERROR: ", "").strip().splitlines()[0]
    return texto.rsplit(": ", 2)[-2] + ": " + texto.rsplit(": ", 1)[-1] if texto.count(": ") >= 2 else texto


def descartar_parcial(url: str, carpeta: Path) -> bool:
    """Borra lo bajado a medias de `url` en `carpeta`, la bajara quien la bajara (el
    descargador de archivos o yt-dlp). Se usa al quitar una descarga sin terminar."""
    borrado = archivo.descartar_parcial(url, carpeta)
    notas = _notas_yt_dlp(url, carpeta)
    temporales = _leer_notas(notas)
    if temporales:
        _borrar_temporales(set(temporales))
        borrado = True
    notas.unlink(missing_ok=True)
    return borrado


def _notas_yt_dlp(url: str, carpeta: Path) -> Path:
    """Archivo donde apuntamos los temporales de yt-dlp de una descarga.

    El nombre sale de una "huella" del enlace: hashlib.sha1 convierte cualquier texto
    en 40 caracteres que siempre son los mismos para ese texto. Así, al reintentar o al
    quitar la descarga, encontramos sus notas sin tener que guardar el nombre en otro
    sitio. Empieza por "." para que no se confunda con un archivo descargado.
    """
    huella = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    return carpeta / f".descargador-{huella}.temporales"


def _leer_notas(notas: Path) -> list[Path]:
    try:
        return [Path(r) for r in json.loads(notas.read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        return []


def _escribir_notas(notas: Path, archivos: set[Path]) -> None:
    try:
        notas.parent.mkdir(parents=True, exist_ok=True)
        notas.write_text(json.dumps(sorted(str(a) for a in archivos)), encoding="utf-8")
    except OSError:
        pass  # sin notas solo se pierde la limpieza al quitar: no es motivo para fallar


def _borrar_temporales(archivos: set[Path]) -> None:
    """Borra lo que quedó a medias: el ".part", el ".ytdl" (notas internas de yt-dlp
    para reanudar) y la parte de vídeo que ya bajó si faltaba unirla con el audio."""
    for ruta in archivos:
        for candidato in (ruta, ruta.with_name(ruta.name + ".ytdl")):
            try:
                candidato.unlink(missing_ok=True)
            except OSError:
                pass  # en uso o sin permisos: no es grave, solo queda basura


def _traducir(d: dict) -> Progreso | None:
    """Convierte el diccionario que manda yt-dlp en un Progreso.

    yt-dlp llama al hook con d["status"] = "downloading", "finished" o "error".
    """
    info = d.get("info_dict", {})
    titulo = info.get("title", "")

    # Con "bv*+ba" YouTube nos da DOS archivos: primero el vídeo y luego el audio
    # (por eso la barra llegaría al 100 % dos veces). Lo indicamos con "parte".
    # Un formato sin vídeo tiene vcodec == "none"; uno sin audio, acodec == "none".
    if info.get("vcodec") == "none":
        parte = N_("audio")
    elif info.get("acodec") == "none":
        parte = N_("vídeo")
    else:
        parte = ""

    if d["status"] == "downloading":
        descargado = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        porcentaje = descargado * 100 / total if total else None
        return Progreso("descargando", titulo, parte, porcentaje, d.get("speed"),
                        total=total, eta=d.get("eta"))

    if d["status"] == "finished":
        # Esta parte terminó de bajar. Si falta unir vídeo+audio, FFmpeg trabaja ahora.
        return Progreso("procesando", titulo, parte, 100.0, None)

    return None


def formatear_velocidad(bytes_por_segundo: float | None) -> str:
    """1536000 -> '1.5 MB/s'. Función "pura": mismo dato de entrada, mismo resultado,
    sin tocar nada más. Son las más fáciles de entender y de probar."""
    if not bytes_por_segundo:
        return "—"
    valor = float(bytes_por_segundo)
    for unidad in ("B/s", "KB/s", "MB/s"):
        if valor < 1024:
            return f"{valor:.1f} {unidad}"
        valor /= 1024
    return f"{valor:.1f} GB/s"


def formatear_tiempo(segundos: float | None) -> str:
    """125 -> "2 min 5 s"; 3700 -> "1 h 1 min"."""
    if segundos is None or segundos < 0:
        return "—"
    # Hacia arriba: si quedan 0,4 s, decir "0 s" parecería que ya ha terminado.
    segundos = math.ceil(segundos)
    if segundos < 60:
        return f"{segundos} s"
    if segundos < 3600:
        return f"{segundos // 60} min {segundos % 60} s"
    # divmod(a, b) devuelve a la vez el cociente y el resto: divmod(3700, 3600) = (1, 100)
    horas, resto = divmod(segundos, 3600)
    return f"{horas} h {resto // 60} min"
