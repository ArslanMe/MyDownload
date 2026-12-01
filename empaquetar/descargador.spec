# Receta de PyInstaller para construir Descargador.exe. No se usa a mano: la usa
# construir.ps1, que antes deja preparadas las dependencias en empaquetar/dependencias/.
#
# Un .spec es un archivo Python normal. PyInstaller lo ejecuta y nos da ya definidas
# Analysis, PYZ, EXE, COLLECT y SPECPATH (la carpeta donde está este archivo).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

RAIZ = Path(SPECPATH).parent
DEPENDENCIAS = Path(SPECPATH) / "dependencias"

# --------------------------------------------------------------------------------------
# Biblioteca estándar COMPLETA.
# yt-dlp no va congelado (ver más abajo), así que PyInstaller no puede saber qué módulos
# de Python usarán las versiones FUTURAS de yt-dlp que descargue el actualizador. Si una
# usara un módulo que no incluimos, fallaría. Por eso metemos toda la biblioteca estándar
# (unos pocos MB), salvo lo que seguro no hace falta.
# --------------------------------------------------------------------------------------
NO_HACEN_FALTA = {"tkinter", "turtle", "turtledemo", "idlelib", "test", "lib2to3",
                  "ensurepip", "venv", "pydoc_data", "this", "antigravity"}
estandar = []
for modulo in sorted(sys.stdlib_module_names):   # nombres de toda la biblioteca estándar
    if modulo not in NO_HACEN_FALTA and not modulo.startswith("_"):
        estandar += collect_submodules(modulo)

a = Analysis(
    [str(RAIZ / "main.py")],
    pathex=[str(RAIZ)],
    hiddenimports=estandar,
    datas=[
        (str(DEPENDENCIAS / "bin"), "bin"),          # ffmpeg, ffprobe, deno
        (str(DEPENDENCIAS / "yt-dlp"), "yt-dlp"),    # los .whl de yt-dlp y yt-dlp-ejs
        (str(RAIZ / "descargador" / "recursos"), "descargador/recursos"),  # icono y ayuda
        (str(RAIZ / "LICENSE"), "."),                # "Ver licencia" en Acerca de
        (str(RAIZ / "extension"), "extension"),      # la extensión del navegador
    ],
    excludes=sorted(NO_HACEN_FALTA),
)

# --------------------------------------------------------------------------------------
# Sacamos yt-dlp (y yt-dlp-ejs) de lo congelado.
# Analysis ha recorrido yt-dlp para descubrir lo que necesita (certifi, brotli,
# websockets, módulos de Python...): eso SÍ se queda. Pero el código de yt-dlp no:
# lo congelado tiene prioridad sobre sys.path, y entonces el actualizador nunca podría
# sustituirlo por una versión nueva. yt-dlp viaja como .whl en la carpeta "yt-dlp".
# --------------------------------------------------------------------------------------
def es_de_yt_dlp(nombre: str) -> bool:
    raiz = nombre.replace("\\", "/").split("/")[0].split(".")[0]
    return raiz in ("yt_dlp", "yt_dlp_ejs")

a.pure = [m for m in a.pure if not es_de_yt_dlp(m[0])]
a.datas = [d for d in a.datas if not es_de_yt_dlp(d[0])]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,      # modo "carpeta" (onedir): ver construir.ps1
    name="Descargador",
    icon=str(Path(SPECPATH) / "icono.ico"),
    console=False,              # programa de ventana: sin la consola negra detrás
    upx=False,
)

coll = COLLECT(exe, a.binaries, a.datas, name="Descargador", upx=False)
