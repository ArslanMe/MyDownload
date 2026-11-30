"""Pruebas de la lógica del programador (funciones puras: fechas inventadas, sin esperar)."""
from datetime import datetime

from descargador import sistema
from descargador.programador import (
    Programa,
    describir_proximo,
    proximo_inicio,
    toca_empezar,
    toca_parar,
)

LUNES_0200 = datetime(2026, 11, 30, 2, 0, 30)    # el 30/11/2026 es lunes


def test_empieza_solo_a_su_hora_y_en_sus_dias():
    p = Programa(activo=True, inicio="02:00", dias=[0, 1, 2, 3, 4])   # de lunes a viernes
    assert toca_empezar(p, LUNES_0200)
    assert not toca_empezar(p, LUNES_0200.replace(minute=1))
    assert not toca_empezar(p, datetime(2026, 12, 5, 2, 0))           # sábado
    assert not toca_empezar(Programa(activo=False), LUNES_0200)


def test_parada_aunque_caiga_en_otro_dia():
    p = Programa(activo=True, dias=[4], parar=True, fin="07:00")     # solo viernes
    assert toca_parar(p, datetime(2026, 12, 5, 7, 0))                # sábado a las 07:00
    assert not toca_parar(Programa(activo=True, parar=False, fin="07:00"),
                          datetime(2026, 12, 5, 7, 0))


def test_proximo_inicio():
    p = Programa(activo=True, inicio="02:00", dias=[2])              # solo miércoles
    assert proximo_inicio(p, LUNES_0200) == datetime(2026, 12, 2, 2, 0)
    assert describir_proximo(p, LUNES_0200) == "Programado: miércoles a las 02:00"
    todos = Programa(activo=True, inicio="23:30")
    assert describir_proximo(todos, LUNES_0200) == "Programado: hoy a las 23:30"
    assert describir_proximo(Programa(activo=True, inicio="01:00"), LUNES_0200) == \
        "Programado: mañana a las 01:00"
    assert proximo_inicio(Programa(activo=True, dias=[]), LUNES_0200) is None


def test_se_guarda_y_se_recupera_como_texto():
    p = Programa(activo=True, inicio="03:15", dias=[5, 6], parar=True, al_terminar="apagar")
    assert Programa.de_texto(p.a_texto()) == p
    assert Programa.de_texto("") == Programa()
    assert Programa.de_texto("{roto") == Programa()


def test_sistema_rechaza_acciones_desconocidas(monkeypatch):
    monkeypatch.setattr(sistema.sys, "platform", "win32")
    try:
        sistema.ejecutar("explotar")
    except ValueError:
        pass
    else:
        raise AssertionError("debería rechazarla")
