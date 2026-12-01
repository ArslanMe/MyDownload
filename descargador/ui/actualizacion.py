"""Interfaz de la actualización del programa: buscar, avisar, descargar y aplicar.

Como siempre, lo que tarda (preguntar a GitHub, bajar 230 MB) va en hilos; el diálogo
solo muestra y pregunta.
"""
from PySide6.QtCore import QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from descargador import __version__, actualizacion_programa, instalacion
from descargador.actualizacion_programa import VersionNueva
from descargador.motor.capturador import formatear_tamano
from descargador.idioma import tr


class HiloBuscarVersion(QThread):
    encontrada = Signal(object)     # VersionNueva
    al_dia = Signal()
    fallido = Signal(str)

    def run(self) -> None:
        try:
            nueva = actualizacion_programa.buscar_version_nueva(
                instalado=instalacion.es_instalado())
        except Exception as error:  # noqa: BLE001 - sin internet no debe romper nada
            self.fallido.emit(str(error))
        else:
            if nueva is not None:
                self.encontrada.emit(nueva)
            else:
                self.al_dia.emit()


class HiloDescargarVersion(QThread):
    progreso = Signal(int, int)     # bajado, total
    preparada = Signal(str)         # el instalador nuevo, o la carpeta con el .zip descomprimido
    fallido = Signal(str)

    def __init__(self, nueva: VersionNueva) -> None:
        super().__init__()
        self.nueva = nueva
        self._cancelar = False

    def cancelar(self) -> None:
        self._cancelar = True

    def run(self) -> None:
        try:
            bajado = actualizacion_programa.descargar(
                self.nueva, lambda b, t: self.progreso.emit(b, t), lambda: self._cancelar)
            # El instalador se usa tal cual; el .zip del portable hay que descomprimirlo.
            listo = bajado if self.nueva.es_instalador else actualizacion_programa.preparar(bajado)
        except Exception as error:  # noqa: BLE001 - se muestra al usuario
            self.fallido.emit(str(error))
        else:
            self.preparada.emit(str(listo))


class DialogoVersionNueva(QDialog):
    """ "Hay una versión nueva" con las notas de la Release y el botón para actualizar.

    Al pulsar "Actualizar ahora" baja la versión aquí mismo (con su barra) y, cuando está
    lista, emite `lista` con la carpeta: la ventana principal hace el resto (cerrar y
    reemplazar), porque es la que sabe si hay descargas en marcha."""

    lista = Signal(str)

    def __init__(self, nueva: VersionNueva, se_puede_actualizar: bool, padre=None) -> None:
        super().__init__(padre)
        self.nueva = nueva
        self.hilo: HiloDescargarVersion | None = None
        self.setWindowTitle(tr("Versión nueva del Descargador"))

        titulo = QLabel(tr('<b>Hay una versión nueva: {version}</b> (tienes la {actual})', version=nueva.version, actual=__version__))
        notas = QTextBrowser()
        # Las notas de una Release están en Markdown (**negrita**, listas con -...):
        # QTextBrowser sabe mostrarlo con formato.
        notas.setMarkdown(nueva.notas or tr("_Sin notas._"))
        notas.setOpenExternalLinks(True)
        self.barra = QProgressBar()
        self.barra.setVisible(False)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        if not se_puede_actualizar:
            self.aviso.setText(tr("Estás usando el programa desde el código fuente: actualízalo con "
                               "«git pull». (La actualización automática es para el .exe.)"))

        self.boton_actualizar = QPushButton(tr('Actualizar ahora ({tamano})', tamano=formatear_tamano(nueva.tamano)))
        self.boton_actualizar.setEnabled(se_puede_actualizar)
        self.boton_actualizar.setDefault(True)
        self.boton_actualizar.clicked.connect(self._actualizar)
        en_github = QPushButton(tr("Ver en GitHub"))
        en_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(nueva.url_pagina)))
        self.boton_cerrar = QPushButton(tr("Más tarde"))
        self.boton_cerrar.clicked.connect(self.reject)

        botones = QHBoxLayout()
        botones.addWidget(en_github)
        botones.addStretch()
        botones.addWidget(self.boton_actualizar)
        botones.addWidget(self.boton_cerrar)
        disposicion = QVBoxLayout(self)
        disposicion.addWidget(titulo)
        disposicion.addWidget(QLabel(tr("Novedades:")))
        disposicion.addWidget(notas)
        disposicion.addWidget(self.barra)
        disposicion.addWidget(self.aviso)
        disposicion.addLayout(botones)
        self.resize(560, 420)

    def _actualizar(self) -> None:
        self.boton_actualizar.setEnabled(False)
        self.boton_cerrar.setText(tr("Cancelar"))
        self.barra.setVisible(True)
        self.aviso.setText(tr("Descargando la versión nueva…"))
        self.hilo = HiloDescargarVersion(self.nueva)
        self.hilo.progreso.connect(self._al_progresar)
        self.hilo.preparada.connect(self._al_preparar)
        self.hilo.fallido.connect(self._al_fallar)
        self.hilo.start()

    def _al_progresar(self, bajado: int, total: int) -> None:
        self.barra.setRange(0, 100)
        self.barra.setValue(int(bajado * 100 / total) if total else 0)
        self.aviso.setText(tr('Descargando la versión nueva… {tamano} de '
                              '{total}',
                              tamano=formatear_tamano(bajado),
                              total=formatear_tamano(total)))

    def _al_preparar(self, carpeta: str) -> None:
        self.aviso.setText(tr("Lista. El Descargador se cerrará, se actualizará y se volverá a abrir."))
        self.lista.emit(carpeta)

    def _al_fallar(self, mensaje: str) -> None:
        self.barra.setVisible(False)
        self.aviso.setText(tr('No se pudo actualizar: {mensaje}', mensaje=mensaje))
        self.boton_actualizar.setEnabled(True)
        self.boton_cerrar.setText(tr("Más tarde"))

    def reject(self) -> None:
        """Cerrar o "Cancelar" mientras se descarga: paramos la descarga."""
        if self.hilo is not None and self.hilo.isRunning():
            self.hilo.cancelar()
            self.hilo.wait(5000)
        super().reject()
