"""Hilo del capturador: analiza un enlace y luego comprueba sus archivos EN PARALELO.

Comprobar 50 archivos uno detrás de otro tardaría 50 x (lo que tarde cada servidor).
Con un "pool" (grupo) de 8 hilos trabajadores se comprueban 8 a la vez.

    HiloCapturador (QThread)
      ├─ capturar(url)              -> señal "capturado" (la tabla aparece al momento)
      └─ ThreadPoolExecutor (8 hilos)
           ├─ comprobar(enlace 0)   -> señal "comprobado" (se actualiza esa fila)
           ├─ comprobar(enlace 1)   -> ...
           └─ ...
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace

from PySide6.QtCore import QThread, Signal

from descargador.motor.capturador import (
    Enlace,
    capturar,
    capturar_enlaces,
    capturar_varios,
    comprobar,
)

HILOS_TRABAJADORES = 8


class HiloCapturador(QThread):
    capturado = Signal(object)        # Captura (con los enlaces aún sin comprobar)
    comprobado = Signal(int, object)  # índice del enlace en la Captura, Enlace ya comprobado
    fallido = Signal(str)             # mensaje de error

    def __init__(self, urls: list[str], titulo: str | None = None,
                 sesiones: dict[str, tuple[str, str]] | None = None) -> None:
        super().__init__()
        self.urls = urls     # uno o varios enlaces; varios se juntan en un paquete
        # {enlace: (referer, cookies)}: la sesión del navegador de cada enlace (extensión).
        self.sesiones = sesiones or {}
        # Con título: los enlaces ya vienen sacados de una página (la extensión del
        # navegador) y no hay que entrar en ellos, solo clasificarlos.
        self.titulo = titulo
        self._detener = False

    def detener(self) -> None:
        """Las comprobaciones que ya están en marcha terminan; las demás ni empiezan."""
        self._detener = True

    def run(self) -> None:
        try:
            if self.titulo is not None:
                captura = capturar_enlaces(self.titulo, self.urls)
            elif len(self.urls) == 1:
                captura = capturar(self.urls[0])
            else:
                captura = capturar_varios(self.urls)
        except Exception as error:  # noqa: BLE001 - se muestra al usuario
            texto = str(error).replace("ERROR: ", "").strip() or type(error).__name__
            self.fallido.emit(texto.splitlines()[0])
            return
        for enlace in captura.enlaces:
            referer, cookies = self.sesiones.get(enlace.url, ("", ""))
            enlace.referer, enlace.cookies = referer, cookies
        self.capturado.emit(captura)

        # Solo comprobamos lo que no se sabe ya (un enlace directo llega comprobado).
        pendientes = [(i, e) for i, e in enumerate(captura.enlaces) if e.disponible is None]
        # "with" garantiza que, al salir, el pool espera a sus hilos y los libera.
        with ThreadPoolExecutor(max_workers=HILOS_TRABAJADORES) as pool:
            # submit() encarga una tarea y devuelve un "Future": una promesa de resultado.
            # replace(e) crea una COPIA del Enlace: cada hilo trabaja con la suya y no
            # toca el objeto que la interfaz está mostrando.
            futuros = {pool.submit(self._comprobar, replace(e)): i for i, e in pendientes}
            # as_completed() entrega los futuros según van TERMINANDO, no en orden:
            # el archivo del servidor más rápido aparece comprobado primero.
            for futuro in as_completed(futuros):
                enlace = futuro.result()
                if enlace is not None:
                    self.comprobado.emit(futuros[futuro], enlace)

    def _comprobar(self, enlace: Enlace) -> Enlace | None:
        if self._detener:
            return None
        return comprobar(enlace)
