# Descargador

Gestor de descargas estilo IDM/JDownloader: vídeos (YouTube y otras webs) y cualquier archivo por enlace directo.

- Lenguaje: Python 3.12, interfaz con PySide6
- Motor: yt-dlp (con Deno para YouTube) + FFmpeg para vídeo; descargador HTTP propio para archivos
- Solo Windows (no hay versión Android prevista)
- Debe actualizar yt-dlp automáticamente
- Explica cada paso: quiero entender el código, no solo recibirlo