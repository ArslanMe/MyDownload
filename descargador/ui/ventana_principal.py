"""Ventana principal del Descargador.

De momento solo es la "carcasa": barra para pegar el enlace, botón y tabla de descargas.
Todavía NO descarga; eso lo conectaremos en el siguiente paso con un hilo (QThread),
porque yt-dlp bloquea y, si lo llamamos aquí directamente, la ventana se congelaría.
"""
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

# Columnas de la tabla. Guardamos los índices en constantes para no usar "números mágicos".
COLUMNAS = ["Nombre", "Progreso", "Velocidad", "Estado"]
COL_NOMBRE, COL_PROGRESO, COL_VELOCIDAD, COL_ESTADO = range(len(COLUMNAS))


class VentanaPrincipal(QMainWindow):
    """QMainWindow ya trae barra de menús, barra de estado y un 'widget central'."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Descargador")
        self.resize(800, 450)

        # 1) Creamos los controles (widgets).
        self.campo_url = QLineEdit()
        self.campo_url.setPlaceholderText("Pega aquí el enlace de YouTube…")
        self.campo_url.setClearButtonEnabled(True)

        self.boton_descargar = QPushButton("Descargar")

        self.tabla = QTableWidget(0, len(COLUMNAS))  # 0 filas al principio
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)   # seleccionar filas enteras
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)    # solo lectura
        self.tabla.verticalHeader().setVisible(False)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(COL_NOMBRE, QHeaderView.Stretch)  # el nombre ocupa lo que sobra
        cabecera.setSectionResizeMode(COL_PROGRESO, QHeaderView.Fixed)  # ancho fijo para la barra
        self.tabla.setColumnWidth(COL_PROGRESO, 160)
        for col in (COL_VELOCIDAD, COL_ESTADO):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        # 2) Los colocamos con "layouts" (Qt calcula tamaños y posiciones por nosotros).
        fila_superior = QHBoxLayout()           # horizontal: [campo URL][botón]
        fila_superior.addWidget(self.campo_url)
        fila_superior.addWidget(self.boton_descargar)

        disposicion = QVBoxLayout()             # vertical: fila superior encima de la tabla
        disposicion.addLayout(fila_superior)
        disposicion.addWidget(self.tabla)

        central = QWidget()
        central.setLayout(disposicion)
        self.setCentralWidget(central)

        self.statusBar().showMessage("Listo")

        # 3) Conectamos señales -> slots: "cuando pase X, llama a esta función".
        self.boton_descargar.clicked.connect(self.al_pulsar_descargar)
        self.campo_url.returnPressed.connect(self.al_pulsar_descargar)  # Enter también sirve

    def al_pulsar_descargar(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            self.statusBar().showMessage("Primero pega un enlace", 3000)  # 3000 ms
            return

        self.agregar_fila(url)
        self.campo_url.clear()
        self.statusBar().showMessage("Añadido a la lista (la descarga real llega en el paso 2)", 3000)

    def agregar_fila(self, nombre: str) -> int:
        """Añade una descarga a la tabla y devuelve su número de fila."""
        fila = self.tabla.rowCount()
        self.tabla.insertRow(fila)

        self.tabla.setItem(fila, COL_NOMBRE, QTableWidgetItem(nombre))

        barra = QProgressBar()        # un widget de verdad dentro de una celda
        barra.setRange(0, 100)
        barra.setValue(0)
        self.tabla.setCellWidget(fila, COL_PROGRESO, barra)

        self.tabla.setItem(fila, COL_VELOCIDAD, QTableWidgetItem("—"))
        self.tabla.setItem(fila, COL_ESTADO, QTableWidgetItem("En espera"))
        return fila
