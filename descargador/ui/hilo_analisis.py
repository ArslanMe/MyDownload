"""Lee el índice de una lista de reproducción en segundo plano.

Consultar YouTube tarda unos segundos (más en listas grandes). Mismo patrón que los
otros hilos: el trabajo en run() y el resultado mediante señales.
"""
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from descargador.motor.descarga import Formato
from descargador.motor.listas import leer_lista


class HiloAnalisis(QThread):
    # Además de la Lista devolvemos la carpeta y el formato que estaban elegidos al
    # pulsar "Descargar": si el usuario los cambia mientras se lee la lista, se
    # respeta lo que había cuando pidió la descarga.
    listo = Signal(object, object, object)   # Lista, carpeta (Path), Formato
    fallido = Signal(str, str)               # url, mensaje de error

    def __init__(self, url: str, carpeta: Path, formato: Formato) -> None:
        super().__init__()
        self.url = url
        self.carpeta = carpeta
        self.formato = formato

    def run(self) -> None:
        try:
            lista = leer_lista(self.url)
        except Exception as error:  # noqa: BLE001 - se muestra al usuario
            texto = str(error).replace("ERROR: ", "").strip() or type(error).__name__
            self.fallido.emit(self.url, texto.splitlines()[0])
        else:
            self.listo.emit(lista, self.carpeta, self.formato)
