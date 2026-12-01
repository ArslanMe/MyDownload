"""Autoprueba: comprueba que el programa (sobre todo el .exe) tiene todo lo que necesita.

    Descargador.exe --autoprueba informe.txt [enlace_de_prueba]

No abre ninguna ventana: escribe un informe en el archivo indicado y termina con
código 0 si todo está bien o 1 si algo falla. Así se puede verificar cada .exe que
se construya, también en un servidor sin pantalla (GitHub Actions).
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def ejecutar(destino: str, url_prueba: str | None, version_yt_dlp: str) -> int:
    lineas, fallos = [], []

    def comprobar(nombre: str, funcion) -> None:
        """Ejecuta una comprobación; si lanza una excepción, la apunta como fallo."""
        try:
            lineas.append(f"OK    {nombre}: {funcion()}")
        except Exception as error:  # noqa: BLE001 - queremos ver CUALQUIER fallo
            lineas.append(f"FALLO {nombre}: {type(error).__name__}: {error}")
            fallos.append(nombre)

    def yt_dlp_activo():
        import yt_dlp
        import yt_dlp.version
        # Debe venir de un .whl (…\yt_dlp-2026.11.23-py3-none-any.whl\yt_dlp\__init__.py):
        # si viniera de dentro del .exe, la actualización automática no tendría efecto.
        from descargador.entorno import EMPAQUETADO
        if EMPAQUETADO and ".whl" not in yt_dlp.__file__:
            raise RuntimeError(f"yt-dlp no viene de un .whl: {yt_dlp.__file__}")
        return f"{yt_dlp.version.__version__} ({version_yt_dlp} elegida) desde {yt_dlp.__file__}"

    def ejs():
        from yt_dlp.dependencies import yt_dlp_ejs
        if yt_dlp_ejs is None:
            raise RuntimeError("yt-dlp-ejs no está disponible")
        import yt_dlp_ejs.yt.solver as solver
        return f"{yt_dlp_ejs.__file__} (script principal: {len(solver.core())} caracteres)"

    def programa(nombre: str, argumento: str):
        def comprobacion():
            ruta = shutil.which(nombre)  # lo busca en el PATH, igual que yt-dlp
            if ruta is None:
                raise RuntimeError(f"no se encuentra «{nombre}» en el PATH")
            salida = subprocess.run([ruta, argumento], capture_output=True, text=True,
                                    timeout=60, check=True).stdout
            return f"{ruta} -> {salida.splitlines()[0]}"
        return comprobacion

    def qt():
        import PySide6
        from PySide6.QtNetwork import QLocalServer   # para "una sola copia abierta"
        from PySide6.QtWidgets import QApplication   # basta con que carguen sin error
        return f"{PySide6.__version__} ({QApplication.__name__} y {QLocalServer.__name__} disponibles)"

    def extractores():
        from descargador.motor.descarga import es_sitio_de_video
        if not es_sitio_de_video("https://www.youtube.com/watch?v=jNQXAC9IVRw"):
            raise RuntimeError("no reconoce YouTube")
        return "reconoce YouTube"

    def descarga():
        import time
        from descargador.motor.descarga import buscar_formato, descargar
        # Hasta 3 intentos: los servidores de descargas (también los de GitHub, adonde
        # redirige 7-zip.org) fallan a veces un momento ("618 jwt:expired"), y eso no
        # dice nada de si el .exe funciona.
        for intento in range(1, 4):
            try:
                with tempfile.TemporaryDirectory() as carpeta:
                    descargar(url_prueba, Path(carpeta), buscar_formato("720p"))
                    archivos = [f"{p.name} ({p.stat().st_size} B)" for p in Path(carpeta).iterdir()]
                break
            except OSError:
                if intento == 3:
                    raise
                time.sleep(5 * intento)
        if not archivos:
            raise RuntimeError("no se descargó nada")
        return ", ".join(archivos)

    comprobar("Python", lambda: sys.version.split()[0])
    comprobar("yt-dlp", yt_dlp_activo)
    comprobar("yt-dlp-ejs", ejs)
    comprobar("FFmpeg", programa("ffmpeg", "-version"))
    comprobar("FFprobe", programa("ffprobe", "-version"))
    comprobar("Deno", programa("deno", "--version"))
    comprobar("PySide6", qt)
    comprobar("Extractores", extractores)

    def extension():
        from descargador.ui.extension import carpeta_incluida, version_de
        version = version_de(carpeta_incluida())
        if version is None:
            raise FileNotFoundError(f"no está en {carpeta_incluida()}")
        return f"versión {version}"

    def puente():
        from descargador.puente import ServidorPuente
        servidor = ServidorPuente(lambda pedido: None, puerto=0)   # un puerto libre cualquiera
        servidor.server_close()
        return "el buzón para la extensión se puede abrir"

    def siete_zip():
        from descargador.motor.descomprimir import buscar_7z
        ruta = buscar_7z()
        if ruta is None:
            raise FileNotFoundError("no se encuentra 7z")
        salida = subprocess.run([ruta, "i"], capture_output=True, text=True, timeout=30).stdout
        version = next((l.strip() for l in salida.splitlines() if l.strip().startswith("7-Zip")), "")
        if "Rar" not in salida:
            raise RuntimeError("7-Zip no trae el formato RAR (¿falta 7z.dll?)")
        return version.split(":")[0].strip() + " (con RAR)"

    comprobar("7-Zip", siete_zip)
    comprobar("Extensión del navegador", extension)
    comprobar("Puente con la extensión", puente)
    if url_prueba:
        comprobar(f"Descarga de {url_prueba}", descarga)

    lineas.append("")
    lineas.append("RESULTADO: " + ("TODO BIEN" if not fallos else f"FALLAN {', '.join(fallos)}"))
    Path(destino).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return 1 if fallos else 0
