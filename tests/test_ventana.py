"""Pruebas de la ventana: reintentos automáticos y botón del limitador.

Usan la ventana de verdad, pero sin pantalla (QT_QPA_PLATFORM=offscreen) y con unas
preferencias y un historial aparte, para no tocar los del usuario.
"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # antes de importar Qt

import time
from pathlib import Path

import pytest
from PySide6.QtCore import QItemSelectionModel, QSettings, Qt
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
    # Tampoco preguntamos a GitHub por versiones nuevas del programa.
    from descargador import actualizacion_programa
    monkeypatch.setattr(actualizacion_programa, "buscar_version_nueva", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    ajustes = QSettings()
    ajustes.clear()
    ajustes.setValue(vp.AJUSTE_REINTENTOS, 3)
    ajustes.setValue(vp.AJUSTE_ESPERA, 1)        # 1 s para que la prueba vaya rápido
    ajustes.setValue(vp.AJUSTE_EXTENSION, False)  # sin buzón en el puerto 9614 (ver test_puente)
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


# --------------------------------------------------------------------------------------
# Categorías, bandeja y tema
# --------------------------------------------------------------------------------------

from descargador import categorias                  # noqa: E402
from descargador.historial import Descarga           # noqa: E402
from descargador.ui import tema                      # noqa: E402
from PySide6.QtWidgets import QSystemTrayIcon        # noqa: E402


def elegir_categoria(v, clave):
    for i in range(v.lista_categorias.count()):
        if v.lista_categorias.item(i).data(0x0100) == clave:   # 0x0100 = Qt.UserRole
            v.lista_categorias.setCurrentRow(i)
            return
    raise AssertionError(clave)


def texto_categoria(v, clave):
    for i in range(v.lista_categorias.count()):
        if v.lista_categorias.item(i).data(0x0100) == clave:
            return v.lista_categorias.item(i).text()


def test_categorias_cuentan_y_filtran(ventana):
    for nombre, estado in [("a.exe", "completada"), ("b.msi", "error"), ("c.pdf", "completada"),
                           ("d.zip", "detenida")]:
        ventana._agregar(Descarga(url=f"https://web.com/{nombre}", nombre=nombre, carpeta=".",
                                  formato="720p", estado=estado, directo=True))
    ventana._refrescar_categorias()
    assert texto_categoria(ventana, categorias.TODAS) == "Todas las descargas (4)"
    assert texto_categoria(ventana, categorias.TERMINADAS) == "Terminadas (2)"
    assert texto_categoria(ventana, "Programas") == "Programas (2)"
    assert texto_categoria(ventana, "Vídeo") == "Vídeo"            # sin "(0)"

    def visibles():
        return [ventana.tabla.item(f, 0).text() for f in range(ventana.tabla.rowCount())
                if not ventana.tabla.isRowHidden(f)]
    elegir_categoria(ventana, "Programas")
    assert visibles() == ["a.exe", "b.msi"]
    elegir_categoria(ventana, categorias.SIN_TERMINAR)
    assert visibles() == ["b.msi", "d.zip"]
    # Una descarga nueva respeta el filtro elegido desde el primer momento.
    ventana._agregar(Descarga(url="https://web.com/e.jpg", nombre="e.jpg", carpeta=".",
                              formato="720p", estado="completada", directo=True))
    assert "e.jpg" not in visibles()
    elegir_categoria(ventana, categorias.TODAS)
    assert len(visibles()) == 5


@pytest.fixture
def con_bandeja(monkeypatch):
    """Simula que Windows tiene bandeja (en las pruebas sin pantalla no la hay)."""
    monkeypatch.setattr(QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))


def test_cerrar_esconde_en_la_bandeja_y_salir_cierra(con_bandeja, ventana):
    assert ventana.bandeja is not None
    avisos = []
    ventana.bandeja.avisar = lambda titulo, texto: avisos.append(titulo)
    ventana.show()
    ventana.close()
    assert not ventana.isVisible() and not ventana.cerrando        # solo escondida
    assert avisos == ["El Descargador sigue abierto"]               # se explica una vez
    ventana.mostrar()
    assert ventana.isVisible()
    ventana.salir()
    assert ventana.cerrando                                         # ahora sí ha salido


def test_avisos_se_agrupan(con_bandeja, ventana):
    avisos = []
    ventana.bandeja.avisar = lambda titulo, texto: avisos.append((titulo, texto))
    ventana.hide()                       # el usuario no mira la ventana
    for nombre in ("uno.zip", "dos.zip", "tres.zip"):
        ventana._avisar("completadas", nombre)
    esperar(lambda: avisos, segundos=5)
    QApplication.processEvents()
    assert avisos == [("3 descargas completadas", "uno.zip\ndos.zip\ntres.zip")]


def test_tema_oscuro_y_claro(ventana):
    ventana.gestor_tema.elegir(tema.OSCURO)
    assert tema.es_oscuro()
    assert QApplication.style().name().lower() == "fusion"
    ventana.gestor_tema.elegir(tema.CLARO)
    assert not tema.es_oscuro()


# --------------------------------------------------------------------------------------
# Pausa de la cola, programador y "al terminar"
# --------------------------------------------------------------------------------------

from datetime import datetime                         # noqa: E402

from descargador import programador, sistema          # noqa: E402
from descargador.ui import programador as ui_programador   # noqa: E402


def test_pausar_detiene_y_reanudar_sigue(ventana, servidor):
    id_ = descargar(ventana, f"{servidor.base}/archivo/{4 * MB}?kbps=1024&p=1")
    esperar(lambda: ventana.descargas[id_].estado == "activa" and id_ in ventana.hilos)
    time.sleep(0.5)
    ventana.accion_pausar.setChecked(True)
    esperar(lambda: not ventana.hilos)
    assert ventana.descargas[id_].estado == "en_cola" and id_ in ventana.cola
    # Lo que se añade con la cola en pausa espera.
    otro = descargar(ventana, f"{servidor.base}/archivo/{MB}?p=2")
    assert ventana.descargas[otro].estado == "en_cola" and not ventana.hilos
    ventana.accion_pausar.setChecked(False)
    esperar(lambda: all(ventana.descargas[i].estado == "completada" for i in (id_, otro)))


def test_inicio_programado_reanuda_y_recupera_detenidas(ventana):
    ventana.accion_pausar.setChecked(True)
    detenida = ventana._agregar(Descarga(url="https://web.com/x.zip", nombre="x.zip", carpeta=".",
                                         formato="720p", estado="detenida", directo=True))
    p = programador.Programa(activo=True, inicio="02:00", al_terminar="suspender")
    QSettings().setValue(vp.AJUSTE_PROGRAMA, p.a_texto())
    ventana._revisar_programa(datetime(2026, 11, 30, 2, 0))       # lunes 02:00
    assert not ventana.accion_pausar.isChecked()
    assert ventana.sesion_programada
    assert ventana.descargas[detenida].estado in ("en_cola", "activa")
    assert ventana.al_terminar_ahora == "suspender"
    for hilo in list(ventana.hilos.values()):    # no queremos bajar web.com de verdad
        hilo.cancelar()


def test_al_terminar_ejecuta_la_accion_tras_la_cuenta_atras(ventana, servidor, monkeypatch):
    ejecutadas = []
    monkeypatch.setattr(sistema, "ejecutar", ejecutadas.append)
    # La cuenta atrás "termina" sola al instante (en la prueba no esperamos 60 s).
    monkeypatch.setattr(ui_programador.DialogoCuentaAtras, "exec",
                        lambda self: ui_programador.DialogoCuentaAtras.Accepted)
    ventana.al_terminar_ahora = "apagar"
    id_ = descargar(ventana, f"{servidor.base}/archivo/{MB}?t=1")
    esperar(lambda: ventana.descargas[id_].estado == "completada")
    esperar(lambda: ejecutadas, segundos=5)
    assert ejecutadas == ["apagar"]
    assert ventana.al_terminar_ahora == "nada"     # solo esta vez


def test_cancelar_la_cuenta_atras_no_hace_nada(ventana, servidor, monkeypatch):
    ejecutadas = []
    monkeypatch.setattr(sistema, "ejecutar", ejecutadas.append)
    monkeypatch.setattr(ui_programador.DialogoCuentaAtras, "exec",
                        lambda self: ui_programador.DialogoCuentaAtras.Rejected)
    ventana.al_terminar_ahora = "suspender"
    id_ = descargar(ventana, f"{servidor.base}/archivo/{MB}?t=2")
    esperar(lambda: ventana.descargas[id_].estado == "completada")
    fin = time.monotonic() + 1
    while time.monotonic() < fin:
        QApplication.processEvents()
        time.sleep(0.05)
    assert ejecutadas == []


# --------------------------------------------------------------------------------------
# Columnas, ordenar, abrir archivo, copiar enlace y Formatos…
# --------------------------------------------------------------------------------------

from PySide6.QtGui import QDesktopServices             # noqa: E402

from descargador.motor.descarga import FormatoDisponible   # noqa: E402
from descargador.ui import formatos as ui_formatos     # noqa: E402


def test_ordenar_por_tamano_mueve_tambien_las_barras(ventana):
    for nombre, tamano, estado in [("mediano.zip", 5 * MB, "error"),
                                   ("grande.zip", 50 * MB, "completada"),
                                   ("pequeno.zip", MB, "detenida")]:
        ventana._agregar(Descarga(url=f"https://web.com/{nombre}", nombre=nombre, carpeta=".",
                                  formato="720p", estado=estado, directo=True, tamano=tamano))
    def filas():
        return [(ventana.tabla.item(f, vp.COL_NOMBRE).text(),
                 ventana.tabla.cellWidget(f, vp.COL_PROGRESO).value())
                for f in range(ventana.tabla.rowCount())]
    ventana._ordenar_por(vp.COL_TAMANO)
    assert filas() == [("pequeno.zip", 0), ("mediano.zip", 0), ("grande.zip", 100)]
    ventana._ordenar_por(vp.COL_TAMANO)            # segundo clic: al revés
    assert [n for n, _ in filas()] == ["grande.zip", "mediano.zip", "pequeno.zip"]
    # Tras ordenar, cada id sigue encontrando SU fila.
    id_grande = next(i for i, d in ventana.descargas.items() if d.nombre == "grande.zip")
    assert ventana.tabla.item(ventana._fila_de(id_grande), vp.COL_NOMBRE).text() == "grande.zip"


def test_abrir_archivo_y_copiar_enlace(ventana, servidor, monkeypatch):
    abiertos = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: abiertos.append(url.toLocalFile()))
    url = f"{servidor.base}/archivo/{MB}?abrir=1"
    id_ = descargar(ventana, url)
    esperar(lambda: ventana.descargas[id_].estado == "completada")
    d = ventana.descargas[id_]
    assert d.ruta and d.ruta.endswith(".bin") and d.tamano == MB
    assert ventana.tabla.item(ventana._fila_de(id_), vp.COL_TAMANO).text() == "1.0 MB"

    ventana.tabla.clearSelection()
    ventana.tabla.selectRow(ventana._fila_de(id_))
    assert ventana.accion_abrir_archivo.isEnabled()
    ventana.tabla.cellDoubleClicked.emit(ventana._fila_de(id_), 0)   # doble clic
    # Comparamos como rutas, no como texto: Qt devuelve "C:/Users/..." y Windows guarda
    # "C:\\Users\\...". Path entiende las dos formas y las considera iguales.
    assert [Path(a) for a in abiertos] == [Path(d.ruta)]
    ventana.accion_copiar_enlace.trigger()
    assert QApplication.clipboard().text() == url


def test_elegir_un_formato_concreto(ventana, monkeypatch):
    formatos = [FormatoDisponible("137", "Solo vídeo", 1080, 30, "avc1", "mp4", 50 * MB, 4000),
                FormatoDisponible("140", "Solo audio", 0, None, "mp4a", "m4a", 3 * MB, 129)]
    monkeypatch.setattr(ui_formatos, "listar_formatos", lambda url: ("Mi vídeo", formatos))
    # "Elegimos" la segunda fila (el audio) y aceptamos el diálogo.
    def exec_simulado(dialogo):
        dialogo.tabla.selectRow(1)
        return ui_formatos.DialogoFormatos.Accepted
    monkeypatch.setattr(ui_formatos.DialogoFormatos, "exec", exec_simulado)
    ventana.accion_pausar.setChecked(True)          # que no intente descargar de verdad
    ventana.campo_url.setText("https://www.youtube.com/watch?v=abc")
    ventana.ver_formatos()
    esperar(lambda: ventana.descargas)
    d = next(iter(ventana.descargas.values()))
    assert (d.nombre, d.formato, d.formato_propio) == ("Mi vídeo", "propio_audio", "140")
    assert ventana.tabla.item(0, vp.COL_FORMATO).text() == "Audio mp4a (m4a)"
    assert ventana.campo_url.text() == ""
    esperar(lambda: ventana.hilo_formatos is None)


# --------------------------------------------------------------------------------------
# Ventana de progreso con los trozos de cada conexión
# --------------------------------------------------------------------------------------

def test_ventana_de_progreso_con_trozos(ventana, servidor):
    id_ = descargar(ventana, f"{servidor.base}/archivo/{8 * MB}?kbps=1024&prog=1")
    esperar(lambda: id_ in ventana.ultimo_progreso
            and len(ventana.ultimo_progreso[id_].trozos or ()) >= 4)
    ventana.tabla.clearSelection()
    ventana.tabla.selectRow(ventana._fila_de(id_))
    ventana.tabla.cellDoubleClicked.emit(ventana._fila_de(id_), 0)   # sin terminar: progreso
    vp_ = ventana.ventanas_progreso[id_]
    assert vp_.isVisible()
    esperar(lambda: vp_.tabla.rowCount() >= 4)
    estados = {vp_.tabla.item(f, 5).text() for f in range(vp_.tabla.rowCount())}
    assert "Descargando" in estados
    assert vp_.reanudable.text().startswith("Sí")
    assert vp_.barra.trozos and vp_.barra.total == 8 * MB
    assert not vp_.barra.grab().isNull()                # se dibuja sin errores
    vp_.boton_cancelar.click()                          # cancelar desde la ventana
    esperar(lambda: ventana.descargas[id_].estado == "cancelada")
    assert "Cancelada" in vp_.estado.text()
    vp_.close()
    esperar(lambda: id_ not in ventana.ventanas_progreso)   # se olvida al cerrarla


# --------------------------------------------------------------------------------------
# Menú Ayuda
# --------------------------------------------------------------------------------------

def test_menu_ayuda(ventana):
    titulos = [a.text() for a in ventana.menuBar().actions()]
    assert "A&yuda" in titulos
    ventana.accion_ayuda.trigger()                          # F1
    assert ventana.ventana_ayuda is not None and ventana.ventana_ayuda.isVisible()
    assert ventana.accion_ayuda.shortcut().toString() == "F1"
    ventana.ventana_ayuda.close()
    # La casilla "Buscar actualizaciones al iniciar" guarda la preferencia.
    ventana.accion_buscar_al_iniciar.setChecked(False)
    assert QSettings().value(vp.AJUSTE_BUSCAR_VERSIONES, type=bool) is False
    ventana.accion_buscar_al_iniciar.setChecked(True)
    assert QSettings().value(vp.AJUSTE_BUSCAR_VERSIONES, type=bool) is True


# --------------------------------------------------------------------------------------
# Capturador: volúmenes en paquetes, "ya en tu lista", carpetas y sumas SHA-256
# --------------------------------------------------------------------------------------

def test_capturador_volumenes_y_ya_en_lista(ventana, servidor):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QTreeWidgetItem
    from descargador.motor.capturador import Captura, Enlace
    from descargador.motor.huellas import calcular
    from servidor_pruebas import contenido, huella

    ya_estaba = f"{servidor.base}/archivo/1000"
    id_viejo = descargar(ventana, ya_estaba)
    esperar(lambda: ventana.descargas[id_viejo].estado == "completada")

    def enlace(n, url=None, carpeta="", huella_=""):
        return Enlace(url=url or f"{servidor.base}/archivo/{n}", nombre=f"vol.part{n}.rar"
                      if n < 10 else f"f{n}.bin", tipo="Comprimido", servidor="local",
                      carpeta_relativa=carpeta, huella=huella_, disponible=True)
    captura = Captura("Carpeta", [
        enlace(1, url=f"{servidor.base}/archivo/1001"), enlace(2, url=f"{servidor.base}/archivo/1002"),
        enlace(20000, carpeta="docs/viejos", huella_=huella(contenido(20000, 1))),
        enlace(30000, huella_="0" * 64),             # suma equivocada: debe fallar
        enlace(1000, url=ya_estaba),
    ], es_lista=True)
    panel = ventana.capturador
    provisional = QTreeWidgetItem(["…"])
    panel.arbol.addTopLevelItem(provisional)
    panel._al_capturar(object(), captura, provisional)

    titulos = [panel.arbol.topLevelItem(i).text(0) for i in range(panel.arbol.topLevelItemCount())]
    assert titulos == ["Carpeta", "vol (2 partes)"]
    principal = panel.arbol.topLevelItem(0)
    repetido = principal.child(2)
    assert "Ya está en tu lista" in repetido.toolTip(0)
    assert repetido.checkState(0) == Qt.Unchecked            # sale desmarcado

    antes = set(ventana.descargas)
    panel.anadir_marcados()
    nuevas = {ventana.descargas[i].nombre: i for i in set(ventana.descargas) - antes}
    assert sorted(nuevas) == ["f20000.bin", "f30000.bin", "vol.part1.rar", "vol.part2.rar"]
    # Del capturador llegan "Sin empezar" (y seleccionadas): no arrancan hasta «Iniciar».
    QApplication.processEvents()
    assert {ventana.descargas[i].estado for i in nuevas.values()} == {"preparada"}
    assert estado(ventana, nuevas["vol.part1.rar"]) == "Sin empezar"
    assert ventana.accion_iniciar.isEnabled()
    ventana.accion_iniciar.trigger()
    bueno, malo = nuevas["f20000.bin"], nuevas["f30000.bin"]
    esperar(lambda: all(ventana.descargas[i].estado in ("completada", "error")
                        for i in nuevas.values()))
    d = ventana.descargas[bueno]
    # Mismo árbol que en el servidor: <carpeta>/Carpeta/docs/viejos/...
    assert Path(d.ruta).parent == ventana.carpeta / "Carpeta" / "docs" / "viejos"
    assert d.verificada and estado(ventana, bueno) == "Completado ✓"
    assert calcular(Path(d.ruta)) == d.huella
    assert ventana.descargas[malo].estado == "error"          # error definitivo, sin reintentos
    assert "no coincide" in ventana.descargas[malo].mensaje
    assert ventana.descargas[malo].reintentos == 0


def test_comprobar_suma_desde_la_lista(ventana, servidor, monkeypatch):
    from servidor_pruebas import contenido, huella

    id_ = descargar(ventana, f"{servidor.base}/archivo/50000")
    esperar(lambda: ventana.descargas[id_].estado == "completada")
    assert estado(ventana, id_) == "Completado"               # sin suma conocida: sin ✓
    ventana.tabla.selectRow(ventana._fila_de(id_))
    assert ventana.accion_huella.isEnabled()

    abiertos = []
    monkeypatch.setattr(vp.DialogoHuella, "exec", lambda self: abiertos.append(self))
    ventana.accion_huella.trigger()
    dialogo = abiertos[0]
    esperar(lambda: "sha256" in dialogo.calculadas)
    assert dialogo.calculada.text() == huella(contenido(50000, 1))
    dialogo.esperada.setText(huella(contenido(50000, 1)).upper())
    assert "✓ Coincide" in dialogo.resultado.text()
    dialogo.esperada.setText("ab" * 16)                        # una MD5: cambia el algoritmo
    assert dialogo.algoritmo.currentData() == "md5"
    esperar(lambda: "md5" in dialogo.calculadas)
    assert "NO coincide" in dialogo.resultado.text()
    dialogo.reject()


# --------------------------------------------------------------------------------------
# Arranque escondido e "Iniciar con Windows"
# --------------------------------------------------------------------------------------

def test_arrancar_minimizado_solo_con_bandeja(con_bandeja, ventana):
    ventana.arrancar(minimizado=True)
    assert not ventana.isVisible()                 # solo el icono de la bandeja
    ventana.arrancar(minimizado=False)
    assert ventana.isVisible()


def test_arrancar_minimizado_sin_bandeja_se_muestra(ventana):
    if ventana.bandeja is not None:
        pytest.skip("este Windows tiene bandeja")
    ventana.arrancar(minimizado=True)
    assert ventana.isVisible()                     # si no, no habría forma de abrirla


def test_opcion_iniciar_con_windows(ventana, monkeypatch):
    from descargador import instalacion
    from descargador.ui import opciones

    registro = {"activado": False}
    monkeypatch.setattr(instalacion, "INICIO_DISPONIBLE", True)
    monkeypatch.setattr(instalacion, "inicio_con_windows", lambda: registro["activado"])
    monkeypatch.setattr(instalacion, "poner_inicio_con_windows",
                        lambda activar, exe: registro.update(activado=activar, exe=exe))

    def aceptar_marcando(dialogo):
        assert dialogo.iniciar_con_windows.isEnabled()
        assert not dialogo.iniciar_con_windows.isChecked()
        dialogo.iniciar_con_windows.setChecked(True)
        return opciones.DialogoOpciones.Accepted
    monkeypatch.setattr(opciones.DialogoOpciones, "exec", aceptar_marcando)
    ventana.abrir_opciones()
    assert registro["activado"] is True

    # Desde el código fuente la casilla sale desactivada y no se toca el registro.
    monkeypatch.setattr(instalacion, "INICIO_DISPONIBLE", False)
    registro["exe"] = None

    def aceptar_sin_tocar(dialogo):
        assert not dialogo.iniciar_con_windows.isEnabled()
        return opciones.DialogoOpciones.Accepted
    monkeypatch.setattr(opciones.DialogoOpciones, "exec", aceptar_sin_tocar)
    ventana.abrir_opciones()
    assert registro["exe"] is None


# --------------------------------------------------------------------------------------
# Extensión del navegador
# --------------------------------------------------------------------------------------

def test_pedido_de_la_extension_con_sesion(ventana, servidor):
    from urllib.parse import quote

    from descargador.puente import EnlaceRecibido, Pedido
    from servidor_pruebas import contenido

    pagina = f"{servidor.base}/zona-privada"
    url = f"{servidor.base}/archivo/400000?cookie=sesion%3Dabc&referer={quote(pagina, safe='')}"
    ventana.al_recibir_pedido(Pedido("descargar", [
        EnlaceRecibido(url, "privado.bin", referer=pagina, cookies="sesion=abc")]))
    id_ = max(ventana.descargas)
    d = ventana.descargas[id_]
    assert d.nombre == "privado.bin" and d.referer == pagina
    esperar(lambda: d.estado in ("completada", "error"))
    assert d.estado == "completada", d.mensaje
    assert Path(d.ruta).read_bytes() == contenido(400000, 1)
    assert id_ not in ventana.cookies                       # las cookies, fuera de la memoria
    # Y no se guardan en el historial (solo el Referer).
    ventana._guardar_historial()
    guardado = historial.ARCHIVO.read_text(encoding="utf-8")
    assert pagina in guardado and "sesion=abc" not in guardado


def test_pedido_de_capturar_va_al_capturador(ventana, servidor, monkeypatch):
    from descargador.puente import EnlaceRecibido, Pedido
    from descargador.ui import hilo_capturador

    # Sin internet: la comprobación de cada enlace (que con YouTube preguntaría a la web)
    # se sustituye por una que contesta al momento.
    # De paso apuntamos con qué sesión se comprueba cada enlace.
    sesiones = {}

    def comprobar(enlace):
        sesiones[enlace.url] = (enlace.referer, enlace.cookies)
        return enlace
    monkeypatch.setattr(hilo_capturador, "comprobar", comprobar)

    urls = [f"{servidor.base}/doc.pdf", f"{servidor.base}/menu", "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            # Los enlaces de navegación de YouTube (inicio, suscripciones, un canal) no
            # son vídeos de esa página: se quedan fuera.
            "https://www.youtube.com/", "https://www.youtube.com/feed/subscriptions",
            "https://www.youtube.com/@uncanal"]
    pagina = f"{servidor.base}/pagina"
    ventana.al_recibir_pedido(Pedido("capturar", [
        EnlaceRecibido(u, referer=pagina, cookies="sesion=abc" if u.endswith(".pdf") else "")
        for u in urls], "Mi página"))
    assert ventana.pestanas.currentWidget() is ventana.capturador
    arbol = ventana.capturador.arbol
    esperar(lambda: arbol.topLevelItemCount() and arbol.topLevelItem(0).childCount())
    paquete = arbol.topLevelItem(0)
    assert paquete.text(0) == "Mi página"
    # La página del menú no es descargable: se queda fuera.
    nombres = sorted(paquete.child(i).text(0) for i in range(paquete.childCount()))
    assert len(nombres) == 2 and "doc.pdf" in nombres
    esperar(lambda: not ventana.capturador.hilos)   # que no quede ningún hilo trabajando
    # Cada enlace se comprobó con la sesión que mandó la extensión.
    assert sesiones[f"{servidor.base}/doc.pdf"] == (pagina, "sesion=abc")
    ventana.capturador.vaciar()


def test_opcion_de_la_extension_enciende_y_apaga(ventana, monkeypatch):
    from descargador.ui import opciones

    llamadas = []
    monkeypatch.setattr(ventana.puente, "encender", lambda: llamadas.append("encender"))
    monkeypatch.setattr(ventana.puente, "apagar", lambda: llamadas.append("apagar"))
    for marcar in (True, False):
        def aceptar(dialogo, marcar=marcar):
            dialogo.extension.setChecked(marcar)
            return opciones.DialogoOpciones.Accepted
        monkeypatch.setattr(opciones.DialogoOpciones, "exec", aceptar)
        ventana.abrir_opciones()
    assert llamadas == ["encender", "apagar"]
    assert QSettings().value(vp.AJUSTE_EXTENSION, type=bool) is False


# --------------------------------------------------------------------------------------
# Descomprimir al terminar
# --------------------------------------------------------------------------------------

@pytest.fixture
def web_de_archivos(tmp_path):
    """Un servidor web sencillo que sirve una carpeta (como cualquier web de descargas)."""
    import threading
    from functools import partial
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    carpeta = tmp_path / "web"
    carpeta.mkdir()
    manejador = partial(SimpleHTTPRequestHandler, directory=str(carpeta))
    manejador.func.log_message = lambda *a: None
    s = ThreadingHTTPServer(("127.0.0.1", 0), manejador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield carpeta, f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


@pytest.mark.skipif(__import__("descargador.motor.descomprimir", fromlist=["x"]).buscar_7z() is None,
                    reason="hace falta 7-Zip")
def test_descomprime_al_terminar_todas_las_partes(ventana, web_de_archivos):
    import random

    from test_descomprimir import comprimir

    carpeta_web, base = web_de_archivos
    video = random.Random(5).randbytes(250_000)
    comprimir(carpeta_web / "pelicula.7z", {"pelicula.mkv": video}, "-pclave", "-v100k")
    partes = sorted(p.name for p in carpeta_web.glob("pelicula.7z.*"))
    assert len(partes) == 3
    ajustes = QSettings()
    ajustes.setValue(vp.AJUSTE_CONTRASENAS, "otra\nclave")
    ajustes.setValue(vp.AJUSTE_DESC_BORRAR, True)
    formato = ventana.selector_formato.currentData()
    ventana.selector_simultaneas.setValue(1)     # de una en una: la primera termina sola
    for nombre in partes:
        ventana._encolar(nombre, f"{base}/{nombre}", ventana.carpeta, formato, directo=True)
    ids = sorted(ventana.descargas)[-3:]
    primera = ventana.descargas[ids[0]]
    esperar(lambda: primera.estado == "completada")
    QApplication.processEvents()
    assert primera.descompresion == "esperando"
    assert "esperando las demás partes" in estado(ventana, ids[0])
    esperar(lambda: all(ventana.descargas[i].descompresion == "hecho" for i in ids), segundos=30)
    assert (ventana.carpeta / "pelicula.mkv").read_bytes() == video
    assert not list(ventana.carpeta.glob("pelicula.7z.*"))          # partes borradas
    assert estado(ventana, ids[0]) == "Completado · descomprimido"
    assert primera.ruta == str(ventana.carpeta / "pelicula.mkv")    # "Abrir" abre el vídeo


@pytest.mark.skipif(__import__("descargador.motor.descomprimir", fromlist=["x"]).buscar_7z() is None,
                    reason="hace falta 7-Zip")
def test_descomprimir_a_mano_y_error(ventana, web_de_archivos):
    import zipfile

    carpeta_web, base = web_de_archivos
    with zipfile.ZipFile(carpeta_web / "docs.zip", "w") as z:
        z.writestr("a.txt", "uno")
        z.writestr("b.txt", "dos")
    (carpeta_web / "roto.zip").write_bytes(b"PK\x03\x04 no soy un zip" * 20)
    QSettings().setValue(vp.AJUSTE_DESCOMPRIMIR, False)            # automático desactivado
    id_ = descargar(ventana, f"{base}/docs.zip")
    esperar(lambda: ventana.descargas[id_].estado == "completada")
    QApplication.processEvents()
    assert ventana.descargas[id_].descompresion == ""             # no lo ha tocado
    ventana.tabla.selectRow(ventana._fila_de(id_))
    assert ventana.accion_descomprimir.isEnabled()
    ventana.accion_descomprimir.trigger()
    esperar(lambda: ventana.descargas[id_].descompresion == "hecho")
    assert (ventana.carpeta / "docs" / "b.txt").read_text() == "dos"

    QSettings().setValue(vp.AJUSTE_DESCOMPRIMIR, True)
    id_roto = descargar(ventana, f"{base}/roto.zip")
    esperar(lambda: ventana.descargas[id_roto].descompresion == "error")
    assert estado(ventana, id_roto) == "Completado · error al descomprimir"
    item = ventana.tabla.item(ventana._fila_de(id_roto), vp.COL_ESTADO)
    assert item.toolTip()                                          # el motivo, al pasar el ratón


@pytest.mark.skipif(__import__("descargador.motor.descomprimir", fromlist=["x"]).buscar_7z() is None,
                    reason="hace falta 7-Zip")
def test_pide_la_contrasena_y_la_guarda(ventana, web_de_archivos, monkeypatch):
    from descargador.ui import contrasena as dlg
    from test_descomprimir import comprimir

    carpeta_web, base = web_de_archivos
    comprimir(carpeta_web / "secreto.7z", {"dentro.txt": b"hola"}, "-psuperclave", "-mhe=on")
    QSettings().setValue(vp.AJUSTE_CONTRASENAS, "otra")
    respuestas = ["mala", "superclave"]          # primero se equivoca; luego acierta
    pedidas = []

    def contestar(dialogo):
        pedidas.append("incorrecta" if "no es correcta" in dialogo.findChild(
            __import__("PySide6.QtWidgets", fromlist=["QLabel"]).QLabel).text() else "primera")
        dialogo.campo.setText(respuestas.pop(0))
        return dlg.DialogoContrasena.Accepted
    monkeypatch.setattr(dlg.DialogoContrasena, "exec", contestar)
    ventana.show()                                   # mirando la ventana: la pide en seguida
    id_ = descargar(ventana, f"{base}/secreto.7z")
    esperar(lambda: ventana.descargas[id_].descompresion == "hecho", segundos=30)
    assert pedidas == ["primera", "incorrecta"]
    assert (ventana.carpeta / "dentro.txt").read_bytes() == b"hola"
    # La buena se guarda en la lista (la mala, no).
    assert QSettings().value(vp.AJUSTE_CONTRASENAS, type=str).splitlines() == ["otra", "superclave"]


def test_calidad_de_cada_video_antes_de_iniciar(ventana):
    from descargador.motor.descarga import buscar_formato
    formato = buscar_formato("720p")
    for n in (1, 2):
        ventana._encolar(f"vídeo {n}", f"https://www.youtube.com/watch?v=video{n}xxxxx",
                         ventana.carpeta, formato, es_video=True, empezar=False)
    uno, dos = sorted(ventana.descargas)[-2:]
    assert not ventana.hilos and not ventana.cola           # ninguna ha empezado
    assert estado(ventana, uno) == "Sin empezar"
    # Al primero, 1080p; al segundo, solo audio.
    for id_, clave in ((uno, "1080p"), (dos, "mp3")):
        ventana.tabla.clearSelection()
        ventana.tabla.selectRow(ventana._fila_de(id_))
        assert ventana.accion_calidad.isEnabled()
        accion = next(a for a in ventana.accion_calidad.menu().actions()
                      if a.text() == buscar_formato(clave).nombre)
        accion.trigger()
    assert ventana.descargas[uno].formato == "1080p" and ventana.descargas[dos].formato == "mp3"
    assert ventana.tabla.item(ventana._fila_de(dos), vp.COL_FORMATO).text() == "Solo audio (MP3)"
    assert ventana.accion_iniciar.isEnabled() and not ventana.hilos  # siguen esperando «Iniciar»


def test_categorias_sin_hueco_y_abrir_en_el_navegador(ventana, monkeypatch):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QTreeWidgetItem

    # Categorías: todas seguidas (sin la fila vacía de separación) y todas con icono.
    lista = ventana.lista_categorias
    claves = [lista.item(i).data(Qt.UserRole) for i in range(lista.count())]
    assert None not in claves and len(claves) == 10
    assert all(not lista.item(i).icon().isNull() for i in range(lista.count()))

    abiertas = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: abiertas.append(QUrl(url).toString()))
    # En el capturador, también desde un paquete que dio "Error" (p. ej. Cloudflare).
    panel = ventana.capturador
    pagina = "https://www.mediafire.com/file/abc/archivo.rar"
    provisional = QTreeWidgetItem(["…"])
    provisional.setData(0, panel_rol_urls(), [pagina])
    panel.arbol.addTopLevelItem(provisional)
    panel._al_fallar(provisional, "Cloudflare")
    provisional.setSelected(True)
    panel._abrir_en_el_navegador()
    assert abiertas == [pagina]


def panel_rol_urls():
    from descargador.ui.capturador import ROL_URLS
    return ROL_URLS


@pytest.mark.skipif(__import__("descargador.motor.descomprimir", fromlist=["x"]).buscar_7z() is None,
                    reason="hace falta 7-Zip")
def test_descomprime_de_uno_en_uno_y_avisa_si_no_puede_borrar(ventana, web_de_archivos, monkeypatch):
    import zipfile

    from descargador.motor import descomprimir as dc
    carpeta_web, base = web_de_archivos
    for nombre in ("uno.zip", "dos.zip"):
        with zipfile.ZipFile(carpeta_web / nombre, "w") as z:
            z.writestr(f"{nombre}.txt", "hola")
            z.writestr("otro.txt", "x")
    QSettings().setValue(vp.AJUSTE_DESCOMPRIMIR, False)        # las lanzamos nosotros
    ids = [descargar(ventana, f"{base}/{n}") for n in ("uno.zip", "dos.zip")]
    esperar(lambda: all(ventana.descargas[i].estado == "completada" for i in ids))
    QSettings().setValue(vp.AJUSTE_DESC_A_LA_VEZ, 1)
    QSettings().setValue(vp.AJUSTE_DESC_BORRAR, True)
    # El comprimido "dos.zip" no se deja borrar (como si estuviera abierto en otro programa).
    original = dc._borrar
    monkeypatch.setattr(dc, "_borrar", lambda ruta, *a, **k: "está abierto en otro programa"
                        if ruta.name == "dos.zip" else original(ruta, *a, **k))
    for i in ids:
        ventana._descomprimir_si_toca(i, a_mano=True)
    # De uno en uno: el segundo espera su turno.
    assert ventana.descargas[ids[1]].descompresion == "en_espera"
    assert "esperando para descomprimir" in estado(ventana, ids[1])
    esperar(lambda: all(ventana.descargas[i].descompresion == "hecho" for i in ids))
    dos = ventana.descargas[ids[1]]
    assert "No se pudo borrar dos.zip" in dos.aviso and "⚠" in estado(ventana, ids[1])
    assert "No se pudo borrar" in ventana.tabla.item(ventana._fila_de(ids[1]), vp.COL_ESTADO).toolTip()
    assert "⚠" not in estado(ventana, ids[0])                  # uno.zip sí se borró


def test_avisa_si_la_actualizacion_fallo(ventana, monkeypatch):
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: avisos.append(a[2]))
    ventana.informar_actualizacion("ok")
    assert "Actualizado a la versión" in ventana.statusBar().currentMessage()
    ventana.informar_actualizacion("error 5")
    esperar(lambda: avisos)
    assert "código 5" in avisos[0] and "registro" in avisos[0]


def test_canal_en_el_capturador_y_lista_sin_preguntar(ventana, monkeypatch):
    from PySide6.QtWidgets import QTreeWidgetItem
    from descargador.motor.capturador import TIPO_LISTA, Captura, Enlace

    videos = [Enlace(f"https://www.youtube.com/watch?v=v{n:010d}", f"Vídeo {n}", "Vídeo web",
                     "youtube.com", carpeta_relativa="Vídeos") for n in (1, 2)]
    lista = Enlace("https://www.youtube.com/playlist?list=PLuno", "Recetas", TIPO_LISTA,
                   "youtube.com", disponible=True)
    captura = Captura("Mi Canal", [*videos, lista], es_lista=True,
                      grupos=[("Mi Canal · Vídeos (2)", [0, 1]), ("Mi Canal · Listas (1)", [2])])
    panel = ventana.capturador
    provisional = QTreeWidgetItem(["…"])
    panel.arbol.addTopLevelItem(provisional)

    class HiloFalso:          # lo que el panel espera de un hilo de análisis
        def detener(self):
            pass
    panel._al_capturar(HiloFalso(), captura, provisional)
    assert [panel.arbol.topLevelItem(i).text(0) for i in range(panel.arbol.topLevelItemCount())] == \
        ["Mi Canal · Vídeos (2)", "Mi Canal · Listas (1)"]

    leidas = []
    monkeypatch.setattr(ventana, "_leer_lista", lambda url, carpeta, formato, preguntar=True, empezar=True:
                        leidas.append((url, carpeta, preguntar, empezar)))
    antes = set(ventana.descargas)
    panel.anadir_marcados()
    nuevas = [ventana.descargas[i] for i in set(ventana.descargas) - antes]
    assert sorted(d.nombre for d in nuevas) == ["Vídeo 1", "Vídeo 2"]
    assert all(Path(d.carpeta) == ventana.carpeta / "Mi Canal" / "Vídeos" for d in nuevas)
    # La lista no se añade como un vídeo: se lee (sin preguntar) hacia "Mi Canal".
    assert leidas == [(lista.url, ventana.carpeta / "Mi Canal", False, False)]


def test_yt_dlp_nuevo_y_reiniciar(ventana, monkeypatch):
    from PySide6.QtCore import QProcess

    ventana.al_actualizar_yt_dlp("2099.1.1")
    assert ventana.boton_reiniciar.isVisible() or not ventana.isVisible()
    assert "2099.1.1" in ventana.boton_reiniciar.text()
    assert "2099.1.1" in ventana.etiqueta_version.text()
    lanzados, salidas = [], []
    monkeypatch.setattr(QProcess, "startDetached", staticmethod(lambda prog, args: lanzados.append(args) or True))
    monkeypatch.setattr(ventana, "salir", lambda: salidas.append(1))
    ventana.reiniciar()
    (argumentos,) = lanzados
    assert "--esperar" in argumentos and str(__import__("os").getpid()) in argumentos
    assert salidas == [1]


def test_importar_y_quitar_cookies_en_opciones(ventana, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from descargador.motor import cookies
    from descargador.ui import opciones

    monkeypatch.setattr(cookies, "ARCHIVO_COOKIES", tmp_path / "cookies.txt")
    exportado = tmp_path / "youtube.json"
    exportado.write_text('[{"domain": ".youtube.com", "name": "SID", "value": "x", '
                         '"expirationDate": 2000000000}]', encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(exportado), ""))
    avisos = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: avisos.append(a[2]))

    def probar(dialogo):
        assert not dialogo.quitar_cookies.isEnabled()
        dialogo._importar_cookies()
        assert cookies.cuantas() == 1 and "1" in dialogo.estado_cookies.text()
        assert dialogo.quitar_cookies.isEnabled() and avisos
        dialogo._quitar_cookies()
        assert not cookies.hay_cookies() and not dialogo.quitar_cookies.isEnabled()
        return opciones.DialogoOpciones.Rejected
    monkeypatch.setattr(opciones.DialogoOpciones, "exec", probar)
    ventana.abrir_opciones()
    assert avisos[0].startswith("Importadas 1 cookies")   # y el diálogo de verdad se abrió
