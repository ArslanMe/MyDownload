"""Ventana principal del Descargador.

Barra para pegar el enlace, botón, barra de herramientas y tabla de descargas.
Cada descarga corre en su propio HiloDescarga (ver hilo_descarga.py) y nos avisa
mediante señales.
"""
from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QAction, QCloseEvent, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStyle,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador.config import CARPETA_DESCARGAS
from descargador.motor.descarga import FORMATOS, Progreso, buscar_formato, formatear_velocidad
from descargador.ui.hilo_actualizacion import HiloActualizacion
from descargador.ui.hilo_descarga import HiloDescarga

# Columnas de la tabla. Guardamos los índices en constantes para no usar "números mágicos".
# Gracias a esto, añadir la columna "Formato" solo ha obligado a tocar estas dos líneas:
# todo el código usa COL_PROGRESO, etc., nunca el número a pelo.
COLUMNAS = ["Nombre", "Formato", "Progreso", "Velocidad", "Estado"]
COL_NOMBRE, COL_FORMATO, COL_PROGRESO, COL_VELOCIDAD, COL_ESTADO = range(len(COLUMNAS))

# Clave con la que guardamos la última calidad elegida (ver QSettings más abajo).
AJUSTE_FORMATO = "descarga/formato"

# Cada celda de Qt puede guardar datos "invisibles" además del texto, en distintos
# "roles". Qt.UserRole está reservado para lo que queramos: ahí guardamos el id.
ROL_ID = Qt.UserRole


