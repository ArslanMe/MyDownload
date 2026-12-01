"""Diálogo "Extensión del navegador": cómo instalarla, paso a paso.

La extensión va dentro del programa (carpeta "extension"). Pero los navegadores la cargan
desde una carpeta que NO debe moverse ni desaparecer, y la del programa cambia en cada
actualización (o si mueves el portable). Por eso, al pulsar "Preparar la carpeta", la
copiamos a una carpeta fija:

    %LOCALAPPDATA%\\Descargador\\extension

y desde ahí la cargas en el navegador una sola vez. Al actualizarse el programa, la
copia se pone al día sola (ver actualizar_copia) y el navegador la recarga al reiniciarse.
"""
import json
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from descargador.config import CARPETA_DATOS
from descargador.puente import PUERTO
from descargador.idioma import N_, tr

COPIA = CARPETA_DATOS / "extension"


def carpeta_incluida() -> Path:
    """Dónde está la extensión que trae el programa."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "extension"
    return Path(__file__).resolve().parent.parent.parent / "extension"


def version_de(carpeta: Path) -> str | None:
    try:
        return json.loads((carpeta / "manifest.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return None


def preparar_copia(origen: Path | None = None, destino: Path = COPIA) -> Path:
    """Copia la extensión a la carpeta fija (sustituyendo la anterior). Devuelve la ruta."""
    origen = origen or carpeta_incluida()
    if not (origen / "manifest.json").is_file():
        raise OSError(tr("No se encuentra la extensión en {carpeta}", carpeta=origen))
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(origen, destino)
    return destino


def actualizar_copia(origen: Path | None = None, destino: Path = COPIA) -> bool:
    """Al arrancar: si ya preparaste la carpeta y la extensión del programa es de otra
    versión, la ponemos al día. Devuelve True si la ha actualizado."""
    origen = origen or carpeta_incluida()
    if not destino.exists() or version_de(destino) == version_de(origen) or version_de(origen) is None:
        return False
    try:
        preparar_copia(origen, destino)
    except OSError:
        return False
    return True


# Lo que se ve en el diálogo (Markdown). {puerto} se rellena al mostrarlo.
PASOS = N_("""
### Chrome, Edge, Brave u Opera

1. Pulsa **Preparar la carpeta** (abajo): se abrirá la carpeta de la extensión.
2. En el navegador, abre la página de extensiones: escribe en la barra de direcciones
   `chrome://extensions` (en Edge, `edge://extensions`). El botón **Copiar dirección**
   la copia por ti.
3. Activa el **Modo de desarrollador** (arriba a la derecha; en Edge, a la izquierda).
4. Pulsa **Cargar descomprimida** y elige la carpeta que se abrió en el paso 1.
5. Fija el icono del Descargador en la barra (el icono de la pieza de puzle → 📌).

### Firefox

Firefox solo instala para siempre las extensiones firmadas por Mozilla. Para probarla:

1. Pulsa **Preparar la carpeta**.
2. Abre `about:debugging#/runtime/this-firefox` → **Cargar complemento temporal…** y
   elige el archivo `manifest.json` de esa carpeta. (Se quita al cerrar Firefox.)
3. Pulsa el icono del Descargador y dale permiso para acceder a las webs.

### Cómo se usa

- **Botón derecho sobre un enlace, vídeo o imagen → Descargar con el Descargador.**
- **Botón derecho en la página → Capturar los enlaces de esta página**: aparecen en la
  pestaña *Capturador de enlaces*, como si hubieras pegado la página (pero con lo que tú
  ves, también en páginas con sesión iniciada).
- **Icono del Descargador** en la barra: muestra si el programa está abierto, descarga
  la página (útil en vídeos) o captura sus enlaces, y tiene la casilla
  **Enviar al Descargador las descargas del navegador**.

La extensión habla con el programa por `127.0.0.1:{puerto}` (solo dentro de tu PC). Si el
programa está cerrado, la extensión lo abre.
""")


class DialogoExtension(QDialog):
    def __init__(self, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Extensión del navegador"))
        texto = QTextBrowser()
        texto.setMarkdown(tr(PASOS, puerto=PUERTO))
        texto.setOpenExternalLinks(True)
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        if COPIA.exists():
            self.estado.setText(tr('Carpeta preparada: {carpeta}', carpeta=COPIA))

        preparar = QPushButton(tr("Preparar la carpeta"))
        preparar.setDefault(True)
        preparar.clicked.connect(self.preparar)
        copiar = QPushButton(tr("Copiar dirección (chrome://extensions)"))
        copiar.clicked.connect(
            lambda: QGuiApplication.clipboard().setText("chrome://extensions"))
        cerrar = QPushButton(tr("Cerrar"))
        cerrar.clicked.connect(self.accept)

        botones = QHBoxLayout()
        botones.addWidget(preparar)
        botones.addWidget(copiar)
        botones.addStretch()
        botones.addWidget(cerrar)
        disposicion = QVBoxLayout(self)
        disposicion.addWidget(texto)
        disposicion.addWidget(self.estado)
        disposicion.addLayout(botones)
        self.resize(620, 560)

    def preparar(self) -> None:
        try:
            carpeta = preparar_copia()
        except OSError as error:
            self.estado.setText(tr('No se pudo preparar: {error}', error=error))
            return
        self.estado.setText(tr('Carpeta preparada: {carpeta}', carpeta=carpeta))
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))
