"""Descarga de archivos "normales" por HTTP: .exe, .pdf, .zip, imágenes... (sin Qt).

yt-dlp está pensado para webs de vídeo. Para un enlace directo a un archivo usamos
este descargador propio, que:
  - toma el nombre que propone el servidor (cabecera Content-Disposition) o, si no
    hay, el del enlace;
  - no pisa archivos que ya tengas: "manual.pdf" -> "manual (1).pdf";
  - descarga a un ".part" y solo al terminar lo renombra, igual que yt-dlp;
  - usa VARIAS CONEXIONES a la vez si el servidor lo permite, y puede REANUDAR una
    descarga cancelada, cortada o interrumpida por un cierre del programa.

Cómo funciona con varias conexiones:

    El servidor dice "Accept-Ranges: bytes"  ->  podemos pedir trozos:
        GET /archivo.zip   Range: bytes=0-52428799          (conexión 1: primeros 50 MB)
        GET /archivo.zip   Range: bytes=52428800-104857599  (conexión 2: siguientes 50 MB)
    Cada conexión escribe su trozo en SU posición dentro de "archivo.zip.part" (que se
    crea ya con el tamaño final). Qué trozo baja cada una lo decide segmentos.py.

    Cada segundo se guarda en "archivo.zip.part.estado" (JSON) cuánto lleva cada trozo.
    Si la descarga se interrumpe, al reintentarla se lee ese estado y se sigue por donde
    iba, tras comprobar que el archivo del servidor no ha cambiado.
"""
import json
import os
import re
import threading
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

from yt_dlp.utils import sanitize_filename

from descargador.motor import segmentos as plan
from descargador.motor.limitador import LIMITADOR
from descargador.motor.segmentos import Segmento
from descargador.idioma import tr

# Algunos servidores rechazan a los programas que no se presentan como un navegador.
CABECERAS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Descargador/1.0"}
TIEMPO_ESPERA = 30          # segundos sin recibir nada antes de rendirse
TAMANO_BLOQUE = 256 * 1024  # leemos de 256 KB en 256 KB
AVISAR_CADA = 0.3           # segundos entre avisos de progreso (no saturar la interfaz)
GUARDAR_CADA = 1.0          # segundos entre guardados del estado (para reanudar)
CONEXIONES_POR_DEFECTO = 8
REINTENTOS = 5              # fallos seguidos de una conexión antes de rendirse
SUFIJO_PARTE = ".part"
SUFIJO_ESTADO = ".part.estado"



@dataclass(frozen=True)
class Sesion:
    """Lo que el navegador mandaría con la petición, para los archivos que lo necesitan
    (los manda la extensión del navegador):

    - referer: la página desde la que se pulsó el enlace. Algunas webs solo sirven el
      archivo si vienes "desde" su página.
    - cookies: tu sesión iniciada en esa web ("nombre=valor; otro=valor"). Sin ellas,
      un archivo de una zona privada daría error o una página de "inicia sesión".

    Las cookies son como la llave de tu cuenta: SOLO se mandan al servidor del enlace
    original. Si ese servidor nos redirige a otro (p. ej. a un CDN), allí no van.
    """
    referer: str = ""
    cookies: str = ""

    def para(self, url_original: str, url: str) -> "Sesion":
        """La sesión que toca mandar a `url`: sin cookies si es otro servidor."""
        if urlparse(url).hostname == urlparse(url_original).hostname:
            return self
        return Sesion(self.referer)


SIN_SESION = Sesion()


class _Parado(Exception):
    """Se pidió parar mientras una conexión esperaba su turno."""


