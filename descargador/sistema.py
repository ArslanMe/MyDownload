"""Acciones sobre el equipo: apagar, suspender, hibernar (solo Windows; sin Qt).

    - Apagar: el programa "shutdown" de Windows. /s = apagar, /t 0 = sin esperar (la
      cuenta atrás ya la ha mostrado el Descargador, con opción de cancelar).
    - Suspender e hibernar: la función SetSuspendState de powrprof.dll, una biblioteca de
      Windows. ctypes permite llamar a funciones de bibliotecas del sistema desde Python.
      Sus tres parámetros: (hibernar, forzar, desactivar_despertadores).

Nota: llamar a SetSuspendState desde "rundll32.exe" (como recomiendan muchas webs) a veces
hiberna en vez de suspender, porque rundll32 no le pasa bien los parámetros. Con ctypes
se los pasamos exactos.
"""
import subprocess
import sys
from descargador.idioma import tr


def ejecutar(accion: str) -> None:
    """accion: "apagar", "suspender" o "hibernar". Lanza OSError si no se puede."""
    if sys.platform != "win32":
        raise OSError(tr("Apagar o suspender el equipo solo está disponible en Windows"))
    if accion == "apagar":
        subprocess.run(["shutdown", "/s", "/t", "0"], check=True)
    elif accion in ("suspender", "hibernar"):
        import ctypes   # solo en Windows existe ctypes.windll
        hecho = ctypes.windll.powrprof.SetSuspendState(accion == "hibernar", True, False)
        if not hecho:
            raise OSError(tr("Windows no ha permitido {accion}", accion=accion))
    else:
        raise ValueError(f"Acción desconocida: {accion}")
