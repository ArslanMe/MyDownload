"""Planificador de segmentos: qué trozo del archivo baja cada conexión (sin red, sin Qt).

La idea (la misma que usan IDM y otros gestores):

  1. Al principio hay UN segmento: el archivo entero, [0, total).
  2. Cada vez que una conexión queda libre, busca el segmento al que MÁS le falta y lo
     parte por la mitad de lo que le queda. La conexión dueña se queda con la primera
     mitad; la libre, con la segunda.

         conexión 1: [■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■■]  (todo el archivo)
         llega la 2: [■■■■■■■■■■■■■■■■■■■■][■■■■■■■■■■■■■■■■■■■■]
         llega la 3: [■■■■■■■■■■][■■■■■■■■■■][■■■■■■■■■■■■■■■■■■■■]
                      ↑ ya bajado  ↑ lo que falta se reparte

  Así ninguna conexión se queda sin trabajo mientras quede algo grande por bajar, y las
  rápidas acaban "robando" trabajo a las lentas.

Este módulo NO es seguro entre hilos por sí solo: quien lo usa (archivo.py) lo llama
siempre con un candado (Lock) cogido.
"""
from dataclasses import dataclass

# No partimos trozos más pequeños que esto: abrir una conexión nueva cuesta tiempo,
# y para 100 KB no compensa.
MINIMO = 1024 * 1024  # 1 MB


@dataclass
class Segmento:
    inicio: int          # primer byte del trozo
    fin: int             # primer byte que YA NO es del trozo (como en range(inicio, fin))
    hecho: int = 0       # bytes ya escritos desde "inicio"
    ocupado: bool = False  # True mientras una conexión lo está bajando

    @property
    def posicion(self) -> int:
        """Siguiente byte a escribir."""
        return self.inicio + self.hecho

    @property
    def pendiente(self) -> int:
        return self.fin - self.posicion


def tomar(segmentos: list[Segmento], minimo: int = MINIMO) -> Segmento | None:
    """Devuelve un trozo para una conexión libre, o None si no queda nada que repartir.

    1. Si hay un segmento con trabajo pendiente y SIN dueño (al reanudar, o porque una
       conexión lo soltó), se lo damos tal cual.
    2. Si no, partimos por la mitad el que más trabajo tenga pendiente.
    """
    for segmento in segmentos:
        if not segmento.ocupado and segmento.pendiente > 0:
            segmento.ocupado = True
            return segmento

    candidatos = [s for s in segmentos if s.pendiente >= 2 * minimo]
    if not candidatos:
        return None
    # max(..., key=...) elige el elemento con el valor más alto de esa "clave".
    mayor = max(candidatos, key=lambda s: s.pendiente)
    medio = mayor.posicion + mayor.pendiente // 2
    nuevo = Segmento(inicio=medio, fin=mayor.fin, ocupado=True)
    mayor.fin = medio          # el dueño anterior se queda con la primera mitad
    segmentos.append(nuevo)
    return nuevo


def total_hecho(segmentos: list[Segmento]) -> int:
    return sum(s.hecho for s in segmentos)


def completo(segmentos: list[Segmento], total: int) -> bool:
    return all(s.pendiente == 0 for s in segmentos) and total_hecho(segmentos) == total
