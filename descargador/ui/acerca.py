"""Ventana "Acerca del Descargador": versión, autor, licencia y componentes."""
import platform
from pathlib import Path

import PySide6
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from descargador import __anio__, __autor__, __licencia__, __version__
from descargador.actualizacion_programa import REPOSITORIO
from descargador.entorno import CARPETA_INCLUIDA
from descargador.idioma import N_, tr

ICONO = Path(__file__).resolve().parent.parent / "recursos" / "icono.png"

# Lo que va dentro del .exe y su licencia (el README lo explica también).
COMPONENTES = [
    ("yt-dlp", N_("Unlicense (dominio público)"), "https://github.com/yt-dlp/yt-dlp"),
    ("FFmpeg", "GPL", "https://ffmpeg.org"),
    ("Deno", "MIT", "https://deno.com"),
    ("7-Zip", N_("LGPL + restricción unRAR"), "https://www.7-zip.org"),
    ("Qt / PySide6", "LGPL", "https://www.qt.io/qt-for-python"),
    ("Python", "PSF", "https://www.python.org"),
]


def ruta_licencia() -> Path:
    """El archivo LICENSE: junto al .exe (va incluido) o en la raíz del proyecto."""
    base = CARPETA_INCLUIDA if CARPETA_INCLUIDA is not None else Path(__file__).resolve().parents[2]
    return base / "LICENSE"


def texto_licencia() -> str:
    try:
        return ruta_licencia().read_text(encoding="utf-8")
    except OSError:
        return tr("Licencia {licencia}. Copyright (c) {anio} {autor}.\n"
                  "Texto completo: {enlace}", licencia=__licencia__, anio=__anio__, autor=__autor__,
                  enlace=f"https://github.com/{REPOSITORIO}/blob/main/LICENSE")


class DialogoAcercaDe(QDialog):
    def __init__(self, version_yt_dlp: str, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Acerca del Descargador"))

        icono = QLabel()
        icono.setPixmap(QIcon(str(ICONO)).pixmap(72, 72))
        icono.setAlignment(Qt.AlignTop)

        enlace = f"https://github.com/{REPOSITORIO}"
        # Una línea por componente (una <table> de HTML a veces se recorta al calcular
        # la altura de la etiqueta).
        lineas = "<br>".join(f'<a href="{url}">{nombre}</a>: {tr(lic)}' for nombre, lic, url in COMPONENTES)
        # QLabel entiende un HTML sencillo: negritas, saltos de línea, enlaces, tablas.
        info = QLabel(
            tr('<h2>Descargador</h2><p>Versión <b>{version}</b></p><p>Gestor de '
               'descargas para Windows: vídeos de YouTube y más de 1800 webs, y '
               'cualquier archivo por enlace directo.</p><p>Creado por '
               '<b>{autor}</b><br>© {anio} {autor} · Licencia <b>{licencia}</b> '
               '(software libre: se puede usar, copiar y modificar)</p><p><a '
               'href="{enlace}">{direccion}</a></p><p><b>Versiones</b><br>yt-dlp '
               '{version_yt_dlp} · Python {python_version} · PySide6 '
               '{version_pyside}</p><p><b>Incluye</b> (cada uno con su propia '
               'licencia):<br>{lineas}</p>',
               version=__version__,
               autor=__autor__,
               anio=__anio__,
               licencia=__licencia__,
               enlace=enlace,
               direccion=enlace.removeprefix("https://"),
               version_yt_dlp=version_yt_dlp,
               python_version=platform.python_version(),
               version_pyside=PySide6.__version__,
               lineas=lineas))
        info.setTextFormat(Qt.RichText)
        info.setOpenExternalLinks(True)     # los enlaces se abren en el navegador
        info.setWordWrap(True)
        info.setTextInteractionFlags(Qt.TextBrowserInteraction)
        # Con ajuste de línea, una etiqueta solo sabe cuánto alto necesita si sabe su
        # ancho. Si no se lo fijamos, el diálogo calcula mal su altura y recorta el final.
        info.setFixedWidth(420)

        ver_licencia = QPushButton(tr("Ver licencia"))
        ver_licencia.clicked.connect(self._ver_licencia)
        en_github = QPushButton(tr("Ver en GitHub"))
        en_github.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(enlace)))
        cerrar = QPushButton(tr("Cerrar"))
        cerrar.setDefault(True)
        cerrar.clicked.connect(self.accept)

        cuerpo = QHBoxLayout()
        cuerpo.addWidget(icono)
        cuerpo.addWidget(info, 1)
        botones = QHBoxLayout()
        botones.addWidget(ver_licencia)
        botones.addWidget(en_github)
        botones.addStretch()
        botones.addWidget(cerrar)
        disposicion = QVBoxLayout(self)
        disposicion.addLayout(cuerpo)
        disposicion.addLayout(botones)
        self.setMinimumWidth(500)

    def _ver_licencia(self) -> None:
        dialogo = QDialog(self)
        dialogo.setWindowTitle(tr('Licencia {licencia}', licencia=__licencia__))
        texto = QTextBrowser()
        texto.setPlainText(texto_licencia())
        cerrar = QPushButton(tr("Cerrar"))
        cerrar.clicked.connect(dialogo.accept)
        disposicion = QVBoxLayout(dialogo)
        disposicion.addWidget(texto)
        disposicion.addWidget(cerrar, 0, Qt.AlignRight)
        dialogo.resize(560, 420)
        dialogo.exec()
