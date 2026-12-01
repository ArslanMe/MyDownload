"""El puente con la extensión del navegador, en versión Qt.

El servidor (descargador/puente.py) recibe los pedidos en SU hilo. Desde ahí no se puede
tocar la ventana, así que los convertimos en una señal de Qt: Qt la entrega en el hilo
principal, igual que hacen los hilos de descarga.
"""
from PySide6.QtCore import QObject, Signal

from descargador.puente import PUERTO, ServidorPuente
from descargador.idioma import tr


class PuenteQt(QObject):
    pedido = Signal(object)          # un descargador.puente.Pedido

    def __init__(self, padre=None) -> None:
        super().__init__(padre)
        self.servidor: ServidorPuente | None = None

    @property
    def activo(self) -> bool:
        return self.servidor is not None

    def encender(self, puerto: int = PUERTO) -> str | None:
        """Empieza a escuchar. Devuelve None si va bien o el motivo si no (p. ej. otro
        programa ya usa ese puerto)."""
        if self.servidor is not None:
            return None
        try:
            # emit() desde el hilo del servidor: Qt lo pone en cola para el principal.
            self.servidor = ServidorPuente(self.pedido.emit, puerto).arrancar()
        except OSError as error:
            return tr("No se pudo usar el puerto {puerto}: {error}", puerto=puerto,
                      error=error.strerror or error)
        return None

    def apagar(self) -> None:
        if self.servidor is not None:
            self.servidor.parar()
            self.servidor = None
