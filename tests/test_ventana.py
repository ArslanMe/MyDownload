"""Pruebas de la ventana: reintentos automáticos y botón del limitador.

Usan la ventana de verdad, pero sin pantalla (QT_QPA_PLATFORM=offscreen) y con unas
preferencias y un historial aparte, para no tocar los del usuario.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # antes de importar Qt

import time

import pytest
from PySide6.QtCore import QItemSelectionModel, QSettings
from PySide6.QtWidgets import QApplication, QMessageBox

from descargador import historial
from descargador.motor import actualizador
from descargador.motor.limitador import LIMITADOR
from descargador.ui import ventana_principal as vp
from servidor_pruebas import ServidorPruebas

MB = 1024 * 1024


@pytest.fixture(scope="module")
def servidor():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


@pytest.fixture(scope="module")
def app():
    aplicacion = QApplication.instance() or QApplication([])
    aplicacion.setOrganizationName("DescargadorPruebas")
    aplicacion.setApplicationName("DescargadorPruebas")
    return aplicacion


@pytest.fixture
def ventana(app, tmp_path, monkeypatch):
    # monkeypatch cambia algo SOLO durante la prueba y lo restaura después.
    monkeypatch.setattr(historial, "ARCHIVO", tmp_path / "descargas.json")
    monkeypatch.setattr(actualizador, "buscar_actualizacion", lambda version: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    ajustes = QSettings()
    ajustes.clear()
    ajustes.setValue(vp.AJUSTE_REINTENTOS, 3)
    ajustes.setValue(vp.AJUSTE_ESPERA, 1)        # 1 s para que la prueba vaya rápido
    v = vp.VentanaPrincipal("pruebas")
    v.carpeta = tmp_path / "descargas"
    yield v
    v.close()
    LIMITADOR.velocidad = 0


def esperar(condicion, segundos=20):
    """Deja correr la interfaz (processEvents) hasta que se cumpla la condición."""
    limite = time.monotonic() + segundos
    while not condicion():
        assert time.monotonic() < limite, "tiempo agotado esperando"
        QApplication.processEvents()
        time.sleep(0.02)


def descargar(v, url):
    v.campo_url.setText(url)
    v.al_pulsar_descargar()
    return max(v.descargas)   # el id de la descarga recién añadida


def estado(v, id_descarga):
    return v.tabla.item(v._fila_de(id_descarga), vp.COL_ESTADO).text()


def test_reintenta_solo_y_termina(ventana, servidor):
    """El servidor falla las 2 primeras veces: debe reintentar solo y completar."""
    id_ = descargar(ventana, f"{servidor.base}/archivo/{2 * MB}?fallar_primeras=2")
    vistos = set()
    def terminada():
        vistos.add(estado(ventana, id_))
        return ventana.descargas[id_].estado == "completada"
    esperar(terminada)
    assert any(t.startswith("Reintento 1/3") for t in vistos), vistos
    assert any(t.startswith("Reintento 2/3") for t in vistos), vistos
    assert ventana.descargas[id_].reintentos == 0      # se reinicia al completar


def test_error_definitivo_no_se_reintenta(ventana, servidor):
    id_ = descargar(ventana, f"{servidor.base}/no-existe.zip")
    esperar(lambda: ventana.descargas[id_].estado == "error")
    assert "404" in ventana.descargas[id_].mensaje
    assert id_ not in ventana.reintentar_en


def test_se_rinde_tras_el_maximo(ventana, servidor):
    QSettings().setValue(vp.AJUSTE_REINTENTOS, 2)
    id_ = descargar(ventana, f"{servidor.base}/archivo/{MB}?fallar_primeras=99")
    esperar(lambda: ventana.descargas[id_].estado == "error")
    assert ventana.descargas[id_].reintentos == 2
    assert "500" in ventana.descargas[id_].mensaje


def test_cancelar_mientras_espera_el_reintento(ventana, servidor):
    QSettings().setValue(vp.AJUSTE_ESPERA, 3)
    id_ = descargar(ventana, f"{servidor.base}/archivo/{MB}?fallar_primeras=99&c=1")
    esperar(lambda: ventana.descargas[id_].estado == "esperando")
    ventana.tabla.selectionModel().select(
        ventana.tabla.model().index(ventana._fila_de(id_), 0),
        QItemSelectionModel.Select | QItemSelectionModel.Rows)
    ventana.accion_cancelar.trigger()
    assert ventana.descargas[id_].estado == "cancelada"
    # Pasado el tiempo de espera, NO debe volver a la cola.
    fin = time.monotonic() + 4
    while time.monotonic() < fin:
        QApplication.processEvents()
        time.sleep(0.05)
    assert ventana.descargas[id_].estado == "cancelada"
    assert id_ not in ventana.cola and id_ not in ventana.hilos


def test_boton_del_limitador(ventana):
    QSettings().setValue(vp.AJUSTE_LIMITE_KB, 512)
    ventana.accion_limitar.setChecked(True)
    assert LIMITADOR.velocidad == 512 * 1024
    assert "512" in ventana.etiqueta_limite.text()
    ventana.accion_limitar.setChecked(False)
    assert LIMITADOR.velocidad == 0
    assert ventana.etiqueta_limite.text() == ""
