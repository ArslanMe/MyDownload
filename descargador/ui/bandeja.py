"""Icono en la bandeja del sistema (el área de notificación, junto al reloj de Windows).

Con él, cerrar la ventana no cierra el programa: se esconde aquí y las descargas
siguen. Desde su menú se vuelve a la ventana o se sale de verdad. También muestra
avisos ("Descarga completada") como notificaciones de Windows.

QSystemTrayIcon es la clase de Qt para esto. En algunos sistemas no hay bandeja (o en
las pruebas, que van sin pantalla): QSystemTrayIcon.isSystemTrayAvailable() lo dice, y
entonces el programa se comporta como antes (cerrar = salir).
"""
from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon
from descargador.idioma import tr


class Bandeja(QSystemTrayIcon):
    mostrar_ventana = Signal()
    salir = Signal()

    def __init__(self, icono: QIcon, acciones_extra: list[QAction], padre=None) -> None:
        super().__init__(icono, padre)

        menu = QMenu()
        abrir = menu.addAction(tr("Abrir Descargador"))
        abrir.triggered.connect(self.mostrar_ventana)
        menu.addSeparator()
        for accion in acciones_extra:       # p. ej. "Limitar velocidad": la misma QAction
            menu.addAction(accion)           # que en la barra, así van siempre a la par
        menu.addSeparator()
        menu.addAction(tr("Salir")).triggered.connect(self.salir)
        # Guardamos el menú en el objeto: si solo fuera una variable local, Python lo
        # borraría al terminar __init__ y el menú desaparecería.
        self.menu = menu
        self.setContextMenu(menu)

        self.activated.connect(self._al_activar)
        self.setToolTip(tr("Descargador"))

    def _al_activar(self, motivo: QSystemTrayIcon.ActivationReason) -> None:
        # Trigger = clic izquierdo; DoubleClick = doble clic. El derecho abre el menú.
        if motivo in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.mostrar_ventana.emit()

    def avisar(self, titulo: str, texto: str) -> None:
        """Una notificación de Windows, que se cierra sola a los 5 s."""
        self.showMessage(titulo, texto, QSystemTrayIcon.Information, 5000)
