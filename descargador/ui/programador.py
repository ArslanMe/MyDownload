"""Diálogos del programador: la programación y la cuenta atrás antes de apagar/suspender."""
from PySide6.QtCore import QTime, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTimeEdit,
    QVBoxLayout,
)

from descargador.programador import ACCIONES, DIAS, Programa
from descargador.idioma import tr


def _combo_acciones(actual: str) -> QComboBox:
    combo = QComboBox()
    for clave, texto in ACCIONES.items():
        combo.addItem(tr(texto), clave)
    combo.setCurrentIndex(list(ACCIONES).index(actual if actual in ACCIONES else "nada"))
    return combo


class DialogoProgramador(QDialog):
    def __init__(self, programa: Programa, al_terminar_ahora: str, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Programador"))

        # --- Programación diaria ---
        self.activo = QCheckBox(tr("Activar la programación"))
        self.activo.setChecked(programa.activo)
        # QTimeEdit: un campo para horas, con flechas y la rueda del ratón.
        self.inicio = QTimeEdit(QTime.fromString(programa.inicio, "HH:mm"))
        self.inicio.setDisplayFormat("HH:mm")
        self.dias = []
        fila_dias = QHBoxLayout()
        for numero, nombre in enumerate(DIAS):
            casilla = QCheckBox(tr(nombre)[:2])        # "Lu", "Ma", "Mi"... ("Mo", "Tu"...)
            casilla.setToolTip(tr(nombre))
            casilla.setChecked(numero in programa.dias)
            self.dias.append(casilla)
            fila_dias.addWidget(casilla)
        self.parar = QCheckBox(tr("Detener a las"))
        self.parar.setChecked(programa.parar)
        self.fin = QTimeEdit(QTime.fromString(programa.fin, "HH:mm"))
        self.fin.setDisplayFormat("HH:mm")
        self.fin.setEnabled(programa.parar)
        self.parar.toggled.connect(self.fin.setEnabled)
        self.incluir = QCheckBox(tr("Al empezar, reintentar también las detenidas y las que dieron error"))
        self.incluir.setChecked(programa.incluir_detenidas)
        self.al_terminar_programa = _combo_acciones(programa.al_terminar)

        grupo = QGroupBox(tr("Programar las descargas"))
        formulario = QFormLayout(grupo)
        formulario.addRow(self.activo)
        formulario.addRow(tr("Empezar a las:"), self.inicio)
        formulario.addRow(tr("Los días:"), fila_dias)
        fila_fin = QHBoxLayout()
        fila_fin.addWidget(self.parar)
        fila_fin.addWidget(self.fin)
        fila_fin.addStretch()
        formulario.addRow(fila_fin)
        formulario.addRow(self.incluir)
        formulario.addRow(tr("Al terminar:"), self.al_terminar_programa)
        nota = QLabel(tr("Mientras tanto, la cola queda en pausa: lo que añadas espera a esa hora. "
                      "El Descargador tiene que estar abierto (puede estar en la bandeja); "
                      "no despierta al equipo si está suspendido."))
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Solo esta vez ---
        self.al_terminar_ahora = _combo_acciones(al_terminar_ahora)
        grupo_ahora = QGroupBox(tr("Al terminar las descargas actuales (solo esta vez)"))
        formulario = QFormLayout(grupo_ahora)
        formulario.addRow(tr("Entonces:"), self.al_terminar_ahora)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(grupo)
        disposicion.addWidget(grupo_ahora)
        disposicion.addWidget(botones)
        self.setMinimumWidth(480)

    def resultado(self) -> tuple[Programa, str]:
        programa = Programa(
            activo=self.activo.isChecked(),
            inicio=self.inicio.time().toString("HH:mm"),
            dias=[i for i, c in enumerate(self.dias) if c.isChecked()],
            parar=self.parar.isChecked(),
            fin=self.fin.time().toString("HH:mm"),
            incluir_detenidas=self.incluir.isChecked(),
            al_terminar=self.al_terminar_programa.currentData(),
        )
        return programa, self.al_terminar_ahora.currentData()


class DialogoCuentaAtras(QDialog):
    """"El equipo se apagará en 60 s" con "Hacerlo ya" y "Cancelar". Si nadie toca nada,
    al llegar a 0 se acepta solo. Así, si hay alguien delante, siempre puede evitarlo."""

    def __init__(self, accion: str, segundos: int = 60, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Descargas terminadas"))
        self.texto_accion = tr(ACCIONES[accion])
        self.quedan = segundos

        self.mensaje = QLabel()
        self.barra = QProgressBar()
        self.barra.setRange(0, segundos)
        self.barra.setTextVisible(False)
        ya = QPushButton(tr("Hacerlo ya"))
        cancelar = QPushButton(tr("Cancelar"))
        cancelar.setDefault(True)          # Enter cancela: lo más seguro
        ya.clicked.connect(self.accept)
        cancelar.clicked.connect(self.reject)

        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(ya)
        botones.addWidget(cancelar)
        disposicion = QVBoxLayout(self)
        disposicion.addWidget(self.mensaje)
        disposicion.addWidget(self.barra)
        disposicion.addLayout(botones)

        self.reloj = QTimer(self)
        self.reloj.timeout.connect(self._tic)
        self.reloj.start(1000)
        self._pintar()

    def _tic(self) -> None:
        self.quedan -= 1
        if self.quedan <= 0:
            self.reloj.stop()
            self.accept()
        else:
            self._pintar()

    def _pintar(self) -> None:
        self.mensaje.setText(tr('Todas las descargas han terminado.\n{texto_accion} en {quedan} s.', texto_accion=self.texto_accion, quedan=self.quedan))
        self.barra.setValue(self.quedan)
