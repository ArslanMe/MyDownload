"""Punto de entrada: `python main.py`."""
import sys

from PySide6.QtWidgets import QApplication

from descargador.motor import actualizador


def main() -> int:
    # 0. ANTES de que nada importe yt_dlp: si descargamos una versión más nueva en una
    #    sesión anterior, la ponemos en sys.path para que sea la que se use.
    version_yt_dlp = actualizador.activar()

    # Importamos la ventana AQUÍ y no arriba del archivo a propósito: la ventana importa
    # el motor, y el motor importa yt_dlp. Si estuviera arriba, yt_dlp se cargaría
    # antes del paso 0 y la actualización no tendría efecto.
    from descargador.ui.ventana_principal import VentanaPrincipal

    app = QApplication(sys.argv)                   # 1. Exactamente un QApplication
    # Nombre del programa: QSettings lo usa para saber DÓNDE guardar las preferencias.
    app.setOrganizationName("Descargador")
    app.setApplicationName("Descargador")
    ventana = VentanaPrincipal(version_yt_dlp)     # 2. Creamos la ventana…
    ventana.show()                                 # 3. …la mostramos…
    return app.exec()                              # 4. …y entramos en el bucle de eventos


if __name__ == "__main__":
    sys.exit(main())
