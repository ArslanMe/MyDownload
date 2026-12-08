"""Actualización automática de yt-dlp (sin Qt).

¿POR QUÉ ASÍ Y NO CON "pip install -U yt-dlp"?
pip solo funciona si el programa corre con un Python instalado. Cuando lo empaquetemos
como .exe no habrá pip. En cambio, este método vale para los dos casos:

  1. Un archivo .whl (el formato en que PyPI distribuye paquetes) es simplemente un ZIP.
  2. Python puede IMPORTAR módulos directamente desde un ZIP si ponemos su ruta en sys.path
     (se llama "zipimport"; el propio yt-dlp para Linux se distribuye así).
  3. Así que: descargamos el .whl más reciente a una carpeta nuestra y, al arrancar,
     lo ponemos el PRIMERO en sys.path. Cuando alguien haga "import yt_dlp", Python
     lo encontrará ahí antes que la versión instalada.

DOS REGLAS IMPORTANTES:
  - activar() debe llamarse ANTES del primer "import yt_dlp". Un módulo ya importado no
    se puede cambiar en caliente, por eso una actualización se aplica al REINICIAR.
  - yt-dlp exige una versión EXACTA de yt-dlp-ejs (los scripts que Deno ejecuta para
    resolver los retos de YouTube). Por eso siempre actualizamos los dos juntos.

Este archivo NO importa yt_dlp: si lo hiciera, ya sería tarde para cambiar sys.path.
"""
import hashlib
import importlib.metadata
import json
import os
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

from descargador.config import CARPETA_DATOS
from descargador.entorno import CARPETA_INCLUIDA
from descargador.idioma import tr

CARPETA = CARPETA_DATOS / "yt-dlp"
ARCHIVO_ESTADO = CARPETA / "estado.json"   # qué versión descargamos y en qué archivos
URL_PYPI = "https://pypi.org/pypi/{paquete}/{version}json"
TIEMPO_ESPERA = 20  # segundos antes de rendirse si PyPI no responde

# Paquete de PyPI -> nombre del módulo Python que contiene (para validar el .whl).
MODULOS = {"yt-dlp": "yt_dlp", "yt-dlp-ejs": "yt_dlp_ejs"}


# --------------------------------------------------------------------------
# 1) Al arrancar: decidir qué yt-dlp usar
# --------------------------------------------------------------------------

def activar() -> str:
    """Decide qué yt-dlp se usa en esta sesión y lo pone en sys.path. Devuelve su versión.

    Hay hasta dos candidatos:
      - el "de serie": instalado con pip, o los .whl que acompañan al .exe;
      - el descargado por este actualizador en una sesión anterior.
    Gana el más nuevo.
    """
    serie, archivos_serie = _version_de_serie()
    estado = _leer_estado()
    _limpiar_archivos_viejos(estado)

    descargada = estado.get("version")
    archivos = [CARPETA / nombre for nombre in estado.get("archivos", [])]

    if descargada and all(a.is_file() for a in archivos) and _es_mas_nueva(descargada, serie):
        usar, version = archivos, descargada
    else:
        usar, version = archivos_serie, serie
    # insert(0, ...) = al principio: Python busca en sys.path por orden.
    for archivo in reversed(usar):
        sys.path.insert(0, str(archivo))
    return version or "desconocida"


def _version_de_serie() -> tuple[str | None, list[Path]]:
    """Versión de yt-dlp que trae el programa "de serie", y sus .whl si hay que activarlos.

    - Con "python main.py": la instalada con pip (leída de sus metadatos, ¡sin importar
      yt_dlp!). No hay que añadir nada a sys.path: pip ya lo dejó accesible.
    - En el .exe: yt-dlp NO va congelado dentro (ver construir.ps1), sino como .whl en
      la carpeta del programa. Su versión sale del nombre: yt_dlp-2026.11.23-py3-...whl
    """
    if CARPETA_INCLUIDA is not None:
        ruedas = sorted((CARPETA_INCLUIDA / "yt-dlp").glob("*.whl"))
        for rueda in ruedas:
            if rueda.name.startswith("yt_dlp-"):
                return rueda.name.split("-")[1], ruedas
        return None, []
    try:
        return importlib.metadata.version("yt-dlp"), []
    except importlib.metadata.PackageNotFoundError:
        return None, []


# --------------------------------------------------------------------------
# 2) En segundo plano: buscar e instalar una versión nueva
# --------------------------------------------------------------------------

def buscar_actualizacion(version_actual: str) -> str | None:
    """Pregunta a PyPI cuál es la última versión. Devuelve esa versión si es más
    nueva que `version_actual`, o None si ya estamos al día."""
    ultima = _consultar_pypi("yt-dlp")["info"]["version"]
    # Si ya la bajamos (y solo falta reiniciar para usarla), no la volvemos a bajar.
    descargada = _leer_estado().get("version")
    if descargada and not _es_mas_nueva(ultima, descargada):
        return None
    return ultima if _es_mas_nueva(ultima, version_actual) else None


