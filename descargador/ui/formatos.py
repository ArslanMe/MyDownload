"""Botón "Formatos…": ver los formatos concretos de un vídeo y elegir uno.

    ┌ Formatos de «Me at the zoo» ───────────────────────────────────┐
    │ Tipo          Resolución  Códecs        Contenedor  Tamaño  ID │
    │ Solo vídeo    1080p60     vp09          webm        85 MB  303 │
    │ Vídeo + audio 360p        avc1 + mp4a   mp4         12 MB   18 │
    │ Solo audio    —           opus          webm         3 MB  251 │
    └────────────────────────────────────────── [Descargar] [Cancelar] ┘

Consultar los formatos tarda unos segundos (yt-dlp analiza la página): lo hace un
hilo (HiloFormatos) para que la ventana no se congele, igual que las demás consultas.
"""
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from descargador.motor.capturador import formatear_tamano
from descargador.motor.descarga import FormatoDisponible, listar_formatos
from descargador.idioma import N_, tr


class HiloFormatos(QThread):
    listo = Signal(str, object)      # título, lista de FormatoDisponible
    fallido = Signal(str)

    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def run(self) -> None:
        try:
            titulo, formatos = listar_formatos(self.url)
        except Exception as error:  # noqa: BLE001 - se muestra al usuario
            texto = str(error).replace("ERROR: ", "").strip() or type(error).__name__
            self.fallido.emit(texto.splitlines()[0])
        else:
            self.listo.emit(titulo, formatos)


class DialogoFormatos(QDialog):
    COLUMNAS = [N_("Tipo"), N_("Resolución"), N_("Códecs"), N_("Contenedor"), N_("Tamaño"),
                N_("Bitrate"), N_("ID")]

    def __init__(self, titulo: str, formatos: list[FormatoDisponible], padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr('Formatos de «{titulo}»', titulo=titulo))
        self.formatos = formatos

        self.tabla = QTableWidget(len(formatos), len(self.COLUMNAS))
        self.tabla.setHorizontalHeaderLabels([tr(c) for c in self.COLUMNAS])
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)   # uno solo
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.verticalHeader().setVisible(False)
        for fila, f in enumerate(formatos):
            bitrate = f"{f.bitrate:.0f} kbit/s" if f.bitrate else "—"
            valores = [f.tipo, f.resolucion, f.codecs, f.contenedor,
                       formatear_tamano(f.tamano), bitrate, f.id]
            for col, valor in enumerate(valores):
                item = QTableWidgetItem(valor)
                if col in (4, 5):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.tabla.setItem(fila, col, item)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        if formatos:
            self.tabla.selectRow(0)    # el primero es el de más calidad
        # Doble clic en una fila = elegirla y aceptar.
        self.tabla.cellDoubleClicked.connect(lambda *_: self.accept())

        nota = QLabel(tr("Los formatos «Solo vídeo» no llevan sonido: se les añade el mejor audio "
                      "y se unen en un MP4. Los «Solo audio» se guardan tal cual (sin convertir a MP3)."))
        nota.setWordWrap(True)
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.button(QDialogButtonBox.Ok).setText(tr("Descargar este"))
        botones.accepted.connect(self.accept)
        botones.rejected.connect(self.reject)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(self.tabla)
        disposicion.addWidget(nota)
        disposicion.addWidget(botones)
        self.resize(720, 460)

    def elegido(self) -> FormatoDisponible | None:
        filas = self.tabla.selectionModel().selectedRows()
        return self.formatos[filas[0].row()] if filas else None