class PermisosPorServidor:
    """Cuántas conexiones a la vez acepta cada servidor, COMPARTIDO por todas las descargas.

    Muchos servidores de descargas (MediaFire y similares) solo aceptan unas pocas
    conexiones a la vez desde la misma IP y rechazan el resto (error 503 o 429). Si
    bajamos 3 archivos con 8 conexiones cada uno, abrimos 24: la mayoría se rechazan y
    cada rechazo hace esperar a esa conexión. Así todo va lentísimo.

    Aquí cada servidor tiene un "aforo":
      - al principio, sin límite;
      - si rechaza una conexión, el aforo pasa a ser las que tenía abiertas menos una (las
        que de verdad acepta). Desde entonces, las conexiones que sobran ESPERAN su turno
        en vez de insistir (y ser rechazadas otra vez);
      - cada SUBIR_CADA segundos sin rechazos, el aforo sube en uno, por si el servidor
        acepta más de lo que creíamos (o fue un mal momento suyo).
    """

    SUBIR_CADA = 60.0

    def __init__(self) -> None:
        # Condition = un candado + poder "esperar hasta que alguien avise" (notify).
        self._condicion = threading.Condition()
        self._aforo: dict[str, int] = {}
        self._activas: Counter = Counter()
        self._ultimo_cambio: dict[str, float] = {}

    def aforo(self, servidor: str) -> int | None:
        with self._condicion:
            return self._aforo.get(servidor)

    def _maximo(self, servidor: str) -> float:
        aforo = self._aforo.get(servidor)
        if aforo is None:
            return float("inf")
        if time.monotonic() - self._ultimo_cambio[servidor] > self.SUBIR_CADA:
            self._aforo[servidor] = aforo = aforo + 1
            self._ultimo_cambio[servidor] = time.monotonic()
        return aforo

    @contextmanager
    def conexion(self, servidor: str, parar: threading.Event):
        """with permisos.conexion(servidor, parar): ... -> espera a que haya sitio y lo
        ocupa mientras dura el bloque. Lanza _Parado si se pide parar mientras espera."""
        with self._condicion:
            while self._activas[servidor] >= self._maximo(servidor):
                if parar.is_set():
                    raise _Parado()
                self._condicion.wait(0.5)
            self._activas[servidor] += 1
        try:
            yield
        finally:
            with self._condicion:
                self._activas[servidor] -= 1
                self._condicion.notify_all()      # que pase la siguiente que espera

    def rechazo(self, servidor: str) -> None:
        """El servidor rechazó una conexión (se llama DENTRO de conexion(): las activas
        incluyen la rechazada). Acepta, como mucho, las demás."""
        with self._condicion:
            self._aforo[servidor] = max(1, self._activas[servidor] - 1)
            self._ultimo_cambio[servidor] = time.monotonic()


PERMISOS = PermisosPorServidor()

# al_progresar(nombre, descargado, total, velocidad, conexiones, trozos). Si lanza una
# excepción (así cancela la interfaz), la descarga se detiene; lo bajado se conserva si se
# puede reanudar. "trozos" es una foto de los segmentos (ver _foto) o None si va por una
# sola conexión sin trozos.
Trozos = tuple[tuple[int, int, int, bool], ...]
CallbackArchivo = Callable[[str, int, int | None, float | None, int, Trozos | None], None]

# Destinos que se están descargando ahora mismo en este programa: dos descargas del
# mismo enlace a la vez no deben compartir el mismo ".part".
_en_uso: set[Path] = set()
_candado_en_uso = threading.Lock()


class _SinRangos(Exception):
    """El servidor ignoró nuestro "Range" (respondió 200 con el archivo entero): o no
    admite trozos, o el archivo cambió (If-Range). Toca bajarlo entero de una vez."""


def abrir(url: str, metodo: str = "GET", tiempo_espera: float = TIEMPO_ESPERA,
          cabeceras: dict | None = None, sesion: Sesion = SIN_SESION):
    """Se conecta y devuelve la respuesta SIN leer el contenido todavía.

    Así podemos mirar las cabeceras (qué tipo de contenido es, cuánto pesa, cómo se
    llama) y decidir qué hacer antes de bajar un solo byte del archivo.

    metodo="HEAD" pide SOLO las cabeceras: el servidor no envía el archivo. Es lo que
    usa el capturador para saber el tamaño de 50 archivos sin descargarlos.
    """
    peticion = Request(url, headers={**CABECERAS, **(cabeceras or {})}, method=metodo)
    if sesion.referer:
        peticion.add_header("Referer", sesion.referer)
    if sesion.cookies:
        # "unredirected": si el servidor nos redirige a otro sitio, urllib copia las
        # demás cabeceras a la petición nueva, pero ESTA no. Así las cookies no salen
        # del servidor al que pertenecen.
        peticion.add_unredirected_header("Cookie", sesion.cookies)
    return urlopen(peticion, timeout=tiempo_espera)


def es_pagina_web(respuesta) -> bool:
    """Content-Type dice qué es: "text/html" es una página; "application/pdf",
    "application/octet-stream" (binario genérico, p. ej. un .exe), "image/png"... no."""
    return respuesta.headers.get_content_type() in ("text/html", "application/xhtml+xml")


# --------------------------------------------------------------------------------------
# Punto de entrada
# --------------------------------------------------------------------------------------