def instalar(version: str) -> None:
    """Descarga yt-dlp `version` y el yt-dlp-ejs que esa versión exige.

    Si algo falla a mitad, el estado anterior queda intacto: solo escribimos
    estado.json al final, cuando todo se ha descargado y verificado.
    """
    CARPETA.mkdir(parents=True, exist_ok=True)
    datos = _consultar_pypi("yt-dlp", version)
    archivos = [_descargar_wheel("yt-dlp", datos)]

    version_ejs = _version_ejs_requerida(datos["info"].get("requires_dist") or [])
    if version_ejs:
        archivos.append(_descargar_wheel("yt-dlp-ejs", _consultar_pypi("yt-dlp-ejs", version_ejs)))

    _guardar_estado({"version": version, "archivos": [a.name for a in archivos]})


def _consultar_pypi(paquete: str, version: str = "") -> dict:
    """PyPI ofrece un JSON con la info de cada paquete: versión, archivos y sus huellas."""
    url = URL_PYPI.format(paquete=paquete, version=f"{version}/" if version else "")
    with urllib.request.urlopen(url, timeout=TIEMPO_ESPERA) as respuesta:
        return json.load(respuesta)


def _version_ejs_requerida(requisitos: list[str]) -> str | None:
    """Busca algo como "yt-dlp-ejs==0.8.0; extra == 'default'" y devuelve "0.8.0"."""
    for requisito in requisitos:
        coincidencia = re.match(r"yt-dlp-ejs\s*==\s*([\w.]+)", requisito)
        if coincidencia:
            return coincidencia.group(1)
    return None


def _descargar_wheel(paquete: str, datos: dict) -> Path:
    """Descarga el .whl, comprueba su huella SHA-256 y que contiene el módulo."""
    # De todos los archivos publicados, queremos el wheel "py3-none-any"
    # (Python puro: sirve en cualquier sistema). Hay otro ".tar.gz" (código fuente) que no usamos.
    wheel = next(u for u in datos["urls"]
                 if u["packagetype"] == "bdist_wheel" and u["filename"].endswith("-none-any.whl"))
    destino = CARPETA / wheel["filename"]
    if destino.is_file() and _sha256(destino) == wheel["digests"]["sha256"]:
        return destino  # ya lo teníamos

    # Descargamos a un archivo ".part" y solo lo renombramos si todo está bien.
    # Así nunca queda un .whl a medias con el nombre bueno.
    temporal = destino.with_name(destino.name + ".part")
    with urllib.request.urlopen(wheel["url"], timeout=TIEMPO_ESPERA) as respuesta, \
            open(temporal, "wb") as salida:
        while bloque := respuesta.read(64 * 1024):
            salida.write(bloque)

    # La huella SHA-256 es como un DNI del archivo: si cambia un solo byte, cambia
    # por completo. PyPI nos la da, así detectamos descargas corruptas o incompletas.
    if _sha256(temporal) != wheel["digests"]["sha256"]:
        temporal.unlink()
        raise ValueError(tr("La huella de {archivo} no coincide; descarga descartada",
                            archivo=wheel["filename"]))

    modulo = MODULOS[paquete]
    with zipfile.ZipFile(temporal) as zip_:
        if f"{modulo}/__init__.py" not in zip_.namelist():
            temporal.unlink()
            raise ValueError(tr("{archivo} no contiene {modulo}", archivo=wheel["filename"], modulo=modulo))

    os.replace(temporal, destino)  # renombrado "atómico": o se hace entero o no se hace
    return destino


def _sha256(archivo: Path) -> str:
    h = hashlib.sha256()
    with open(archivo, "rb") as f:
        while bloque := f.read(64 * 1024):
            h.update(bloque)
    return h.hexdigest()


# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------

def _es_mas_nueva(a: str | None, b: str | None) -> bool:
    """¿Es la versión `a` más nueva que `b`?

    yt-dlp usa fechas como versión: "2026.11.23" (o "2026.11.23.1"). No sirve comparar
    como texto ("2026.9.1" > "2026.11.1" alfabéticamente), así que las convertimos en
    tuplas de números: (2026, 11, 23) < (2026, 11, 23, 1). Python compara tuplas
    elemento a elemento.
    """
    if not a:
        return False
    if not b:
        return True
    return _a_tupla(a) > _a_tupla(b)


def _a_tupla(version: str) -> tuple[int, ...]:
    return tuple(int(parte) for parte in re.findall(r"\d+", version))


def _leer_estado() -> dict:
    try:
        return json.loads(ARCHIVO_ESTADO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # no existe o está dañado: como si no hubiéramos descargado nada


def _guardar_estado(estado: dict) -> None:
    temporal = ARCHIVO_ESTADO.with_suffix(".tmp")
    temporal.write_text(json.dumps(estado, indent=2), encoding="utf-8")
    os.replace(temporal, ARCHIVO_ESTADO)


def _limpiar_archivos_viejos(estado: dict) -> None:
    """Borra los .whl que ya no se usan. Se hace al ARRANCAR, nunca durante la sesión:
    yt-dlp carga partes de sí mismo según las necesita, así que borrar el .whl que está
    en uso rompería el programa a mitad de una descarga."""
    if not CARPETA.is_dir():
        return
    en_uso = set(estado.get("archivos", []))
    for archivo in CARPETA.iterdir():
        if archivo.suffix in (".whl", ".part") and archivo.name not in en_uso:
            try:
                archivo.unlink()
            except OSError:
                pass  # si no se puede (p. ej. abierto por otro programa), lo intentamos otro día
