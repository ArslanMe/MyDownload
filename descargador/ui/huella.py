"""Diálogo "Comprobar suma…": calcula la huella de un archivo y la compara con la publicada.

    ┌ Comprobar suma · instalador.exe ───────────────────────────────┐
    │ Algoritmo: [SHA-256 ▾]                                          │
    │ Calculada: 9f86d081884c7d659a2feaa0c55ad015...   [Copiar]       │
    │ Pega aquí la suma que publica la web:                           │
    │ [9f86d081884c7d659a2feaa0c55ad015...                       ]    │
    │ ✓ Coincide: el archivo es exactamente el publicado.             │
    └─────────────────────────────────────────────────────────────────┘
"""
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QColor, QFontDatabase, QPalette
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from descargador.motor import huellas
from descargador.ui import tema
from descargador.idioma import tr


class HiloHuella(QThread):
    progreso = Signal(int, int)
    listo = Signal(str, str)          # algoritmo, huella
    fallido = Signal(str)

    def __init__(self, ruta: Path, algoritmo: str) -> None:
        super().__init__()
        self.ruta, self.algoritmo = ruta, algoritmo
        self._cancelar = False

    def cancelar(self) -> None:
        self._cancelar = True

    def run(self) -> None:
        try:
            resultado = huellas.calcular(self.ruta, self.algoritmo,
                                         lambda l, t: self.progreso.emit(l, t),
                                         lambda: self._cancelar)
        except InterruptedError:
            return
        except OSError as error:
            self.fallido.emit(str(error))
        else:
            self.listo.emit(self.algoritmo, resultado)


class DialogoHuella(QDialog):
    def __init__(self, ruta: Path, esperada: str = "", padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr('Comprobar suma · {nombre}', nombre=ruta.name))
        self.ruta = ruta
        self.hilo: HiloHuella | None = None
        self.calculadas: dict[str, str] = {}    # algoritmo -> huella (no recalcular)

        self.algoritmo = QComboBox()
        for clave, texto in huellas.ALGORITMOS.items():
            self.algoritmo.addItem(texto, clave)
        self.calculada = QLineEdit()
        self.calculada.setReadOnly(True)
        # Letra de ancho fijo (como en un terminal): las huellas se comparan mejor a ojo.
        monoespaciada = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.calculada.setFont(monoespaciada)
        copiar = QPushButton(tr("Copiar"))
        copiar.clicked.connect(lambda: QApplication.clipboard().setText(self.calculada.text()))
        self.barra = QProgressBar()
        self.esperada = QLineEdit(esperada)
        self.esperada.setFont(monoespaciada)
        self.esperada.setPlaceholderText(tr("Pega aquí la suma que publica la web (MD5, SHA-1, SHA-256 o SHA-512)"))
        self.esperada.setClearButtonEnabled(True)
        self.resultado = QLabel()
        self.resultado.setWordWrap(True)

        fila = QHBoxLayout()
        fila.addWidget(self.calculada)
        fila.addWidget(copiar)
        formulario = QFormLayout()
        formulario.addRow(tr("Archivo:"), QLabel(str(ruta)))
        formulario.addRow(tr("Algoritmo:"), self.algoritmo)
        formulario.addRow(tr("Calculada:"), fila)
        formulario.addRow("", self.barra)
        formulario.addRow(tr("Publicada:"), self.esperada)
        cerrar = QPushButton(tr("Cerrar"))
        cerrar.clicked.connect(self.reject)
        disposicion = QVBoxLayout(self)
        disposicion.addLayout(formulario)
        disposicion.addWidget(self.resultado)
        disposicion.addWidget(cerrar, 0)
        self.setMinimumWidth(640)

        self.algoritmo.currentIndexChanged.connect(self._calcular)
        self.esperada.textChanged.connect(self._al_pegar)
        self._al_pegar(esperada)        # si ya traíamos una suma, elegimos su algoritmo
        self._calcular()

    def _al_pegar(self, texto: str) -> None:
        """Al pegar una suma, elegimos el algoritmo que le corresponde por su longitud."""
        algoritmo = huellas.algoritmo_por_longitud(huellas.limpiar(texto))
        if algoritmo and algoritmo != self.algoritmo.currentData():
            self.algoritmo.setCurrentIndex(list(huellas.ALGORITMOS).index(algoritmo))
        else:
            self._comparar()

    def _calcular(self) -> None:
        algoritmo = self.algoritmo.currentData()
        if algoritmo in self.calculadas:
            self.calculada.setText(self.calculadas[algoritmo])
            self._comparar()
            return
        if self.hilo is not None:
            self.hilo.cancelar()
            self.hilo.wait()
        self.calculada.setText(tr("Calculando…"))
        self.barra.setVisible(True)
        self.hilo = HiloHuella(self.ruta, algoritmo)
        self.hilo.progreso.connect(lambda l, t: self.barra.setValue(int(l * 100 / t) if t else 100))
        self.hilo.listo.connect(self._al_calcular)
        self.hilo.fallido.connect(lambda e: self.calculada.setText(tr('Error: {error}', error=e)))
        self.hilo.start()

    def _al_calcular(self, algoritmo: str, resultado: str) -> None:
        self.calculadas[algoritmo] = resultado
        if algoritmo == self.algoritmo.currentData():
            self.calculada.setText(resultado)
            self.barra.setVisible(False)
            self._comparar()

    def _comparar(self) -> None:
        esperada = huellas.limpiar(self.esperada.text())
        calculada = self.calculadas.get(self.algoritmo.currentData())
        if not esperada or calculada is None:
            self.resultado.setText("")
            return
        verde, rojo = ("#81c784", "#ef9a9a") if tema.es_oscuro() else ("#2e7d32", "#c62828")
        if esperada == calculada:
            texto, color = tr("✓ Coincide: el archivo es exactamente el publicado."), verde
        else:
            texto, color = tr("✗ NO coincide: el archivo está dañado o no es el que se publicó. "
                              "No lo abras; vuelve a descargarlo de la web oficial."), rojo
        paleta = self.resultado.palette()
        paleta.setColor(QPalette.WindowText, QColor(color))
        self.resultado.setPalette(paleta)
        self.resultado.setText(texto)

    def reject(self) -> None:
        if self.hilo is not None and self.hilo.isRunning():
            self.hilo.cancelar()
            self.hilo.wait()
        super().reject()
