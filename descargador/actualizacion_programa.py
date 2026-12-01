"""Actualización del propio programa desde las Releases de GitHub (sin Qt).

Pasos:
  1. buscar_version_nueva(): pregunta a la API de GitHub por la última Release y la
     compara con nuestra versión (descargador.__version__).
  2. descargar(): baja su "Descargador-windows.zip" y comprueba su huella SHA-256.
  3. preparar(): lo descomprime en una carpeta aparte, comprobando que no hay trampas.
  4. lanzar_reemplazo(): Windows no deja sobrescribir un .exe que se está ejecutando.
     Por eso escribimos un pequeño script de PowerShell que: espera a que el programa se
     cierre, copia los archivos nuevos encima de los viejos y vuelve a abrirlo. Lo
     lanzamos "por separado" y cerramos el programa.

Solo se reemplaza cuando corremos como .exe. Con "python main.py" solo se avisa (el
código se actualiza con "git pull").
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen

from descargador import __version__
from descargador.config import CARPETA_DATOS

REPOSITORIO = "ArslanMe/MyDownload"
API_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
NOMBRE_ZIP = "Descargador-windows.zip"
NOMBRE_EXE = "Descargador.exe"
CARPETA = CARPETA_DATOS / "actualizacion"
TIEMPO_ESPERA = 20


@dataclass
class VersionNueva:
    version: str          # "0.2.0"
    notas: str            # el texto de la Release (lo que cambia)
    url_zip: str
    tamano: int
    huella: str | None    # SHA-256 del .zip, si GitHub la da
    url_pagina: str       # la página de la Release, para verla en el navegador


def a_tupla(version: str) -> tuple[int, ...]:
    """ "V0.10.2" -> (0, 10, 2). Como con yt-dlp: comparar como texto fallaría
    ("0.10" < "0.9" alfabéticamente), como tuplas de números no."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


def buscar_version_nueva(actual: str = __version__, url: str = API_ULTIMA) -> VersionNueva | None:
    """La última Release si es más nueva que `actual` y trae el .zip; si no, None.
    Lanza OSError si no hay conexión (quien llama decide si avisar o callar)."""
    peticion = Request(url, headers={"Accept": "application/vnd.github+json",
                                     "User-Agent": "Descargador"})
    with urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta:
        datos = json.load(respuesta)
    etiqueta = datos.get("tag_name") or ""
    if datos.get("draft") or datos.get("prerelease") or a_tupla(etiqueta) <= a_tupla(actual):
        return None
    zip_ = next((a for a in datos.get("assets", []) if a.get("name") == NOMBRE_ZIP), None)
    if zip_ is None:
        return None    # Release sin .zip (aún construyéndose): ya lo veremos otro día
    digest = zip_.get("digest") or ""
    return VersionNueva(
        version=etiqueta.lstrip("vV"),
        notas=datos.get("body") or "",
        url_zip=zip_["browser_download_url"],
        tamano=zip_.get("size") or 0,
        huella=digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
        url_pagina=datos.get("html_url") or f"https://github.com/{REPOSITORIO}/releases",
    )


def descargar(nueva: VersionNueva, al_progresar: Callable[[int, int], None] | None = None,
              cancelar: Callable[[], bool] | None = None) -> Path:
    """Baja el .zip a la carpeta de actualización y comprueba su huella. Devuelve la ruta."""
    CARPETA.mkdir(parents=True, exist_ok=True)
    destino = CARPETA / NOMBRE_ZIP
    temporal = destino.with_name(destino.name + ".part")
    huella = hashlib.sha256()   # la calculamos MIENTRAS bajamos: sin leer el archivo dos veces
    bajado = 0
    peticion = Request(nueva.url_zip, headers={"User-Agent": "Descargador"})
    try:
        with urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta, open(temporal, "wb") as f:
            total = int(respuesta.headers.get("Content-Length") or nueva.tamano or 0)
            while bloque := respuesta.read(256 * 1024):
                if cancelar and cancelar():
                    raise InterruptedError("Actualización cancelada")
                f.write(bloque)
                huella.update(bloque)
                bajado += len(bloque)
                if al_progresar:
                    al_progresar(bajado, total)
        if nueva.huella and huella.hexdigest() != nueva.huella:
            raise ValueError("El archivo descargado no coincide con el publicado (huella SHA-256)")
        if nueva.tamano and bajado != nueva.tamano:
            raise ValueError("La descarga de la actualización está incompleta")
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise
    temporal.replace(destino)
    return destino


