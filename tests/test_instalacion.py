"""Pruebas de "¿instalado o portable?", "Iniciar con Windows" y "una sola copia abierta"."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import subprocess
import sys
import time
import uuid
from pathlib import Path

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


# La segunda copia, en OTRO proceso (como en la vida real): sale con 0 si encontró a la
# primera y con 1 si no.
SEGUNDA_COPIA = """
import sys
from PySide6.QtCore import QCoreApplication
from descargador.ui.instancia import InstanciaUnica
app = QCoreApplication([])
sys.exit(0 if InstanciaUnica(sys.argv[1]).avisar_a_la_primera() else 1)
"""


def test_una_sola_copia(app):
    nombre = f"DescargadorPrueba-{uuid.uuid4().hex}"
    primera = InstanciaUnica(nombre)
    assert not primera.avisar_a_la_primera()        # nadie escuchando: somos la primera
    primera.escuchar()
    pedidos = []
    primera.mostrar_pedido.connect(lambda: pedidos.append(1))

    raiz = Path(__file__).resolve().parent.parent
    segunda = subprocess.Popen([sys.executable, "-c", SEGUNDA_COPIA, nombre], cwd=raiz)
    limite = time.monotonic() + 30
    while segunda.poll() is None and time.monotonic() < limite:
        app.processEvents()                         # la primera atiende a la segunda
        time.sleep(0.01)
    app.processEvents()
    assert segunda.returncode == 0                  # la segunda encontró a la primera
    assert pedidos == [1]                           # y la primera recibió "mostrar"
    primera.cerrar()


# --------------------------------------------------------------------------------------
# Copia de la extensión del navegador en una carpeta fija
# --------------------------------------------------------------------------------------

def test_copia_de_la_extension(tmp_path):
    import json

    from descargador.ui import extension

    incluida = extension.carpeta_incluida()
    manifiesto = json.loads((incluida / "manifest.json").read_text(encoding="utf-8"))
    assert manifiesto["manifest_version"] == 3
    # Todos los archivos que nombra el manifiesto existen de verdad.
    for ruta in [*manifiesto["icons"].values(), manifiesto["action"]["default_popup"],
                 manifiesto["background"]["service_worker"]]:
        assert (incluida / ruta).is_file(), ruta

    destino = tmp_path / "extension"
    assert not extension.actualizar_copia(incluida, destino)    # aún no preparada: nada
    extension.preparar_copia(incluida, destino)
    assert extension.version_de(destino) == manifiesto["version"]
    assert not extension.actualizar_copia(incluida, destino)    # misma versión: nada
    # Una versión vieja preparada antes se pone al día.
    viejo = json.loads((destino / "manifest.json").read_text(encoding="utf-8"))
    viejo["version"] = "0.0.1"
    (destino / "manifest.json").write_text(json.dumps(viejo), encoding="utf-8")
    assert extension.actualizar_copia(incluida, destino)
    assert extension.version_de(destino) == manifiesto["version"]


def test_esperar_a_que_termine():
    inicio = time.monotonic()
    proceso = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
    # En Linux, un hijo que termina queda "zombi" (y sigue existiendo) hasta que su padre
    # lo recoge con wait(): lo recogemos en paralelo, como pasaría con un proceso ajeno.
    import threading
    threading.Thread(target=proceso.wait, daemon=True).start()
    instalacion.esperar_a_que_termine(proceso.pid, segundos=20)
    assert 0.5 < time.monotonic() - inicio < 15


def test_no_vuelve_a_bajar_el_yt_dlp_pendiente(monkeypatch):
    from descargador.motor import actualizador
    monkeypatch.setattr(actualizador, "_consultar_pypi", lambda paquete, version="": {"info": {"version": "2026.12.6"}})
    monkeypatch.setattr(actualizador, "_leer_estado", lambda: {})
    assert actualizador.buscar_actualizacion("2026.11.23") == "2026.12.6"
    # Ya descargado (falta reiniciar para usarlo): no se vuelve a bajar cada 6 horas.
    monkeypatch.setattr(actualizador, "_leer_estado", lambda: {"version": "2026.12.6"})
    assert actualizador.buscar_actualizacion("2026.11.23") is None
