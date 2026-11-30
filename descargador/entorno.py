"""Prepara el entorno al arrancar, sobre todo cuando corremos como .exe (sin Qt).

Cuando PyInstaller empaqueta el programa, el .exe se descomprime en una carpeta
(sys._MEIPASS) que contiene, además del código:

    _internal/
    ├── bin/            ffmpeg.exe, ffprobe.exe, deno.exe
    └── yt-dlp/         los .whl de yt-dlp y yt-dlp-ejs (NO congelados, ver actualizador.py)

Este módulo:
  1. Pone bin/ al principio del PATH: yt-dlp busca "ffmpeg" y "deno" en el PATH, así
     que los encuentra sin que el usuario tenga que instalar nada.
  2. Si no hay consola (un .exe de ventana no la tiene), manda lo que se escribiría en
     ella (avisos y errores de yt-dlp) a un archivo de registro.
"""
import os
import sys
from pathlib import Path

from descargador.config import CARPETA_DATOS

# sys.frozen solo existe dentro de un ejecutable de PyInstaller.
EMPAQUETADO = getattr(sys, "frozen", False)
# Carpeta con lo que acompaña al .exe (o None si corremos con "python main.py").
CARPETA_INCLUIDA = Path(sys._MEIPASS) if EMPAQUETADO else None
ARCHIVO_REGISTRO = CARPETA_DATOS / "registro.txt"


def preparar() -> None:
    if CARPETA_INCLUIDA is not None:
        bin_ = CARPETA_INCLUIDA / "bin"
        # os.pathsep es ";" en Windows: PATH = "C:\...\bin;C:\Windows;..."
        os.environ["PATH"] = f"{bin_}{os.pathsep}{os.environ.get('PATH', '')}"

    if sys.stdout is None or sys.stderr is None:
        # En un .exe sin consola, sys.stdout y sys.stderr son None y cualquier print()
        # o aviso de yt-dlp haría fallar el programa. Los mandamos a un archivo.
        # buffering=1: se escribe línea a línea, así no se pierde nada si se cierra mal.
        ARCHIVO_REGISTRO.parent.mkdir(parents=True, exist_ok=True)
        registro = open(ARCHIVO_REGISTRO, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or registro
        sys.stderr = sys.stderr or registro