def descargar(url: str, respuesta, carpeta: Path, al_progresar: CallbackArchivo,
              conexiones: int = CONEXIONES_POR_DEFECTO, sesion: Sesion = SIN_SESION) -> Path:
    """Descarga el archivo de `respuesta` (ya abierta con abrir(url)) y devuelve su ruta.

    Elige el método según lo que permita el servidor:
      - tamaño conocido y "Accept-Ranges: bytes" -> varias conexiones y reanudable;
      - si no                                    -> una conexión, sin reanudación.
    """
    carpeta.mkdir(parents=True, exist_ok=True)
    total = _tamano(respuesta)
    admite_trozos = respuesta.headers.get("Accept-Ranges", "").lower() == "bytes"

    if not (total and admite_trozos):
        return _una_conexion(respuesta, carpeta, al_progresar)

    nombre = nombre_de_archivo(respuesta)
    validadores = _validadores(respuesta)
    url_final = respuesta.url      # tras redirecciones: las conexiones van directas ahí
    respuesta.close()              # no leemos su contenido: cada conexión pide su trozo

    destino, segmentos = _preparar(carpeta, nombre, url, total, validadores)
    try:
        descarga = _DescargaSegmentada(url, url_final, destino, total, validadores,
                                       segmentos, conexiones, al_progresar,
                                       sesion.para(url, url_final))
        try:
            return descarga.ejecutar()
        except _SinRangos:
            # El servidor dijo que admitía trozos pero no lo cumple (o el archivo cambió):
            # empezamos de cero, con una sola conexión.
            _borrar_parcial(destino)
            return _una_conexion(abrir(url, sesion=sesion), carpeta, al_progresar, destino)
    finally:
        with _candado_en_uso:
            _en_uso.discard(destino)


def descartar_parcial(url: str, carpeta: Path) -> bool:
    """Borra lo bajado a medias de `url` en `carpeta` (al quitar una descarga de la
    lista). Devuelve True si había algo que borrar."""
    if not carpeta.is_dir():
        return False
    borrado = False
    for estado in carpeta.glob(f"*{SUFIJO_ESTADO}"):
        if _leer_estado(estado).get("url") == url:
            destino = estado.with_name(estado.name.removesuffix(SUFIJO_ESTADO))
            with _candado_en_uso:
                if destino in _en_uso:
                    continue  # se está descargando ahora mismo
            _borrar_parcial(destino)
            borrado = True
    return borrado


# --------------------------------------------------------------------------------------
# Reanudar: ¿hay algo a medias de este mismo archivo?
# --------------------------------------------------------------------------------------

def _preparar(carpeta: Path, nombre: str, url: str, total: int,
              validadores: dict) -> tuple[Path, list[Segmento]]:
    """Elige el destino y los segmentos de partida: los del estado guardado si se puede
    reanudar, o uno solo con el archivo entero si se empieza de cero."""
    base = carpeta / nombre
    with _candado_en_uso:
        # Recorremos "x.zip", "x (1).zip", "x (2).zip"... mientras exista algo con ese
        # nombre, buscando un ".part" a medias de ESTE enlace.
        for candidata in _candidatas(base):
            ocupada = candidata.exists() or _parte(candidata).exists()
            if not ocupada:
                break  # hueco libre: aquí empezaremos de cero
            if candidata in _en_uso:
                continue
            estado = _leer_estado(_estado(candidata))
            if estado.get("url") == url and _parte(candidata).exists():
                if (estado.get("total") == total and estado.get("validadores") == validadores
                        and _parte(candidata).stat().st_size == total):
                    _en_uso.add(candidata)
                    segmentos = [Segmento(i, f, h) for i, f, h in estado["segmentos"]]
                    return candidata, segmentos
                # Mismo enlace, pero el archivo del servidor ya no es el mismo (otro
                # tamaño, otro ETag...): lo bajado no sirve. Empezamos de cero aquí.
                _borrar_parcial(candidata)
                break
        _en_uso.add(candidata)

    # Creamos el ".part" con el tamaño final de una vez: así cada conexión puede
    # escribir en su posición aunque las anteriores aún no hayan llegado hasta ahí.
    with open(_parte(candidata), "wb") as f:
        f.truncate(total)
    return candidata, [Segmento(0, total)]


def _candidatas(base: Path):
    """Genera "x.zip", "x (1).zip", "x (2).zip"... ("yield": ver capturador._aplanar)."""
    yield base
    n = 1
    while True:
        yield base.with_name(f"{base.stem} ({n}){base.suffix}")
        n += 1


