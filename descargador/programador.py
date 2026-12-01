"""Programador de descargas (sin Qt): qué está programado y si "toca" hacer algo.

Ejemplo: "de lunes a viernes, empieza a las 02:00, para a las 07:00 y, al terminar,
suspende el equipo". La ventana pregunta cada pocos segundos:

    toca_empezar(programa, ahora)  ->  ¿es la hora de inicio de un día marcado?
    toca_parar(programa, ahora)    ->  ¿es la hora de parada?

Separar estas decisiones (funciones puras: misma entrada, misma salida) del reloj y de
la interfaz permite probarlas con cualquier fecha inventada, sin esperar a las 02:00.
"""
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from descargador.idioma import N_, tr

# Qué hacer cuando terminan todas las descargas. Clave interna -> texto visible.
ACCIONES = {
    "nada": N_("No hacer nada"),
    "cerrar": N_("Cerrar el Descargador"),
    "suspender": N_("Suspender el equipo"),
    "hibernar": N_("Hibernar el equipo"),
    "apagar": N_("Apagar el equipo"),
}
# datetime.weekday(): 0 = lunes ... 6 = domingo.
DIAS = [N_("Lunes"), N_("Martes"), N_("Miércoles"), N_("Jueves"), N_("Viernes"), N_("Sábado"),
        N_("Domingo")]


@dataclass
class Programa:
    activo: bool = False
    inicio: str = "02:00"            # "HH:MM"
    # field(default_factory=...): para valores por defecto que son listas. Si
    # escribiéramos "= [0, 1, ...]", TODOS los Programa compartirían la misma lista.
    dias: list[int] = field(default_factory=lambda: list(range(7)))
    parar: bool = False
    fin: str = "07:00"
    incluir_detenidas: bool = True   # al empezar, reintentar también detenidas y con error
    al_terminar: str = "nada"        # una clave de ACCIONES

    def a_texto(self) -> str:
        return json.dumps(asdict(self))

    @staticmethod
    def de_texto(texto: str | None) -> "Programa":
        """Lo contrario de a_texto(). Si el texto está vacío o roto, uno por defecto."""
        try:
            return Programa(**json.loads(texto or "{}"))
        except (ValueError, TypeError):
            return Programa()


def _hhmm(ahora: datetime) -> str:
    return ahora.strftime("%H:%M")   # p. ej. "02:00"


def toca_empezar(programa: Programa, ahora: datetime) -> bool:
    return (programa.activo and ahora.weekday() in programa.dias
            and _hhmm(ahora) == programa.inicio)


def toca_parar(programa: Programa, ahora: datetime) -> bool:
    """La parada no mira el día: si empieza el viernes a las 23:00 y para a las 07:00,
    la parada cae en sábado aunque el sábado no esté marcado."""
    return programa.activo and programa.parar and _hhmm(ahora) == programa.fin


def proximo_inicio(programa: Programa, ahora: datetime) -> datetime | None:
    """El siguiente momento en que empezará, para mostrarlo en la barra de estado."""
    if not programa.activo or not programa.dias:
        return None
    hora, minuto = (int(x) for x in programa.inicio.split(":"))
    for dias_despues in range(8):    # hoy y los 7 días siguientes
        dia = ahora + timedelta(days=dias_despues)
        candidato = dia.replace(hour=hora, minute=minuto, second=0, microsecond=0)
        if candidato > ahora and candidato.weekday() in programa.dias:
            return candidato
    return None


def describir_proximo(programa: Programa, ahora: datetime) -> str:
    momento = proximo_inicio(programa, ahora)
    if momento is None:
        return ""
    if momento.date() == ahora.date():
        cuando = tr("hoy")
    elif momento.date() == (ahora + timedelta(days=1)).date():
        cuando = tr("mañana")
    else:
        cuando = tr(DIAS[momento.weekday()]).lower()
    return tr("Programado: {cuando} a las {hora}", cuando=cuando, hora=programa.inicio)
