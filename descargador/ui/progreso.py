"""Ventana de progreso de una descarga, como la de IDM, con los trozos de cada conexión.

    ┌ 45% · instalador.exe ──────────────────────────────────────────────┐
    │ Estado: Descargando · 8 conexiones   Tamaño: 120 MB   Reanudable: Sí │
    │ [██████▒▒▒░░░|█████▒▒░░░░|████████▒░|██▒░░░░░░░|...]  <- BarraTrozos │
    │  N  Inicio     Fin       Descargado   %    Estado                   │
    │  1  0 B        15 MB     15 MB      100%  Terminado                 │
    │  2  15 MB      30 MB     6 MB        40%  Descargando               │
    └─────────────────────────────────────────── [Cancelar] [Cerrar] ─────┘

No descarga nada: la ventana principal le pasa cada aviso de progreso (actualizar()).
"""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador.historial import ESTADOS, Descarga
from descargador.motor.capturador import formatear_tamano
from descargador.motor.descarga import Progreso, formatear_tiempo, formatear_velocidad
from descargador.idioma import N_, tr


class BarraTrozos(QWidget):
    """Una barra que dibuja el archivo entero y, encima, lo bajado de cada trozo.

    Un widget propio se dibuja en paintEvent(): Qt lo llama cada vez que hay que pintarlo
    (al aparecer, al cambiar de tamaño, o cuando nosotros llamamos a update()). Dentro,
    un QPainter es el "pincel": rectángulos, líneas, colores...
    """

    def __init__(self) -> None:
        super().__init__()
        self.trozos: tuple = ()
        self.total = 0
        self.fraccion = 0.0      # para descargas sin trozos: cuánto lleva (0 a 1)
        self.setMinimumHeight(26)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def poner(self, trozos: tuple | None, total: int | None, fraccion: float) -> None:
        self.trozos, self.total, self.fraccion = trozos or (), total or 0, fraccion
        self.update()   # "píntate cuando puedas": Qt llamará a paintEvent

    def paintEvent(self, _evento) -> None:
        pincel = QPainter(self)
        paleta = self.palette()
        acento = paleta.color(QPalette.Highlight)            # el azul del tema (claro u oscuro)
        pendiente = paleta.color(QPalette.Base)
        en_marcha = QColor(acento)
        en_marcha.setAlpha(110)                               # el mismo azul, más transparente
        marco = paleta.color(QPalette.Mid)

        ancho, alto = self.width() - 1, self.height() - 1
        pincel.fillRect(QRectF(0, 0, ancho, alto), pendiente)
        if self.trozos and self.total:
            escala = ancho / self.total                       # píxeles por byte
            for inicio, fin, hecho, ocupado in self.trozos:
                x = inicio * escala
                # Lo bajado de este trozo, en azul sólido...
                pincel.fillRect(QRectF(x, 0, hecho * escala, alto), acento)
                # ...y si una conexión lo está bajando ahora, lo que le falta en azul claro.
                if ocupado and hecho < fin - inicio:
                    pincel.fillRect(QRectF(x + hecho * escala, 0, (fin - inicio - hecho) * escala,
                                           alto), en_marcha)
                pincel.setPen(marco)
                pincel.drawLine(int(x), 0, int(x), alto)      # una raya entre trozos
        else:
            pincel.fillRect(QRectF(0, 0, ancho * self.fraccion, alto), acento)
        pincel.setPen(marco)
        pincel.drawRect(0, 0, ancho, alto)
        pincel.end()


