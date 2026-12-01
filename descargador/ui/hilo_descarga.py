"""Hilo de descarga: el puente entre el motor (que bloquea) y la ventana (que no debe bloquearse).

¿Por qué hace falta?
La ventana vive en el "hilo principal", que ejecuta el bucle de eventos (app.exec()).
Si ese hilo se queda parado dentro de ydl.download(), nadie atiende los clics ni
repinta la ventana -> Windows dice "No responde". Por eso la descarga va en OTRO hilo.

Regla de Qt: desde un hilo secundario NO se puede tocar la interfaz (ni la tabla,
ni las barras...). La forma correcta de comunicarse es emitir SEÑALES: Qt las
entrega en el hilo principal de forma segura (lo hace automáticamente cuando el
emisor y el receptor viven en hilos distintos).
"""
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from descargador.motor.archivo import SIN_SESION, Sesion
from descargador.motor.descarga import Formato, Progreso, descargar


class DescargaCancelada(Exception):
    """La lanzamos desde el hook para que yt-dlp detenga la descarga."""


class HiloDescarga(QThread):
    # Las señales se declaran a nivel de CLASE, indicando el tipo de cada dato.
    # El primer int es siempre el id de la descarga, para saber de cuál se trata.
    # (No usamos el número de fila: si quitas una fila de la tabla, las de debajo
    # cambian de número, pero el id de cada descarga no cambia nunca.)
    progreso = Signal(int, object)   # id, Progreso   (object = cualquier objeto Python)
    completado = Signal(int, str)    # id, ruta del archivo final ("" si no se sabe)
    fallido = Signal(int, str)       # id, mensaje de error

    def __init__(self, id_descarga: int, url: str, carpeta: Path, formato: Formato,
                 conexiones: int = 8, huella: str = "", sesion: Sesion = SIN_SESION) -> None:
        super().__init__()
        self.id_descarga = id_descarga
        self.url = url
        self.carpeta = carpeta
        self.formato = formato
        self.conexiones = conexiones
        self.huella = huella
        self.sesion = sesion
        self._cancelar = False

    def cancelar(self) -> None:
        """Se llama desde el hilo principal. Solo levanta una bandera;
        el propio hilo la revisa en el siguiente aviso de progreso.

        Limitación: yt-dlp solo avisa mientras BAJA datos. Si cancelas mientras aún
        está "Conectando…", se detiene en cuanto empieza a bajar; si ya está
        "Procesando…" (FFmpeg uniendo), es demasiado tarde y terminará."""
        self._cancelar = True

    def run(self) -> None:
        """Lo que está dentro de run() se ejecuta en el hilo secundario.
        Ojo: se arranca con hilo.start(), NUNCA llamando a run() directamente."""
        try:
            ruta = descargar(self.url, self.carpeta, self.formato, self._al_progresar,
                             self.conexiones, self.huella, self.sesion)
        except DescargaCancelada:
            self.fallido.emit(self.id_descarga, "Cancelada")
        except Exception as error:  # noqa: BLE001 - cualquier fallo debe llegar a la tabla
            self.fallido.emit(self.id_descarga, _mensaje_corto(error))
        else:
            self.completado.emit(self.id_descarga, str(ruta) if ruta else "")

    @property
    def cancelando(self) -> bool:
        return self._cancelar

    def _al_progresar(self, p: Progreso) -> None:
        # Este método lo llama yt-dlp, todavía DENTRO del hilo secundario.
        if self._cancelar:
            raise DescargaCancelada
        self.progreso.emit(self.id_descarga, p)


def _mensaje_corto(error: Exception) -> str:
    """yt-dlp añade prefijos como 'ERROR: [youtube] abc123:'; dejamos lo útil."""
    texto = str(error).replace("ERROR: ", "").strip()
    return texto.splitlines()[0] if texto else type(error).__name__
