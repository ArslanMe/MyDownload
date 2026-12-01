"""Sumas de comprobación ("huellas") de archivos: SHA-256, SHA-1, MD5, SHA-512 (sin Qt).

Una huella es un resumen de un archivo: 64 caracteres (en SHA-256) que cambian por
completo si cambia un solo byte. Muchas webs publican la de sus descargas; si la nuestra
coincide, el archivo ha llegado íntegro y es exactamente el que publicaron.

    calcular(ruta)                    -> "9f86d081884c7d65..."
    algoritmo_por_longitud("9f86...") -> "sha256"  (por cuántos caracteres tiene)
"""
import hashlib
import re
from pathlib import Path
from typing import Callable
from descargador.idioma import tr

BLOQUE = 1024 * 1024    # leemos de 1 MB en 1 MB: un archivo de 10 GB no cabe en memoria

# Cada algoritmo produce una huella de una longitud fija (en caracteres hexadecimales).
ALGORITMOS = {"sha256": "SHA-256", "sha1": "SHA-1", "md5": "MD5", "sha512": "SHA-512"}
_LONGITUDES = {64: "sha256", 40: "sha1", 32: "md5", 128: "sha512"}


def calcular(ruta: Path, algoritmo: str = "sha256",
             al_progresar: Callable[[int, int], None] | None = None,
             cancelar: Callable[[], bool] | None = None) -> str:
    """La huella del archivo, en hexadecimal y minúsculas.

    hashlib.new("sha256") crea el "calculador"; con update() le damos el archivo por
    trozos y hexdigest() devuelve el resultado. Así sirve para archivos enormes."""
    calculador = hashlib.new(algoritmo)
    total = ruta.stat().st_size
    leido = 0
    with open(ruta, "rb") as archivo:
        while bloque := archivo.read(BLOQUE):
            if cancelar and cancelar():
                raise InterruptedError(tr("Cálculo cancelado"))
            calculador.update(bloque)
            leido += len(bloque)
            if al_progresar:
                al_progresar(leido, total)
    return calculador.hexdigest()


def limpiar(texto: str) -> str:
    """Una huella pegada por el usuario: sin espacios, en minúsculas. Las webs a veces la
    publican como "SHA256: 9F86 D081 ..." o junto al nombre del archivo; nos quedamos con
    la secuencia hexadecimal más larga."""
    candidatas = re.findall(r"[0-9a-fA-F]{32,128}", texto.replace(" ", ""))
    return max(candidatas, key=len).lower() if candidatas else ""


def algoritmo_por_longitud(huella: str) -> str | None:
    """Adivina el algoritmo por la longitud: 64 caracteres = SHA-256, 40 = SHA-1..."""
    return _LONGITUDES.get(len(huella))


def coincide(ruta: Path, esperada: str, al_progresar=None, cancelar=None) -> bool:
    """¿Coincide el archivo con la huella esperada? El algoritmo se deduce de su longitud."""
    esperada = limpiar(esperada)
    algoritmo = algoritmo_por_longitud(esperada)
    if algoritmo is None:
        raise ValueError(tr("Eso no parece una suma de comprobación (MD5, SHA-1, SHA-256 o SHA-512)"))
    return calcular(ruta, algoritmo, al_progresar, cancelar) == esperada
