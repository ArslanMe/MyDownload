"""Descomprimir al terminar: .zip, .rar, .7z, .tar... y archivos partidos en volúmenes (sin Qt).

No descomprimimos nosotros: usamos 7-Zip (7z.exe), que va incluido en el programa y
entiende casi todos los formatos, también los .rar y los partidos en volúmenes. Lo
ejecutamos como un programa aparte, igual que haríamos en la consola:

    7z x "peli.part1.rar" -o"C:\\...\\carpeta" -p"contraseña"

Pasos (descomprimir()):
  1. ¿Lleva contraseña? Lo preguntamos con "7z l" (listar). Si la lleva, probamos las de
     tu lista con "7z t" (comprobar) sobre el archivo más pequeño: es rápido y no escribe.
  2. Descomprimimos en una carpeta temporal oculta junto al destino (".descomprimiendo-…").
     Si algo falla a medias, se borra y no queda basura mezclada con tus archivos.
  3. Movemos lo descomprimido a su sitio, sin pisar nada ("foto (1).jpg" si ya existe).
     Si dentro solo hay UNA cosa (una carpeta o un archivo), la ponemos tal cual, para no
     acabar con "peli\\peli\\peli.mkv".
  4. Si lo pediste, borramos los comprimidos (todas sus partes).

Seguridad: un archivo comprimido puede venir preparado para escribir FUERA de su carpeta
("../../Windows/algo.dll"). 7-Zip ya quita esas rutas peligrosas, y además lo sacamos
todo primero a una carpeta temporal y solo movemos lo que hay DENTRO de ella. Por eso
importa tener un 7-Zip reciente: construir.ps1 baja siempre la última versión.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from descargador.motor.capturador import _volumen
from descargador.idioma import N_, tr

# Extensiones de un archivo comprimido "normal" (de una pieza).
EXTENSIONES = (".zip", ".7z", ".rar", ".tar", ".tgz", ".tar.gz", ".tar.bz2", ".tar.xz", ".tbz2", ".txz")
TIEMPO_LISTAR = 120              # segundos para listar o comprobar (no para descomprimir)
SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0   # CREATE_NO_WINDOW

# Lo que 7-Zip escribe cuando algo va mal -> lo que le decimos al usuario.
_ERRORES = [
    (re.compile(r"Wrong password|Can not open encrypted archive", re.I),
     N_("La contraseña no es correcta (o no está en tu lista de contraseñas)")),
    (re.compile(r"Missing volume|Unexpected end of archive|There are some data after the end", re.I),
     N_("Faltan partes del archivo o alguna está incompleta")),
    (re.compile(r"Data Error|CRC Failed|Headers Error", re.I),
     N_("El archivo está dañado")),
    (re.compile(r"Can not open (the )?file as archive|is not supported archive", re.I),
     N_("No es un archivo comprimido válido")),
    (re.compile(r"There is not enough space|No space left", re.I),
     N_("No hay espacio suficiente en el disco")),
]


class ErrorDescompresion(Exception):
    """Algo salió mal al descomprimir; el mensaje ya está pensado para el usuario."""


class ContrasenaNecesaria(ErrorDescompresion):
    """Lleva contraseña y ninguna de las que tenemos sirve. La interfaz la pide al usuario
    y vuelve a intentarlo con ella (ver ventana_principal._pedir_contrasena)."""


_CONTRASENA = re.compile(r"Wrong password|Can not open encrypted archive", re.I)


def _error(salida: str) -> ErrorDescompresion:
    """El error que toca según lo que escribió 7-Zip."""
    clase = ContrasenaNecesaria if _CONTRASENA.search(salida) else ErrorDescompresion
    return clase(_traducir_error(salida))


@dataclass
class OpcionesDescompresion:
    subcarpeta: bool = True        # en una carpeta con el nombre del archivo (si no, al lado)
    borrar: bool = False           # borrar los comprimidos si todo fue bien
    contrasenas: list[str] = field(default_factory=list)


@dataclass
class Resultado:
    destino: Path                  # carpeta (o archivo) donde quedó lo descomprimido
    contrasena: str | None         # la que funcionó (None si no hacía falta)
    borrados: list[Path] = field(default_factory=list)
    # Los que se pidió borrar y no se pudo, con el motivo (p. ej. abiertos en otro programa).
    no_borrados: list[tuple[Path, str]] = field(default_factory=list)


# --------------------------------------------------------------------------------------
# ¿Es un comprimido? ¿De qué grupo de volúmenes?
# --------------------------------------------------------------------------------------

def clave_de_grupo(nombre: str) -> tuple[str, int] | None:
    """Para saber qué archivos van juntos: ("peli.rar", 2) para "peli.part2.rar".

    La clave (en minúsculas) es la misma para todas las partes de un archivo, y el número
    dice el orden. La parte que hay que abrir es la de número más bajo:
        peli.part1.rar, peli.part2.rar...      -> abrir peli.part1.rar
        datos.7z.001, datos.7z.002...          -> abrir datos.7z.001
        viejo.rar (-1), viejo.r00, viejo.r01   -> abrir viejo.rar
        copia.zip (-1), copia.z01, copia.z02   -> abrir copia.zip (7-Zip busca el resto)
    Un comprimido de una sola pieza es un grupo de uno. None si no es un comprimido."""
    minusculas = nombre.lower()
    volumen = _volumen(nombre)
    if volumen is not None:
        base, numero = volumen
        base = base.lower()
        if re.search(r"\.part\d+\.rar$", minusculas):
            return f"{base}.rar", numero
        if re.search(r"\.r\d{2}$", minusculas):
            return f"{base}.rar", numero
        if re.search(r"\.z\d{2}$", minusculas):
            return f"{base}.zip", numero
        return base, numero                         # datos.7z.001 -> "datos.7z"
    if minusculas.endswith(EXTENSIONES):
        return minusculas, -1                       # x.rar va antes que x.r00; x.zip, antes que x.z01
    return None


def es_comprimido(nombre: str) -> bool:
    return clave_de_grupo(nombre) is not None


def partes_de(archivo: Path) -> tuple[Path, list[Path]]:
    """(la parte que hay que abrir, todas las partes) mirando qué hay en su carpeta."""
    clave = clave_de_grupo(archivo.name)
    if clave is None:
        raise ErrorDescompresion(tr("No es un archivo comprimido"))
    partes = []
    for otro in archivo.parent.iterdir():
        otra_clave = clave_de_grupo(otro.name)
        if otro.is_file() and otra_clave is not None and otra_clave[0] == clave[0]:
            partes.append((otra_clave[1], otro))
    partes.sort()
    return partes[0][1], [ruta for _, ruta in partes]


def nombre_base(archivo: Path) -> str:
    """El nombre "limpio" para la carpeta: "Peli" para Peli.part1.rar, Peli.7z.001 o Peli.zip."""
    volumen = _volumen(archivo.name)
    nombre = volumen[0] if volumen else archivo.name     # "Peli" / "Peli.7z" / "Peli.zip"
    for extension in sorted(EXTENSIONES, key=len, reverse=True):
        if nombre.lower().endswith(extension):
            return nombre[:-len(extension)] or nombre
    return nombre


# --------------------------------------------------------------------------------------
# 7-Zip
# --------------------------------------------------------------------------------------

def buscar_7z() -> str | None:
    """El 7-Zip incluido en el programa (está en el PATH, ver entorno.py) o el instalado."""
    for nombre in ("7z", "7zz", "7za"):
        if (ruta := shutil.which(nombre)) is not None:
            return ruta
    instalado = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "7-Zip" / "7z.exe"
    return str(instalado) if instalado.is_file() else None


def _siete(*argumentos: str, tiempo: float | None = TIEMPO_LISTAR) -> tuple[int, str]:
    programa = buscar_7z()
    if programa is None:
        raise ErrorDescompresion(tr("No se encuentra 7-Zip para descomprimir"))
    # stdin=DEVNULL: si 7-Zip quisiera preguntar algo (una contraseña), no se queda
    # esperando una respuesta que nunca llegará: recibe "nada" y falla.
    proceso = subprocess.run([programa, *argumentos], capture_output=True, text=True,
                             encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                             timeout=tiempo, creationflags=SIN_VENTANA)
    return proceso.returncode, proceso.stdout + proceso.stderr


def _argumento_contrasena(contrasena: str | None) -> str:
    # Siempre pasamos -p: sin él, 7-Zip PREGUNTARÍA la contraseña. "-p" + una que no puede
    # ser la buena sirve como "sin contraseña" (en un archivo sin cifrar se ignora).
    return f"-p{contrasena}" if contrasena else "-pDescargador-sin-contrasena"


def _traducir_error(salida: str) -> str:
    for patron, mensaje in _ERRORES:
        if patron.search(salida):
            return tr(mensaje)
    ultima = next((l.strip() for l in reversed(salida.splitlines()) if l.strip()), "")
    return (tr("7-Zip no pudo descomprimirlo: {detalle}", detalle=ultima) if ultima
            else tr("7-Zip no pudo descomprimirlo"))


def _listar(archivo: Path, contrasena: str | None) -> tuple[bool, list[tuple[str, int, bool]]]:
    """(¿se pudo abrir?, [(ruta, tamaño, cifrado), ...]). "-slt" = una línea por dato."""
    codigo, salida = _siete("l", "-slt", "-y", _argumento_contrasena(contrasena), "--", str(archivo))
    if codigo != 0:
        if re.search(r"Wrong password|Can not open encrypted archive", salida, re.I):
            return False, []
        raise _error(salida)
    entradas, actual = [], {}
    # Tras "----------" vienen los archivos, separados por líneas en blanco.
    for linea in salida.split("----------", 1)[-1].splitlines() + [""]:
        if not linea.strip():
            if "Path" in actual and actual.get("Folder") != "+":
                entradas.append((actual["Path"], int(actual.get("Size") or 0),
                                 actual.get("Encrypted") == "+"))
            actual = {}
        elif " = " in linea:
            clave, valor = linea.split(" = ", 1)
            actual[clave.strip()] = valor.strip()
    return True, entradas


def buscar_contrasena(archivo: Path, contrasenas: list[str]) -> str | None:
    """None si no lleva contraseña; la que funciona si la lleva. ErrorDescompresion si
    ninguna de la lista vale."""
    candidatas = [None, *dict.fromkeys(c for c in contrasenas if c)]   # sin repetidas
    for candidata in candidatas:
        abierto, entradas = _listar(archivo, candidata)
        if not abierto:
            continue      # los NOMBRES van cifrados y esta contraseña no los abre
        cifradas = [e for e in entradas if e[2]]
        if not cifradas:
            return candidata          # nada cifrado (o la contraseña abrió los nombres)
        # Los nombres se ven pero el contenido va cifrado: probamos la contraseña
        # comprobando ("t") el archivo más pequeño, que es lo más rápido.
        pequeno = min(cifradas, key=lambda e: e[1])[0]
        for otra in (candidatas if candidata is None else [candidata]):
            if otra is None:
                continue
            codigo, _ = _siete("t", "-y", _argumento_contrasena(otra), "--", str(archivo), pequeno)
            if codigo == 0:
                return otra
        break
    raise ContrasenaNecesaria(tr("La contraseña no es correcta (o no está en tu lista de contraseñas)"))


# --------------------------------------------------------------------------------------
# Descomprimir
# --------------------------------------------------------------------------------------

def descomprimir(archivo: Path, opciones: OpcionesDescompresion | None = None,
                 al_progresar: Callable[[int], None] | None = None,
                 cancelar: Callable[[], bool] | None = None) -> Resultado:
    """Descomprime `archivo` (cualquiera de sus partes) junto a él. OJO: bloquea; desde
    la interfaz, en otro hilo. al_progresar(porcentaje); si cancelar() devuelve True, se
    detiene y no deja nada a medias."""
    opciones = opciones or OpcionesDescompresion()
    primero, partes = partes_de(archivo)
    contrasena = buscar_contrasena(primero, opciones.contrasenas)
    carpeta = primero.parent
    temporal = Path(tempfile.mkdtemp(prefix=".descomprimiendo-", dir=carpeta))
    try:
        _extraer(primero, temporal, contrasena, al_progresar, cancelar)
        destino = _colocar(temporal, carpeta, nombre_base(primero), opciones.subcarpeta)
    finally:
        shutil.rmtree(temporal, ignore_errors=True)

    borrados, no_borrados = [], []
    if opciones.borrar:
        for parte in partes:
            motivo = _borrar(parte)
            if motivo is None:
                borrados.append(parte)
            else:
                no_borrados.append((parte, motivo))
    return Resultado(destino, contrasena, borrados, no_borrados)


def _borrar(ruta: Path, intentos: int = 3, pausa: float = 1.0) -> str | None:
    """Borra el archivo. None si se borró (o ya no estaba); si no, el motivo.

    Reintenta un par de veces: en Windows es muy normal que el antivirus (o el indexador)
    abra el archivo justo al terminar de descomprimirlo, y un segundo después ya se puede.
    """
    for intento in range(1, intentos + 1):
        try:
            ruta.unlink()
            return None
        except FileNotFoundError:
            return None                       # ya no estaba: lo que se quería
        except PermissionError:
            # Windows: "El proceso no tiene acceso al archivo porque está siendo utilizado
            # por otro proceso" (WinError 32), o sin permiso para borrarlo.
            motivo = tr("está abierto en otro programa o no hay permiso para borrarlo")
        except OSError as error:
            motivo = error.strerror or str(error)
        if intento < intentos:
            time.sleep(pausa)
    return motivo


def _extraer(archivo: Path, carpeta: Path, contrasena: str | None,
             al_progresar: Callable[[int], None] | None, cancelar: Callable[[], bool] | None) -> None:
    programa = buscar_7z()
    if programa is None:
        raise ErrorDescompresion(tr("No se encuentra 7-Zip para descomprimir"))
    # x = con sus carpetas; -o = dónde; -y = sí a todo; -bsp1 = el progreso (" 45%") a la
    # salida normal; -bso0 = sin la lista de archivos; -bse1 = los errores también ahí.
    argumentos = [programa, "x", "-y", "-bsp1", "-bso0", "-bse1", f"-o{carpeta}",
                  _argumento_contrasena(contrasena), "--", str(archivo)]
    proceso = subprocess.Popen(argumentos, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               stdin=subprocess.DEVNULL, creationflags=SIN_VENTANA)
    salida = bytearray()
    try:
        # 7-Zip pinta el progreso "en el sitio" (con retrocesos), sin saltos de línea: por
        # eso leemos trozos tal cual llegan y buscamos el último "NN%".
        while bloque := proceso.stdout.read1(4096):
            salida += bloque
            if cancelar and cancelar():
                proceso.kill()
                raise InterruptedError(tr("Descompresión cancelada"))
            porcentajes = re.findall(rb"(\d{1,3})%", bloque)
            if porcentajes and al_progresar:
                al_progresar(min(100, int(porcentajes[-1])))
        codigo = proceso.wait()
    except BaseException:
        proceso.kill()
        proceso.wait()
        raise
    if codigo != 0:
        raise _error(salida.decode("utf-8", errors="replace"))


def _sin_repetir(ruta: Path) -> Path:
    """"foto.jpg" -> "foto (1).jpg" si ya existe (como en las descargas)."""
    if not ruta.exists():
        return ruta
    # Una carpeta que ya existe: "peli (1)"; un archivo: "foto (1).jpg".
    base, extension = (ruta.name, "") if ruta.is_dir() else (ruta.stem, ruta.suffix)
    n = 1
    while (otra := ruta.with_name(f"{base} ({n}){extension}")).exists():
        n += 1
    return otra


def _colocar(temporal: Path, carpeta: Path, nombre: str, subcarpeta: bool) -> Path:
    """Mueve lo descomprimido desde la carpeta temporal a su sitio. Devuelve dónde quedó."""
    contenido = list(temporal.iterdir())
    if not contenido:
        raise ErrorDescompresion(tr("El archivo comprimido está vacío"))
    if len(contenido) == 1:
        # Una sola cosa dentro: tal cual, sin meterla en otra carpeta con el mismo nombre.
        destino = _sin_repetir(carpeta / contenido[0].name)
        shutil.move(str(contenido[0]), str(destino))
        return destino
    if subcarpeta:
        destino = _sin_repetir(carpeta / nombre)
        shutil.move(str(temporal), str(destino))
        temporal.mkdir()          # para que el rmtree del final no falle (queda vacía)
        return destino
    for elemento in contenido:
        shutil.move(str(elemento), str(_sin_repetir(carpeta / elemento.name)))
    return carpeta
