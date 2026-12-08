"""Pruebas de la ayuda y de "Acerca de"."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from descargador import __autor__, __licencia__, __version__
from descargador.ui.acerca import DialogoAcercaDe, texto_licencia
from descargador.ui.ayuda import ARCHIVO_AYUDA, DialogoAyuda, leer_secciones, normalizar


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_trocear_por_secciones():
    texto = "# Título\nintro\n## Uno\nA\n\n## Dos\nB\n### Sub\nC"
    assert leer_secciones(texto) == [("Uno", "A"), ("Dos", "B\n### Sub\nC")]


def test_buscar_sin_tildes_ni_mayusculas():
    assert normalizar("Vídeo SUBTÍTULOS") == "video subtitulos"


# Si se añade una función y no se documenta, esta prueba lo recordará.
FUNCIONES = ["Formatos…", "Listas y canales", "subtítulos", "sesión", "Capturador",
             "Vistas", "portapapeles", "Categorías", "ventana de progreso", "Conexiones",
             "Pausar cola", "Limitar velocidad", "Reintentar", "Programador", "apagar",
             "bandeja", "Tema", "Actualizaciones", "volúmenes", "Ya en tu lista", "Index of",
             "Releases de GitHub", "Comprobar suma", "SHA-256", "Instalador", "Portable",
             "Iniciar con Windows", "Una sola copia", "Extensión del navegador",
             "Capturar los enlaces", "descargas del navegador", "cookies", "Descomprimir al terminar",
             "Contraseñas", "esperando las demás partes", "Idioma", "English", "Sin empezar", "Iniciar", "MediaFire",
             "Cloudflare", "necesita contraseña", "error 429", "No comprobado", "Abrir en el navegador", "no se puede borrar",
             "Descomprimir a la vez", "esperando para descomprimir", "ventana de progreso del instalador", "Reiniciar para usar yt-dlp",
             "Canales", "Listas de reproducción", "cada 6 horas", "F1", "Supr", "Problemas frecuentes"]


@pytest.mark.parametrize("funcion", FUNCIONES)
def test_la_ayuda_cubre(funcion):
    assert normalizar(funcion) in normalizar(ARCHIVO_AYUDA.read_text(encoding="utf-8"))


def test_dialogo_de_ayuda_filtra(app):
    d = DialogoAyuda()
    visibles = lambda: [d.indice.item(i).text() for i in range(d.indice.count())
                        if not d.indice.item(i).isHidden()]
    assert len(visibles()) >= 15 and d.contenido.toPlainText().startswith("Primeros pasos")
    d.buscador.setText("apagar")
    assert "Programador" in visibles() and "Primeros pasos" not in visibles()
    assert d.indice.currentItem().text() in visibles()
    d.buscador.setText("xyzzy-no-existe")
    assert visibles() == [] and d.sin_resultados.isVisibleTo(d)
    d.buscador.clear()
    assert len(visibles()) == d.indice.count()


def test_acerca_de_muestra_version_autor_y_licencia(app):
    d = DialogoAcercaDe("2026.11.23")
    texto = " ".join(e.text() for e in d.findChildren(QLabel))
    assert __version__ in texto and __autor__ in texto and __licencia__ in texto
    assert "2026.11.23" in texto
    licencia = texto_licencia()
    assert "MIT License" in licencia and __autor__ in licencia
