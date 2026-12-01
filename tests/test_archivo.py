"""Pruebas del descargador de archivos contra el servidor de pruebas con fallos.

Se ejecutan con:  python -m pytest
Cada prueba descarga de verdad (por la red local) y compara el resultado byte a byte.
"""
import time
from pathlib import Path

import pytest

from descargador.motor import archivo
from servidor_pruebas import ServidorPruebas, contenido, huella

MB = 1024 * 1024


class Cancelado(Exception):
    pass


@pytest.fixture(scope="module")
def servidor():
    """Un servidor para todas las pruebas de este archivo (fixture de pytest: lo que
    devuelve esta función llega a cada prueba que tenga un parámetro "servidor")."""
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


@pytest.fixture(autouse=True)
def contadores_a_cero(servidor):
    servidor.reiniciar_contadores()


def bajar(url: str, carpeta: Path, conexiones: int = 8, al_progresar=None) -> Path:
    cb = al_progresar or (lambda *a: None)
    return archivo.descargar(url, archivo.abrir(url), carpeta, cb, conexiones)


def cancelar_al(porcentaje: float):
    """Devuelve un callback que "pulsa Cancelar" al llegar a ese porcentaje."""
    def cb(nombre, hecho, total, velocidad, activas, trozos):
        if total and hecho >= total * porcentaje / 100:
            raise Cancelado()
    return cb


def test_varias_conexiones_archivo_identico(servidor, tmp_path):
    tamano = 8 * MB
    ruta = bajar(f"{servidor.base}/archivo/{tamano}?kbps=2048", tmp_path)
    assert ruta.name == f"prueba-{tamano}.bin"
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 1))
    assert servidor.max_simultaneas > 1                  # de verdad usó varias
    assert not list(tmp_path.glob("*.part*"))           # no quedan restos


def test_varias_conexiones_es_mas_rapido(servidor, tmp_path):
    """Con un servidor que limita cada conexión a 1 MB/s, 8 conexiones deben tardar
    bastante menos que 1."""
    url = f"{servidor.base}/archivo/{6 * MB}?kbps=1024"
    t0 = time.monotonic()
    bajar(url, tmp_path / "una", conexiones=1)
    una = time.monotonic() - t0
    t0 = time.monotonic()
    bajar(url, tmp_path / "ocho", conexiones=8)
    ocho = time.monotonic() - t0
    assert ocho < una / 2, f"1 conexión: {una:.1f} s, 8 conexiones: {ocho:.1f} s"


def test_cancelar_y_reanudar_no_repite_lo_bajado(servidor, tmp_path):
    tamano = 6 * MB
    url = f"{servidor.base}/archivo/{tamano}?kbps=1024"
    with pytest.raises(Cancelado):
        bajar(url, tmp_path, al_progresar=cancelar_al(50))
    # Lo bajado se conserva: el .part y su estado siguen ahí.
    assert (tmp_path / f"prueba-{tamano}.bin.part").exists()
    assert (tmp_path / f"prueba-{tamano}.bin.part.estado").exists()
    enviados_antes = servidor.bytes_enviados

    ruta = bajar(url, tmp_path)
    assert ruta.name == f"prueba-{tamano}.bin"           # mismo nombre: no "(1)"
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 1))
    # En total no se ha enviado mucho más que el archivo una vez (algo de margen por los
    # trozos que estaban "en vuelo" al cancelar).
    assert servidor.bytes_enviados < tamano * 1.3, (enviados_antes, servidor.bytes_enviados)
    assert not list(tmp_path.glob("*.part*"))


def test_cortes_de_conexion(servidor, tmp_path):
    tamano = 5 * MB
    ruta = bajar(f"{servidor.base}/archivo/{tamano}?cortes=0.01", tmp_path)
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 1))


def test_servidor_sin_trozos_usa_una_conexion(servidor, tmp_path):
    tamano = 3 * MB
    ruta = bajar(f"{servidor.base}/archivo/{tamano}?sin_rangos=1", tmp_path)
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 1))
    assert servidor.peticiones_con_rango == 0


def test_servidor_que_limita_las_conexiones(servidor, tmp_path):
    tamano = 6 * MB
    ruta = bajar(f"{servidor.base}/archivo/{tamano}?max_conexiones=2&kbps=4096", tmp_path)
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 1))
    assert servidor.max_simultaneas <= 2
    assert servidor.rechazadas > 0                       # lo intentó y se adaptó


def test_archivo_cambiado_en_el_servidor_empieza_de_cero(servidor, tmp_path):
    tamano = 6 * MB
    base = f"{servidor.base}/archivo/{tamano}?kbps=1024"
    with pytest.raises(Cancelado):
        bajar(base + "&version=1", tmp_path, al_progresar=cancelar_al(40))
    # Mismo enlace... pero el servidor ahora tiene otra versión del archivo.
    estado = tmp_path / f"prueba-{tamano}.bin.part.estado"
    texto = estado.read_text().replace("version=1", "version=2")
    estado.write_text(texto)                              # el estado apunta al enlace nuevo
    ruta = bajar(base + "&version=2", tmp_path)
    assert huella(ruta.read_bytes()) == huella(contenido(tamano, 2))   # la versión nueva


def test_no_pisa_archivos_existentes(servidor, tmp_path):
    tamano = 2 * MB
    url = f"{servidor.base}/archivo/{tamano}"
    primera = bajar(url, tmp_path)
    segunda = bajar(url, tmp_path)
    assert (primera.name, segunda.name) == (f"prueba-{tamano}.bin", f"prueba-{tamano} (1).bin")


def test_descartar_parcial(servidor, tmp_path):
    tamano = 4 * MB
    url = f"{servidor.base}/archivo/{tamano}?kbps=1024"
    with pytest.raises(Cancelado):
        bajar(url, tmp_path, al_progresar=cancelar_al(30))
    assert archivo.descartar_parcial(url, tmp_path)
    assert not list(tmp_path.iterdir())