class VentanaPrincipal(QMainWindow):
    """QMainWindow ya trae barra de menús, barras de herramientas, barra de estado
    y un 'widget central'."""

    def __init__(self, version_yt_dlp: str) -> None:
        super().__init__()
        self.setWindowTitle("Descargador")
        self.resize(800, 450)

        # Cada descarga recibe un id único que no cambia nunca (1, 2, 3...).
        # NO usamos el número de fila: al quitar la fila 0, la antigua fila 1 pasa a
        # ser la 0, y los avisos de su hilo acabarían pintándose en la fila equivocada.
        self.siguiente_id = 1
        # Hilos activos {id: hilo}. ¡Importante! Si no guardamos una referencia,
        # Python podría borrar el objeto QThread mientras sigue corriendo.
        self.hilos: dict[int, HiloDescarga] = {}
        # Descargas que el usuario quiso quitar mientras corrían: las quitamos de la
        # tabla cuando su hilo termine de verdad.
        self.quitar_al_terminar: set[int] = set()

        # 1) Creamos los controles (widgets).
        self.campo_url = QLineEdit()
        self.campo_url.setPlaceholderText("Pega aquí el enlace de YouTube…")
        self.campo_url.setClearButtonEnabled(True)

        # Desplegable de calidad. addItem(texto, dato): el texto es lo que se ve y el
        # "dato" es un objeto cualquiera que va pegado a esa opción; aquí, el Formato.
        self.selector_formato = QComboBox()
        for formato in FORMATOS:
            self.selector_formato.addItem(formato.nombre, formato)
        self.selector_formato.setToolTip("Calidad y formato de las próximas descargas")

        # QSettings guarda preferencias entre sesiones sin que tengamos que elegir archivo:
        # en Windows van al Registro (HKEY_CURRENT_USER\Software\Descargador),
        # en Linux a un .conf y en Android a su almacenamiento propio.
        self.ajustes = QSettings()
        guardado = buscar_formato(self.ajustes.value(AJUSTE_FORMATO, ""))
        self.selector_formato.setCurrentIndex(FORMATOS.index(guardado))

        self.boton_descargar = QPushButton("Descargar")

        self.tabla = QTableWidget(0, len(COLUMNAS))  # 0 filas al principio
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)       # filas enteras
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)    # varias con Ctrl/Mayús
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)        # solo lectura
        self.tabla.verticalHeader().setVisible(False)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(COL_NOMBRE, QHeaderView.Stretch)  # el nombre ocupa lo que sobra
        cabecera.setSectionResizeMode(COL_PROGRESO, QHeaderView.Fixed)  # ancho fijo para la barra
        self.tabla.setColumnWidth(COL_PROGRESO, 160)
        for col in (COL_FORMATO, COL_VELOCIDAD, COL_ESTADO):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        self._crear_acciones()

        # 2) Los colocamos con "layouts" (Qt calcula tamaños y posiciones por nosotros).
        fila_superior = QHBoxLayout()           # horizontal: [campo URL][calidad][botón]
        fila_superior.addWidget(self.campo_url)
        fila_superior.addWidget(self.selector_formato)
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
        # Guardamos la calidad en cuanto el usuario la cambia (no hace falta esperar a salir).
        self.selector_formato.currentIndexChanged.connect(
            lambda: self.ajustes.setValue(AJUSTE_FORMATO, self.selector_formato.currentData().id))
        # Cada vez que cambia la selección, revisamos qué acciones tienen sentido.
        self.tabla.itemSelectionChanged.connect(self._actualizar_acciones)

    def _crear_acciones(self) -> None:
        """Una QAction es una "orden" (texto + icono + atajo + función) que se puede
        poner en varios sitios a la vez: barra de herramientas, menú contextual...
        Si la desactivas, se desactiva en todos los sitios donde aparece."""
        icono = self.style().standardIcon  # iconos que trae Qt, sin archivos extra

        self.accion_cancelar = QAction(icono(QStyle.SP_BrowserStop), "Cancelar", self)
        self.accion_cancelar.setToolTip("Detener las descargas seleccionadas")
        self.accion_cancelar.triggered.connect(self.cancelar_seleccion)

        self.accion_quitar = QAction(icono(QStyle.SP_TrashIcon), "Quitar de la lista", self)
        self.accion_quitar.setToolTip("Quitar de la lista (los archivos ya descargados no se borran)")
        self.accion_quitar.setShortcut(QKeySequence.Delete)  # tecla Supr
        # Sin esto, pulsar Supr en el campo de la URL quitaría descargas en vez de borrar
        # una letra. WidgetShortcut = el atajo solo funciona si la TABLA tiene el foco.
        self.accion_quitar.setShortcutContext(Qt.WidgetShortcut)
        self.accion_quitar.triggered.connect(self.quitar_seleccion)

        self.accion_abrir_carpeta = QAction(icono(QStyle.SP_DirOpenIcon), "Abrir carpeta", self)
        self.accion_abrir_carpeta.setToolTip(str(CARPETA_DESCARGAS))
        self.accion_abrir_carpeta.triggered.connect(self.abrir_carpeta)

        barra = self.addToolBar("Acciones")
        barra.setMovable(False)
        barra.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)  # icono + texto
        barra.addAction(self.accion_cancelar)
        barra.addAction(self.accion_quitar)
        barra.addSeparator()
        barra.addAction(self.accion_abrir_carpeta)

        # Menú del botón derecho en la tabla: con ActionsContextMenu, Qt construye el
        # menú solo, a partir de las acciones que le añadimos al widget.
        self.tabla.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.tabla.addActions([self.accion_cancelar, self.accion_quitar])

        self._actualizar_acciones()

    # ---- Acciones del usuario ----

    def al_pulsar_descargar(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            self.statusBar().showMessage("Primero pega un enlace", 3000)  # 3000 ms
            return

        # currentData() devuelve el "dato" que pegamos a la opción elegida: el Formato.
        formato = self.selector_formato.currentData()

        id_descarga = self.siguiente_id
        self.siguiente_id += 1
        self.agregar_fila(id_descarga, url, formato.nombre)
        self.campo_url.clear()

        CARPETA_DESCARGAS.mkdir(parents=True, exist_ok=True)
        hilo = HiloDescarga(id_descarga, url, CARPETA_DESCARGAS, formato)
        # Conectamos las señales del hilo con métodos de la ventana. Como el hilo emite
        # desde otro hilo, Qt pone cada aviso "en cola" y lo ejecuta en el hilo principal.
        hilo.progreso.connect(self.al_progresar)
        hilo.completado.connect(self.al_completar)
        hilo.fallido.connect(self.al_fallar)
        hilo.finished.connect(lambda: self.al_terminar_hilo(id_descarga))  # señal de QThread
        self.hilos[id_descarga] = hilo
        hilo.start()  # ¡start(), no run()! start() crea el hilo y él llama a run()

        self._poner_estado(id_descarga, "Conectando…")
        self.statusBar().showMessage(f"Guardando en {CARPETA_DESCARGAS}", 5000)

    def cancelar_seleccion(self) -> None:
        for id_descarga in self._ids_seleccionados():
            hilo = self.hilos.get(id_descarga)
            if hilo is not None and not hilo.cancelando:
                hilo.cancelar()
                self._poner_estado(id_descarga, "Cancelando…")
        self._actualizar_acciones()

    def quitar_seleccion(self) -> None:
        for id_descarga in self._ids_seleccionados():
            hilo = self.hilos.get(id_descarga)
            if hilo is None:
                # Ya terminó: la quitamos al momento.
                self.tabla.removeRow(self._fila_de(id_descarga))
            else:
                # Sigue corriendo: no podemos quitar la fila aún (el hilo seguiría
                # mandando avisos). La cancelamos y la quitamos cuando el hilo acabe.
                hilo.cancelar()
                self.quitar_al_terminar.add(id_descarga)
                self._poner_estado(id_descarga, "Quitando…")
        self._actualizar_acciones()

    def abrir_carpeta(self) -> None:
        CARPETA_DESCARGAS.mkdir(parents=True, exist_ok=True)
        # QDesktopServices pide al sistema que abra la URL con el programa por defecto:
        # para una carpeta, el Explorador de archivos en Windows.
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(CARPETA_DESCARGAS)))

    # ---- Slots: se ejecutan en el hilo principal, así que AQUÍ sí podemos tocar la tabla ----

    def al_actualizar_yt_dlp(self, version: str) -> None:
        # La versión en uso no cambia hasta reiniciar (ver actualizador.py), así que
        # lo decimos claramente en vez de fingir que ya está aplicada.
        self.etiqueta_version.setText(f"{self.etiqueta_version.text()} → {version} al reiniciar")
        self.statusBar().showMessage(
            f"yt-dlp {version} descargado. Se usará la próxima vez que abras el programa.", 10000)

    def al_progresar(self, id_descarga: int, p: Progreso) -> None:
        fila = self._fila_de(id_descarga)
        hilo = self.hilos.get(id_descarga)
        if fila is None or hilo is None or hilo.cancelando:
            return  # no pisamos el "Cancelando…" con avisos que ya venían de camino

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

    def al_completar(self, id_descarga: int) -> None:
        fila = self._fila_de(id_descarga)
        if fila is None:
            return
        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        barra.setRange(0, 100)
        barra.setValue(100)
        self.tabla.item(fila, COL_VELOCIDAD).setText("—")
        self.tabla.item(fila, COL_ESTADO).setText("Completado")

    def al_fallar(self, id_descarga: int, mensaje: str) -> None:
        fila = self._fila_de(id_descarga)
        if fila is None:
            return
        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        if barra.maximum() == 0:        # si estaba en modo "ocupada", la paramos
            barra.setRange(0, 100)
        self.tabla.item(fila, COL_VELOCIDAD).setText("—")
        estado = self.tabla.item(fila, COL_ESTADO)
        estado.setText("Cancelada" if mensaje == "Cancelada" else "Error")
        estado.setToolTip(mensaje)      # el detalle aparece al pasar el ratón

    def al_terminar_hilo(self, id_descarga: int) -> None:
        hilo = self.hilos.pop(id_descarga)
        hilo.deleteLater()  # pedimos a Qt que libere el objeto cuando sea seguro
        if id_descarga in self.quitar_al_terminar:
            self.quitar_al_terminar.discard(id_descarga)
            fila = self._fila_de(id_descarga)
            if fila is not None:
                self.tabla.removeRow(fila)
        self._actualizar_acciones()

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

    # ---- Utilidades de la tabla ----

    def agregar_fila(self, id_descarga: int, nombre: str, formato: str) -> None:
        """Añade una descarga al final de la tabla."""
        fila = self.tabla.rowCount()
        self.tabla.insertRow(fila)

        item_nombre = QTableWidgetItem(nombre)
        item_nombre.setData(ROL_ID, id_descarga)  # el id viaja "escondido" en la celda
        self.tabla.setItem(fila, COL_NOMBRE, item_nombre)
        self.tabla.setItem(fila, COL_FORMATO, QTableWidgetItem(formato))

        barra = QProgressBar()        # un widget de verdad dentro de una celda
        barra.setRange(0, 100)
        barra.setValue(0)
        self.tabla.setCellWidget(fila, COL_PROGRESO, barra)

        self.tabla.setItem(fila, COL_VELOCIDAD, QTableWidgetItem("—"))
        self.tabla.setItem(fila, COL_ESTADO, QTableWidgetItem("En espera"))

    def _fila_de(self, id_descarga: int) -> int | None:
        """¿En qué fila está ahora la descarga `id_descarga`? None si ya se quitó.
        Recorrer la tabla es instantáneo con decenas o cientos de filas."""
        for fila in range(self.tabla.rowCount()):
            if self.tabla.item(fila, COL_NOMBRE).data(ROL_ID) == id_descarga:
                return fila
        return None

    def _ids_seleccionados(self) -> list[int]:
        filas = self.tabla.selectionModel().selectedRows()  # una entrada por fila
        return [self.tabla.item(i.row(), COL_NOMBRE).data(ROL_ID) for i in filas]

    def _poner_estado(self, id_descarga: int, texto: str) -> None:
        fila = self._fila_de(id_descarga)
        if fila is not None:
            self.tabla.item(fila, COL_ESTADO).setText(texto)

    def _actualizar_acciones(self) -> None:
        """Activa o desactiva los botones según lo que haya seleccionado.
        Un botón gris que no hace nada es más claro que uno que falla al pulsarlo."""
        ids = self._ids_seleccionados()
        cancelables = [i for i in ids if i in self.hilos and not self.hilos[i].cancelando]
        self.accion_cancelar.setEnabled(bool(cancelables))
        self.accion_quitar.setEnabled(bool(ids))
