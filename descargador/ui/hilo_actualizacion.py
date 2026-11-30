"""Busca e instala actualizaciones de yt-dlp en segundo plano.

Consultar PyPI y descargar unos MB puede tardar varios segundos: si lo hiciéramos en el
hilo principal, la ventana tardaría en aparecer o se congelaría. Mismo patrón que
HiloDescarga: el trabajo en run() y los avisos mediante señales.
"""
from PySide6.QtCore import QThread, Signal

from descargador.motor import actualizador


class HiloActualizacion(QThread):
    actualizado = Signal(str)   # versión nueva descargada (se usará al reiniciar)
    al_dia = Signal()           # no había nada nuevo
    fallido = Signal(str)       # mensaje de error (p. ej. sin internet)

    def __init__(self, version_actual: str) -> None:
        super().__init__()
        self.version_actual = version_actual

    def run(self) -> None:
        try:
            nueva = actualizador.buscar_actualizacion(self.version_actual)
            if nueva is None:
                self.al_dia.emit()
                return
            actualizador.instalar(nueva)
        except Exception as error:  # noqa: BLE001 - sin internet no debe romper el programa
            self.fallido.emit(str(error))
        else:
            self.actualizado.emit(nueva)