def preparar(zip_: Path) -> Path:
    """Descomprime la actualización en una carpeta aparte y devuelve la carpeta que
    contiene Descargador.exe (dentro del .zip va en "Descargador/").

    Seguridad ("zip slip"): un .zip malicioso puede traer nombres como
    "../../Windows/algo.dll" que, al descomprimir, se escribirían FUERA de la carpeta.
    Antes de extraer comprobamos que cada archivo cae dentro de ella."""
    carpeta = CARPETA / "nueva"
    if carpeta.exists():
        _borrar_carpeta(carpeta)
    carpeta.mkdir(parents=True)
    raiz = carpeta.resolve()
    with zipfile.ZipFile(zip_) as z:
        for nombre in z.namelist():
            # resolve() convierte "a/../../b" en la ruta real a la que apunta.
            ruta = (carpeta / nombre).resolve()
            if raiz != ruta and raiz not in ruta.parents:
                raise ValueError(f"El .zip contiene una ruta no permitida: {nombre}")
        z.extractall(carpeta)
    exes = list(carpeta.rglob(NOMBRE_EXE))
    if len(exes) != 1:
        raise ValueError(f"El .zip no contiene {NOMBRE_EXE}")
    return exes[0].parent


# Script de PowerShell que hace el reemplazo cuando el programa ya se ha cerrado.
# param(...) son sus "argumentos". robocopy es la herramienta de Windows para copiar
# carpetas: /E copia subcarpetas, /R:5 /W:1 reintenta 5 veces esperando 1 s (por si algún
# archivo tarda en liberarse). No usamos /MIR, que BORRARÍA lo que no esté en la
# versión nueva: si el usuario guardó algo suyo en la carpeta del programa, se respeta.
# /IS e /IT: copiar SIEMPRE, aunque el archivo parezca el mismo. Sin ellos, robocopy se
# salta los que tienen igual tamaño y fecha, y un .exe nuevo podría quedarse sin copiar.
# robocopy devuelve códigos 0-7 cuando todo va bien y 8 o más si algo falla.
SCRIPT = r"""param([int]$Proceso, [string]$Origen, [string]$Destino, [string]$Registro, [string]$Exe = "")
Start-Transcript -Path $Registro -Force | Out-Null
try { Wait-Process -Id $Proceso -Timeout 120 -ErrorAction Stop } catch { }
Start-Sleep -Seconds 1
robocopy $Origen $Destino /E /IS /IT /R:5 /W:1 /NFL /NDL /NP
$codigo = $LASTEXITCODE
if ($codigo -lt 8) {
    Write-Output "Actualizado"
    Remove-Item -LiteralPath (Split-Path $Origen) -Recurse -Force -ErrorAction SilentlyContinue
} else {
    Write-Output "robocopy falló con el código $codigo"
}
if ($Exe) { Start-Process -FilePath $Exe }
Stop-Transcript | Out-Null
"""


def lanzar_reemplazo(origen: Path, destino: Path, exe: Path | None,
                     proceso: int | None = None) -> Path:
    """Escribe el script y lo lanza aparte de este programa. Devuelve la ruta del registro
    (lo que el script escribe), por si hay que revisar qué pasó.

    Todo lo que PowerShell escriba (también sus errores, si ni siquiera llega a arrancar
    el script) va a "reemplazar.salida.txt", junto al registro."""
    if sys.platform != "win32":
        raise OSError("La actualización automática solo funciona en Windows")
    CARPETA.mkdir(parents=True, exist_ok=True)
    script = CARPETA / "reemplazar.ps1"
    script.write_text(SCRIPT, encoding="utf-8-sig")   # PowerShell prefiere UTF-8 con BOM
    registro = CARPETA / "reemplazar.log"
    argumentos = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                  "-Proceso", str(proceso or os.getpid()), "-Origen", str(origen),
                  "-Destino", str(destino), "-Registro", str(registro)]
    if exe:
        # Solo si hay algo que pasar: con -File, un argumento vacío ("") puede perderse y
        # descolocar los siguientes.
        argumentos += ["-Exe", str(exe)]
    # CREATE_NO_WINDOW: PowerShell tiene consola (la necesita para arrancar) pero oculta.
    # (Con DETACHED_PROCESS no tendría ninguna y puede cerrarse sin hacer nada.) El hijo
    # sigue vivo aunque este programa se cierre: en Windows, cerrar el padre no mata a
    # sus hijos.
    with open(CARPETA / "reemplazar.salida.txt", "w", encoding="utf-8") as salida:
        subprocess.Popen(argumentos, creationflags=0x08000000, stdin=subprocess.DEVNULL,
                         stdout=salida, stderr=subprocess.STDOUT, close_fds=True)
    return registro


def _borrar_carpeta(carpeta: Path) -> None:
    shutil.rmtree(carpeta, ignore_errors=True)
