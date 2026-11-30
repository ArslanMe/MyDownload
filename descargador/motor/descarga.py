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
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Callable

from yt_dlp import YoutubeDL
from yt_dlp.extractor import gen_extractor_classes

from descargador.motor import archivo
from descargador.motor.limitador import LIMITADOR


@dataclass
class Progreso:
    """Lo que la interfaz necesita saber, ya "traducido" desde el diccionario de yt-dlp.

    Así la interfaz no depende de los nombres internos de yt-dlp ("downloaded_bytes",
    "total_bytes_estimate"...). Si yt-dlp los cambia, solo hay que tocar este archivo.
    """
    estado: str                 # "descargando" o "procesando"
    titulo: str
    parte: str                  # "vídeo", "audio" o "" (cuando viene todo junto)
    porcentaje: float | None    # 0-100, o None si no se sabe el tamaño total
    velocidad: float | None     # bytes por segundo, o None si aún no se conoce
    directo: bool = False       # True = archivo normal (no vídeo): la calidad no aplica
    conexiones: int = 0         # conexiones recibiendo datos a la vez (archivos normales)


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
    Formato("mejor", "Mejor calidad", "bv*+ba/b"),
    Formato("1080p", "Vídeo 1080p", _video(1080)),
    Formato("720p", "Vídeo 720p", _video(720)),
    Formato("480p", "Vídeo 480p", _video(480)),
    Formato("360p", "Vídeo 360p", _video(360)),
    Formato("mp3", "Solo audio (MP3)", "ba/b", solo_audio=True),
]
FORMATO_POR_DEFECTO = "720p"  # lo que hacía prueba_motor.py


def buscar_formato(id_formato: str) -> Formato:
    """Devuelve el Formato con ese id, o el de por defecto si no existe
    (por ejemplo, si guardamos uno que en una versión nueva hemos quitado)."""
    for formato in FORMATOS:
        if formato.id == id_formato:
            return formato
    return buscar_formato(FORMATO_POR_DEFECTO)


def descargar(url: str, carpeta: Path, formato: Formato,
              al_progresar: CallbackProgreso | None = None,
              conexiones: int = archivo.CONEXIONES_POR_DEFECTO) -> None:
    """Descarga `url` en `carpeta`. Punto de entrada único: decide el motor y lo usa.

    `conexiones`: cuántas conexiones a la vez usar con archivos normales, si el servidor
    lo permite (los vídeos los gestiona yt-dlp a su manera).

    OJO: BLOQUEA hasta que la descarga termina (y puede conectarse a internet para
    decidir). Desde una interfaz gráfica hay que llamarla en otro hilo.
    """
    avisar = al_progresar or (lambda p: None)  # si no nos pasan callback, uno que no hace nada

    if not es_sitio_de_video(url):
        # No es una web de vídeo conocida: nos conectamos y miramos QUÉ nos devuelve.
        respuesta = archivo.abrir(url)
        if not archivo.es_pagina_web(respuesta):
            # Es un archivo: lo bajamos nosotros, con varias conexiones si se puede.
            def traducir(nombre, hecho, total, velocidad, activas):
                porcentaje = hecho * 100 / total if total else None
                avisar(Progreso("descargando", nombre, "", porcentaje, velocidad,
                                directo=True, conexiones=activas))
            archivo.descargar(url, respuesta, carpeta, traducir, conexiones)
            return
        respuesta.close()  # es una página: cerramos y dejamos que yt-dlp la analice

    try:
        _descargar_con_yt_dlp(url, carpeta, formato, avisar)
    except Exception as error:
        if "Unsupported URL" in str(error):
            # Mensaje de yt-dlp poco claro para el usuario: lo traducimos.
            raise ValueError("Es una página web sin vídeo. Para ver los archivos que contiene, "
                             "usa la pestaña «Capturador de enlaces»") from error
        raise


# Errores que NO se arreglan reintentando: el enlace no existe, no tenemos permiso, el
# vídeo es privado o se ha borrado... Reintentar solo haría perder el tiempo.
# (?i) = sin distinguir mayúsculas. 408 (tiempo agotado) y 429 (demasiadas peticiones)
# sí son temporales, por eso la expresión los excluye.
_DEFINITIVOS = re.compile(
    r"(?i)HTTP Error 4(?!08|29)\d\d|página web sin vídeo|Unsupported URL|Video unavailable"
    r"|Private video|video is private|has been removed|no longer available|Ya existe")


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


def id_de_video(url: str) -> str | None:
    """Identificador único de un vídeo, sea cual sea la forma del enlace.

    youtube.com/watch?v=abc, youtu.be/abc y youtube.com/embed/abc son el MISMO vídeo:
    los tres dan "Youtube:abc". Sirve para no mostrar el mismo vídeo dos veces.
    """
    for extractor in _extractores_de_sitios():
        if extractor.suitable(url):
            return f"{extractor.ie_key()}:{extractor.get_temp_id(url)}"
    return None


def info_de_video(url: str) -> dict:
    """Pregunta a yt-dlp por un vídeo SIN descargarlo: título, duración, etc.
    Lanza una excepción si el vídeo no existe o no está disponible."""
    with YoutubeDL({"quiet": True, "noplaylist": True, "skip_download": True}) as ydl:
        return ydl.extract_info(url, download=False)


def _descargar_con_yt_dlp(url: str, carpeta: Path, formato: Formato,
                          al_progresar: CallbackProgreso) -> None:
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
        "outtmpl": str(carpeta / "%(title)s.%(ext)s"),
        "format": formato.selector,
        # Si el enlace es "watch?v=...&list=...", bajar SOLO ese vídeo. Las listas las
        # trocea antes la interfaz (ver listas.py) en una descarga por vídeo.
        "noplaylist": True,
        "progress_hooks": [hook],
        "quiet": True,        # que yt-dlp no escriba en la consola...
        "noprogress": True,   # ...ni su propia barra de progreso: ya tenemos la nuestra
    }
    if LIMITADOR.velocidad > 0:
        # Con límite, bloques pequeños y fijos: yt-dlp los agranda solo hasta varios MB,
        # y el freno del hook llegaría "a golpes" (4 MB, espera de 4 s, 4 MB...).
        opciones["buffersize"] = LIMITADOR.bloque_recomendado(1024 * 1024)
        opciones["noresizebuffer"] = True
    if formato.solo_audio:
        # Los "postprocesadores" son pasos que yt-dlp ejecuta DESPUÉS de bajar el archivo,
        # usando FFmpeg. Aquí: convertir a MP3 y escribir título/artista en el archivo.
        opciones["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"},
            {"key": "FFmpegMetadata"},
        ]
    else:
        # Si hubo que unir vídeo y audio (o el vídeo no era MP4), el resultado será MP4.
        opciones["merge_output_format"] = "mp4"
    with YoutubeDL(opciones) as ydl:
        ydl.download([url])
    # Terminado: yt-dlp ya ha borrado sus temporales al unir vídeo y audio. Las notas
    # ya no hacen falta.
    notas.unlink(missing_ok=True)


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
    for archivo in archivos:
        for candidato in (archivo, archivo.with_name(archivo.name + ".ytdl")):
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
        parte = "audio"
    elif info.get("acodec") == "none":
        parte = "vídeo"
    else:
        parte = ""

    if d["status"] == "downloading":
        descargado = d.get("downloaded_bytes") or 0
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        porcentaje = descargado * 100 / total if total else None
        return Progreso("descargando", titulo, parte, porcentaje, d.get("speed"))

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
