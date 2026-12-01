"""Idiomas del programa: español (el original) e inglés (sin Qt).

Cómo funciona:

    from descargador.idioma import tr
    boton = QPushButton(tr("Descargar"))                       # -> "Download" en inglés
    aviso = tr("Descargando {nombre}", nombre=archivo)         # -> "Downloading peli.mp4"

  - El texto de dentro de tr() está en ESPAÑOL: es la "clave" para buscar su traducción
    en recursos/idiomas/en.json, un diccionario {"español": "inglés"}. Si no encuentra
    traducción (o el idioma es español), devuelve el texto tal cual.
  - Los datos que cambian van como {huecos} con nombre, no con f-strings: así la frase
    entera se traduce de una vez y el inglés puede poner las palabras en otro orden.
    (Si una frase con huecos tiene llaves de verdad, se escriben dobles: "{{" y "}}".)
  - N_("texto") no traduce nada: solo MARCA un texto para que la prueba de traducciones
    lo encuentre. Se usa en constantes (p. ej. los nombres de los estados), que se
    definen al cargar el módulo y se traducen después, al mostrarlas: tr(ESTADOS[x]).

El idioma se elige UNA vez, al arrancar (main.py), antes de crear la ventana. Cambiarlo
en Opciones se aplica la próxima vez que se abre el programa.

La prueba tests/test_idioma.py recorre todo el código buscando tr() y N_() y comprueba
que cada texto tiene su traducción, con los mismos {huecos}.
"""
import json
from pathlib import Path

IDIOMAS = {"es": "Español", "en": "English"}
CARPETA = Path(__file__).resolve().parent / "recursos" / "idiomas"

actual = "es"
_catalogo: dict[str, str] = {}


def N_(texto: str) -> str:
    """Marca un texto para traducir más tarde (ver arriba). Lo devuelve sin tocar."""
    return texto


def tr(texto: str, /, **valores) -> str:
    """El texto en el idioma elegido, con los {huecos} rellenos con `valores`."""
    traducido = _catalogo.get(texto) or texto
    return traducido.format(**valores) if valores else traducido


def elegir(codigo: str) -> str:
    """Carga el idioma `codigo` ("es" o "en"); si no existe, español. Devuelve el elegido."""
    global actual, _catalogo
    codigo = codigo if codigo in IDIOMAS else "es"
    catalogo = {}
    if codigo != "es":
        try:
            catalogo = json.loads((CARPETA / f"{codigo}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            codigo = "es"       # sin el archivo de traducciones: mejor en español que roto
    actual, _catalogo = codigo, catalogo
    return codigo


def del_sistema(nombre_local: str) -> str:
    """El idioma "automático": español si Windows está en español ("es_ES", "es_MX"...);
    si no, inglés (el que más gente entiende)."""
    return "es" if nombre_local.lower().startswith("es") else "en"
