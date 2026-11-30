"""Ventana principal del Descargador.

Barra para pegar el enlace, botón y tabla de descargas. Cada descarga corre en su
propio HiloDescarga (ver hilo_descarga.py) y nos avisa mediante señales.
"""
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador.config import CARPETA_DESCARGAS
from descargador.motor.descarga import Progreso, formatear_velocidad
from descargador.ui.hilo_actualizacion import HiloActualizacion
from descargador.ui.hilo_descarga import HiloDescarga

# Columnas de la tabla. Guardamos los índices en constantes para no usar "números mágicos".
COLUMNAS = ["Nombre", "Progreso", "Velocidad", "Estado"]
COL_NOMBRE, COL_PROGRESO, COL_VELOCIDAD, COL_ESTADO = range(len(COLUMNAS))


class VentanaPrincipal(QMainWindow):
    """QMainWindow ya trae barra de menús, barra de estado y un 'widget central'."""

    def __init__(self, version_yt_dlp: str) -> None:
        super().__init__()
        self.setWindowTitle("Descargador")
        self.resize(800, 450)

        # Guardamos los hilos activos {fila: hilo}. ¡Importante! Si no guardamos una
        # referencia, Python podría borrar el objeto QThread mientras sigue corriendo.
        self.hilos: dict[int, HiloDescarga] = {}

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

        # Etiqueta "permanente" a la derecha de la barra de estado: los mensajes
        # temporales de showMessage() aparecen a la izquierda y no la tapan.
        self.etiqueta_version = QLabel(f"yt-dlp {version_yt_dlp}")
        self.statusBar().addPermanentWidget(self.etiqueta_version)

        # Buscamos actualizaciones de yt-dlp en segundo plano nada más abrir.
        self.hilo_actualizacion = HiloActualizacion(version_yt_dlp)
        self.hilo_actualizacion.actualizado.connect(self.al_actualizar_yt_dlp)
        self.hilo_actualizacion.al_dia.connect(
            lambda: self.statusBar().showMessage("yt-dlp está al día", 5000))
        self.hilo_actualizacion.fallido.connect(
            lambda error: self.statusBar().showMessage(
                f"No se pudo buscar actualizaciones de yt-dlp: {error}", 8000))
        self.hilo_actualizacion.start()

        # 3) Conectamos señales -> slots: "cuando pase X, llama a esta función".
        self.boton_descargar.clicked.connect(self.al_pulsar_descargar)
        self.campo_url.returnPressed.connect(self.al_pulsar_descargar)  # Enter también sirve

    def al_pulsar_descargar(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            self.statusBar().showMessage("Primero pega un enlace", 3000)  # 3000 ms
            return

        fila = self.agregar_fila(url)
        self.campo_url.clear()

        CARPETA_DESCARGAS.mkdir(parents=True, exist_ok=True)
        hilo = HiloDescarga(fila, url, CARPETA_DESCARGAS)
        # Conectamos las señales del hilo con métodos de la ventana. Como el hilo emite
        # desde otro hilo, Qt pone cada aviso "en cola" y lo ejecuta en el hilo principal.
        hilo.progreso.connect(self.al_progresar)
        hilo.completado.connect(self.al_completar)
        hilo.fallido.connect(self.al_fallar)
        hilo.finished.connect(lambda: self.al_terminar_hilo(fila))  # señal propia de QThread
        self.hilos[fila] = hilo
        hilo.start()  # ¡start(), no run()! start() crea el hilo y él llama a run()

        self.tabla.item(fila, COL_ESTADO).setText("Conectando…")
        self.statusBar().showMessage(f"Guardando en {CARPETA_DESCARGAS}", 5000)

    # ---- Slots: se ejecutan en el hilo principal, así que AQUÍ sí podemos tocar la tabla ----

    def al_actualizar_yt_dlp(self, version: str) -> None:
        # La versión en uso no cambia hasta reiniciar (ver actualizador.py), así que
        # lo decimos claramente en vez de fingir que ya está aplicada.
        self.etiqueta_version.setText(f"{self.etiqueta_version.text()} → {version} al reiniciar")
        self.statusBar().showMessage(
            f"yt-dlp {version} descargado. Se usará la próxima vez que abras el programa.", 10000)

    def al_progresar(self, fila: int, p: Progreso) -> None:
        if p.titulo:
            self.tabla.item(fila, COL_NOMBRE).setText(p.titulo)

        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        if p.porcentaje is None:
            barra.setRange(0, 0)        # rango 0-0 = barra "ocupada" que va y viene
        else:
            barra.setRange(0, 100)
            barra.setValue(int(p.porcentaje))

        self.tabla.item(fila, COL_VELOCIDAD).setText(formatear_velocidad(p.velocidad))

        if p.estado == "descargando":
            texto = f"Descargando {p.parte}".strip()
        else:
            texto = "Procesando…"   # p. ej. FFmpeg uniendo vídeo y audio
        self.tabla.item(fila, COL_ESTADO).setText(texto)

    def al_completar(self, fila: int) -> None:
        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        barra.setRange(0, 100)
        barra.setValue(100)
        self.tabla.item(fila, COL_VELOCIDAD).setText("—")
        self.tabla.item(fila, COL_ESTADO).setText("Completado")

    def al_fallar(self, fila: int, mensaje: str) -> None:
        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        if barra.maximum() == 0:        # si estaba en modo "ocupada", la paramos
            barra.setRange(0, 100)
        self.tabla.item(fila, COL_VELOCIDAD).setText("—")
        estado = self.tabla.item(fila, COL_ESTADO)
        estado.setText("Cancelada" if mensaje == "Cancelada" else "Error")
        estado.setToolTip(mensaje)      # el detalle aparece al pasar el ratón

    def al_terminar_hilo(self, fila: int) -> None:
        hilo = self.hilos.pop(fila)
        hilo.deleteLater()  # pedimos a Qt que libere el objeto cuando sea seguro

    def closeEvent(self, evento: QCloseEvent) -> None:
        """Qt llama a este método al cerrar la ventana. Si hay descargas en curso,
        preguntamos; si el usuario acepta, las cancelamos y esperamos a que paren
        (cerrar con hilos vivos haría que el programa se cerrara de golpe)."""
        if self.hilos:
            respuesta = QMessageBox.question(
                self,
                "Descargas en curso",
                f"Hay {len(self.hilos)} descarga(s) en curso. ¿Cancelarlas y salir?",
            )
            if respuesta != QMessageBox.Yes:
                evento.ignore()  # no se cierra
                return
            for hilo in self.hilos.values():
                hilo.cancelar()
            for hilo in list(self.hilos.values()):
                hilo.wait()      # bloquea hasta que el hilo termina

        # El hilo de actualización no se puede cancelar a mitad de una descarga de red.
        # Le damos 3 s; si sigue, lo cortamos. No pasa nada: descarga a un ".part" que
        # nunca se usa, y activar() lo borra en el próximo arranque.
        if not self.hilo_actualizacion.wait(3000):
            self.hilo_actualizacion.terminate()
            self.hilo_actualizacion.wait()
        evento.accept()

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
