"""Descarga de archivos "normales" por HTTP: .exe, .pdf, .zip, imágenes... (sin Qt).

yt-dlp está pensado para webs de vídeo. Para un enlace directo a un archivo usamos
este descargador propio, que:
  - toma el nombre que propone el servidor (cabecera Content-Disposition) o, si no
    hay, el del enlace;
  - no pisa archivos que ya tengas: "manual.pdf" -> "manual (1).pdf";
  - descarga a un ".part" y solo al terminar lo renombra, igual que yt-dlp.
"""
import re
import time
from pathlib import Path
from typing import Callable
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

from yt_dlp.utils import sanitize_filename

# Algunos servidores rechazan a los programas que no se presentan como un navegador.
CABECERAS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Descargador/1.0"}
TIEMPO_ESPERA = 30          # segundos sin recibir nada antes de rendirse
TAMANO_BLOQUE = 256 * 1024  # leemos de 256 KB en 256 KB
AVISAR_CADA = 0.3           # segundos entre avisos de progreso (no saturar la interfaz)


def abrir(url: str, metodo: str = "GET", tiempo_espera: float = TIEMPO_ESPERA):
    """Se conecta y devuelve la respuesta SIN leer el contenido todavía.

    Así podemos mirar las cabeceras (qué tipo de contenido es, cuánto pesa, cómo se
    llama) y decidir qué hacer antes de bajar un solo byte del archivo.

    metodo="HEAD" pide SOLO las cabeceras: el servidor no envía el archivo. Es lo que
    usa el capturador para saber el tamaño de 50 archivos sin descargarlos.
    """
    peticion = Request(url, headers=CABECERAS, method=metodo)
    return urlopen(peticion, timeout=tiempo_espera)


def es_pagina_web(respuesta) -> bool:
    """Content-Type dice qué es: "text/html" es una página; "application/pdf",
    "application/octet-stream" (binario genérico, p. ej. un .exe), "image/png"... no."""
    return respuesta.headers.get_content_type() in ("text/html", "application/xhtml+xml")


def guardar(respuesta, carpeta: Path, al_progresar: Callable[[str, float | None, float | None], None]) -> Path:
    """Guarda el contenido de `respuesta` en `carpeta` y devuelve la ruta final.

    `al_progresar(nombre, porcentaje, velocidad)` se llama cada ~0,3 s. Si lanza una
    excepción (así cancelamos), se borra el ".part" y la excepción sigue su camino.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = _sin_repetir(carpeta / nombre_de_archivo(respuesta))
    temporal = destino.with_name(destino.name + ".part")

    # Content-Length = tamaño en bytes. Puede faltar (p. ej. archivos generados al vuelo).
    total = int(respuesta.headers.get("Content-Length") or 0) or None
    descargado = 0
    ultimo_aviso, bytes_desde_aviso = time.monotonic(), 0

    try:
        with respuesta, open(temporal, "wb") as salida:
            al_progresar(destino.name, 0.0 if total else None, None)
            while bloque := respuesta.read(TAMANO_BLOQUE):
                salida.write(bloque)
                descargado += len(bloque)
                bytes_desde_aviso += len(bloque)

                # time.monotonic() es un reloj que nunca va hacia atrás (a diferencia de
                # la hora del sistema, que puede cambiar): ideal para medir intervalos.
                ahora = time.monotonic()
                if ahora - ultimo_aviso >= AVISAR_CADA:
                    velocidad = bytes_desde_aviso / (ahora - ultimo_aviso)
                    porcentaje = descargado * 100 / total if total else None
                    al_progresar(destino.name, porcentaje, velocidad)
                    ultimo_aviso, bytes_desde_aviso = ahora, 0

        if total and descargado < total:
            raise ConnectionError(f"La conexión se cortó ({descargado} de {total} bytes)")
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise

    temporal.replace(destino)  # ".part" -> nombre definitivo
    return destino


def nombre_de_archivo(respuesta) -> str:
    """Decide el nombre del archivo, de mejor a peor fuente:

    1. Content-Disposition: el servidor nos dice el nombre. Hay dos variantes:
         attachment; filename="informe.pdf"
         attachment; filename*=UTF-8''informe%20a%C3%B1o.pdf   (admite tildes, ñ...)
    2. La última parte del enlace (tras redirecciones): .../descargas/app-1.2.exe
    3. "descarga" si no hay nada mejor.
    """
    cabecera = respuesta.headers.get("Content-Disposition", "")
    nombre = None
    if m := re.search(r"filename\*\s*=\s*[^']*''([^;]+)", cabecera, re.IGNORECASE):
        nombre = unquote(m.group(1).strip().strip('"'))
    elif m := re.search(r'filename\s*=\s*"?([^";]+)"?', cabecera, re.IGNORECASE):
        nombre = m.group(1).strip()
    if not nombre:
        # respuesta.url es el enlace FINAL, después de seguir redirecciones.
        nombre = unquote(Path(urlparse(respuesta.url).path).name)
    # sanitize_filename quita lo que Windows no admite (: ? * " < > | /).
    return sanitize_filename(nombre or "descarga") or "descarga"


def _sin_repetir(ruta: Path) -> Path:
    """Si "manual.pdf" ya existe (o se está descargando), prueba "manual (1).pdf", etc."""
    candidata, n = ruta, 1
    while candidata.exists() or candidata.with_name(candidata.name + ".part").exists():
        candidata = ruta.with_name(f"{ruta.stem} ({n}){ruta.suffix}")
        n += 1
    return candidata
