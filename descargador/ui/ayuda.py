"""Ventana de ayuda: el contenido de recursos/ayuda.md, por secciones y con buscador.

    ┌ Ayuda del Descargador ──────────────────────────────────────────┐
    │ [Buscar en la ayuda…        ]                                    │
    │ Primeros pasos        │ ## Descargar vídeos                      │
    │ Descargar vídeos   ◀  │ Pega el enlace de un vídeo de YouTube…   │
    │ Listas y canales      │                                          │
    └──────────────────────────────────────────────────────────────────┘

La ayuda está escrita en Markdown en un archivo aparte (no en el código): así se puede
mejorar sin tocar Python. Este módulo la trocea por sus títulos "## " en secciones.
"""
import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
)
from descargador import idioma
from descargador.idioma import tr

RECURSOS = Path(__file__).resolve().parent.parent / "recursos"
ARCHIVO_AYUDA = RECURSOS / "ayuda.md"          # la ayuda en español (la original)


def archivo_de_ayuda(codigo: str | None = None) -> Path:
    """La ayuda en el idioma elegido: ayuda.md (español) o ayuda.en.md (inglés)."""
    codigo = codigo or idioma.actual
    return ARCHIVO_AYUDA if codigo == "es" else RECURSOS / f"ayuda.{codigo}.md"


def leer_secciones(texto: str) -> list[tuple[str, str]]:
    """Trocea el Markdown por sus títulos de nivel 2 ("## Título").
    Devuelve [(título, texto de la sección en Markdown), ...]."""
    secciones = []
    titulo, lineas = None, []
    for linea in texto.splitlines():
        if linea.startswith("## "):
            if titulo is not None:
                secciones.append((titulo, "\n".join(lineas).strip()))
            titulo, lineas = linea[3:].strip(), []
        elif titulo is not None:          # lo anterior al primer "## " (el título) se omite
            lineas.append(linea)
    if titulo is not None:
        secciones.append((titulo, "\n".join(lineas).strip()))
    return secciones


def normalizar(texto: str) -> str:
    """Para buscar sin que importen mayúsculas ni tildes: "Vídeo" -> "video".

    unicodedata.normalize("NFD", ...) separa cada letra de su tilde ("í" -> "i" + "´");
    luego quitamos las marcas (categoría "Mn")."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", texto)
                         if unicodedata.category(c) != "Mn")
    return sin_tildes.casefold()


class DialogoAyuda(QDialog):
    def __init__(self, padre=None, seccion_inicial: str | None = None) -> None:
        super().__init__(padre)
        self.setWindowFlag(Qt.Window, True)     # ventana normal: se puede dejar abierta
        self.setWindowTitle(tr("Ayuda del Descargador"))

        try:
            texto = archivo_de_ayuda().read_text(encoding="utf-8")
        except OSError:
            texto = tr("## Ayuda no disponible\nNo se encontró el archivo de ayuda.")
        self.secciones = leer_secciones(texto)

        self.buscador = QLineEdit()
        self.buscador.setPlaceholderText(tr("Buscar en la ayuda… (por ejemplo: subtítulos, apagar, bot)"))
        self.buscador.setClearButtonEnabled(True)
        self.indice = QListWidget()
        for titulo, _ in self.secciones:
            self.indice.addItem(QListWidgetItem(titulo))
        self.contenido = QTextBrowser()
        self.contenido.setOpenExternalLinks(True)
        self.sin_resultados = QLabel(tr("Ninguna sección contiene ese texto."))
        self.sin_resultados.setVisible(False)

        divisor = QSplitter(Qt.Horizontal)
        divisor.addWidget(self.indice)
        divisor.addWidget(self.contenido)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([240, 600])
        # Los títulos caben enteros: sin barra horizontal en el índice.
        self.indice.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        arriba = QHBoxLayout()
        arriba.addWidget(self.buscador)
        disposicion = QVBoxLayout(self)
        disposicion.addLayout(arriba)
        disposicion.addWidget(self.sin_resultados)
        disposicion.addWidget(divisor)
        self.resize(860, 600)

        self.indice.currentRowChanged.connect(self._mostrar)
        self.buscador.textChanged.connect(self._filtrar)
        fila = next((i for i, (t, _) in enumerate(self.secciones) if t == seccion_inicial), 0)
        self.indice.setCurrentRow(fila)

    def _mostrar(self, fila: int) -> None:
        if fila < 0:
            return
        titulo, cuerpo = self.secciones[fila]
        # setMarkdown entiende negritas, listas, tablas y `código`.
        self.contenido.setMarkdown(f"## {titulo}\n\n{cuerpo}")
        buscado = self.buscador.text().strip()
        if buscado:
            # Resaltamos (seleccionamos) la primera aparición de lo buscado.
            self.contenido.find(buscado, QTextDocument.FindFlag(0))

    def _filtrar(self, texto: str) -> None:
        """Deja visibles solo las secciones que contienen lo buscado."""
        buscado = normalizar(texto.strip())
        primera_visible = None
        for fila, (titulo, cuerpo) in enumerate(self.secciones):
            visible = not buscado or buscado in normalizar(f"{titulo}\n{cuerpo}")
            self.indice.item(fila).setHidden(not visible)
            if visible and primera_visible is None:
                primera_visible = fila
        self.sin_resultados.setVisible(primera_visible is None)
        actual = self.indice.currentRow()
        if primera_visible is not None and (actual < 0 or self.indice.item(actual).isHidden()):
            self.indice.setCurrentRow(primera_visible)
        elif actual >= 0:
            self._mostrar(actual)       # misma sección: volvemos a resaltar lo buscado
