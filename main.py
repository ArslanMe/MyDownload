"""Punto de entrada: `python main.py`."""
import sys

from PySide6.QtWidgets import QApplication

from descargador.ui.ventana_principal import VentanaPrincipal


def main() -> int:
    app = QApplication(sys.argv)   # 1. Toda app Qt necesita exactamente un QApplication
    ventana = VentanaPrincipal()   # 2. Creamos la ventana…
    ventana.show()                 # 3. …la mostramos (nace oculta)…
    return app.exec()              # 4. …y entramos en el "bucle de eventos" hasta que se cierre


if __name__ == "__main__":
    sys.exit(main())
