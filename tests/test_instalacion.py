"""Pruebas de "¿instalado o portable?", "Iniciar con Windows" y "una sola copia abierta"."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import time
import uuid

import pytest
from PySide6.QtWidgets import QApplication

from descargador import instalacion
from descargador.ui.instancia import InstanciaUnica


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_instalado_si_hay_desinstalador(tmp_path):
    assert not instalacion.es_instalado(tmp_path)           # portable
    (tmp_path / "unins000.exe").write_bytes(b"")
    assert instalacion.es_instalado(tmp_path)               # instalado
    assert not instalacion.es_instalado(None)               # desde el código fuente


def test_orden_de_inicio_con_comillas(tmp_path):
    exe = tmp_path / "Ana María" / "Descargador.exe"
    assert instalacion.orden_de_inicio(exe) == f'"{exe}" --minimizado'


@pytest.mark.skipif(sys.platform != "win32", reason="el registro solo existe en Windows")
def test_inicio_con_windows_en_el_registro(tmp_path, monkeypatch):
    # Un nombre propio de la prueba: no tocamos el "Descargador" de verdad.
    monkeypatch.setattr(instalacion, "NOMBRE_INICIO", f"DescargadorPrueba{uuid.uuid4().hex[:6]}")
    monkeypatch.setattr(instalacion, "INICIO_DISPONIBLE", True)
    exe = tmp_path / "Descargador.exe"
    try:
        assert not instalacion.inicio_con_windows()
        instalacion.poner_inicio_con_windows(True, exe)
        assert instalacion.inicio_con_windows()
        # Si movemos la carpeta, al arrancar se corrige la ruta.
        movido = tmp_path / "otra" / "Descargador.exe"
        instalacion.reparar_inicio(movido)
        assert instalacion._leer_inicio() == instalacion.orden_de_inicio(movido)
    finally:
        instalacion.poner_inicio_con_windows(False, exe)
    assert not instalacion.inicio_con_windows()


def test_sin_exe_no_se_puede_iniciar_con_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(instalacion, "INICIO_DISPONIBLE", False)
    assert not instalacion.inicio_con_windows()
    with pytest.raises(OSError):
        instalacion.poner_inicio_con_windows(True, tmp_path / "x.exe")


def test_una_sola_copia(app):
    nombre = f"DescargadorPrueba-{uuid.uuid4().hex}"
    primera = InstanciaUnica(nombre)
    assert not primera.avisar_a_la_primera()        # nadie escuchando: somos la primera
    primera.escuchar()
    pedidos = []
    primera.mostrar_pedido.connect(lambda: pedidos.append(1))

    segunda = InstanciaUnica(nombre)
    assert segunda.avisar_a_la_primera()            # la segunda encuentra a la primera
    for _ in range(100):                            # dejamos que la primera lea el aviso
        app.processEvents()
        if pedidos:
            break
        time.sleep(0.02)
    assert pedidos == [1]
    primera.cerrar()
