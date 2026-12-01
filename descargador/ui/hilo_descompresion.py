"""Descomprimir en segundo plano (7-Zip puede tardar minutos con un archivo grande)."""
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from descargador.motor.descomprimir import (
    ContrasenaNecesaria,
    ErrorDescompresion,
    OpcionesDescompresion,
    descomprimir,
)
from descargador.idioma import tr


class HiloDescompresion(QThread):
    progreso = Signal(int)            # porcentaje
    terminado = Signal(object)        # descomprimir.Resultado
    fallido = Signal(str)             # mensaje para el usuario
    falta_contrasena = Signal(str)    # lleva contraseña y ninguna de la lista sirve

    def __init__(self, archivo: Path, opciones: OpcionesDescompresion) -> None:
        super().__init__()
        self.archivo, self.opciones = archivo, opciones
        self._cancelar = False

    def cancelar(self) -> None:
        self._cancelar = True

    def run(self) -> None:
        try:
            resultado = descomprimir(self.archivo, self.opciones,
                                     self.progreso.emit, lambda: self._cancelar)
        except InterruptedError:
            self.fallido.emit(tr("Cancelada"))
        except ContrasenaNecesaria as error:
            self.falta_contrasena.emit(str(error))
        except (ErrorDescompresion, OSError) as error:
            self.fallido.emit(str(error))
        except Exception as error:  # noqa: BLE001 - cualquier fallo debe verse en la tabla
            self.fallido.emit(f"{type(error).__name__}: {error}")
        else:
            self.terminado.emit(resultado)
