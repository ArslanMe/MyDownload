"""Diálogo "Opciones": reintentos automáticos y limitador de velocidad.

Un QDialog es una ventana secundaria. exec() la muestra y ESPERA a que el usuario pulse
Aceptar o Cancelar; devuelve QDialog.Accepted o QDialog.Rejected. Este diálogo no
guarda nada por sí mismo: solo muestra unos valores y devuelve los que el usuario
elija. Quien lo abre (la ventana principal) decide qué hacer con ellos.
"""
from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
)


@dataclass
class ValoresOpciones:
    reintentos: int          # reintentos automáticos por descarga (0 = ninguno)
    espera: int              # segundos antes de cada reintento
    limitar: bool            # limitador de velocidad activado
    limite_kb: int           # KB/s para TODAS las descargas juntas


class DialogoOpciones(QDialog):
    def __init__(self, valores: ValoresOpciones, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle("Opciones")

        # --- Reintentos ---
        self.reintentos = QSpinBox()
        self.reintentos.setRange(0, 10)
        self.reintentos.setValue(valores.reintentos)
        # setSpecialValueText: lo que se muestra en lugar del valor mínimo (aquí, 0).
        self.reintentos.setSpecialValueText("Desactivados")
        self.espera = QSpinBox()
        self.espera.setRange(5, 3600)
        self.espera.setSuffix(" s")
        self.espera.setValue(valores.espera)

        grupo_reintentos = QGroupBox("Reintentos automáticos")
        # QFormLayout: el diseño típico de formulario, "etiqueta: control" por filas.
        formulario = QFormLayout(grupo_reintentos)
        formulario.addRow("Reintentos por descarga:", self.reintentos)
        formulario.addRow("Esperar antes de reintentar:", self.espera)
        nota = QLabel("Si una descarga falla por un corte o un error del servidor, se vuelve a "
                      "intentar sola, siguiendo por donde iba. Los errores que no se arreglan "
                      "solos (enlace inexistente, vídeo privado…) no se reintentan.")
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Limitador ---
        self.limitar = QCheckBox("Limitar la velocidad de todas las descargas juntas")
        self.limitar.setChecked(valores.limitar)
        self.limite = QSpinBox()
        self.limite.setRange(16, 1_000_000)   # _ separa miles: 1_000_000 = 1000000
        self.limite.setSingleStep(128)
        self.limite.setSuffix(" KB/s")
        self.limite.setValue(valores.limite_kb)
        self.limite.setEnabled(valores.limitar)
        # Al marcar o desmarcar la casilla, se activa o desactiva el campo de velocidad.
        self.limitar.toggled.connect(self.limite.setEnabled)

        grupo_limite = QGroupBox("Limitador de velocidad")
        formulario = QFormLayout(grupo_limite)
        formulario.addRow(self.limitar)
        formulario.addRow("Velocidad máxima:", self.limite)
        nota = QLabel("Útil para seguir navegando o en videollamadas mientras descargas. "
                      "Un buen punto de partida: dos tercios de la velocidad de tu conexión "
                      "(1 MB/s ≈ 1024 KB/s).")
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # Botones estándar Aceptar/Cancelar (con los textos del idioma del sistema).
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)   # accept() cierra devolviendo Accepted
        botones.rejected.connect(self.reject)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(grupo_reintentos)
        disposicion.addWidget(grupo_limite)
        disposicion.addWidget(botones)
        self.setMinimumWidth(460)

    def valores(self) -> ValoresOpciones:
        return ValoresOpciones(self.reintentos.value(), self.espera.value(),
                               self.limitar.isChecked(), self.limite.value())
