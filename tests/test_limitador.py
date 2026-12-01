"""Pruebas del limitador de velocidad: el "cubo de fichas" solo y dentro de las descargas."""
import threading
import time

import pytest

from descargador.motor import archivo
from descargador.motor.descarga import _descargar_con_yt_dlp, buscar_formato
from descargador.motor.limitador import LIMITADOR, Limitador
from servidor_pruebas import ServidorPruebas, contenido, huella

MB = 1024 * 1024


@pytest.fixture(scope="module")
def servidor():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


@pytest.fixture(autouse=True)
def sin_caratula(monkeypatch):
    """Los "vídeos" del servidor de pruebas son bytes al azar: FFmpeg no puede escribirles
    carátula ni datos (título, autor...). Con vídeos de verdad sí (ver test_videos_reales)."""
    from descargador.motor.descarga import OPCIONES_VIDEO
    monkeypatch.setattr(OPCIONES_VIDEO, "caratula", False)


@pytest.fixture
def limite():
    """Activa el limitador global durante la prueba y lo deja como estaba al acabar."""
    def poner(bytes_por_segundo):
        LIMITADOR.velocidad = bytes_por_segundo
    yield poner
    LIMITADOR.velocidad = 0


def test_sin_limite_no_espera():
    cubo = Limitador(0)
    t0 = time.monotonic()
    for _ in range(1000):
        cubo.consumir(MB)
    assert time.monotonic() - t0 < 0.1


def test_varios_hilos_respetan_el_total():
    """4 hilos piden 512 KB cada uno a 1 MB/s en total: 2 MB deben tardar ~1,5-2 s
    (el cubo empieza vacío y admite medio segundo de ráfaga)."""
    cubo = Limitador(MB)
    def pedir():
        for _ in range(8):
            cubo.consumir(64 * 1024)
    hilos = [threading.Thread(target=pedir) for _ in range(4)]
    t0 = time.monotonic()
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    duracion = time.monotonic() - t0
    assert 1.4 < duracion < 2.6, duracion


def test_bloque_recomendado():
    assert Limitador(0).bloque_recomendado(256 * 1024) == 256 * 1024
    assert Limitador(50 * 1024).bloque_recomendado(256 * 1024) == 16 * 1024  # mínimo
    assert Limitador(1024 * 1024).bloque_recomendado(256 * 1024) == 104857   # ~0,1 s


def test_limita_las_descargas_de_archivos(servidor, tmp_path, limite):
    """3 MB a 1 MB/s con 8 conexiones: aunque las conexiones sumen mucho más, el total
    no debe pasar del límite."""
    limite(MB)
    url = f"{servidor.base}/archivo/{3 * MB}"
    t0 = time.monotonic()
    ruta = archivo.descargar(url, archivo.abrir(url), tmp_path, lambda *a: None, 8)
    duracion = time.monotonic() - t0
    assert huella(ruta.read_bytes()) == huella(contenido(3 * MB, 1))
    assert 2.2 < duracion < 4.5, duracion


def test_cambiar_el_limite_en_marcha(servidor, tmp_path, limite):
    """Empieza muy lento y a mitad se quita el límite: debe acelerar al momento."""
    limite(256 * 1024)
    url = f"{servidor.base}/archivo/{4 * MB}"
    threading.Timer(1.0, lambda: setattr(LIMITADOR, "velocidad", 0)).start()
    t0 = time.monotonic()
    archivo.descargar(url, archivo.abrir(url), tmp_path, lambda *a: None, 4)
    # A 256 KB/s tardaría 16 s; al quitar el límite al segundo, acaba enseguida.
    assert time.monotonic() - t0 < 4


def test_limita_las_descargas_de_yt_dlp(servidor, tmp_path, limite):
    """Los vídeos los baja yt-dlp; el freno llega por su "progress hook"."""
    limite(MB)
    url = f"{servidor.base}/archivo/{3 * MB}?x=video.mp4"
    t0 = time.monotonic()
    _descargar_con_yt_dlp(url, tmp_path, buscar_formato("720p"), lambda p: None)
    duracion = time.monotonic() - t0
    assert 2.2 < duracion < 5, duracion
    assert len(list(tmp_path.iterdir())) == 1
