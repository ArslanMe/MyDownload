"""Tema claro u oscuro, siguiendo a Windows si se elige "Automático".

Cómo se pinta una aplicación Qt:
  - El ESTILO decide la forma de los controles (botones, barras, casillas...). El de
    Windows imita los controles nativos, pero ignora los colores oscuros.
  - La PALETA decide los colores: fondo de ventana, texto, selección...

Para el modo oscuro usamos el estilo "Fusion" (el multiplataforma de Qt, que sí respeta
la paleta) con una paleta oscura propia. En modo claro volvemos al estilo nativo de
Windows con su paleta normal, para que el programa se vea como siempre.

Windows avisa cuando el usuario cambia entre claro y oscuro (styleHints().colorSchemeChanged):
en modo "Automático" el programa cambia en el momento, sin reiniciar.
"""
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication
from descargador.idioma import N_

AUTOMATICO, CLARO, OSCURO = "automatico", "claro", "oscuro"
TEMAS = {AUTOMATICO: N_("Automático (como Windows)"), CLARO: N_("Claro"), OSCURO: N_("Oscuro")}


def paleta_oscura() -> QPalette:
    """Una QPalette asigna un color a cada "papel" (rol) de la interfaz."""
    p = QPalette()
    fondo, base, texto = QColor(32, 32, 32), QColor(43, 43, 43), QColor(230, 230, 230)
    acento = QColor(66, 133, 244)
    p.setColor(QPalette.Window, fondo)            # fondo de ventanas y diálogos
    p.setColor(QPalette.WindowText, texto)
    p.setColor(QPalette.Base, base)               # fondo de campos de texto, listas, tablas
    p.setColor(QPalette.AlternateBase, QColor(50, 50, 50))
    p.setColor(QPalette.Text, texto)
    p.setColor(QPalette.Button, QColor(45, 45, 45))
    p.setColor(QPalette.ButtonText, texto)
    p.setColor(QPalette.ToolTipBase, QColor(60, 60, 60))
    p.setColor(QPalette.ToolTipText, texto)
    p.setColor(QPalette.PlaceholderText, QColor(140, 140, 140))
    p.setColor(QPalette.Highlight, acento)        # fila seleccionada, barra de progreso
    p.setColor(QPalette.HighlightedText, Qt.white)
    p.setColor(QPalette.Link, acento.lighter(130))
    p.setColor(QPalette.BrightText, Qt.red)
    # Los controles desactivados (p. ej. "Cancelar" sin nada seleccionado) más apagados.
    for rol in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, rol, QColor(110, 110, 110))
    return p


def windows_esta_en_oscuro() -> bool:
    return QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark


def es_oscuro() -> bool:
    """¿Está la aplicación pintada en oscuro AHORA? Lo usan las partes que eligen sus
    propios colores (p. ej. el verde/rojo de "En línea") para que se lean bien."""
    return QApplication.palette().color(QPalette.Window).lightness() < 128


class GestorTema(QObject):
    """Aplica el tema elegido y lo mantiene al día si Windows cambia de claro a oscuro.
    Avisa con la señal `cambiado` para que quien pinte colores propios los repinte."""

    cambiado = Signal()

    def __init__(self, app: QApplication, preferencia: str = AUTOMATICO) -> None:
        super().__init__(app)
        self.app = app
        self.preferencia = preferencia
        # El estilo con el que arrancó Qt (en Windows, el nativo): para volver a él.
        self.estilo_original = app.style().name()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._al_cambiar_windows)
        self.aplicar()

    def elegir(self, preferencia: str) -> None:
        self.preferencia = preferencia
        self.aplicar()

    def aplicar(self) -> None:
        if getattr(self, "_aplicando", False):
            return   # setColorScheme() avisa de un cambio, que nos volvería a llamar
        self._aplicando = True
        try:
            self._aplicar()
        finally:
            self._aplicando = False

    def _aplicar(self) -> None:
        # Le decimos también a Qt qué esquema queremos. Con el estilo de Windows 11, Qt se
        # pone oscuro por su cuenta si Windows lo está; así "Claro" es claro de verdad.
        # Unknown = "no fuerces nada, sigue a Windows". (Solo existe desde Qt 6.8.)
        indicaciones = QGuiApplication.styleHints()
        if hasattr(indicaciones, "setColorScheme"):
            esquema = {CLARO: Qt.ColorScheme.Light, OSCURO: Qt.ColorScheme.Dark}
            indicaciones.setColorScheme(esquema.get(self.preferencia, Qt.ColorScheme.Unknown))

        oscuro = self.preferencia == OSCURO or (
            self.preferencia == AUTOMATICO and windows_esta_en_oscuro())
        if oscuro:
            self.app.setStyle("Fusion")
            self.app.setPalette(paleta_oscura())
        else:
            self.app.setStyle(self.estilo_original)
            self.app.setPalette(self.app.style().standardPalette())
        self.cambiado.emit()

    def _al_cambiar_windows(self, _esquema) -> None:
        if self.preferencia == AUTOMATICO:
            self.aplicar()