# --------------------------------------------------------------------------------------
# Varias conexiones
# --------------------------------------------------------------------------------------

class _DescargaSegmentada:
    """Coordina N hilos "trabajadores", cada uno con su conexión, y vigila el progreso.

    El hilo que llama a ejecutar() hace de "capataz": no descarga, sino que cada 0,3 s
    avisa del progreso, cada segundo guarda el estado y comprueba si hay que parar.
    """

    def __init__(self, url, url_final, destino, total, validadores, segmentos,
                 conexiones, al_progresar, sesion: Sesion = SIN_SESION):
        self.url, self.url_final = url, url_final
        self.sesion = sesion      # ya preparada para url_final (ver Sesion.para)
        self.destino, self.total = destino, total
        self.validadores, self.segmentos = validadores, segmentos
        self.conexiones = max(1, conexiones)
        self.al_progresar = al_progresar
        # El candado protege self.segmentos: varios hilos los leen y los cambian, y sin
        # él dos podrían "partir" el mismo trozo a la vez y pisarse.
        self.candado = threading.Lock()
        # Event: una bandera que varios hilos pueden consultar o esperar. Al activarla,
        # todos los trabajadores dejan lo que están haciendo.
        self.parar = threading.Event()
        self.error: BaseException | None = None
        self.hilos: list[threading.Thread] = []
        self.activas = 0       # conexiones recibiendo datos ahora mismo

    def ejecutar(self) -> Path:
        for _ in range(self.conexiones):
            self._lanzar_trabajador()

        nombre = self.destino.name
        anterior, momento = plan.total_hecho(self.segmentos), time.monotonic()
        ultimo_guardado = momento
        try:
            while True:
                self.parar.wait(AVISAR_CADA)   # espera 0,3 s (o menos si hay que parar)
                # Un trabajador que se rinde guarda su error y activa "parar": aquí, en el
                # hilo del capataz, lo relanzamos para que llegue a quien nos llamó.
                if self.error is not None:
                    raise self.error

                with self.candado:
                    hecho = plan.total_hecho(self.segmentos)
                    terminado = plan.completo(self.segmentos, self.total)
                    foto = self._foto()
                    vivos = any(h.is_alive() for h in self.hilos)
                    pendiente = any(s.pendiente > 0 for s in self.segmentos)
                if terminado:
                    break
                if not vivos and pendiente:
                    # Todas las conexiones acabaron pero queda un trozo sin dueño (una lo
                    # soltó porque el servidor no admitía tantas): lanzamos otra.
                    self._lanzar_trabajador()

                ahora = time.monotonic()
                velocidad = (hecho - anterior) / (ahora - momento) if ahora > momento else None
                anterior, momento = hecho, ahora
                # Si el usuario cancela, al_progresar lanza una excepción aquí mismo.
                self.al_progresar(nombre, hecho, self.total, velocidad, self.activas, foto)
                if ahora - ultimo_guardado >= GUARDAR_CADA:
                    self._guardar_estado()
                    ultimo_guardado = ahora
        except BaseException:
            self._detener()
            self._guardar_estado()   # lo bajado se conserva para reanudar más tarde
            raise

        self._detener()
        if self.destino.exists():
            raise FileExistsError(tr("Ya existe {nombre}", nombre=self.destino.name))
        _parte(self.destino).replace(self.destino)   # ".part" -> nombre definitivo
        _estado(self.destino).unlink(missing_ok=True)
        with self.candado:
            foto = self._foto()
        self.al_progresar(nombre, self.total, self.total, None, 0, foto)
        return self.destino

    def _foto(self) -> Trozos:
        """Una "foto" de los segmentos para dibujarlos: (inicio, fin, hecho, ocupado) de
        cada uno, ordenados por su posición en el archivo. Es una tupla (inmutable) de
        valores copiados: la interfaz la puede leer tranquila aunque los hilos sigan
        cambiando los segmentos de verdad. Se llama con el candado cogido."""
        return tuple((s.inicio, s.fin, s.hecho, s.ocupado)
                     for s in sorted(self.segmentos, key=lambda s: s.inicio))

    def _lanzar_trabajador(self) -> None:
        # daemon=True: si el programa se cierra de golpe, estos hilos no lo retienen.
        hilo = threading.Thread(target=self._trabajador, daemon=True)
        self.hilos.append(hilo)
        hilo.start()

    def _detener(self) -> None:
        self.parar.set()
        for hilo in self.hilos:
            hilo.join(timeout=TIEMPO_ESPERA)

    def _trabajador(self) -> None:
        """Lo que hace cada conexión: pedir trozos y bajarlos hasta que no quede nada."""
        fallos = 0
        with self.candado:
            segmento = plan.tomar(self.segmentos)
        while segmento is not None and not self.parar.is_set():
            try:
                self._bajar(segmento)
                fallos = 0
                with self.candado:
                    segmento.ocupado = False
                    segmento = plan.tomar(self.segmentos)
            except _SinRangos as error:
                self.error = error
                self.parar.set()
                return
            except _Parado:
                break
            except HTTPError as error:
                if error.code in (429, 503) and self._quedan_otras():
                    # "Demasiadas peticiones": el servidor no quiere tantas conexiones.
                    # Soltamos el trozo (lo cogerá otra conexión) y nos retiramos.
                    with self.candado:
                        segmento.ocupado = False
                    return
                # Era la única conexión de esta descarga: con el aforo ya aprendido
                # (ver _bajar), al reintentar esperará su turno. Basta una pausa corta.
                fallos = self._reintentar(fallos, error,
                                          espera=1 if error.code in (429, 503) else None)
            except OSError as error:    # corte, tiempo agotado, servidor caído...
                fallos = self._reintentar(fallos, error)
        if segmento is not None:
            with self.candado:
                segmento.ocupado = False

    def _reintentar(self, fallos: int, error: BaseException, espera: float | None = None) -> int:
        fallos += 1
        if fallos > REINTENTOS:
            self.error = error
            self.parar.set()
        else:
            # Espera creciente: 1, 2, 4, 8, 16 s. wait() en vez de sleep() para poder
            # despertar en cuanto alguien pida parar.
            self.parar.wait(espera if espera is not None else 2 ** (fallos - 1))
        return fallos

    def _quedan_otras(self) -> bool:
        actual = threading.current_thread()
        return any(h.is_alive() and h is not actual for h in self.hilos)

    def _bajar(self, segmento: Segmento) -> None:
        with self.candado:
            desde, hasta = segmento.posicion, segmento.fin - 1
        if desde > hasta:
            return
        cabeceras = {"Range": f"bytes={desde}-{hasta}"}
        if self.validadores.get("if_range"):
            # If-Range: "dame este trozo SOLO si el archivo sigue siendo el mismo; si
            # cambió, mándame el archivo entero". Así nunca mezclamos dos versiones.
            cabeceras["If-Range"] = self.validadores["if_range"]
        servidor = urlparse(self.url_final).hostname or ""
        # Esperamos turno en el aforo del servidor (compartido con las demás descargas).
        with PERMISOS.conexion(servidor, self.parar):
            try:
                respuesta = abrir(self.url_final, cabeceras=cabeceras, sesion=self.sesion)
            except HTTPError as error:
                if error.code in (429, 503):
                    PERMISOS.rechazo(servidor)    # ya sabemos cuántas acepta
                raise
            self._bajar_respuesta(segmento, respuesta)

    def _bajar_respuesta(self, segmento: Segmento, respuesta) -> None:
        with respuesta:
            if respuesta.status != 206:   # 206 Partial Content = "aquí tienes el trozo"
                raise _SinRangos()
            with self.candado:
                self.activas += 1
            try:
                # buffering=0: sin búfer intermedio de Python, cada write() va directo al
                # sistema. Así, si el programa se cae, lo que el estado dice "escrito" lo
                # está de verdad. Cada conexión abre el archivo por su cuenta.
                with open(_parte(self.destino), "r+b", buffering=0) as archivo:
                    while not self.parar.is_set():
                        # read1() devuelve en cuanto llega ALGO (hasta 256 KB), sin esperar
                        # a juntar el bloque entero: con un servidor lento, el progreso y
                        # la cancelación responden enseguida.
                        bloque = respuesta.read1(LIMITADOR.bloque_recomendado(TAMANO_BLOQUE))
                        if not bloque:
                            raise ConnectionError(tr("el servidor cortó la conexión"))
                        # Permiso del limitador de velocidad (espera si vamos demasiado
                        # rápido). FUERA del candado: mientras esta conexión espera su
                        # turno, las demás deben poder seguir anotando lo suyo.
                        LIMITADOR.consumir(len(bloque))
                        with self.candado:
                            # Otra conexión puede habernos "robado" la segunda mitad de
                            # nuestro trozo mientras leíamos: solo escribimos hasta el fin
                            # ACTUAL. Escribimos con el candado cogido para que el estado
                            # guardado nunca diga más de lo que hay en el disco.
                            cabe = min(len(bloque), segmento.pendiente)
                            archivo.seek(segmento.posicion)
                            archivo.write(bloque[:cabe])
                            segmento.hecho += cabe
                            if segmento.pendiente <= 0:
                                return   # trozo terminado: el "with" cierra la conexión
            finally:
                with self.candado:
                    self.activas -= 1

    def _guardar_estado(self) -> None:
        with self.candado:
            datos = {
                "url": self.url,
                "total": self.total,
                "validadores": self.validadores,
                "segmentos": [[s.inicio, s.fin, s.hecho] for s in self.segmentos],
            }
        ruta = _estado(self.destino)
        temporal = ruta.with_name(ruta.name + ".tmp")
        temporal.write_text(json.dumps(datos), encoding="utf-8")
        os.replace(temporal, ruta)   # renombrado atómico: nunca queda un estado a medias


