"""Guarda y recupera la lista de descargas entre sesiones (sin Qt).

Se guarda como JSON, un formato de texto que cualquiera puede abrir con el Bloc de
notas: C:\\Users\\<tu usuario>\\AppData\\Local\\Descargador\\descargas.json

¿Por qué no QSettings, como las preferencias? QSettings es para unos pocos valores
sueltos (la calidad, la carpeta...). Una lista de cientos de descargas, cada una con
varios campos, encaja mejor en un archivo propio.
"""
import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime

from descargador.config import CARPETA_DATOS
from descargador.idioma import N_

ARCHIVO = CARPETA_DATOS / "descargas.json"

# Estados posibles de una descarga y el texto que ve el usuario.
ESTADOS = {
    "preparada": N_("Sin empezar"),   # añadida desde el capturador: espera a «Iniciar»
    "en_cola": N_("En cola"),
    "activa": N_("Conectando…"),
    "completada": N_("Completado"),
    "error": N_("Error"),
    "cancelada": N_("Cancelada"),
    "detenida": N_("Detenida"),       # estaba pendiente cuando se cerró el programa
    "esperando": N_("Reintento…"),    # falló y se reintentará sola dentro de un rato
}
# Las que se pueden volver a lanzar con "Reintentar".
REINTENTABLES = {"error", "cancelada", "detenida", "esperando"}


@dataclass
class Descarga:
    """Todo lo que sabemos de una descarga. Es lo que se guarda en el JSON."""
    url: str
    nombre: str
    carpeta: str        # texto y no Path: JSON solo entiende textos, números, listas...
    formato: str        # el id del Formato ("720p", "mp3"...)
    estado: str = "en_cola"
    mensaje: str = ""   # detalle del error, si lo hubo
    directo: bool = False
    reintentos: int = 0  # reintentos automáticos ya hechos desde el último éxito o Reintentar
    # ¿Es un vídeo de una web que conoce yt-dlp? Se apunta al añadirla (casi siempre ya lo
    # sabemos) para no tener que preguntárselo a yt-dlp cada vez: ver categorias.py.
    # None = no se sabe (descargas guardadas por versiones anteriores del programa).
    es_video: bool | None = None
    ruta: str = ""              # el archivo final, cuando se completa ("Abrir archivo")
    tamano: int | None = None   # bytes, en cuanto se conocen
    # Cuándo se añadió, en formato ISO ("2026-12-01T10:30:00"): se ordena bien como texto.
    # default_factory: se calcula al crear CADA descarga (no una vez para todas).
    anadido: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    # Un formato concreto elegido en "Formatos…" (si no, se usa "formato" de la lista).
    formato_propio: str = ""    # selector de yt-dlp, p. ej. "137+bestaudio"
    formato_nombre: str = ""    # lo que se ve en la columna Formato
    huella: str = ""            # suma SHA-256 publicada (se comprueba al terminar)
    verificada: bool = False    # True si se comprobó que coincide
    # La página desde la que se pidió (lo manda la extensión del navegador): algunas webs
    # solo sirven el archivo si vienes de su página. Las COOKIES no se guardan aquí, a
    # propósito: son tu sesión y no deben quedarse en un archivo (ver ventana._iniciar).
    referer: str = ""
    # Descomprimir al terminar: "" (no toca), "esperando" (faltan otras partes),
    # "descomprimiendo", "hecho" o "error". El detalle: dónde quedó, o qué falló.
    descompresion: str = ""
    descompresion_detalle: str = ""
    # Algo que conviene saber aunque la descarga saliera bien (p. ej. "Sin subtítulos:
    # HTTP Error 429"): se ve con un ⚠ en el estado y, al pasar el ratón, el motivo.
    aviso: str = ""


def cargar() -> list[Descarga]:
    try:
        datos = json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []  # no existe todavía o está dañado: empezamos con la lista vacía

    descargas = []
    for elemento in datos:
        try:
            # **elemento "desempaqueta" el diccionario: Descarga(url=..., nombre=..., ...)
            d = Descarga(**elemento)
        except TypeError:
            continue  # un elemento con campos raros: lo saltamos en vez de fallar
        if d.estado in ("en_cola", "activa", "esperando"):
            # Lo que estaba pendiente al cerrar NO arranca solo al abrir: queda
            # "Detenida" y el usuario decide cuándo seguir con "Reintentar".
            d.estado = "detenida"
        if d.descompresion in ("descomprimiendo", "en_espera"):
            d.descompresion = ""     # se cerró a medias: se puede repetir con "Descomprimir"
        descargas.append(d)
    return descargas


def guardar(descargas: list[Descarga]) -> None:
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    # asdict() convierte cada Descarga en un diccionario, que json sabe escribir.
    texto = json.dumps([asdict(d) for d in descargas], ensure_ascii=False, indent=1)
    # Escribimos en un temporal y lo renombramos: si el programa se cierra a mitad de
    # escribir, el archivo bueno anterior sigue intacto (mismo truco que actualizador.py).
    temporal = ARCHIVO.with_suffix(".tmp")
    temporal.write_text(texto, encoding="utf-8")
    os.replace(temporal, ARCHIVO)
