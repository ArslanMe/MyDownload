"""Motor de descarga: envuelve yt-dlp.

REGLA DE ORO: este archivo NO importa nada de Qt/PySide6.
Así el mismo motor servirá para Windows (PySide6) y, más adelante, para Android.
La interfaz se entera del progreso a través de una función "callback" que le pasamos.
"""
from pathlib import Path
from typing import Callable

from yt_dlp import YoutubeDL

# Tipo del callback: recibe un diccionario con el estado de la descarga.
CallbackProgreso = Callable[[dict], None]


def descargar(url: str, carpeta: Path, al_progresar: CallbackProgreso | None = None) -> None:
    """Descarga un vídeo de YouTube en `carpeta` (máx. 720p, MP4).

    Es la misma lógica que prueba_motor.py, pero convertida en función:
    - ya no usa input() ni print(): quien la llame decide qué hacer con el progreso.
    """
    opciones = {
        "outtmpl": str(carpeta / "%(title)s.%(ext)s"),
        "format": "bv*[height<=720][ext=mp4]+ba[ext=m4a]/b[height<=720]",
        "merge_output_format": "mp4",
    }
    if al_progresar is not None:
        opciones["progress_hooks"] = [al_progresar]

    with YoutubeDL(opciones) as ydl:
        ydl.download([url])
