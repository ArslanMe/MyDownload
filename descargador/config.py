"""Ajustes generales. Por ahora solo la carpeta de destino."""
from pathlib import Path

# En Windows esto es C:\Users\<tu usuario>\Downloads\Descargador
CARPETA_DESCARGAS = Path.home() / "Downloads" / "Descargador"