# --------------------------------------------------------------------------------------
# Una sola conexión (servidores que no admiten trozos o no dicen el tamaño)
# --------------------------------------------------------------------------------------

def _una_conexion(respuesta, carpeta: Path, al_progresar: CallbackArchivo,
                  destino: Path | None = None) -> Path:
    """Baja el archivo de principio a fin por una conexión. No se puede reanudar: si se
    corta o se cancela, se borra el ".part" (no serviría para continuar)."""
    if destino is None:
        destino = _sin_repetir(carpeta / nombre_de_archivo(respuesta))
    temporal = _parte(destino)
    total = _tamano(respuesta)
    descargado = 0
    ultimo_aviso, bytes_desde_aviso = time.monotonic(), 0

    try:
        with respuesta, open(temporal, "wb") as salida:
            al_progresar(destino.name, 0, total, None, 1, None)
            while bloque := respuesta.read1(LIMITADOR.bloque_recomendado(TAMANO_BLOQUE)):
                LIMITADOR.consumir(len(bloque))
                salida.write(bloque)
                descargado += len(bloque)
                bytes_desde_aviso += len(bloque)

                # time.monotonic() es un reloj que nunca va hacia atrás (a diferencia de
                # la hora del sistema, que puede cambiar): ideal para medir intervalos.
                ahora = time.monotonic()
                if ahora - ultimo_aviso >= AVISAR_CADA:
                    velocidad = bytes_desde_aviso / (ahora - ultimo_aviso)
                    al_progresar(destino.name, descargado, total, velocidad, 1, None)
                    ultimo_aviso, bytes_desde_aviso = ahora, 0

        if total and descargado < total:
            raise ConnectionError(tr("La conexión se cortó ({descargado} de {total} bytes)",
                                     descargado=descargado, total=total))
    except BaseException:
        temporal.unlink(missing_ok=True)
        raise

    temporal.replace(destino)  # ".part" -> nombre definitivo
    return destino


