"""Actualización del propio programa desde las Releases de GitHub (sin Qt).

Pasos:
  1. buscar_version_nueva(): pregunta a la API de GitHub por la última Release y la
     compara con nuestra versión (descargador.__version__).
  2. descargar(): baja lo que toca y comprueba su huella SHA-256:
       - si el programa está INSTALADO: "Descargador-instalador.exe";
       - si es PORTABLE: "Descargador-windows.zip".
  3. Windows no deja sobrescribir un .exe que se está ejecutando. Por eso escribimos un
     pequeño script de PowerShell que espera a que el programa se cierre, hace el cambio
     y lo vuelve a abrir. Lo lanzamos "por separado" y cerramos el programa.
       - Instalado: lanzar_instalador() ejecuta el instalador nuevo en modo silencioso
         (así Windows sabe la versión nueva en "Aplicaciones instaladas").
       - Portable: preparar() descomprime el .zip comprobando que no hay trampas, y
         lanzar_reemplazo() copia los archivos encima de los viejos.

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
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen

from descargador import __version__
from descargador.config import CARPETA_DATOS
from descargador.idioma import tr

REPOSITORIO = "ArslanMe/MyDownload"
API_ULTIMA = f"https://api.github.com/repos/{REPOSITORIO}/releases/latest"
NOMBRE_ZIP = "Descargador-windows.zip"
NOMBRE_INSTALADOR = "Descargador-instalador.exe"
NOMBRE_EXE = "Descargador.exe"
CARPETA = CARPETA_DATOS / "actualizacion"
TIEMPO_ESPERA = 20


@dataclass
class VersionNueva:
    version: str          # "0.2.0"
    notas: str            # el texto de la Release (lo que cambia)
    url: str              # el archivo que hay que bajar (el instalador o el .zip)
    tamano: int
    huella: str | None    # su SHA-256, si GitHub la da
    url_pagina: str       # la página de la Release, para verla en el navegador
    nombre: str = NOMBRE_ZIP   # NOMBRE_INSTALADOR o NOMBRE_ZIP

    @property
    def es_instalador(self) -> bool:
        return self.nombre == NOMBRE_INSTALADOR


def a_tupla(version: str) -> tuple[int, ...]:
    """ "V0.10.2" -> (0, 10, 2). Como con yt-dlp: comparar como texto fallaría
    ("0.10" < "0.9" alfabéticamente), como tuplas de números no."""
    return tuple(int(n) for n in re.findall(r"\d+", version))


def buscar_version_nueva(actual: str = __version__, url: str = API_ULTIMA,
                         instalado: bool = False) -> VersionNueva | None:
    """La última Release si es más nueva que `actual` y trae lo que necesitamos (el
    instalador si estamos instalados, el .zip si somos portables); si no, None.
    Lanza OSError si no hay conexión (quien llama decide si avisar o callar)."""
    peticion = Request(url, headers={"Accept": "application/vnd.github+json",
                                     "User-Agent": "Descargador"})
    with urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta:
        datos = json.load(respuesta)
    etiqueta = datos.get("tag_name") or ""
    if datos.get("draft") or datos.get("prerelease") or a_tupla(etiqueta) <= a_tupla(actual):
        return None
    archivos = {a.get("name"): a for a in datos.get("assets", [])}
    # Instalado: mejor el instalador. Si esa Release no lo trae (las antiguas solo traían
    # el .zip), el .zip también sirve: se copia encima igual que en el portable.
    preferidos = [NOMBRE_INSTALADOR, NOMBRE_ZIP] if instalado else [NOMBRE_ZIP]
    elegido = next((archivos[n] for n in preferidos if n in archivos), None)
    if elegido is None:
        return None    # Release aún sin archivos (construyéndose): ya lo veremos otro día
    digest = elegido.get("digest") or ""
    return VersionNueva(
        version=etiqueta.lstrip("vV"),
        notas=datos.get("body") or "",
        url=elegido["browser_download_url"],
        tamano=elegido.get("size") or 0,
        huella=digest.removeprefix("sha256:") if digest.startswith("sha256:") else None,
        url_pagina=datos.get("html_url") or f"https://github.com/{REPOSITORIO}/releases",
        nombre=elegido["name"],
    )


def descargar(nueva: VersionNueva, al_progresar: Callable[[int, int], None] | None = None,
              cancelar: Callable[[], bool] | None = None) -> Path:
    """Baja el instalador o el .zip a la carpeta de actualización y comprueba su huella.
    Devuelve la ruta."""
    CARPETA.mkdir(parents=True, exist_ok=True)
    destino = CARPETA / nueva.nombre
    temporal = destino.with_name(destino.name + ".part")
    huella = hashlib.sha256()   # la calculamos MIENTRAS bajamos: sin leer el archivo dos veces
    bajado = 0
    peticion = Request(nueva.url, headers={"User-Agent": "Descargador"})
    try:
        with urlopen(peticion, timeout=TIEMPO_ESPERA) as respuesta, open(temporal, "wb") as f:
            total = int(respuesta.headers.get("Content-Length") or nueva.tamano or 0)
            while bloque := respuesta.read(256 * 1024):
                if cancelar and cancelar():
                    raise InterruptedError(tr("Actualización cancelada"))
                f.write(bloque)
                huella.update(bloque)
                bajado += len(bloque)
                if al_progresar:
                    al_progresar(bajado, total)
        if nueva.huella and huella.hexdigest() != nueva.huella:
            raise ValueError(tr("El archivo descargado no coincide con el publicado (huella SHA-256)"))
        if nueva.tamano and bajado != nueva.tamano:
            raise ValueError(tr("La descarga de la actualización está incompleta"))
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
                raise ValueError(tr("El .zip contiene una ruta no permitida: {nombre}", nombre=nombre))
        z.extractall(carpeta)
    exes = list(carpeta.rglob(NOMBRE_EXE))
    if len(exes) != 1:
        raise ValueError(tr("El .zip no contiene {exe}", exe=NOMBRE_EXE))
    return exes[0].parent


# Script de PowerShell que hace el reemplazo cuando el programa ya se ha cerrado.
# param(...) son sus "argumentos". robocopy es la herramienta de Windows para copiar
# carpetas: /E copia subcarpetas, /R:5 /W:1 reintenta 5 veces esperando 1 s (por si algún
# archivo tarda en liberarse). No usamos /MIR, que BORRARÍA lo que no esté en la
# versión nueva: si el usuario guardó algo suyo en la carpeta del programa, se respeta.
# /IS e /IT: copiar SIEMPRE, aunque el archivo parezca el mismo. Sin ellos, robocopy se
# salta los que tienen igual tamaño y fecha, y un .exe nuevo podría quedarse sin copiar.
# robocopy devuelve códigos 0-7 cuando todo va bien y 8 o más si algo falla.
SCRIPT = r"""param([int]$Proceso, [string]$Origen, [string]$Destino, [string]$Registro, [string]$Estado, [string]$Exe = "")
Start-Transcript -Path $Registro -Force | Out-Null
Set-Content -LiteralPath $Estado -Value "instalando"
try { Wait-Process -Id $Proceso -Timeout 120 -ErrorAction Stop } catch { }
Start-Sleep -Seconds 1
robocopy $Origen $Destino /E /IS /IT /R:5 /W:1 /NFL /NDL /NP
$codigo = $LASTEXITCODE
if ($codigo -lt 8) {
    Write-Output "Actualizado"
    Set-Content -LiteralPath $Estado -Value "ok"
    Remove-Item -LiteralPath (Split-Path $Origen) -Recurse -Force -ErrorAction SilentlyContinue
} else {
    Write-Output "robocopy falló con el código $codigo"
    Set-Content -LiteralPath $Estado -Value "error $codigo"
}
if ($Exe) { Start-Process -FilePath $Exe }
Stop-Transcript | Out-Null
"""


# El mismo truco para la versión instalada, pero en vez de copiar, ejecuta el instalador:
#   /SILENT            sin preguntas (instala en la misma carpeta de antes), pero CON su
#                      ventanita de progreso: así se ve que se está instalando. (Con
#                      /VERYSILENT no se veía nada durante casi un minuto, parecía que no
#                      hacía nada, y abrir el programa a mano en ese rato lo estropeaba.)
#   /SUPPRESSMSGBOXES  ni siquiera mensajes de error emergentes
#   /NORESTART         nunca reiniciar Windows
#   /ACTUALIZAR        nuestro: le dice que es una actualización, para que no vuelva a
#                      crear el icono del escritorio ni el inicio con Windows si los quitaste
#   /LOG=...           su propio registro, por si algo falla
# Si se instaló "para todos los usuarios", el instalador pedirá permiso (UAC) él solo.
SCRIPT_INSTALADOR = r"""param([int]$Proceso, [string]$Instalador, [string]$Registro, [string]$Estado, [string]$Exe = "")
Start-Transcript -Path $Registro -Force | Out-Null
Set-Content -LiteralPath $Estado -Value "instalando"
try { Wait-Process -Id $Proceso -Timeout 120 -ErrorAction Stop } catch { }
Start-Sleep -Seconds 1
$log = Join-Path (Split-Path $Registro) "instalador.log"
$argumentos = @("/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ACTUALIZAR", "/LOG=`"$log`"")
$p = Start-Process -FilePath $Instalador -ArgumentList $argumentos -Wait -PassThru
if ($p.ExitCode -eq 0) {
    Write-Output "Actualizado"
    Set-Content -LiteralPath $Estado -Value "ok"
    Remove-Item -LiteralPath $Instalador -Force -ErrorAction SilentlyContinue
} else {
    Write-Output "El instalador terminó con el código $($p.ExitCode)"
    Set-Content -LiteralPath $Estado -Value "error $($p.ExitCode)"
}
if ($Exe) { Start-Process -FilePath $Exe }
Stop-Transcript | Out-Null
"""


def lanzar_reemplazo(origen: Path, destino: Path, exe: Path | None,
                     proceso: int | None = None) -> Path:
    """Portable: escribe el script de copiar y lo lanza aparte de este programa.
    Devuelve la ruta del registro (lo que el script escribe), por si hay que revisar qué
    pasó."""
    return _lanzar_script("reemplazar", SCRIPT, ["-Origen", str(origen), "-Destino", str(destino)],
                          exe, proceso)


def lanzar_instalador(instalador: Path, exe: Path | None, proceso: int | None = None) -> Path:
    """Instalado: escribe el script que ejecuta el instalador nuevo y lo lanza aparte."""
    return _lanzar_script("instalar", SCRIPT_INSTALADOR, ["-Instalador", str(instalador)],
                          exe, proceso)


def _lanzar_script(nombre: str, codigo: str, propios: list[str], exe: Path | None,
                   proceso: int | None) -> Path:
    """Todo lo que PowerShell escriba (también sus errores, si ni siquiera llega a arrancar
    el script) va a "<nombre>.salida.txt", junto al registro."""
    if sys.platform != "win32":
        raise OSError(tr("La actualización automática solo funciona en Windows"))
    CARPETA.mkdir(parents=True, exist_ok=True)
    script = CARPETA / f"{nombre}.ps1"
    script.write_text(codigo, encoding="utf-8-sig")   # PowerShell prefiere UTF-8 con BOM
    registro = CARPETA / f"{nombre}.log"
    archivo_estado().write_text("instalando", encoding="utf-8")   # ya, por si el script tarda
    argumentos = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                  "-Proceso", str(proceso or os.getpid()), *propios, "-Registro", str(registro),
                  "-Estado", str(archivo_estado())]
    if exe:
        # Solo si hay algo que pasar: con -File, un argumento vacío ("") puede perderse y
        # descolocar los siguientes.
        argumentos += ["-Exe", str(exe)]
    # CREATE_NO_WINDOW: PowerShell tiene consola (la necesita para arrancar) pero oculta.
    # (Con DETACHED_PROCESS no tendría ninguna y puede cerrarse sin hacer nada.) El hijo
    # sigue vivo aunque este programa se cierre: en Windows, cerrar el padre no mata a
    # sus hijos.
    with open(CARPETA / f"{nombre}.salida.txt", "w", encoding="utf-8") as salida:
        subprocess.Popen(argumentos, creationflags=0x08000000, stdin=subprocess.DEVNULL,
                         stdout=salida, stderr=subprocess.STDOUT, close_fds=True)
    return registro


# "¿Cómo fue la actualización?" Lo escribe el script: "instalando" mientras trabaja, y al
# acabar "ok" o "error <código>". El programa lo lee al arrancar (ver estado_actualizacion).
def archivo_estado() -> Path:
    return CARPETA / "estado.txt"


CADUCA = 15 * 60      # un "instalando" de hace más de 15 minutos es de un intento que se cortó


def estado_actualizacion(estado: Path | None = None) -> str | None:
    """Al abrir el programa:
      - "instalando": se está actualizando AHORA (alguien lo abrió durante la instalación).
      - "ok" / "error <código>": cómo terminó la última actualización (se lee una vez).
      - None: nada que contar."""
    estado = estado or archivo_estado()
    try:
        texto = estado.read_text(encoding="utf-8-sig").strip()
        antiguedad = time.time() - estado.stat().st_mtime
    except OSError:
        return None
    if texto == "instalando" and antiguedad < CADUCA:
        return texto                       # no lo borramos: el script lo cambiará al acabar
    estado.unlink(missing_ok=True)
    return texto if texto != "instalando" else None


def _borrar_carpeta(carpeta: Path) -> None:
    shutil.rmtree(carpeta, ignore_errors=True)