class DialogoProgreso(QDialog):
    cancelar = Signal()     # el usuario pulsó "Cancelar descarga"

    COLUMNAS = [N_("N"), N_("Inicio"), N_("Fin"), N_("Descargado"), "%", N_("Estado")]

    def __init__(self, d: Descarga, padre=None) -> None:
        super().__init__(padre)
        # Qt.Window: una ventana normal e independiente (se puede dejar detrás de la
        # principal y tener varias abiertas), no un diálogo que bloquea.
        self.setWindowFlag(Qt.Window, True)
        self.d = d

        self.nombre = QLabel()
        self.nombre.setWordWrap(True)
        fuente = self.nombre.font()
        fuente.setBold(True)
        self.nombre.setFont(fuente)
        self.url = QLabel(d.url)
        self.url.setTextInteractionFlags(Qt.TextSelectableByMouse)   # se puede copiar
        self.url.setWordWrap(True)
        self.estado, self.tamano, self.bajado = QLabel(), QLabel(), QLabel()
        self.velocidad, self.restante, self.reanudable = QLabel(), QLabel(), QLabel()

        datos = QFormLayout()
        datos.addRow(tr("Enlace:"), self.url)
        datos.addRow(tr("Estado:"), self.estado)
        datos.addRow(tr("Tamaño:"), self.tamano)
        datos.addRow(tr("Descargado:"), self.bajado)
        datos.addRow(tr("Velocidad:"), self.velocidad)
        datos.addRow(tr("Tiempo restante:"), self.restante)
        datos.addRow(tr("Reanudable:"), self.reanudable)

        self.barra = BarraTrozos()
        self.tabla = QTableWidget(0, len(self.COLUMNAS))
        self.tabla.setHorizontalHeaderLabels([tr(c) for c in self.COLUMNAS])
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionMode(QAbstractItemView.NoSelection)
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)

        self.boton_cancelar = QPushButton(tr("Cancelar descarga"))
        self.boton_cancelar.clicked.connect(self.cancelar)
        cerrar = QPushButton(tr("Cerrar"))
        cerrar.clicked.connect(self.close)     # cerrar esta ventana NO para la descarga
        botones = QHBoxLayout()
        botones.addStretch()
        botones.addWidget(self.boton_cancelar)
        botones.addWidget(cerrar)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(self.nombre)
        disposicion.addLayout(datos)
        disposicion.addWidget(QLabel(tr("Trozos que baja cada conexión:")))
        disposicion.addWidget(self.barra)
        disposicion.addWidget(self.tabla)
        disposicion.addLayout(botones)
        self.resize(560, 480)
        self.mostrar_estado(d.estado)

    def actualizar(self, p: Progreso) -> None:
        """Un aviso de progreso de la descarga: lo pintamos todo."""
        porcentaje = p.porcentaje or 0
        self.setWindowTitle(f"{porcentaje:.0f}% · {p.titulo or self.d.nombre}")
        self.nombre.setText(p.titulo or self.d.nombre)
        conexiones = tr(" · {n} conexiones", n=p.conexiones) if p.conexiones > 1 else ""
        texto = (tr("Procesando…") if p.estado == "procesando"
                 else tr("Descargando {parte}", parte=tr(p.parte) if p.parte else "").strip())
        self.estado.setText(texto + conexiones)
        self.tamano.setText(formatear_tamano(p.total))
        bajado = sum(t[2] for t in p.trozos) if p.trozos else (
            int(p.total * porcentaje / 100) if p.total else None)
        self.bajado.setText(f"{formatear_tamano(bajado)} ({porcentaje:.1f}%)")
        self.velocidad.setText(formatear_velocidad(p.velocidad))
        self.restante.setText(formatear_tiempo(p.eta))
        if p.trozos:
            self.reanudable.setText(tr("Sí: si se corta, sigue por donde iba"))
        elif p.directo:
            self.reanudable.setText(tr("No: el servidor no permite pedir trozos"))
        else:
            self.reanudable.setText(tr("Sí (lo gestiona yt-dlp)"))
        self.barra.poner(p.trozos, p.total, porcentaje / 100)
        self._pintar_tabla(p.trozos)

    def mostrar_estado(self, estado: str) -> None:
        """Estado final o en espera (sin datos de progreso)."""
        self.setWindowTitle(f"{tr(ESTADOS[estado])} · {self.d.nombre}")
        self.nombre.setText(self.d.nombre)
        if estado != "activa":
            self.estado.setText(tr(ESTADOS[estado]) + (f": {self.d.mensaje}" if self.d.mensaje else ""))
            self.velocidad.setText("—")
            self.restante.setText("—")
            if self.d.tamano:
                self.tamano.setText(formatear_tamano(self.d.tamano))
            if estado == "completada":
                self.barra.poner(None, None, 1.0)
        self.boton_cancelar.setEnabled(estado in ("activa", "en_cola", "esperando"))

    def _pintar_tabla(self, trozos: tuple | None) -> None:
        trozos = trozos or ()
        self.tabla.setRowCount(len(trozos))
        for fila, (inicio, fin, hecho, ocupado) in enumerate(trozos):
            tamano = fin - inicio
            if hecho >= tamano:
                estado = "Terminado"
            elif ocupado:
                estado = "Descargando"
            else:
                estado = "En espera"
            valores = [str(fila + 1), formatear_tamano(inicio), formatear_tamano(fin),
                       formatear_tamano(hecho), f"{hecho * 100 / tamano:.0f}%" if tamano else "—",
                       estado]
            for col, valor in enumerate(valores):
                item = self.tabla.item(fila, col)
                if item is None:
                    item = QTableWidgetItem()
                    item.setTextAlignment(Qt.AlignCenter)
                    self.tabla.setItem(fila, col, item)
                item.setText(valor)
