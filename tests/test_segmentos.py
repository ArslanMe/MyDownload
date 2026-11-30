"""Pruebas del planificador de segmentos (lógica pura: sin red ni archivos).

Se ejecutan con:  python -m pytest
"""
import random

from descargador.motor.segmentos import MINIMO, Segmento, completo, tomar


def comprobar_reparto(segmentos: list[Segmento], total: int) -> None:
    """Los segmentos deben cubrir [0, total) sin huecos ni solapes."""
    ordenados = sorted(segmentos, key=lambda s: s.inicio)
    assert ordenados[0].inicio == 0
    for anterior, siguiente in zip(ordenados, ordenados[1:]):
        assert anterior.fin == siguiente.inicio
    assert ordenados[-1].fin == total
    for s in segmentos:
        assert 0 <= s.hecho <= s.fin - s.inicio


def test_el_primero_se_lleva_todo_y_el_segundo_la_mitad():
    total = 10 * MINIMO
    segmentos = [Segmento(0, total)]
    primero = tomar(segmentos)
    assert (primero.inicio, primero.fin) == (0, total)
    segundo = tomar(segmentos)
    assert (primero.fin, segundo.inicio, segundo.fin) == (total // 2, total // 2, total)
    comprobar_reparto(segmentos, total)


def test_no_parte_trozos_demasiado_pequenos():
    segmentos = [Segmento(0, MINIMO)]
    assert tomar(segmentos) is not None
    assert tomar(segmentos) is None          # 1 MB no se parte en dos


def test_parte_lo_que_falta_no_lo_ya_bajado():
    total = 8 * MINIMO
    segmentos = [Segmento(0, total, ocupado=True, hecho=6 * MINIMO)]
    nuevo = tomar(segmentos)
    # Quedaban 2 MB (del 6 al 8): la mitad, desde el 7.
    assert (nuevo.inicio, nuevo.fin) == (7 * MINIMO, total)


def test_al_reanudar_reparte_primero_los_trozos_sin_dueno():
    segmentos = [Segmento(0, 5 * MINIMO, hecho=5 * MINIMO), Segmento(5 * MINIMO, 9 * MINIMO, hecho=MINIMO)]
    trozo = tomar(segmentos)
    assert trozo is segmentos[1] and trozo.ocupado


def test_simulacion_aleatoria_siempre_completa_sin_huecos():
    """Simula muchas descargas con conexiones que avanzan a ritmos distintos y comprueba
    que, pase lo que pase, el reparto nunca deja huecos ni solapes y termina."""
    azar = random.Random(1234)
    for _ in range(200):
        total = azar.randint(1, 40) * MINIMO + azar.randint(0, MINIMO)
        segmentos = [Segmento(0, total)]
        activos = []
        conexiones = azar.randint(1, 10)
        while not completo(segmentos, total):
            while len(activos) < conexiones and (s := tomar(segmentos)) is not None:
                activos.append(s)
            assert activos, "quedan bytes pero nadie los baja"
            s = azar.choice(activos)
            avance = min(s.pendiente, azar.randint(1, 2 * MINIMO))
            s.hecho += avance
            if s.pendiente == 0:
                s.ocupado = False
                activos.remove(s)
            comprobar_reparto(segmentos, total)
