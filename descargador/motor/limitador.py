"""Limitador de velocidad global (sin Qt): un "cubo de fichas" (token bucket).

Imagina un cubo que se va llenando de fichas a ritmo constante: `velocidad` fichas por
segundo, donde cada ficha es un byte. Para escribir un bloque de datos, una conexión
tiene que sacar del cubo tantas fichas como bytes trae el bloque. Si no hay bastantes,
espera a que se rellene. Así, sumando TODAS las conexiones de TODAS las descargas,
nunca se pasa de `velocidad` bytes por segundo.

    velocidad = 1 MB/s
    ┌────────┐  +1 MB cada segundo
    │ fichas │ ─────────────────────>  conexión 1 saca 256 KB
    └────────┘                          conexión 2 saca 256 KB ...

El cubo tiene un tamaño máximo (medio segundo de fichas): si nadie descarga durante un
rato no se acumulan fichas infinitas, que luego permitirían una ráfaga sin límite.

Hay UN limitador para todo el programa (LIMITADOR, al final del archivo): lo usan el
descargador de archivos y el de vídeos, y la interfaz solo cambia su velocidad.
"""
import threading
import time

TAMANO_MINIMO_BLOQUE = 16 * 1024


class Limitador:
    def __init__(self, velocidad: float = 0) -> None:
        self._candado = threading.Lock()
        self._velocidad = 0.0
        self._fichas = 0.0
        self._ultima = time.monotonic()
        self.velocidad = velocidad

    @property
    def velocidad(self) -> float:
        """Bytes por segundo permitidos en total. 0 = sin límite."""
        return self._velocidad

    @velocidad.setter
    def velocidad(self, valor: float) -> None:
        # Un "setter": se ejecuta al hacer  LIMITADOR.velocidad = 1048576
        with self._candado:
            self._velocidad = max(0.0, float(valor))
            # Al cambiar la velocidad empezamos con el cubo vacío y sin "deudas" de la
            # velocidad anterior (que podían ser enormes si era muy baja).
            self._fichas = 0.0
            self._ultima = time.monotonic()

    def consumir(self, cantidad: int) -> None:
        """Pide permiso para `cantidad` bytes. Vuelve enseguida si hay fichas (o no hay
        límite); si no, ESPERA el tiempo justo. Lo llaman los hilos de descarga."""
        if self._velocidad <= 0:
            return  # camino rápido: sin límite no hace falta ni el candado
        with self._candado:
            self._rellenar()
            # Sacamos las fichas aunque no haya bastantes: el cubo queda "en deuda"
            # (negativo) y esperamos lo que tarde en volver a cero. Así el siguiente
            # que llegue también ve la deuda y espera su turno: el reparto es justo.
            self._fichas -= cantidad
            espera = -self._fichas / self._velocidad if self._fichas < 0 else 0.0
        if espera > 0:
            time.sleep(espera)

    def bloque_recomendado(self, maximo: int) -> int:
        """Con un límite bajo conviene leer bloques pequeños: pedir permiso para 256 KB a
        50 KB/s supondría esperar 5 s de golpe (y la cancelación tardaría en notarse).
        Leemos lo que corresponde a ~0,1 s de velocidad, con un mínimo de 16 KB."""
        if self._velocidad <= 0:
            return maximo
        return max(TAMANO_MINIMO_BLOQUE, min(maximo, int(self._velocidad / 10)))

    def _capacidad(self) -> float:
        return self._velocidad / 2   # medio segundo de margen como mucho

    def _rellenar(self) -> None:
        ahora = time.monotonic()
        self._fichas = min(self._capacidad(),
                           self._fichas + (ahora - self._ultima) * self._velocidad)
        self._ultima = ahora


# El limitador único del programa. 0 = sin límite hasta que la interfaz diga otra cosa.
LIMITADOR = Limitador()
