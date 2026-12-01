"""Pruebas de los idiomas: que no falte ninguna traducción y que funcionen de verdad.

textos_del_codigo() lee TODO el código (sin ejecutarlo, con el módulo ast de Python) y
saca los textos de cada tr("...") y N_("..."). Si alguien añade un texto y no lo traduce,
test_no_falta_ninguna_traduccion dice exactamente cuál falta.
"""
import ast
import json
import os
import string
from pathlib import Path

import pytest

from descargador import idioma

RAIZ = Path(__file__).resolve().parent.parent
CATALOGO = idioma.CARPETA / "en.json"


def textos_del_codigo() -> dict[str, str]:
    """{texto: "archivo:línea"} de todos los tr() y N_() del programa."""
    textos = {}
    for ruta in [RAIZ / "main.py", *sorted((RAIZ / "descargador").rglob("*.py"))]:
        arbol = ast.parse(ruta.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Name)
                    and nodo.func.id in ("tr", "N_") and nodo.args):
                continue
            primero = nodo.args[0]
            donde = f"{ruta.relative_to(RAIZ)}:{nodo.lineno}"
            if isinstance(primero, ast.Constant) and isinstance(primero.value, str):
                textos.setdefault(primero.value, donde)
            elif isinstance(primero, ast.JoinedStr):
                raise AssertionError(f"{donde}: tr() con f-string; usa tr(\"...{{x}}...\", x=...)")
    return textos


def huecos(texto: str) -> set[str]:
    """Los {huecos} de un texto: "Hola {nombre}" -> {"nombre"}."""
    return {campo for _, campo, _, _ in string.Formatter().parse(texto) if campo is not None}


def test_no_falta_ninguna_traduccion():
    catalogo = json.loads(CATALOGO.read_text(encoding="utf-8"))
    faltan = {t: d for t, d in textos_del_codigo().items() if not catalogo.get(t)}
    assert not faltan, "Sin traducir:\n" + "\n".join(f"  {d}: {t!r}" for t, d in faltan.items())


def test_mismos_huecos_en_las_traducciones():
    catalogo = json.loads(CATALOGO.read_text(encoding="utf-8"))
    distintos = [(t, catalogo[t]) for t in textos_del_codigo()
                 if t in catalogo and huecos(t) != huecos(catalogo[t])]
    assert not distintos, distintos


def test_no_sobran_traducciones():
    """Traducciones de textos que ya no existen en el código: hay que borrarlas."""
    catalogo = json.loads(CATALOGO.read_text(encoding="utf-8"))
    sobran = set(catalogo) - set(textos_del_codigo())
    assert not sobran, sorted(sobran)


def test_tr_traduce_y_rellena_huecos():
    try:
        assert idioma.elegir("en") == "en"
        assert idioma.tr("Descargar") == "Download"
        assert "peli.mp4" in idioma.tr("Descargando {parte}", parte="peli.mp4")
        assert idioma.tr("un texto que no está") == "un texto que no está"
        assert idioma.elegir("klingon") == "es"          # idioma desconocido: español
        assert idioma.tr("Descargar") == "Descargar"
    finally:
        idioma.elegir("es")


def test_idioma_del_sistema():
    assert idioma.del_sistema("es_ES") == "es" and idioma.del_sistema("es_MX") == "es"
    assert idioma.del_sistema("en_US") == "en" and idioma.del_sistema("fr_FR") == "en"


def test_ayuda_en_ingles_con_las_mismas_secciones():
    from descargador.ui.ayuda import archivo_de_ayuda, leer_secciones
    espanol = leer_secciones(archivo_de_ayuda("es").read_text(encoding="utf-8"))
    ingles = leer_secciones(archivo_de_ayuda("en").read_text(encoding="utf-8"))
    assert len(espanol) == len(ingles)


def test_extension_en_los_dos_idiomas():
    """Los mensajes de la extensión: las mismas claves en español y en inglés, y todas
    las que usan sus archivos existen."""
    import re
    carpeta = RAIZ / "extension"
    es = json.loads((carpeta / "_locales" / "es" / "messages.json").read_text(encoding="utf-8"))
    en = json.loads((carpeta / "_locales" / "en" / "messages.json").read_text(encoding="utf-8"))
    assert set(es) == set(en)
    usadas = set()
    for archivo in ("fondo.js", "ventana.js", "ventana.html", "manifest.json"):
        texto = (carpeta / archivo).read_text(encoding="utf-8")
        usadas |= set(re.findall(r'(?:texto\("|getMessage\("|data-i18n=")(\w+)"', texto))
        usadas |= set(re.findall(r"__MSG_(\w+?)__", texto))
        # Los menús: su texto es "menu_" + su id (["enlace", ["link"]] -> menu_enlace).
        usadas |= {f"menu_{id_}" for id_ in re.findall(r'\["(\w+)", \["', texto)}
    assert usadas and usadas <= set(es), usadas - set(es)


@pytest.fixture
def en_ingles():
    idioma.elegir("en")
    yield
    idioma.elegir("es")


def test_ventana_en_ingles(en_ingles, tmp_path, monkeypatch):
    """La ventana entera en inglés: menús, columnas y estados."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QApplication

    from descargador import actualizacion_programa, historial
    from descargador.motor import actualizador
    from descargador.ui import ventana_principal as vp

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(historial, "ARCHIVO", tmp_path / "descargas.json")
    monkeypatch.setattr(actualizador, "buscar_actualizacion", lambda version: None)
    monkeypatch.setattr(actualizacion_programa, "buscar_version_nueva", lambda *a, **k: None)
    QSettings().setValue(vp.AJUSTE_EXTENSION, False)
    v = vp.VentanaPrincipal("pruebas")
    try:
        menus = [a.text() for a in v.menuBar().actions()]
        assert menus[:2] == ["&File", "&Downloads"]
        cabeceras = [v.tabla.horizontalHeaderItem(i).text() for i in range(v.tabla.columnCount())]
        assert cabeceras[0] == "Name" and "Status" in cabeceras
        assert v.pestanas.tabText(1) == "Link grabber"
        assert v.boton_descargar.text() == "Download"
    finally:
        v.close()


def test_errores_definitivos_tambien_en_ingles(en_ingles):
    """Los errores que no se reintentan se reconocen por su texto: también en inglés."""
    from descargador.idioma import tr
    from descargador.motor.descarga import NO_COINCIDE, es_error_definitivo
    for mensaje in (tr("{no_coincide}: el archivo puede estar dañado o no ser el publicado",
                       no_coincide=tr(NO_COINCIDE)),
                    tr("Ya existe {nombre}", nombre="peli.mp4"),
                    tr("Es una página web sin vídeo. Para ver los archivos que contiene, usa la "
                       "pestaña «Capturador de enlaces»")):
        assert es_error_definitivo(mensaje), mensaje
