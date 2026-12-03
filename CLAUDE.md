# Descargador

Gestor de descargas estilo IDM/JDownloader: vídeos (YouTube y otras webs) y cualquier archivo por enlace directo.

- Lenguaje: Python 3.12, interfaz con PySide6
- Motor: yt-dlp (con Deno para YouTube) + FFmpeg para vídeo; descargador HTTP propio para archivos
- Solo Windows (no hay versión Android prevista)
- Debe actualizar yt-dlp automáticamente
- Explica cada paso: quiero entender el código, no solo recibirlo
- Versiones: cada PR con una mejora o arreglo sube `__version__` en `descargador/__init__.py` (y el ejemplo de `empaquetar/instalador.iss`) a la siguiente versión de parche (0.3.7 → 0.3.8…). Al fusionar en main, GitHub Actions publica la Release sola.
