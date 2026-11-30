"""Ajustes generales. Sin Qt: lo usan tanto el motor como la interfaz."""
import os
from pathlib import Path

# En Windows esto es C:\Users\<tu usuario>\Downloads\Descargador
CARPETA_DESCARGAS = Path.home() / "Downloads" / "Descargador"

# Datos internos del programa (p. ej. las versiones nuevas de yt-dlp).
# Windows: C:\Users\<tu usuario>\AppData\Local\Descargador
# Linux:   ~/.local/share/Descargador
if os.name == "nt":
    _base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
else:
    _base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
CARPETA_DATOS = _base / "Descargador"