# --------------------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------------------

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


def _tamano(respuesta) -> int | None:
    longitud = respuesta.headers.get("Content-Length")
    return int(longitud) if longitud and longitud.isdigit() and int(longitud) > 0 else None


def _validadores(respuesta) -> dict:
    """Lo que identifica ESTA versión del archivo en el servidor.

    - ETag: una "huella" que el servidor da al archivo; cambia si el archivo cambia.
      Las que empiezan por W/ son "débiles" y no valen para pedir trozos.
    - Last-Modified: la fecha de la última modificación.
    """
    etag = respuesta.headers.get("ETag")
    fecha = respuesta.headers.get("Last-Modified")
    fuerte = etag if etag and not etag.startswith("W/") else None
    return {"etag": etag, "fecha": fecha, "if_range": fuerte or fecha}


def _parte(destino: Path) -> Path:
    return destino.with_name(destino.name + SUFIJO_PARTE)


def _estado(destino: Path) -> Path:
    return destino.with_name(destino.name + SUFIJO_ESTADO)


def _leer_estado(ruta: Path) -> dict:
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _borrar_parcial(destino: Path) -> None:
    for ruta in (_parte(destino), _estado(destino)):
        try:
            ruta.unlink(missing_ok=True)
        except OSError:
            pass


def _sin_repetir(ruta: Path) -> Path:
    """Si "manual.pdf" ya existe (o se está descargando), prueba "manual (1).pdf", etc."""
    for candidata in _candidatas(ruta):
        if not candidata.exists() and not _parte(candidata).exists():
            return candidata
