"""Diálogo "Este archivo lleva contraseña": la pide, y si funciona, se puede guardar.

    ┌ Hace falta una contraseña ─────────────────────────────┐
    │ «peli.part1.rar» lleva contraseña y ninguna de tu lista │
    │ sirve. Escríbela para descomprimirlo:                   │
    │ [••••••••••••            ] [👁]                          │
    │ ☑ Guardarla en mi lista de contraseñas                  │
    │                              [Aceptar] [Cancelar]       │
    └─────────────────────────────────────────────────────────┘
"""
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QToolButton,
    QVBoxLayout,
)

from descargador.idioma import tr


class DialogoContrasena(QDialog):
    def __init__(self, nombre: str, incorrecta: bool = False, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Hace falta una contraseña"))
        if incorrecta:
            texto = tr("La contraseña no es correcta. Vuelve a escribirla para descomprimir «{nombre}»:",
                       nombre=nombre)
        else:
            texto = tr("«{nombre}» lleva contraseña y ninguna de tu lista sirve. Escríbela para "
                       "descomprimirlo:", nombre=nombre)
        explicacion = QLabel(texto)
        explicacion.setWordWrap(True)

        self.campo = QLineEdit()
        # Password: se ven puntos en vez de letras (por si alguien mira la pantalla).
        self.campo.setEchoMode(QLineEdit.Password)
        ver = QToolButton()
        ver.setText("👁")
        ver.setCheckable(True)
        ver.setToolTip(tr("Mostrar la contraseña"))
        ver.toggled.connect(lambda visible: self.campo.setEchoMode(
            QLineEdit.Normal if visible else QLineEdit.Password))
        self.guardar = QCheckBox(tr("Guardarla en mi lista de contraseñas (si es correcta)"))
        self.guardar.setChecked(True)

        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)
        aceptar = botones.button(QDialogButtonBox.Ok)
        aceptar.setEnabled(False)          # sin contraseña escrita no hay nada que probar
        self.campo.textChanged.connect(lambda t: aceptar.setEnabled(bool(t)))

        fila = QHBoxLayout()
        fila.addWidget(self.campo)
        fila.addWidget(ver)
        disposicion = QVBoxLayout(self)
        disposicion.addWidget(explicacion)
        disposicion.addLayout(fila)
        disposicion.addWidget(self.guardar)
        disposicion.addWidget(botones)
        self.setMinimumWidth(420)

    def contrasena(self) -> str:
        return self.campo.text()
