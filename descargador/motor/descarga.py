"""Motor de descarga: envuelve yt-dlp.

REGLA DE ORO: este archivo NO importa nada de Qt/PySide6.
Así el mismo motor servirá para Windows (PySide6) y, más adelante, para Android.
La interfaz se entera del progreso a través de una función "callback" que le pasamos.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from yt_dlp import YoutubeDL


@dataclass
class Progreso:
    """Lo que la interfaz necesita saber, ya "traducido" desde el diccionario de yt-dlp.

    Así la interfaz no depende de los nombres internos de yt-dlp ("downloaded_bytes",
    "total_bytes_estimate"...). Si yt-dlp los cambia, solo hay que tocar este archivo.
    """
    estado: str                 # "descargando" o "procesando"
    titulo: str
    parte: str                  # "vídeo", "audio" o "" (cuando viene todo junto)
    porcentaje: float | None    # 0-100, o None si yt-dlp no sabe el tamaño total
    velocidad: float | None     # bytes por segundo, o None si aún no se conoce


# Tipo del callback: recibe un Progreso y no devuelve nada.
CallbackProgreso = Callable[[Progreso], None]


def descargar(url: str, carpeta: Path, al_progresar: CallbackProgreso | None = None) -> None:
    """Descarga un vídeo de YouTube en `carpeta` (máx. 720p, MP4).

    Es la misma lógica que prueba_motor.py, pero convertida en función:
    - ya no usa input() ni print(): quien la llame decide qué hacer con el progreso.
    - Si algo falla (o el callback lanza una excepción para cancelar), borramos los
      archivos a medias y dejamos subir la excepción: quien llama decide qué mostrar.

    OJO: esta función BLOQUEA hasta que la descarga termina. Desde una interfaz
    gráfica hay que llamarla en otro hilo.
    """
    # Archivos que ESTA descarga ha ido escribiendo. Solo apuntamos los que aparecen con
    # estado "downloading": si un vídeo ya estaba descargado de antes, yt-dlp solo manda
    # "finished" y nunca lo apuntamos, así que jamás borraremos algo que ya tenías.
    archivos_temporales: set[Path] = set()

    def hook(d: dict) -> None:
        if d["status"] == "downloading":
            for clave in ("tmpfilename", "filename"):
                if d.get(clave):
                    archivos_temporales.add(Path(d[clave]))
        progreso = _traducir(d)
        if progreso is not None and al_progresar is not None:
            al_progresar(progreso)

    opciones = {
        "outtmpl": str(carpeta / "%(title)s.%(ext)s"),
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]",
        "merge_output_format": "mp4",
        "progress_hooks": [hook],
        "quiet": True,        # que yt-dlp no escriba en la consola...
        "noprogress": True,   # ...ni su propia barra de progreso: ya tenemos la nuestra
    }
    try:
        with YoutubeDL(opciones) as ydl:
            ydl.download([url])
    except BaseException:
        # "except + raise" sin nombre: limpiamos y relanzamos LA MISMA excepción.
        # BaseException para que también limpie si la excepción no es un error normal.
        _borrar_temporales(archivos_temporales)
        raise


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
    """1536000 -> '1.5 MB/s'. Función pura: sirve igual para PySide6 que para Android."""
    if not bytes_por_segundo:
        return "—"
    valor = float(bytes_por_segundo)
    for unidad in ("B/s", "KB/s", "MB/s"):
        if valor < 1024:
            return f"{valor:.1f} {unidad}"
        valor /= 1024
    return f"{valor:.1f} GB/s"
