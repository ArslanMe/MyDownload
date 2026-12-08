"""Ventana principal del Descargador.

Barra para pegar el enlace, botón, barra de herramientas y tabla de descargas.

Flujo de una descarga:
  1. El usuario pulsa Descargar. Si es una lista, HiloAnalisis lee su índice y cada
     vídeo se convierte en una descarga independiente.
  2. Cada descarga entra en la COLA (estado "En cola").
  3. Mientras haya hueco (menos de N descargas activas), la primera de la cola sale y
     arranca su propio HiloDescarga, que nos avisa mediante señales.
  4. Cuando un hilo termina, queda un hueco libre y arranca la siguiente de la cola.

La lista completa se guarda en disco (historial.py) y se recupera al abrir.
"""
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import QItemSelectionModel, QPointF, QProcess, QSettings, Qt, QThread, QTimer, QUrl
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QDesktopServices,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador import (
    __version__,
    actualizacion_programa,
    categorias,
    historial,
    instalacion,
    programador,
    sistema,
)
from descargador.entorno import EMPAQUETADO
from descargador.config import CARPETA_DESCARGAS
from descargador.historial import ESTADOS, REINTENTABLES, Descarga
from descargador.motor.descarga import (
    FORMATOS,
    OPCIONES_VIDEO,
    Formato,
    Progreso,
    buscar_formato,
    descartar_parcial,
    es_error_definitivo,
    es_sitio_de_video,
    formatear_tiempo,
    formatear_velocidad,
    formato_elegido,
    id_de_video,
)
from descargador.motor import archivo
from descargador.motor.archivo import Sesion
from descargador.motor.limitador import LIMITADOR
from descargador.ui.opciones import DialogoOpciones, ValoresOpciones
from descargador.ui.programador import DialogoCuentaAtras, DialogoProgramador
from descargador.motor.listas import Lista, carpeta_para_lista, tipo_enlace
from descargador.ui import tema
from descargador.ui.bandeja import Bandeja
from descargador.ui.capturador import PanelCapturador
from descargador.ui.hilo_actualizacion import HiloActualizacion
from descargador.ui.hilo_analisis import HiloAnalisis
from descargador.ui.acerca import DialogoAcercaDe
from descargador.ui.actualizacion import DialogoVersionNueva, HiloBuscarVersion
from descargador.motor.descomprimir import (
    ErrorDescompresion,
    OpcionesDescompresion,
    clave_de_grupo,
    es_comprimido,
    partes_de,
)
from descargador.ui.ayuda import DialogoAyuda
from descargador.ui.contrasena import DialogoContrasena
from descargador.ui.hilo_descompresion import HiloDescompresion
from descargador.ui.extension import DialogoExtension
from descargador.ui.puente import PuenteQt
from descargador.ui.huella import DialogoHuella
from descargador.ui.formatos import DialogoFormatos, HiloFormatos
from descargador.ui.progreso import DialogoProgreso
from descargador.ui.hilo_descarga import HiloDescarga
from descargador.motor.capturador import TIPO_LISTA, formatear_tamano
from descargador.idioma import N_, tr

# Columnas de la tabla. Guardamos los índices en constantes para no usar "números mágicos".
# Gracias a esto, añadir la columna "Formato" solo ha obligado a tocar estas dos líneas:
# todo el código usa COL_PROGRESO, etc., nunca el número a pelo.
COLUMNAS = [N_("Nombre"), N_("Tamaño"), N_("Progreso"), N_("Velocidad"), N_("Restante"),
            N_("Estado"), N_("Formato"), N_("Añadido")]
(COL_NOMBRE, COL_TAMANO, COL_PROGRESO, COL_VELOCIDAD, COL_RESTANTE, COL_ESTADO, COL_FORMATO,
 COL_ANADIDO) = range(len(COLUMNAS))

# Dato "invisible" de cada celda con el que se ORDENA la columna: un número (bytes,
# porcentaje, segundos) o un texto ISO de fecha. Si no, "9 MB" iría antes que "10 MB"
# (ordenando como texto, "9" > "1").
ROL_ORDEN = Qt.UserRole + 1


class ItemOrdenable(QTableWidgetItem):
    """Una celda que se ordena por su dato ROL_ORDEN en vez de por su texto.

    Qt ordena comparando celdas con el operador "<". En Python, "<" llama al método
    __lt__ ("less than"): si lo redefinimos, decidimos cómo se ordena."""

    def __lt__(self, otra: QTableWidgetItem) -> bool:
        a, b = self.data(ROL_ORDEN), otra.data(ROL_ORDEN)
        if a is None or b is None:
            return super().__lt__(otra)          # sin dato: por el texto, como siempre
        return a < b


def icono_documento() -> QIcon:
    """Una hoja con la esquina doblada y renglones de texto, dibujada con QPainter (así no
    hace falta ningún archivo de imagen). Se dibuja a 32 px y Qt la reduce si hace falta."""
    imagen = QPixmap(32, 32)
    imagen.fill(Qt.transparent)
    pintor = QPainter(imagen)
    pintor.setRenderHint(QPainter.Antialiasing)
    borde, doblez = QColor("#5f6b7a"), 9
    # La hoja: un rectángulo al que le falta la esquina de arriba a la derecha.
    hoja = QPolygonF([QPointF(6, 2), QPointF(26 - doblez, 2), QPointF(26, 2 + doblez),
                      QPointF(26, 30), QPointF(6, 30)])
    pintor.setPen(QPen(borde, 1.5))
    pintor.setBrush(QColor("#ffffff"))
    pintor.drawPolygon(hoja)
    # La esquina doblada.
    pintor.setBrush(QColor("#d5dbe3"))
    pintor.drawPolygon(QPolygonF([QPointF(26 - doblez, 2), QPointF(26 - doblez, 2 + doblez),
                                  QPointF(26, 2 + doblez)]))
    # Los renglones, en azul.
    pintor.setPen(QPen(QColor("#2f6fd6"), 2))
    for y, ancho in ((14, 14), (19, 14), (24, 9)):
        pintor.drawLine(QPointF(10, y), QPointF(10 + ancho, y))
    pintor.end()
    return QIcon(imagen)


def formatear_fecha(iso: str) -> str:
    """ "2026-12-01T10:30:00" -> "01/12/2026 10:30" """
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return ""

# Claves con las que guardamos las preferencias (ver QSettings más abajo).
AJUSTE_FORMATO = "descarga/formato"
AJUSTE_CARPETA = "descarga/carpeta"
AJUSTE_SIMULTANEAS = "descarga/simultaneas"
AJUSTE_CONEXIONES = "descarga/conexiones"
AJUSTE_REINTENTOS = "reintentos/maximo"
AJUSTE_ESPERA = "reintentos/espera"
AJUSTE_LIMITAR = "limitador/activo"
AJUSTE_LIMITE_KB = "limitador/kb_por_segundo"
AJUSTE_TEMA = "apariencia/tema"
AJUSTE_BANDEJA = "bandeja/al_cerrar"
AJUSTE_AVISAR = "bandeja/avisar"
AJUSTE_BANDEJA_EXPLICADA = "bandeja/explicada"
AJUSTE_CATEGORIA = "vista/categoria"
AJUSTE_PAUSA = "cola/en_pausa"
AJUSTE_PROGRAMA = "programador/programa"
AJUSTE_NAVEGADOR = "videos/navegador"
AJUSTE_SUBTITULOS = "videos/subtitulos"
AJUSTE_IDIOMAS = "videos/idiomas"
AJUSTE_INCRUSTAR = "videos/incrustar_subtitulos"
AJUSTE_CARATULA = "videos/caratula"
AJUSTE_BUSCAR_VERSIONES = "programa/buscar_versiones"
AJUSTE_EXTENSION = "extension/activada"
BUSCAR_YT_DLP_CADA = 6 * 60 * 60 * 1000     # milisegundos: cada 6 horas
AJUSTE_IDIOMA = "apariencia/idioma"      # lo lee main.py al arrancar
AJUSTE_DESCOMPRIMIR = "descomprimir/al_terminar"
AJUSTE_DESC_SUBCARPETA = "descomprimir/subcarpeta"
AJUSTE_DESC_BORRAR = "descomprimir/borrar"
AJUSTE_CONTRASENAS = "descomprimir/contrasenas"
AJUSTE_DESC_A_LA_VEZ = "descomprimir/a_la_vez"
SIMULTANEAS_POR_DEFECTO = 3

# Cada celda de Qt puede guardar datos "invisibles" además del texto, en distintos
# "roles". Qt.UserRole está reservado para lo que queramos: ahí guardamos el id.
ROL_ID = Qt.UserRole

# __file__ es la ruta de este archivo; desde ahí llegamos a descargador/recursos/.
# Funciona igual con "python main.py" y dentro del .exe (allí los recursos van incluidos).
ICONO = Path(__file__).resolve().parent.parent / "recursos" / "icono.png"

# Para archivos normales (.exe, .pdf...) la calidad de vídeo no aplica.
TEXTO_ARCHIVO = "Archivo"


class VentanaPrincipal(QMainWindow):
    """QMainWindow ya trae barra de menús, barras de herramientas, barra de estado
    y un 'widget central'."""

    def __init__(self, version_yt_dlp: str) -> None:
        super().__init__()
        self.setWindowTitle(tr("Descargador"))
        self.setWindowIcon(QIcon(str(ICONO)))
        self.resize(1100, 560)

        # Cada descarga recibe un id único que no cambia nunca (1, 2, 3...).
        # NO usamos el número de fila: al quitar la fila 0, la antigua fila 1 pasa a
        # ser la 0, y los avisos de su hilo acabarían pintándose en la fila equivocada.
        self.siguiente_id = 1
        # TODAS las descargas de la tabla {id: Descarga}, terminen como terminen.
        self.descargas: dict[int, Descarga] = {}
        # La cola de espera {id: Descarga}. Un dict de Python RECUERDA el orden en que
        # se añadieron las claves, así que nos sirve de cola (el primero en entrar es el
        # primero en salir) y además permite sacar cualquier id al momento (al cancelar).
        self.cola: dict[int, Descarga] = {}
        # Hilos activos {id: hilo}. ¡Importante! Si no guardamos una referencia,
        # Python podría borrar el objeto QThread mientras sigue corriendo.
        self.hilos: dict[int, HiloDescarga] = {}
        # Descargas que el usuario quiso quitar mientras corrían: las quitamos de la
        # tabla cuando su hilo termine de verdad.
        self.quitar_al_terminar: set[int] = set()
        # Hilos que están leyendo listas (mismo motivo: guardar la referencia).
        self.hilos_analisis: set[HiloAnalisis] = set()
        # La celda "Nombre" de cada descarga {id: celda}. Una celda sabe en qué fila
        # está en cada momento (celda.row()), aunque se quiten filas por encima.
        self.celdas: dict[int, QTableWidgetItem] = {}
        self.cerrando = False
        # Descargas esperando su reintento automático {id: momento en que toca}. El
        # momento se mide con time.monotonic() (un reloj que nunca va hacia atrás).
        self.reintentar_en: dict[int, float] = {}
        # Un reloj que hace "tic" cada segundo para la cuenta atrás de los reintentos.
        # (Un único temporizador para todas: más sencillo que uno por descarga.)
        self.reloj_reintentos = QTimer(self)
        self.reloj_reintentos.setInterval(1000)
        self.reloj_reintentos.timeout.connect(self._revisar_reintentos)
        self.reloj_reintentos.start()

        # Recuento de categorías "con retardo", como el guardado: al añadir 500 filas de
        # una lista se recuenta una sola vez, no 500.
        self.temporizador_categorias = QTimer(self)
        self.temporizador_categorias.setSingleShot(True)
        self.temporizador_categorias.setInterval(150)
        self.temporizador_categorias.timeout.connect(self._refrescar_categorias)

        # Velocidad actual de cada descarga activa (para el texto del icono de la bandeja).
        self.velocidades: dict[int, float] = {}
        # Avisos de "terminada"/"error" pendientes de mostrar: se agrupan durante 1,5 s
        # para que 30 vídeos de una lista no lancen 30 notificaciones seguidas.
        self.avisos: dict[str, list[str]] = {"completadas": [], "errores": []}
        self.saliendo = False    # True cuando se sale de verdad (no solo esconder)
        self.forzar_salida = False   # salir sin preguntar (p. ej. para actualizar)
        # Ventanas de progreso abiertas {id: ventana} y el último aviso de cada descarga
        # (para rellenar una ventana que se abre a mitad de descarga).
        self.ventanas_progreso: dict[int, DialogoProgreso] = {}
        self.ultimo_progreso: dict[int, Progreso] = {}
        self.hilo_version: HiloBuscarVersion | None = None
        self.version_nueva = None
        self.busqueda_manual = False
        self.ventana_ayuda = None
        self.bandeja: Bandeja | None = None   # se crea al final, si Windows tiene bandeja
        # Cookies que mandó la extensión del navegador, por descarga. Solo en memoria: al
        # cerrar el programa se olvidan (si una descarga sigue otro día sin ellas y la
        # web las exige, basta con volver a mandarla desde el navegador).
        self.cookies: dict[int, str] = {}
        # Descompresiones en marcha, por la parte que se abre (ruta del primer volumen).
        self.descompresiones: dict[str, HiloDescompresion] = {}
        # Las que esperan turno (Opciones → Descomprimir → "A la vez"): primera parte ->
        # (grupo de descargas, contraseña recién escrita, guardarla).
        self.cola_descompresion: dict[str, tuple[list[int], str, bool]] = {}
        self.porcentaje_descompresion: dict[int, int] = {}

        # Pausar la cola: lo que espera no arranca, y lo que estaba en marcha se detiene
        # y vuelve al principio de la cola (conservando lo bajado).
        self.reencolar_al_detenerse: set[int] = set()
        # Programador: qué hacer cuando terminen todas las descargas ("solo esta vez"),
        # si en esta tanda ha llegado a arrancar alguna, y si la tanda la empezó el
        # programador (para que su hora de parada solo detenga lo que él empezó).
        self.al_terminar_ahora = "nada"
        self.hubo_trabajo = False
        self.sesion_programada = False
        self.ultimo_minuto_revisado = ""

        # Guardado "con retardo" (debounce): cuando algo cambia no guardamos al instante,
        # sino 1 s después. Si en ese segundo cambian 50 cosas (p. ej. al añadir una
        # lista), el temporizador se reinicia cada vez y se guarda UNA sola vez al final.
        self.temporizador_guardado = QTimer(self)
        self.temporizador_guardado.setSingleShot(True)   # dispara una vez, no en bucle
        self.temporizador_guardado.setInterval(1000)
        self.temporizador_guardado.timeout.connect(self._guardar_historial)

        # QSettings guarda preferencias entre sesiones sin que tengamos que elegir archivo:
        # en Windows van al Registro (HKEY_CURRENT_USER\Software\Descargador).
        self.ajustes = QSettings()
        self.carpeta = Path(self.ajustes.value(AJUSTE_CARPETA, str(CARPETA_DESCARGAS)))

        # Tema claro/oscuro: lo aplicamos antes de crear los controles para que la ventana
        # aparezca ya con los colores buenos.
        self.gestor_tema = tema.GestorTema(QApplication.instance(),
                                           self.ajustes.value(AJUSTE_TEMA, tema.AUTOMATICO))

        # 1) Creamos los controles (widgets).
        self.campo_url = QLineEdit()
        self.campo_url.setPlaceholderText(
            tr('Pega aquí un enlace: vídeo, lista de YouTube o cualquier archivo '
               '(.exe, .pdf, .zip…)'))
        self.campo_url.setClearButtonEnabled(True)

        # Desplegable de calidad. addItem(texto, dato): el texto es lo que se ve y el
        # "dato" es un objeto cualquiera que va pegado a esa opción; aquí, el Formato.
        self.selector_formato = QComboBox()
        for formato in FORMATOS:
            self.selector_formato.addItem(tr(formato.nombre), formato)
        self.selector_formato.setToolTip(
            tr('Calidad de las próximas descargas de vídeo (no afecta a archivos '
               'normales)'))
        guardado = buscar_formato(self.ajustes.value(AJUSTE_FORMATO, ""))
        self.selector_formato.setCurrentIndex(FORMATOS.index(guardado))

        self.boton_descargar = QPushButton(tr("Descargar"))
        self.boton_formatos = QPushButton(tr("Formatos…"))
        self.boton_formatos.setToolTip(tr("Ver los formatos concretos del vídeo y elegir uno"))
        self.hilo_formatos: HiloFormatos | None = None

        # Cuántas descargas pueden correr a la vez. QSettings devuelve texto en algunos
        # sistemas, por eso pedimos type=int.
        self.selector_simultaneas = QSpinBox()
        self.selector_simultaneas.setRange(1, 10)
        self.selector_simultaneas.setValue(
            self.ajustes.value(AJUSTE_SIMULTANEAS, SIMULTANEAS_POR_DEFECTO, type=int))
        self.selector_simultaneas.setToolTip(
            tr("Máximo de descargas a la vez. Las demás esperan en la cola."))

        # Conexiones POR descarga (archivos normales): cada una baja un trozo distinto.
        self.selector_conexiones = QSpinBox()
        self.selector_conexiones.setRange(1, 16)
        self.selector_conexiones.setValue(
            self.ajustes.value(AJUSTE_CONEXIONES, archivo.CONEXIONES_POR_DEFECTO, type=int))
        self.selector_conexiones.setToolTip(
            tr("Conexiones por descarga. Más conexiones = más rápido en servidores que limitan\n"
            "la velocidad de cada una. Se aplica a las descargas que empiecen a partir de ahora."))
        self.selector_conexiones.valueChanged.connect(
            lambda valor: self.ajustes.setValue(AJUSTE_CONEXIONES, valor))

        self.tabla = QTableWidget(0, len(COLUMNAS))  # 0 filas al principio
        self.tabla.setHorizontalHeaderLabels([tr(c) for c in COLUMNAS])
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)       # filas enteras
        self.tabla.setSelectionMode(QAbstractItemView.ExtendedSelection)    # varias con Ctrl/Mayús
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)        # solo lectura
        self.tabla.verticalHeader().setVisible(False)
        cabecera = self.tabla.horizontalHeader()
        cabecera.setSectionResizeMode(COL_NOMBRE, QHeaderView.Stretch)  # el nombre ocupa lo que sobra
        cabecera.setSectionResizeMode(COL_PROGRESO, QHeaderView.Fixed)  # ancho fijo para la barra
        self.tabla.setColumnWidth(COL_PROGRESO, 140)
        for col in (COL_TAMANO, COL_VELOCIDAD, COL_RESTANTE, COL_ESTADO, COL_FORMATO, COL_ANADIDO):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        # Ordenar al pulsar el título de una columna. No usamos setSortingEnabled(True):
        # reordenaría la tabla CADA vez que cambia una celda (el progreso cambia varias
        # veces por segundo) y las filas no pararían de saltar. Ordenamos solo al pulsar.
        cabecera.setSectionsClickable(True)
        cabecera.setSortIndicatorShown(True)
        cabecera.setSortIndicator(-1, Qt.AscendingOrder)   # -1 = sin flecha al principio
        cabecera.sectionClicked.connect(self._ordenar_por)
        # Doble clic en una fila: abrir el archivo descargado.
        self.tabla.cellDoubleClicked.connect(lambda *_: self._doble_clic())

        self._crear_acciones()

        # 2) Los colocamos con "layouts" (Qt calcula tamaños y posiciones por nosotros).
        fila_superior = QHBoxLayout()           # horizontal: [campo URL][calidad][botón]
        fila_superior.addWidget(self.campo_url)
        fila_superior.addWidget(self.selector_formato)
        fila_superior.addWidget(self.boton_descargar)
        fila_superior.addWidget(self.boton_formatos)

        # Panel de categorías a la izquierda de la tabla, como en IDM. Un QSplitter deja
        # que el usuario arrastre la separación entre los dos.
        self.lista_categorias = self._crear_categorias()
        divisor = QSplitter(Qt.Horizontal)
        divisor.addWidget(self.lista_categorias)
        divisor.addWidget(self.tabla)
        divisor.setStretchFactor(1, 1)          # al agrandar, crece la tabla
        divisor.setSizes([190, 800])

        disposicion = QVBoxLayout()             # vertical: fila superior encima del resto
        disposicion.addLayout(fila_superior)
        disposicion.addWidget(divisor)

        pagina_descargas = QWidget()
        pagina_descargas.setLayout(disposicion)

        # Pestañas, como en JDownloader: "Descargas" y "Capturador de enlaces".
        # Cada pestaña es un widget cualquiera; QTabWidget solo se encarga de alternarlas.
        self.capturador = PanelCapturador()
        self.pestanas = QTabWidget()
        self.pestanas.addTab(pagina_descargas, tr("Descargas"))
        self.pestanas.addTab(self.capturador, tr("Capturador de enlaces"))
        self.setCentralWidget(self.pestanas)
        self.capturador.anadir_a_descargas.connect(self.al_anadir_desde_capturador)
        self.capturador.ya_en_lista = self._ya_en_lista

        # El puente con la extensión del navegador (ver descargador/puente.py).
        self.puente = PuenteQt(self)
        self.puente.pedido.connect(self.al_recibir_pedido)
        if self.ajustes.value(AJUSTE_EXTENSION, True, type=bool):
            self._encender_puente()
        self.capturador.aviso.connect(self.al_avisar_capturador)
        self.capturador.nuevos_del_portapapeles.connect(self.al_capturar_del_portapapeles)
        # Al entrar en una pestaña, quitamos el contador de novedades de su título.
        self.pestanas.currentChanged.connect(self._al_cambiar_pestana)
        self.novedades_capturador = 0

        self.statusBar().showMessage(tr("Listo"))

        # Etiquetas "permanentes" a la derecha de la barra de estado: los mensajes
        # temporales de showMessage() aparecen a la izquierda y no las tapan.
        self.etiqueta_carpeta = QLabel()
        self.statusBar().addPermanentWidget(self.etiqueta_carpeta)
        self.etiqueta_limite = QLabel()
        self.statusBar().addPermanentWidget(self.etiqueta_limite)
        self.etiqueta_programa = QLabel()
        self.statusBar().addPermanentWidget(self.etiqueta_programa)
        # Botón "plano" (sin borde, parece texto) que solo aparece si hay versión nueva.
        self.boton_version = QPushButton()
        self.boton_version.setFlat(True)
        self.boton_version.setVisible(False)
        self.boton_version.clicked.connect(lambda: self._mostrar_version_nueva(self.version_nueva))
        self.statusBar().addPermanentWidget(self.boton_version)
        # "⟳ Reiniciar para usar yt-dlp X": aparece cuando se ha descargado uno nuevo.
        self.boton_reiniciar = QPushButton()
        self.boton_reiniciar.setFlat(True)
        self.boton_reiniciar.setVisible(False)
        self.boton_reiniciar.clicked.connect(self.reiniciar)
        self.statusBar().addPermanentWidget(self.boton_reiniciar)
        self.etiqueta_version = QLabel(tr('yt-dlp {version_yt_dlp}', version_yt_dlp=version_yt_dlp))
        self.statusBar().addPermanentWidget(self.etiqueta_version)
        self._mostrar_carpeta()
        self._aplicar_limite()
        self._aplicar_opciones_video()

        self._cargar_historial()
        self._refrescar_categorias()
        self._crear_bandeja()
        self._mostrar_programa()

        # Cada 5 s miramos si es la hora de empezar o de parar lo programado. (Basta con
        # que cada minuto se mire al menos una vez; ver _revisar_programa.)
        self.reloj_programa = QTimer(self)
        self.reloj_programa.timeout.connect(self._revisar_programa)
        self.reloj_programa.start(5000)
        # Al cambiar de tema, el capturador repinta sus colores (verde/rojo).
        self.gestor_tema.cambiado.connect(self.capturador.repintar_colores)

        # yt-dlp: buscamos versión nueva al abrir y, después, cada 6 horas (el programa
        # puede pasar días abierto en la bandeja, y YouTube cambia a menudo).
        self.version_yt_dlp = version_yt_dlp
        self.hilo_actualizacion: HiloActualizacion | None = None
        self._buscar_yt_dlp()
        self.reloj_yt_dlp = QTimer(self)
        self.reloj_yt_dlp.timeout.connect(self._buscar_yt_dlp)
        self.reloj_yt_dlp.start(BUSCAR_YT_DLP_CADA)

        # Y, si está activado, si hay una versión nueva del propio programa.
        if self.ajustes.value(AJUSTE_BUSCAR_VERSIONES, True, type=bool):
            self.buscar_version(silencioso=True)

        # 3) Conectamos señales -> slots: "cuando pase X, llama a esta función".
        self.boton_descargar.clicked.connect(self.al_pulsar_descargar)
        self.boton_formatos.clicked.connect(self.ver_formatos)
        self.campo_url.returnPressed.connect(self.al_pulsar_descargar)  # Enter también sirve
        # Guardamos las preferencias en cuanto cambian (no hace falta esperar a salir).
        self.selector_formato.currentIndexChanged.connect(
            lambda: self.ajustes.setValue(AJUSTE_FORMATO, self.selector_formato.currentData().id))
        self.selector_simultaneas.valueChanged.connect(self.al_cambiar_simultaneas)
        # Cada vez que cambia la selección, revisamos qué acciones tienen sentido.
        self.tabla.itemSelectionChanged.connect(self._actualizar_acciones)

    def _crear_acciones(self) -> None:
        """Una QAction es una "orden" (texto + icono + atajo + función) que se puede
        poner en varios sitios a la vez: barra de herramientas, menú contextual...
        Si la desactivas, se desactiva en todos los sitios donde aparece."""
        icono = self.style().standardIcon  # iconos que trae Qt, sin archivos extra

        self.accion_reintentar = QAction(icono(QStyle.SP_BrowserReload), tr("Reintentar"), self)
        self.accion_reintentar.setToolTip(
            tr("Volver a poner en cola las descargas con error, canceladas o detenidas.\n"
            "Si el servidor lo permite, siguen por donde iban en vez de empezar de cero."))
        self.accion_reintentar.triggered.connect(self.reintentar_seleccion)
        self.accion_iniciar = QAction(icono(QStyle.SP_MediaPlay), tr("Iniciar"), self)
        self.accion_iniciar.setToolTip(tr("Empezar las descargas «Sin empezar» seleccionadas "
                                          "(si no hay ninguna seleccionada, todas)"))
        self.accion_iniciar.triggered.connect(self.iniciar_seleccion)
        # "Calidad ▸": cambiar la calidad de los vídeos que aún no han empezado.
        self.accion_calidad = QAction(tr("Calidad"), self)
        menu_calidad = QMenu(self)
        for formato_ in FORMATOS:
            menu_calidad.addAction(tr(formato_.nombre),
                                   lambda f=formato_: self.cambiar_calidad(f))
        menu_calidad.addSeparator()
        menu_calidad.addAction(tr("Formatos concretos…"), self.formatos_de_seleccion)
        self.accion_calidad.setMenu(menu_calidad)

        self.accion_cancelar = QAction(icono(QStyle.SP_BrowserStop), tr("Cancelar"), self)
        self.accion_cancelar.setToolTip(tr("Detener las descargas seleccionadas"))
        self.accion_cancelar.triggered.connect(self.cancelar_seleccion)

        self.accion_quitar = QAction(icono(QStyle.SP_TrashIcon), tr("Quitar de la lista"), self)
        self.accion_quitar.setToolTip(tr("Quitar de la lista (los archivos ya descargados no se borran)"))
        self.accion_quitar.setShortcut(QKeySequence.Delete)  # tecla Supr
        # Sin esto, pulsar Supr en el campo de la URL quitaría descargas en vez de borrar
        # una letra. WidgetShortcut = el atajo solo funciona si la TABLA tiene el foco.
        self.accion_quitar.setShortcutContext(Qt.WidgetShortcut)
        self.accion_quitar.triggered.connect(self.quitar_seleccion)

        self.accion_cambiar_carpeta = QAction(
            icono(QStyle.SP_FileDialogNewFolder), tr("Cambiar carpeta…"), self)
        self.accion_cambiar_carpeta.setToolTip(tr("Elegir dónde se guardan las próximas descargas"))
        self.accion_cambiar_carpeta.triggered.connect(self.cambiar_carpeta)

        self.accion_abrir_carpeta = QAction(icono(QStyle.SP_DirOpenIcon), tr("Abrir carpeta"), self)
        self.accion_abrir_carpeta.triggered.connect(self.abrir_carpeta)

        # Acción "conmutable" (checkable): se queda pulsada o no, como un interruptor.
        self.accion_limitar = QAction(icono(QStyle.SP_MediaSeekBackward), tr("Limitar velocidad"), self)
        self.accion_limitar.setCheckable(True)
        self.accion_limitar.setChecked(self.ajustes.value(AJUSTE_LIMITAR, False, type=bool))
        self.accion_limitar.toggled.connect(self.al_conmutar_limite)

        self.accion_opciones = QAction(icono(QStyle.SP_FileDialogDetailedView), tr("Opciones…"), self)
        self.accion_opciones.triggered.connect(self.abrir_opciones)

        self.accion_pausar = QAction(icono(QStyle.SP_MediaPause), tr("Pausar cola"), self)
        self.accion_pausar.setCheckable(True)
        self.accion_pausar.setChecked(self.ajustes.value(AJUSTE_PAUSA, False, type=bool))
        self.accion_pausar.setToolTip(tr("Detener la cola: lo que está en marcha se para (sin "
                                      "perder lo bajado) y no arranca nada más hasta reanudar"))
        self.accion_pausar.toggled.connect(self.al_pausar_cola)

        self.accion_programador = QAction(icono(QStyle.SP_FileDialogInfoView), tr("Programador…"), self)
        self.accion_programador.setToolTip(tr("Descargar a una hora y apagar o suspender al terminar"))
        self.accion_programador.triggered.connect(self.abrir_programador)

        self.accion_abrir_archivo = QAction(icono(QStyle.SP_FileIcon), tr("Abrir archivo"), self)
        self.accion_abrir_archivo.setToolTip(tr("Abrir lo descargado (también con doble clic)"))
        self.accion_abrir_archivo.triggered.connect(self.abrir_archivo)
        self.accion_abrir_contenedora = QAction(icono(QStyle.SP_DirOpenIcon),
                                                tr("Abrir carpeta contenedora"), self)
        self.accion_abrir_contenedora.triggered.connect(self.abrir_contenedora)
        self.accion_abrir_web = QAction(tr("Abrir en el navegador"), self)
        self.accion_abrir_web.setToolTip(tr("Abrir el enlace en el navegador (p. ej. si la web pide "
                                            "comprobar que eres una persona)"))
        self.accion_abrir_web.triggered.connect(
            lambda: [QDesktopServices.openUrl(QUrl(self.descargas[i].url))
                     for i in self._ids_seleccionados()[:10]])
        self.accion_copiar_enlace = QAction(tr("Copiar enlace"), self)
        self.accion_copiar_enlace.triggered.connect(self.copiar_enlace)
        self.accion_ver_progreso = QAction(icono(QStyle.SP_FileDialogContentsView), tr("Ver progreso"), self)
        self.accion_ver_progreso.setToolTip(tr("Ventana con los detalles y los trozos de cada conexión"))
        self.accion_ver_progreso.triggered.connect(self.ver_progreso)
        self.accion_huella = QAction(tr("Comprobar suma (SHA-256)…"), self)
        self.accion_huella.setToolTip(tr("Calcular la suma de comprobación del archivo y compararla "
                                      "con la que publica la web"))
        self.accion_huella.triggered.connect(self.comprobar_huella)
        self.accion_descomprimir = QAction(tr("Descomprimir"), self)
        self.accion_descomprimir.setToolTip(tr("Descomprimir el archivo (con todas sus partes) junto a él"))
        self.accion_descomprimir.triggered.connect(lambda: self.descomprimir_seleccion())

        # Barra de menús, como en IDM: aquí están TODAS las acciones. Una QAction puede
        # estar a la vez en un menú, en la barra de herramientas y en el botón derecho.
        menu = self.menuBar().addMenu(tr("&Archivo"))   # "&A": Alt+A abre el menú
        menu.addAction(self.accion_cambiar_carpeta)
        menu.addAction(self.accion_abrir_carpeta)
        menu.addSeparator()
        menu.addAction(tr("Salir"), self.salir)
        menu = self.menuBar().addMenu(tr("&Descargas"))
        for accion in (self.accion_ver_progreso, self.accion_huella, self.accion_descomprimir,
                       self.accion_abrir_archivo,
                       self.accion_abrir_contenedora, self.accion_copiar_enlace,
                       self.accion_abrir_web, None,
                       self.accion_iniciar, self.accion_calidad, self.accion_reintentar,
                       self.accion_cancelar, self.accion_quitar, None,
                       self.accion_pausar, self.accion_limitar, self.accion_programador):
            menu.addSeparator() if accion is None else menu.addAction(accion)
        menu = self.menuBar().addMenu(tr("&Herramientas"))
        menu.addAction(self.accion_opciones)
        menu = self.menuBar().addMenu(tr("A&yuda"))
        self.accion_ayuda = QAction(icono(QStyle.SP_DialogHelpButton), tr("Ayuda del Descargador"), self)
        # QKeySequence.HelpContents es la tecla de ayuda estándar del sistema: F1 en Windows.
        self.accion_ayuda.setShortcut(QKeySequence.HelpContents)
        self.accion_ayuda.triggered.connect(self.abrir_ayuda)
        menu.addAction(self.accion_ayuda)
        menu.addAction(tr("Extensión del navegador…"), lambda: DialogoExtension(self).exec())
        menu.addSeparator()
        menu.addAction(tr("Buscar actualizaciones ahora…"),
                       lambda: (self.buscar_version(silencioso=False), self._buscar_yt_dlp(manual=True)))
        # Casilla dentro del menú (checkable): la misma preferencia que en Opciones.
        self.accion_buscar_al_iniciar = QAction(tr("Buscar actualizaciones al iniciar"), self)
        self.accion_buscar_al_iniciar.setCheckable(True)
        self.accion_buscar_al_iniciar.setChecked(
            self.ajustes.value(AJUSTE_BUSCAR_VERSIONES, True, type=bool))
        self.accion_buscar_al_iniciar.toggled.connect(
            lambda activo: self.ajustes.setValue(AJUSTE_BUSCAR_VERSIONES, activo))
        menu.addAction(self.accion_buscar_al_iniciar)
        menu.addSeparator()
        menu.addAction(tr("Acerca del Descargador"), self.acerca_de)

        # Barra de herramientas: solo lo de uso frecuente, para que quepa entera.
        barra = self.addToolBar(tr("Acciones"))
        barra.setMovable(False)
        barra.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)  # icono + texto
        barra.addAction(self.accion_iniciar)
        barra.addAction(self.accion_reintentar)
        barra.addAction(self.accion_cancelar)
        barra.addAction(self.accion_quitar)
        barra.addSeparator()
        barra.addAction(self.accion_abrir_carpeta)
        barra.addSeparator()
        # Una barra de herramientas también admite widgets normales, no solo acciones.
        barra.addWidget(QLabel(tr(" A la vez: ")))
        barra.addWidget(self.selector_simultaneas)
        barra.addWidget(QLabel(tr("  Conexiones: ")))
        barra.addWidget(self.selector_conexiones)
        barra.addSeparator()
        barra.addAction(self.accion_pausar)
        barra.addAction(self.accion_limitar)
        barra.addAction(self.accion_programador)

        # Menú del botón derecho en la tabla: con ActionsContextMenu, Qt construye el
        # menú solo, a partir de las acciones que le añadimos al widget.
        self.tabla.setContextMenuPolicy(Qt.ActionsContextMenu)
        separador = QAction(self)
        separador.setSeparator(True)
        self.tabla.addActions([self.accion_ver_progreso, self.accion_huella, self.accion_descomprimir,
                               self.accion_abrir_archivo,
                               self.accion_abrir_contenedora,
                               self.accion_copiar_enlace, self.accion_abrir_web, separador,
                               self.accion_iniciar,
                               self.accion_calidad, self.accion_reintentar,
                               self.accion_cancelar, self.accion_quitar])

        self._actualizar_acciones()

    # ---- Acciones del usuario ----

    def al_pulsar_descargar(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            self.statusBar().showMessage(tr("Primero pega un enlace"), 3000)  # 3000 ms
            return

        # Guardamos carpeta y formato AHORA: si el usuario los cambia luego, esta
        # descarga (que quizá espere un rato en la cola) usará los de este momento.
        # currentData() devuelve el "dato" que pegamos a la opción elegida: el Formato.
        formato = self.selector_formato.currentData()
        carpeta = self.carpeta

        tipo = tipo_enlace(url)
        if tipo == "video_en_lista":
            tipo = self._preguntar_video_o_lista()
            if tipo is None:
                return  # el usuario canceló: dejamos el enlace en el campo

        self.campo_url.clear()
        if tipo == "lista":
            self._leer_lista(url, carpeta, formato)
        else:
            self._encolar(url, url, carpeta, formato, es_video=es_sitio_de_video(url))

    def _preguntar_video_o_lista(self) -> str | None:
        """Cuadro de diálogo con botones propios. Devuelve "video", "lista" o None."""
        caja = QMessageBox(self)
        caja.setWindowTitle(tr("Vídeo de una lista"))
        caja.setText(tr('Este vídeo forma parte de una lista de reproducción.\n¿Qué quieres '
                        'descargar?'))
        boton_video = caja.addButton(tr("Solo este vídeo"), QMessageBox.AcceptRole)
        boton_lista = caja.addButton(tr("Toda la lista"), QMessageBox.AcceptRole)
        caja.addButton(QMessageBox.Cancel)
        caja.setDefaultButton(boton_video)
        caja.exec()  # exec() muestra el diálogo y ESPERA a que el usuario elija
        pulsado = caja.clickedButton()
        if pulsado == boton_video:
            return "video"
        if pulsado == boton_lista:
            return "lista"
        return None

    def iniciar_seleccion(self) -> None:
        """«Iniciar»: las "Sin empezar" seleccionadas pasan a la cola (sin selección, todas)."""
        seleccionadas = self._ids_seleccionados()
        ids = [i for i in (seleccionadas or list(self.descargas))
               if self.descargas[i].estado == "preparada"]
        for id_descarga in ids:
            self._cambiar_estado(id_descarga, "en_cola")
            self.cola[id_descarga] = self.descargas[id_descarga]
        self._arrancar_siguientes()

    def _calidad_cambiable(self, id_descarga: int) -> bool:
        """¿Se le puede cambiar la calidad? Solo a vídeos que aún no han empezado."""
        d = self.descargas[id_descarga]
        return (not d.directo and d.es_video is not False and id_descarga not in self.hilos
                and d.estado in ("preparada", "en_cola"))

    def cambiar_calidad(self, formato: Formato) -> None:
        for id_descarga in self._ids_seleccionados():
            if self._calidad_cambiable(id_descarga):
                d = self.descargas[id_descarga]
                d.formato, d.formato_propio, d.formato_nombre = formato.id, "", ""
                self._poner_formato(id_descarga)
        self.temporizador_guardado.start()

    def formatos_de_seleccion(self) -> None:
        """"Formatos concretos…" de UN vídeo sin empezar: el mismo diálogo de Formatos…"""
        ids = [i for i in self._ids_seleccionados() if self._calidad_cambiable(i)]
        if len(ids) != 1:
            self.statusBar().showMessage(tr("Selecciona un solo vídeo sin empezar"), 4000)
            return
        id_descarga = ids[0]

        def al_elegir(titulo: str, formato: Formato) -> None:
            d = self.descargas.get(id_descarga)
            if d is None or not self._calidad_cambiable(id_descarga):
                return
            d.formato, d.formato_propio, d.formato_nombre = formato.id, formato.selector, formato.nombre
            self._poner_formato(id_descarga)
            self.temporizador_guardado.start()
        self._consultar_formatos(self.descargas[id_descarga].url, al_elegir)

    def _texto_formato(self, d: Descarga) -> str:
        if d.directo:
            return TEXTO_ARCHIVO
        if d.formato_propio:
            return d.formato_nombre
        return tr(buscar_formato(d.formato).nombre)

    def _poner_formato(self, id_descarga: int) -> None:
        fila = self._fila_de(id_descarga)
        if fila is not None:
            self.tabla.item(fila, COL_FORMATO).setText(self._texto_formato(self.descargas[id_descarga]))

    def reintentar_seleccion(self) -> None:
        for id_descarga in self._ids_seleccionados():
            d = self.descargas[id_descarga]
            if d.estado not in REINTENTABLES or id_descarga in self.hilos:
                continue
            d.mensaje = d.aviso = ""
            d.reintentos = 0                       # a mano: el contador vuelve a empezar
            self.reintentar_en.pop(id_descarga, None)
            self._cambiar_estado(id_descarga, "en_cola")
            barra: QProgressBar = self.tabla.cellWidget(self._fila_de(id_descarga), COL_PROGRESO)
            barra.setValue(0)
            self.cola[id_descarga] = d
        self._arrancar_siguientes()

    def cancelar_seleccion(self) -> None:
        self._cancelar(self._ids_seleccionados())

    def _cancelar(self, ids: list[int]) -> None:
        for id_descarga in ids:
            if id_descarga in self.cola or id_descarga in self.reintentar_en:
                # Aún no había empezado (o esperaba su reintento): basta con sacarla.
                self.cola.pop(id_descarga, None)
                self.reintentar_en.pop(id_descarga, None)
                self._cambiar_estado(id_descarga, "cancelada")
                continue
            hilo = self.hilos.get(id_descarga)
            if hilo is not None and not hilo.cancelando:
                hilo.cancelar()
                self._poner_estado(id_descarga, tr("Cancelando…"))
        self._actualizar_acciones()

    def quitar_seleccion(self) -> None:
        for id_descarga in self._ids_seleccionados():
            hilo = self.hilos.get(id_descarga)
            if hilo is None:
                # En cola o ya terminada: la quitamos al momento.
                # pop(clave, None) = sácala si está; si no está, no pasa nada.
                self.cola.pop(id_descarga, None)
                self.reintentar_en.pop(id_descarga, None)
                self._quitar_fila(id_descarga)
            else:
                # Sigue corriendo: no podemos quitar la fila aún (el hilo seguiría
                # mandando avisos). La cancelamos y la quitamos cuando el hilo acabe.
                hilo.cancelar()
                self.quitar_al_terminar.add(id_descarga)
                self._poner_estado(id_descarga, tr("Quitando…"))
        self._actualizar_acciones()

    def cambiar_carpeta(self) -> None:
        # Diálogo nativo de Windows para elegir carpeta. Devuelve "" si se cancela.
        elegida = QFileDialog.getExistingDirectory(
            self, tr("Carpeta para las descargas"), str(self.carpeta))
        if not elegida:
            return
        self.carpeta = Path(elegida)
        self.ajustes.setValue(AJUSTE_CARPETA, str(self.carpeta))
        self._mostrar_carpeta()
        self.statusBar().showMessage(tr('Las próximas descargas irán a {carpeta}', carpeta=self.carpeta), 5000)

    def abrir_carpeta(self) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        # QDesktopServices pide al sistema que abra la URL con el programa por defecto:
        # para una carpeta, el Explorador de archivos de Windows.
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.carpeta)))

    def al_cambiar_simultaneas(self, valor: int) -> None:
        self.ajustes.setValue(AJUSTE_SIMULTANEAS, valor)
        # Si se ha subido el límite, hay huecos nuevos: arrancamos lo que espera.
        # (Si se ha bajado, no paramos nada: simplemente no arrancará otra hasta
        # que las activas bajen del nuevo límite.)
        self._arrancar_siguientes()

    def al_anadir_desde_capturador(self, seleccion: list) -> None:
        """Llega del capturador: lista de (Enlace, subcarpeta). Los vídeos usan la
        calidad elegida ahora mismo en el desplegable de la pestaña Descargas."""
        formato = self.selector_formato.currentData()
        empezar = self.capturador.empezar_ya.isChecked()
        antes = set(self.descargas)
        self.tabla.setUpdatesEnabled(False)
        try:
            for enlace, subcarpeta in seleccion:
                carpeta = carpeta_para_lista(self.carpeta, subcarpeta) if subcarpeta else self.carpeta
                # De una carpeta "Index of": respetamos su árbol (docs/viejos/...).
                for parte in Path(enlace.carpeta_relativa).parts:
                    carpeta = carpeta_para_lista(carpeta, parte)
                if enlace.tipo == TIPO_LISTA:
                    # Una lista entera (de un canal): se leen sus vídeos y van a su
                    # subcarpeta. Sin preguntar: ya la elegiste en el capturador.
                    self._leer_lista(enlace.url, carpeta, formato, preguntar=False, empezar=empezar)
                    continue
                nombre = Path(enlace.nombre).name if enlace.carpeta_relativa else enlace.nombre
                self._encolar(nombre, enlace.url, carpeta, formato,
                              directo=not enlace.es_video_web, es_video=enlace.es_video_web,
                              huella=enlace.huella, empezar=empezar,
                              referer=enlace.referer, cookies=enlace.cookies)
        finally:
            self.tabla.setUpdatesEnabled(True)
        self.pestanas.setCurrentIndex(0)  # mostramos la pestaña Descargas
        if empezar:
            self.statusBar().showMessage(tr('{n} enlace(s) añadido(s) a la cola', n=len(seleccion)), 5000)
            return
        # Sin empezar: las dejamos seleccionadas, listas para «Calidad» e «Iniciar».
        nuevas = set(self.descargas) - antes
        self.tabla.clearSelection()
        for id_descarga in nuevas:
            fila = self._fila_de(id_descarga)
            if fila is not None:
                self.tabla.selectionModel().select(
                    self.tabla.model().index(fila, 0),
                    QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.statusBar().showMessage(
            tr("{n} descarga(s) sin empezar: elige la calidad si quieres (botón derecho → Calidad) "
               "y pulsa «Iniciar»", n=len(nuevas)), 15000)

    # ---- Extensión del navegador ----

    def _encender_puente(self) -> None:
        error = self.puente.encender()
        if error:
            self.statusBar().showMessage(tr('Extensión del navegador: {error}', error=error), 15000)

    def al_recibir_pedido(self, pedido) -> None:
        """La extensión manda enlaces: a descargar ya, o al capturador para elegir."""
        urls = [e.url for e in pedido.enlaces]
        if pedido.accion == "capturar":
            self.capturador.capturar_de_pagina(
                pedido.titulo or tr("Página del navegador"), urls,
                {e.url: (e.referer, e.cookies) for e in pedido.enlaces})
            self.pestanas.setCurrentWidget(self.capturador)
            self.mostrar()       # para elegir hay que ver la ventana
            return

        formato = self.selector_formato.currentData()
        for e in pedido.enlaces:
            if tipo_enlace(e.url) == "lista":
                self._leer_lista(e.url, self.carpeta, formato)
            else:
                # Un vídeo de una lista ("watch?v=...&list=...") desde el navegador: solo
                # ese vídeo, sin preguntar (para la lista entera está el capturador).
                self._encolar(e.nombre or e.url, e.url, self.carpeta, formato,
                              es_video=es_sitio_de_video(e.url), referer=e.referer,
                              cookies=e.cookies)
        nombre = pedido.enlaces[0].nombre or pedido.enlaces[0].url
        texto = nombre if len(urls) == 1 else f"{len(urls)} enlaces"
        self.statusBar().showMessage(tr('Recibido del navegador: {texto}', texto=texto), 5000)
        if self.bandeja is not None and not self.isVisible():
            self.bandeja.avisar(tr("Añadido al Descargador"), texto)

    def _ya_en_lista(self, enlace) -> bool:
        """¿Está ya este enlace en la lista de descargas? Los vídeos se comparan por su id
        (youtu.be/x y watch?v=x son el mismo); los archivos, por el enlace."""
        def clave(url: str, es_video: bool | None) -> str:
            return (id_de_video(url) if es_video else None) or url
        buscada = clave(enlace.url, enlace.es_video_web)
        return any(clave(d.url, d.es_video) == buscada for d in self.descargas.values())

    def al_avisar_capturador(self, mensaje: str) -> None:
        self.statusBar().showMessage(mensaje, 5000)

    def al_capturar_del_portapapeles(self) -> None:
        # Si el usuario no está mirando el capturador, se lo indicamos en la pestaña.
        if self.pestanas.currentWidget() is not self.capturador:
            self.novedades_capturador += 1
            indice = self.pestanas.indexOf(self.capturador)
            self.pestanas.setTabText(indice, tr("Capturador de enlaces ({n})", n=self.novedades_capturador))

    def _al_cambiar_pestana(self, indice: int) -> None:
        if self.pestanas.widget(indice) is self.capturador:
            self.novedades_capturador = 0
            self.pestanas.setTabText(indice, tr("Capturador de enlaces"))

    # ---- Listas de reproducción ----

    def _leer_lista(self, url: str, carpeta: Path, formato: Formato, preguntar: bool = True,
                    empezar: bool = True) -> None:
        hilo = HiloAnalisis(url, carpeta, formato)
        hilo.listo.connect(lambda lista, c, f, p=preguntar, e=empezar: self.al_leer_lista(lista, c, f, p, e))
        hilo.fallido.connect(self.al_fallar_lista)
        hilo.finished.connect(lambda: self._al_terminar_analisis(hilo))
        self.hilos_analisis.add(hilo)
        hilo.start()
        self.statusBar().showMessage(tr("Leyendo la lista de reproducción…"))

    def al_leer_lista(self, lista: Lista, carpeta: Path, formato: Formato, preguntar: bool = True,
                      empezar: bool = True) -> None:
        if self.cerrando:
            return
        self.statusBar().clearMessage()
        if not lista.entradas:
            QMessageBox.information(self, tr("Lista vacía"), tr("No se encontró ningún vídeo disponible."))
            return

        if lista.es_lista and not preguntar:
            carpeta = carpeta_para_lista(carpeta, lista.titulo)
        elif lista.es_lista:
            n = len(lista.entradas)
            respuesta = QMessageBox.question(
                self,
                tr("Descargar lista"),
                tr('«{titulo}» tiene {n} vídeo(s).\n\nSe guardarán en la '
                   'carpeta:\n{carpeta}\n\n¿Añadirlos a la cola?',
                   titulo=lista.titulo,
                   n=n,
                   carpeta=carpeta_para_lista(carpeta, lista.titulo)),
            )
            if respuesta != QMessageBox.Yes:
                return
            carpeta = carpeta_para_lista(carpeta, lista.titulo)

        # Con cientos de filas, repintar la tabla tras CADA fila es lento. Desactivamos
        # el repintado, añadimos todo y lo reactivamos: Qt pinta una sola vez al final.
        self.tabla.setUpdatesEnabled(False)
        try:
            for entrada in lista.entradas:
                self._encolar(entrada.titulo, entrada.url, carpeta, formato, es_video=True,
                              empezar=empezar)
        finally:
            # "finally" se ejecuta SIEMPRE, incluso si algo falla dentro del try:
            # así nunca se queda la tabla sin repintar.
            self.tabla.setUpdatesEnabled(True)

    def al_fallar_lista(self, url: str, mensaje: str) -> None:
        if self.cerrando:
            return
        self.statusBar().clearMessage()
        QMessageBox.warning(self, tr("No se pudo leer la lista"), f"{url}\n\n{mensaje}")

    def _al_terminar_analisis(self, hilo: HiloAnalisis) -> None:
        self.hilos_analisis.discard(hilo)
        hilo.deleteLater()

    # ---- La cola ----

    def _encolar(self, nombre: str, url: str, carpeta: Path, formato: Formato,
                 directo: bool = False, es_video: bool | None = None, huella: str = "",
                 referer: str = "", cookies: str = "", empezar: bool = True) -> None:
        """Añade una fila "En cola" y, si hay hueco, la arranca enseguida. Con
        empezar=False queda "Sin empezar" hasta que el usuario pulse «Iniciar»."""
        d = Descarga(url=url, nombre=nombre, carpeta=str(carpeta), formato=formato.id,
                     directo=directo, es_video=es_video, huella=huella, referer=referer)
        if formato.id.startswith("propio"):     # un formato concreto de "Formatos…"
            d.formato_propio, d.formato_nombre = formato.selector, formato.nombre
        if not empezar:
            d.estado = "preparada"
        id_descarga = self._agregar(d)
        if cookies:
            self.cookies[id_descarga] = cookies
        if not empezar:
            self._actualizar_acciones()
            return
        self.cola[id_descarga] = d
        self._arrancar_siguientes()

    def _arrancar_siguientes(self) -> None:
        """El corazón de la cola: mientras haya descargas esperando y huecos libres,
        saca la PRIMERA de la cola y la arranca. Se llama al encolar, al terminar un
        hilo, al reintentar y al cambiar el límite."""
        if self.accion_pausar.isChecked():
            self._actualizar_acciones()
            return    # cola en pausa: nada arranca hasta reanudar
        while self.cola and len(self.hilos) < self.selector_simultaneas.value():
            id_descarga = next(iter(self.cola))   # la primera clave = la más antigua
            self._iniciar(id_descarga, self.cola.pop(id_descarga))
        self._actualizar_acciones()

    def _iniciar(self, id_descarga: int, d: Descarga) -> None:
        formato = (Formato(d.formato, d.formato_nombre, d.formato_propio) if d.formato_propio
                   else buscar_formato(d.formato))
        sesion = Sesion(d.referer, self.cookies.get(id_descarga, ""))
        hilo = HiloDescarga(id_descarga, d.url, Path(d.carpeta), formato,
                            self.selector_conexiones.value(), d.huella, sesion)
        # Conectamos las señales del hilo con métodos de la ventana. Como el hilo emite
        # desde otro hilo, Qt pone cada aviso "en cola" y lo ejecuta en el hilo principal.
        hilo.progreso.connect(self.al_progresar)
        hilo.completado.connect(self.al_completar)
        hilo.fallido.connect(self.al_fallar)
        hilo.finished.connect(lambda: self.al_terminar_hilo(id_descarga))  # señal de QThread
        self.hilos[id_descarga] = hilo
        self.hubo_trabajo = True
        hilo.start()  # ¡start(), no run()! start() crea el hilo y él llama a run()
        self._cambiar_estado(id_descarga, "activa")

    # ---- Slots: se ejecutan en el hilo principal, así que AQUÍ sí podemos tocar la tabla ----

    def _buscar_yt_dlp(self, manual: bool = False) -> None:
        """¿Hay un yt-dlp nuevo? (En otro hilo.) manual=True: desde el menú Ayuda, y
        entonces también dice si ya está al día o si falló."""
        if self.hilo_actualizacion is not None and self.hilo_actualizacion.isRunning():
            return
        hilo = HiloActualizacion(self.version_yt_dlp)
        hilo.actualizado.connect(self.al_actualizar_yt_dlp)
        if manual:
            hilo.al_dia.connect(lambda: QMessageBox.information(
                self, tr("Actualizaciones"), tr("yt-dlp está al día ({version}).", version=self.version_yt_dlp)
                if not self.boton_reiniciar.isVisible() else
                tr("Ya está descargado un yt-dlp nuevo: pulsa «Reiniciar» para usarlo.")))
            hilo.fallido.connect(lambda error: QMessageBox.warning(
                self, tr("Actualizaciones"), tr('No se pudo buscar actualizaciones de yt-dlp: {error}', error=error)))
        else:
            hilo.al_dia.connect(lambda: self.statusBar().showMessage(tr("yt-dlp está al día"), 5000))
            hilo.fallido.connect(lambda error: self.statusBar().showMessage(
                tr('No se pudo buscar actualizaciones de yt-dlp: {error}', error=error), 8000))
        self.hilo_actualizacion = hilo
        hilo.start()

    def al_actualizar_yt_dlp(self, version: str) -> None:
        # La versión en uso no cambia hasta reiniciar (ver actualizador.py): lo decimos
        # claramente y damos un botón para reiniciar ya, en vez de esperar al próximo día.
        self.etiqueta_version.setText(tr('{actual} → {version} al reiniciar',
                                         actual=f"yt-dlp {self.version_yt_dlp}", version=version))
        self.boton_reiniciar.setText(tr("⟳ Reiniciar para usar yt-dlp {version}", version=version))
        self.boton_reiniciar.setVisible(True)
        self.statusBar().showMessage(
            tr('yt-dlp {version} descargado. Se usará la próxima vez que abras el '
               'programa.',
               version=version), 10000)
        if self.bandeja is not None and not self.isActiveWindow():
            self.bandeja.avisar(tr("yt-dlp actualizado"), tr(
                "Se descargó yt-dlp {version} (arregla cambios de YouTube y otras webs). "
                "Reinicia el Descargador para usarlo.", version=version))

    def reiniciar(self) -> None:
        """Cierra el programa y lo vuelve a abrir (p. ej. para usar un yt-dlp nuevo). La
        copia nueva espera a que esta termine de cerrarse (ver --esperar en main.py)."""
        if self.hilos or self.cola or self.reintentar_en:
            respuesta = QMessageBox.question(
                self, tr("Reiniciar"), tr("Hay descargas pendientes. Se detendrán y podrás seguir "
                                          "con «Reintentar» al volver.\n\n¿Reiniciar ahora?"))
            if respuesta != QMessageBox.Yes:
                return
        # Con el .exe, el programa es el propio .exe; con "python main.py", Python + main.py.
        argumentos = [] if EMPAQUETADO else [str(Path(sys.argv[0]).resolve())]
        argumentos += ["--esperar", str(os.getpid())]
        if not self.isVisible():
            argumentos.append(instalacion.ARGUMENTO_MINIMIZADO)    # estaba en la bandeja
        if not QProcess.startDetached(sys.executable, argumentos):
            QMessageBox.warning(self, tr("Reiniciar"), tr("No se pudo volver a abrir el programa: "
                                                          "ábrelo tú cuando se cierre."))
        self.forzar_salida = True
        self.salir()

    def al_progresar(self, id_descarga: int, p: Progreso) -> None:
        fila = self._fila_de(id_descarga)
        hilo = self.hilos.get(id_descarga)
        if fila is None or hilo is None or hilo.cancelando:
            return  # no pisamos el "Cancelando…" con avisos que ya venían de camino

        d = self.descargas[id_descarga]
        if p.estado == "aviso":
            # Se muestra al terminar (ver _texto_estado). Puede haber varios avisos.
            if p.parte not in d.aviso:
                d.aviso = f"{d.aviso}\n{p.parte}".strip()
            return
        if p.titulo and p.titulo != d.nombre:
            d.nombre = p.titulo
            self.tabla.item(fila, COL_NOMBRE).setText(p.titulo)
            self.temporizador_categorias.start()   # el nombre real puede cambiar el tipo
        if p.directo and not d.directo:
            d.directo = True
            self.tabla.item(fila, COL_FORMATO).setText(TEXTO_ARCHIVO)
            self.temporizador_categorias.start()

        barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
        if p.porcentaje is None:
            barra.setRange(0, 0)        # rango 0-0 = barra "ocupada" que va y viene
        else:
            barra.setRange(0, 100)
            barra.setValue(int(p.porcentaje))
            self.tabla.item(fila, COL_PROGRESO).setData(ROL_ORDEN, p.porcentaje)
        if p.total and p.total != d.tamano and p.estado == "descargando":
            d.tamano = p.total
            self._poner(fila, COL_TAMANO, formatear_tamano(p.total), p.total)

        self.tabla.item(fila, COL_VELOCIDAD).setText(formatear_velocidad(p.velocidad))
        self.tabla.item(fila, COL_RESTANTE).setText(formatear_tiempo(p.eta))
        self.velocidades[id_descarga] = p.velocidad or 0
        self.ultimo_progreso[id_descarga] = p
        if id_descarga in self.ventanas_progreso:
            self.ventanas_progreso[id_descarga].actualizar(p)

        if p.estado == "descargando":
            texto = tr("Descargando {parte}", parte=tr(p.parte) if p.parte else "").strip()
            if p.conexiones > 1:
                # cuántas reciben datos ahora mismo
                texto += tr(" · {conexiones} conex.", conexiones=p.conexiones)
        else:
            texto = tr("Procesando…")   # p. ej. FFmpeg uniendo vídeo y audio
        self.tabla.item(fila, COL_ESTADO).setText(texto)

    def al_completar(self, id_descarga: int, ruta: str) -> None:
        fila = self._fila_de(id_descarga)
        if fila is None:
            return
        d = self.descargas[id_descarga]
        d.reintentos = 0
        self.cookies.pop(id_descarga, None)    # ya no hacen falta: fuera de la memoria
        # Si había huella esperada y hemos llegado aquí, es que el motor la comprobó y
        # coincide (si no, habría fallado con "La suma de comprobación no coincide").
        d.verificada = bool(d.huella)
        if ruta:
            d.ruta = ruta
            self.tabla.item(fila, COL_NOMBRE).setToolTip(f"{ruta}\n{d.url}")
            if Path(ruta).is_file():
                # El tamaño real del archivo final (tras unir vídeo y audio, convertir...).
                d.tamano = Path(ruta).stat().st_size
                self._poner(fila, COL_TAMANO, formatear_tamano(d.tamano), d.tamano)
        self._cambiar_estado(id_descarga, "completada")
        # ¿Era un comprimido? Se descomprime (o espera a sus otras partes). singleShot(0):
        # justo después, cuando esta descarga ya figura como completada del todo.
        QTimer.singleShot(0, lambda: self._descomprimir_si_toca(id_descarga))
        self._avisar("completadas", self.descargas[id_descarga].nombre)

    def al_fallar(self, id_descarga: int, mensaje: str) -> None:
        if self._fila_de(id_descarga) is None or self.cerrando:
            return  # al cerrar, closeEvent ya las ha marcado como "detenida"
        d = self.descargas[id_descarga]
        if mensaje == "Cancelada":
            d.mensaje = ""
            if id_descarga in self.reencolar_al_detenerse:
                # La paró "Pausar cola", no el usuario: vuelve al PRINCIPIO de la cola.
                # {id: d, **cola} crea un dict nuevo con ella delante y el resto detrás.
                self.reencolar_al_detenerse.discard(id_descarga)
                self._cambiar_estado(id_descarga, "en_cola")
                self.cola = {id_descarga: d, **self.cola}
                return
            self._cambiar_estado(id_descarga, "cancelada")
            return
        d.mensaje = mensaje
        maximo = self.ajustes.value(AJUSTE_REINTENTOS, 3, type=int)
        if (d.reintentos < maximo and not es_error_definitivo(mensaje)
                and id_descarga not in self.quitar_al_terminar):
            # Error pasajero: la programamos para dentro de un rato. Al reintentar se
            # reanuda (si el servidor lo permite), así que no se pierde lo ya bajado.
            d.reintentos += 1
            espera = self.ajustes.value(AJUSTE_ESPERA, 30, type=int)
            self.reintentar_en[id_descarga] = time.monotonic() + espera
            self._cambiar_estado(id_descarga, "esperando")
            self._revisar_reintentos()   # pinta ya la cuenta atrás
        else:
            self._cambiar_estado(id_descarga, "error")
            self._avisar("errores", d.nombre)

    def _revisar_reintentos(self) -> None:
        """Cada segundo: actualiza la cuenta atrás y pasa a la cola las que ya tocan."""
        if not self.reintentar_en:
            return
        ahora = time.monotonic()
        maximo = self.ajustes.value(AJUSTE_REINTENTOS, 3, type=int)
        for id_descarga, momento in list(self.reintentar_en.items()):
            d = self.descargas.get(id_descarga)
            if d is None or d.estado != "esperando":
                del self.reintentar_en[id_descarga]   # la quitaron o cambió de estado
                continue
            quedan = momento - ahora
            # Si su hilo anterior aún está terminando, no la movemos todavía (lo haremos
            # en el siguiente tic), pero la cuenta atrás se pinta igual.
            if quedan <= 0 and id_descarga not in self.hilos:
                del self.reintentar_en[id_descarga]
                self._cambiar_estado(id_descarga, "en_cola")
                self.cola[id_descarga] = d
            else:
                # math.ceil redondea hacia arriba: 0,3 s pendientes se muestran como "1 s".
                self._poner_estado(id_descarga, tr('Reintento {reintentos}/{maximo} en {segundos} s', reintentos=d.reintentos, maximo=maximo, segundos=max(1, math.ceil(quedan))))
        self._arrancar_siguientes()

    # ---- Opciones y limitador ----

    def abrir_opciones(self) -> None:
        actuales = ValoresOpciones(
            self.ajustes.value(AJUSTE_REINTENTOS, 3, type=int),
            self.ajustes.value(AJUSTE_ESPERA, 30, type=int),
            self.accion_limitar.isChecked(),
            self.ajustes.value(AJUSTE_LIMITE_KB, 1024, type=int),
            self.gestor_tema.preferencia,
            self.ajustes.value(AJUSTE_BANDEJA, True, type=bool),
            self.ajustes.value(AJUSTE_AVISAR, True, type=bool),
            OPCIONES_VIDEO.navegador, OPCIONES_VIDEO.subtitulos, OPCIONES_VIDEO.idiomas,
            OPCIONES_VIDEO.incrustar_subtitulos, OPCIONES_VIDEO.caratula,
            self.ajustes.value(AJUSTE_BUSCAR_VERSIONES, True, type=bool),
            # Esto no se guarda en QSettings: lo que manda es el registro de Windows (también
            # lo puede cambiar el instalador). None = no disponible (desde el código fuente).
            instalacion.inicio_con_windows() if instalacion.INICIO_DISPONIBLE else None,
            self.ajustes.value(AJUSTE_EXTENSION, True, type=bool),
            self.ajustes.value(AJUSTE_DESCOMPRIMIR, True, type=bool),
            self.ajustes.value(AJUSTE_DESC_SUBCARPETA, True, type=bool),
            self.ajustes.value(AJUSTE_DESC_BORRAR, False, type=bool),
            self.ajustes.value(AJUSTE_CONTRASENAS, "", type=str),
            self.ajustes.value(AJUSTE_IDIOMA, "automatico", type=str),
            self.ajustes.value(AJUSTE_DESC_A_LA_VEZ, 1, type=int))
        dialogo = DialogoOpciones(actuales, self)
        if dialogo.exec() != DialogoOpciones.Accepted:
            return
        nuevos = dialogo.valores()
        self.ajustes.setValue(AJUSTE_REINTENTOS, nuevos.reintentos)
        self.ajustes.setValue(AJUSTE_ESPERA, nuevos.espera)
        self.ajustes.setValue(AJUSTE_LIMITE_KB, nuevos.limite_kb)
        self.accion_limitar.setChecked(nuevos.limitar)   # dispara al_conmutar_limite si cambia
        self._aplicar_limite()
        self.ajustes.setValue(AJUSTE_TEMA, nuevos.tema)
        self.ajustes.setValue(AJUSTE_BANDEJA, nuevos.bandeja)
        self.ajustes.setValue(AJUSTE_AVISAR, nuevos.avisar)
        self.gestor_tema.elegir(nuevos.tema)
        self.ajustes.setValue(AJUSTE_NAVEGADOR, nuevos.navegador)
        self.ajustes.setValue(AJUSTE_SUBTITULOS, nuevos.subtitulos)
        self.ajustes.setValue(AJUSTE_IDIOMAS, nuevos.idiomas)
        self.ajustes.setValue(AJUSTE_INCRUSTAR, nuevos.incrustar)
        self.ajustes.setValue(AJUSTE_CARATULA, nuevos.caratula)
        self.ajustes.setValue(AJUSTE_BUSCAR_VERSIONES, nuevos.buscar_versiones)
        self.accion_buscar_al_iniciar.setChecked(nuevos.buscar_versiones)   # menú Ayuda al día
        self.ajustes.setValue(AJUSTE_EXTENSION, nuevos.extension)
        self.ajustes.setValue(AJUSTE_DESCOMPRIMIR, nuevos.descomprimir)
        self.ajustes.setValue(AJUSTE_DESC_SUBCARPETA, nuevos.desc_subcarpeta)
        self.ajustes.setValue(AJUSTE_DESC_BORRAR, nuevos.desc_borrar)
        self.ajustes.setValue(AJUSTE_CONTRASENAS, nuevos.contrasenas)
        self.ajustes.setValue(AJUSTE_IDIOMA, nuevos.idioma)
        self.ajustes.setValue(AJUSTE_DESC_A_LA_VEZ, nuevos.desc_a_la_vez)
        if nuevos.extension:
            self._encender_puente()
        else:
            self.puente.apagar()
        if (nuevos.iniciar_con_windows is not None
                and nuevos.iniciar_con_windows != actuales.iniciar_con_windows):
            try:
                instalacion.poner_inicio_con_windows(nuevos.iniciar_con_windows,
                                                     Path(sys.executable))
            except OSError as error:
                QMessageBox.warning(self, tr("Iniciar con Windows"), tr('No se pudo cambiar: {error}', error=error))
        self._aplicar_opciones_video()

    def _aplicar_opciones_video(self) -> None:
        """Copia lo guardado en QSettings a OPCIONES_VIDEO, que lee el motor."""
        OPCIONES_VIDEO.navegador = self.ajustes.value(AJUSTE_NAVEGADOR, "")
        OPCIONES_VIDEO.subtitulos = self.ajustes.value(AJUSTE_SUBTITULOS, False, type=bool)
        OPCIONES_VIDEO.idiomas = self.ajustes.value(AJUSTE_IDIOMAS, "es,en")
        OPCIONES_VIDEO.incrustar_subtitulos = self.ajustes.value(AJUSTE_INCRUSTAR, True, type=bool)
        OPCIONES_VIDEO.caratula = self.ajustes.value(AJUSTE_CARATULA, True, type=bool)

    def al_conmutar_limite(self, activo: bool) -> None:
        self.ajustes.setValue(AJUSTE_LIMITAR, activo)
        self._aplicar_limite()

    def _aplicar_limite(self) -> None:
        """Pasa el límite al limitador del motor. Se nota al momento, también en las
        descargas que ya están en marcha: todas consultan el mismo LIMITADOR."""
        kb = self.ajustes.value(AJUSTE_LIMITE_KB, 1024, type=int)
        if self.accion_limitar.isChecked():
            LIMITADOR.velocidad = kb * 1024
            self.etiqueta_limite.setText(tr('Límite: {velocidad}', velocidad=formatear_velocidad(kb * 1024)))
        else:
            LIMITADOR.velocidad = 0
            self.etiqueta_limite.setText("")
        self.accion_limitar.setToolTip(
            tr('Limitar todas las descargas juntas a {velocidad} (se cambia '
               'en Opciones)',
               velocidad=formatear_velocidad(kb * 1024)))

    def al_terminar_hilo(self, id_descarga: int) -> None:
        hilo = self.hilos.pop(id_descarga)
        hilo.deleteLater()  # pedimos a Qt que libere el objeto cuando sea seguro
        if id_descarga in self.quitar_al_terminar:
            self.quitar_al_terminar.discard(id_descarga)
            self._quitar_fila(id_descarga)
        if not self.cerrando:
            self._arrancar_siguientes()  # ha quedado un hueco libre
            self._comprobar_fin()
        self._actualizar_acciones()

    # ---- Pausa, programador y "al terminar" ----

    def al_pausar_cola(self, pausada: bool) -> None:
        self.ajustes.setValue(AJUSTE_PAUSA, pausada)
        if pausada:
            for id_descarga, hilo in self.hilos.items():
                if not hilo.cancelando:
                    self.reencolar_al_detenerse.add(id_descarga)
                    hilo.cancelar()
                    self._poner_estado(id_descarga, tr("Deteniendo…"))
        else:
            self._arrancar_siguientes()
        self._mostrar_programa()

    def abrir_programador(self) -> None:
        programa = programador.Programa.de_texto(self.ajustes.value(AJUSTE_PROGRAMA, ""))
        dialogo = DialogoProgramador(programa, self.al_terminar_ahora, self)
        if dialogo.exec() != DialogoProgramador.Accepted:
            return
        programa, self.al_terminar_ahora = dialogo.resultado()
        self.ajustes.setValue(AJUSTE_PROGRAMA, programa.a_texto())
        if programa.activo and not self.hilos:
            # Hasta la hora de inicio, lo que se añada espera en la cola.
            self.accion_pausar.setChecked(True)
        if self.al_terminar_ahora != "nada" and (self.hilos or self.cola):
            self.hubo_trabajo = True   # ya hay una tanda en marcha: cuenta como trabajo
        self._mostrar_programa()

    def _revisar_programa(self, ahora: datetime | None = None) -> None:
        """Cada 5 s: ¿es la hora de empezar o de parar? `ahora` solo se pasa en las
        pruebas, para simular cualquier hora sin esperar."""
        ahora = ahora or datetime.now()
        minuto = ahora.strftime("%Y-%m-%d %H:%M")
        if minuto == self.ultimo_minuto_revisado:
            return     # este minuto ya lo hemos atendido (miramos cada 5 s)
        self.ultimo_minuto_revisado = minuto
        programa = programador.Programa.de_texto(self.ajustes.value(AJUSTE_PROGRAMA, ""))

        if programador.toca_empezar(programa, ahora):
            self.sesion_programada = True
            self.al_terminar_ahora = programa.al_terminar
            self.hubo_trabajo = False
            if programa.incluir_detenidas:
                for id_descarga, d in self.descargas.items():
                    if d.estado in ("detenida", "error") and id_descarga not in self.hilos:
                        d.reintentos = 0
                        self._cambiar_estado(id_descarga, "en_cola")
                        self.cola[id_descarga] = d
            self.accion_pausar.setChecked(False)          # reanuda y arranca la cola
            self._arrancar_siguientes()
            if self.bandeja is not None:
                self.bandeja.avisar(tr("Descargas programadas"), tr("Empiezan las descargas programadas."))
            self._comprobar_fin()                         # por si no había nada que bajar
        elif self.sesion_programada and programador.toca_parar(programa, ahora):
            self.sesion_programada = False
            self.al_terminar_ahora = "nada"     # parar por la hora no es "terminar"
            self.accion_pausar.setChecked(True)           # detiene y deja todo en la cola
        self._mostrar_programa()

    def _comprobar_fin(self) -> None:
        """Si hay algo que hacer "al terminar" y ya no queda nada pendiente, lo hace
        (tras una cuenta atrás que se puede cancelar)."""
        if (self.al_terminar_ahora == "nada" or not self.hubo_trabajo or self.hilos
                or self.cola or self.reintentar_en or self.accion_pausar.isChecked()):
            return
        accion = self.al_terminar_ahora
        self.al_terminar_ahora = "nada"   # "solo esta vez": no se repite
        self.hubo_trabajo = False
        self.sesion_programada = False
        self._mostrar_programa()
        # singleShot(0): lo hacemos "en cuanto se pueda", fuera de este slot, para que la
        # tabla termine de actualizarse antes de que aparezca la cuenta atrás.
        QTimer.singleShot(0, lambda: self._ejecutar_al_terminar(accion))

    def _ejecutar_al_terminar(self, accion: str) -> None:
        if self.isHidden() and accion != "cerrar":
            self.mostrar()   # que la cuenta atrás se vea aunque estuviera en la bandeja
        if DialogoCuentaAtras(accion, 60, self).exec() != DialogoCuentaAtras.Accepted:
            self.statusBar().showMessage(tr("Cancelado: {accion}", accion=tr(programador.ACCIONES[accion]).lower()), 8000)
            return
        if accion == "cerrar":
            self.salir()
            return
        self._guardar_historial()      # por si el equipo se apaga del todo
        try:
            sistema.ejecutar(accion)
        except (OSError, ValueError) as error:
            self.statusBar().showMessage(tr('No se pudo: {error}', error=error), 10000)

    def _mostrar_programa(self) -> None:
        partes = []
        if self.accion_pausar.isChecked():
            partes.append(tr("Cola en pausa"))
        programa = programador.Programa.de_texto(self.ajustes.value(AJUSTE_PROGRAMA, ""))
        proximo = programador.describir_proximo(programa, datetime.now())
        if proximo and not self.sesion_programada:
            partes.append(proximo)
        if self.al_terminar_ahora != "nada":
            partes.append(tr("Al terminar: {accion}",
                             accion=tr(programador.ACCIONES[self.al_terminar_ahora]).lower()))
        self.etiqueta_programa.setText(" · ".join(partes))

    def closeEvent(self, evento: QCloseEvent) -> None:
        """Qt llama a este método al cerrar la ventana. Si hay descargas en curso o en
        cola, preguntamos; si el usuario acepta, las detenemos (quedarán guardadas como
        "Detenida" para seguir otro día) y esperamos a que paren los hilos.

        Con la bandeja activada, la X de la ventana NO sale: solo la esconde. Para salir
        de verdad está "Salir" en el menú del icono de la bandeja (ver salir())."""
        if (not self.saliendo and self.bandeja is not None
                and self.ajustes.value(AJUSTE_BANDEJA, True, type=bool)):
            evento.ignore()      # no se cierra...
            self.hide()          # ...solo se esconde; las descargas siguen
            if not self.ajustes.value(AJUSTE_BANDEJA_EXPLICADA, False, type=bool):
                self.ajustes.setValue(AJUSTE_BANDEJA_EXPLICADA, True)
                self.bandeja.avisar(tr("El Descargador sigue abierto"),
                                    tr("Las descargas continúan. Para salir, usa «Salir» en el "
                                    "menú de este icono."))
            return

        if (self.hilos or self.cola or self.reintentar_en) and not self.forzar_salida:
            en_cola = len(self.cola) + len(self.reintentar_en)
            respuesta = QMessageBox.question(
                self,
                tr("Descargas pendientes"),
                tr('Hay {n} descarga(s) en curso y {en_cola} esperando.\nSe detendrán y '
                   'podrás seguir con «Reintentar» la próxima vez.\n\n¿Salir?',
                   n=len(self.hilos),
                   en_cola=en_cola),
            )
            if respuesta != QMessageBox.Yes:
                evento.ignore()  # no se cierra
                self.saliendo = False
                return

        self.cerrando = True
        for id_descarga in [*self.cola, *self.hilos, *self.reintentar_en]:
            if id_descarga not in self.quitar_al_terminar:
                self.descargas[id_descarga].estado = "detenida"
        self.cola.clear()                # que no arranque nada más
        for hilo in self.hilos.values():
            hilo.cancelar()
        for hilo in list(self.hilos.values()):
            hilo.wait()                  # bloquea hasta que el hilo termina

        # Las que el usuario quiso quitar mientras corrían no deben volver al abrir.
        for id_descarga in self.quitar_al_terminar:
            d = self.descargas.pop(id_descarga, None)
            if d is not None:
                descartar_parcial(d.url, Path(d.carpeta))
        self.temporizador_guardado.stop()
        self._guardar_historial()        # ahora mismo, sin esperar al temporizador

        # Leer una lista o descargar una actualización no se puede cancelar a mitad de
        # una petición de red. Les damos 3 s; si siguen, los cortamos. No pasa nada:
        # no han escrito nada que se vaya a usar (ver actualizador.py).
        self.capturador.detener_todo()
        self.puente.apagar()
        for hilo in self.descompresiones.values():
            hilo.cancelar()          # para 7-Zip; lo a medias se borra (carpeta temporal)
        for hilo in list(self.descompresiones.values()):
            hilo.wait()
        otros = [h for h in (self.hilo_formatos, self.hilo_version) if h is not None]
        actualizacion = [self.hilo_actualizacion] if self.hilo_actualizacion is not None else []
        for hilo in [*actualizacion, *self.hilos_analisis, *self.capturador.hilos, *otros]:
            _esperar_o_cortar(hilo)
        if self.bandeja is not None:
            self.bandeja.hide()
        evento.accept()
        # main.py desactiva "salir al cerrar la última ventana" (si no, esconder la
        # ventana en la bandeja cerraría el programa): aquí salimos explícitamente.
        QApplication.quit()

    # ---- Categorías ----

    def _crear_categorias(self) -> QListWidget:
        lista = QListWidget()
        icono = self.style().standardIcon
        iconos = {categorias.TODAS: QStyle.SP_DirHomeIcon,
                  categorias.SIN_TERMINAR: QStyle.SP_BrowserReload,
                  categorias.TERMINADAS: QStyle.SP_DialogApplyButton,
                  "Vídeo": QStyle.SP_MediaPlay, "Música": QStyle.SP_MediaVolume,
                  "Documentos": None, "Programas": QStyle.SP_ComputerIcon,
                  "Comprimidos": QStyle.SP_DriveFDIcon, "Imágenes": QStyle.SP_DesktopIcon,
                  "Otros": QStyle.SP_FileLinkIcon}
        claves = [*categorias.POR_ESTADO, *categorias.POR_TIPO]
        for clave in claves:
            # El icono "archivo" de Qt es una hoja en blanco: para Documentos dibujamos uno.
            item = QListWidgetItem(icono(iconos[clave]) if iconos[clave] is not None
                                   else icono_documento(), "")
            item.setData(Qt.UserRole, clave)
            lista.addItem(item)
        self.categoria_actual = self.ajustes.value(AJUSTE_CATEGORIA, categorias.TODAS)
        if self.categoria_actual not in [*categorias.POR_ESTADO, *categorias.POR_TIPO]:
            self.categoria_actual = categorias.TODAS
        lista.setCurrentRow(claves.index(self.categoria_actual))
        lista.currentItemChanged.connect(self._al_elegir_categoria)
        lista.setMinimumWidth(150)
        return lista

    def _al_elegir_categoria(self, item: QListWidgetItem | None) -> None:
        if item is None or item.data(Qt.UserRole) is None:
            return
        self.categoria_actual = item.data(Qt.UserRole)
        self.ajustes.setValue(AJUSTE_CATEGORIA, self.categoria_actual)
        # Las filas que van a ocultarse no deben quedar seleccionadas: si no, "Quitar"
        # o "Cancelar" actuarían sobre descargas que no se ven.
        self.tabla.clearSelection()
        self._refrescar_categorias()

    def _refrescar_categorias(self) -> None:
        """Recuenta cada categoría, actualiza sus textos y oculta las filas que no tocan."""
        cuentas = {clave: 0 for clave in [*categorias.POR_ESTADO, *categorias.POR_TIPO]}
        for id_descarga, d in self.descargas.items():
            cuentas[categorias.TODAS] += 1
            terminada = d.estado == "completada"
            cuentas[categorias.TERMINADAS if terminada else categorias.SIN_TERMINAR] += 1
            cuentas[categorias.categoria_de(d)] += 1
            fila = self._fila_de(id_descarga)
            if fila is not None:
                self.tabla.setRowHidden(fila, not categorias.pertenece(d, self.categoria_actual))
        for i in range(self.lista_categorias.count()):
            item = self.lista_categorias.item(i)
            clave = item.data(Qt.UserRole)
            if clave is not None:
                nombre = tr(categorias.POR_ESTADO.get(clave, clave))
                item.setText(f"{nombre} ({cuentas[clave]})" if cuentas[clave] else nombre)

    # ---- Bandeja del sistema y avisos ----

    def _crear_bandeja(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.bandeja = None     # sin bandeja: cerrar la ventana = salir, como antes
            return
        self.bandeja = Bandeja(self.windowIcon(), [self.accion_pausar, self.accion_limitar], self)
        self.bandeja.mostrar_ventana.connect(self.mostrar)
        self.bandeja.salir.connect(self.salir)
        self.bandeja.show()
        # Mantenemos su texto al día con el mismo reloj de 1 s de los reintentos.
        self.reloj_reintentos.timeout.connect(self._actualizar_bandeja)

    def arrancar(self, minimizado: bool = False) -> None:
        """Al abrir el programa: con --minimizado (al iniciar Windows) se queda solo el
        icono de la bandeja; sin bandeja no habría forma de abrirla, así que se muestra."""
        if not (minimizado and self.bandeja is not None):
            self.show()

    def mostrar(self) -> None:
        self.showNormal()        # por si estaba minimizada
        self.raise_()            # delante de las demás ventanas
        self.activateWindow()    # y con el foco del teclado

    def salir(self) -> None:
        self.saliendo = True
        self.close()             # closeEvent hace el resto (preguntar, detener, guardar)

    def _actualizar_bandeja(self) -> None:
        activas = len(self.hilos)
        if activas:
            velocidad = formatear_velocidad(sum(self.velocidades.values()))
            texto = tr("Descargador: {activas} descargando · {velocidad}",
                       activas=activas, velocidad=velocidad)
        else:
            texto = tr("Descargador: sin descargas en curso")
        esperando = len(self.cola) + len(self.reintentar_en)
        if esperando:
            texto += "\n" + tr("{esperando} esperando", esperando=esperando)
        self.bandeja.setToolTip(texto)

    def _avisar(self, tipo: str, nombre: str) -> None:
        """Encola un aviso. Solo se muestra si el usuario NO está mirando la ventana: si
        la está viendo, ya se entera por la tabla."""
        if (self.bandeja is None or self.cerrando
                or not self.ajustes.value(AJUSTE_AVISAR, True, type=bool)):
            return
        if self.isVisible() and self.isActiveWindow():
            return
        self.avisos[tipo].append(nombre)
        QTimer.singleShot(1500, self._mostrar_avisos)

    def _mostrar_avisos(self) -> None:
        completadas, errores = self.avisos["completadas"], self.avisos["errores"]
        if not completadas and not errores:
            return   # otro singleShot ya los mostró todos juntos
        if errores:
            titulo = (tr("Error en una descarga") if len(errores) == 1
                      else tr("{n} descargas con error", n=len(errores)))
            self.bandeja.avisar(titulo, "\n".join(errores[:3]))
        elif len(completadas) == 1:
            self.bandeja.avisar(tr("Descarga completada"), completadas[0])
        else:
            self.bandeja.avisar(tr('{n} descargas completadas', n=len(completadas)),
                                "\n".join(completadas[:3]) + ("\n…" if len(completadas) > 3 else ""))
        self.avisos = {"completadas": [], "errores": []}

    # ---- Historial ----

    def _cargar_historial(self) -> None:
        self.tabla.setUpdatesEnabled(False)
        try:
            for d in historial.cargar():
                self._agregar(d)
        finally:
            self.tabla.setUpdatesEnabled(True)
        self.temporizador_guardado.stop()  # recién cargado: no hay nada nuevo que guardar
        detenidas = sum(d.estado == "detenida" for d in self.descargas.values())
        if detenidas:
            self.statusBar().showMessage(
                tr('{detenidas} descarga(s) pendiente(s) de la última vez: selecciónalas '
                   'y pulsa «Reintentar» para seguir.',
                   detenidas=detenidas), 10000)

    def _guardar_historial(self) -> None:
        try:
            # El dict conserva el orden de inserción = el orden de la tabla.
            historial.guardar(list(self.descargas.values()))
        except OSError as error:
            self.statusBar().showMessage(tr('No se pudo guardar la lista: {error}', error=error), 8000)

    # ---- Utilidades ----

    def _agregar(self, d: Descarga) -> int:
        """Da un id a la descarga, la registra y añade su fila al final de la tabla."""
        id_descarga = self.siguiente_id
        self.siguiente_id += 1
        self.descargas[id_descarga] = d

        fila = self.tabla.rowCount()
        self.tabla.insertRow(fila)

        item_nombre = ItemOrdenable(d.nombre)
        item_nombre.setData(ROL_ID, id_descarga)  # el id viaja "escondido" en la celda
        # Al pasar el ratón se ve el enlace (y dónde está el archivo, si ya se bajó).
        item_nombre.setToolTip(f"{d.ruta}\n{d.url}" if d.ruta else d.url)
        self.tabla.setItem(fila, COL_NOMBRE, item_nombre)
        self.celdas[id_descarga] = item_nombre

        self._poner(fila, COL_FORMATO, self._texto_formato(d))
        self._poner(fila, COL_TAMANO, formatear_tamano(d.tamano), d.tamano or -1)
        self._poner(fila, COL_ANADIDO, formatear_fecha(d.anadido), d.anadido)

        barra = QProgressBar()        # un widget de verdad dentro de una celda
        barra.setRange(0, 100)
        barra.setValue(100 if d.estado == "completada" else 0)
        # Debajo de la barra, una celda normal con el porcentaje: sirve para ordenar.
        self._poner(fila, COL_PROGRESO, "", barra.value())
        self.tabla.setCellWidget(fila, COL_PROGRESO, barra)

        self._poner(fila, COL_VELOCIDAD, "—")
        self._poner(fila, COL_RESTANTE, "—")
        self._poner(fila, COL_ESTADO, self._texto_estado(d))
        self.tabla.item(fila, COL_ESTADO).setToolTip(d.mensaje)

        self.tabla.setRowHidden(fila, not categorias.pertenece(d, self.categoria_actual))
        self.temporizador_guardado.start()  # (re)inicia la cuenta de 1 s
        self.temporizador_categorias.start()
        return id_descarga

    def _cambiar_estado(self, id_descarga: int, estado: str) -> None:
        """Cambia el estado guardado Y lo que se ve en la fila, y programa el guardado."""
        d = self.descargas[id_descarga]
        d.estado = estado
        fila = self._fila_de(id_descarga)
        if fila is not None:
            item = self.tabla.item(fila, COL_ESTADO)
            item.setText(self._texto_estado(d))
            if estado == "completada":
                item.setToolTip(d.aviso)
            item.setToolTip(d.mensaje)    # el detalle del error al pasar el ratón
            self.tabla.item(fila, COL_VELOCIDAD).setText("—")
            self.tabla.item(fila, COL_RESTANTE).setText("—")
            barra: QProgressBar = self.tabla.cellWidget(fila, COL_PROGRESO)
            if barra.maximum() == 0:      # si estaba en modo "ocupada", la paramos
                barra.setRange(0, 100)
            if estado == "completada":
                barra.setValue(100)
                self.tabla.item(fila, COL_PROGRESO).setData(ROL_ORDEN, 100)
        if estado != "activa":
            self.velocidades.pop(id_descarga, None)
            self.ultimo_progreso.pop(id_descarga, None)
        if id_descarga in self.ventanas_progreso:
            self.ventanas_progreso[id_descarga].mostrar_estado(estado)
        self.temporizador_guardado.start()
        self.temporizador_categorias.start()   # p. ej. pasa de "Sin terminar" a "Terminadas"
        self._actualizar_acciones()

    def _fila_de(self, id_descarga: int) -> int | None:
        """¿En qué fila está ahora la descarga `id_descarga`? None si ya se quitó.

        Antes recorríamos la tabla fila a fila en Python. Con una lista de 2000 vídeos
        eso se hacía en CADA aviso de progreso. Ahora buscamos la celda en un dict
        (instantáneo) y le preguntamos su fila a Qt, que lo resuelve en C++.
        """
        celda = self.celdas.get(id_descarga)
        return celda.row() if celda is not None else None

    def _quitar_fila(self, id_descarga: int) -> None:
        fila = self._fila_de(id_descarga)
        # Primero la sacamos de los dicts: removeRow() destruye la celda, y guardar una
        # referencia a un objeto de Qt ya destruido provoca errores al usarla.
        del self.celdas[id_descarga]
        d = self.descargas.pop(id_descarga)
        self.tabla.removeRow(fila)
        if d.estado != "completada":
            # Lo bajado a medias (el .part y su estado) ya no se va a reanudar: fuera.
            descartar_parcial(d.url, Path(d.carpeta))
        self.velocidades.pop(id_descarga, None)
        self.ultimo_progreso.pop(id_descarga, None)
        if id_descarga in self.ventanas_progreso:
            self.ventanas_progreso[id_descarga].close()
        self.temporizador_guardado.start()
        self.temporizador_categorias.start()

    def _ids_seleccionados(self) -> list[int]:
        filas = self.tabla.selectionModel().selectedRows()  # una entrada por fila
        return [self.tabla.item(i.row(), COL_NOMBRE).data(ROL_ID) for i in filas]

    def _poner(self, fila: int, columna: int, texto: str, orden=None) -> None:
        """Pone texto (y, si se da, el dato para ordenar) en una celda, creándola si hace
        falta."""
        item = self.tabla.item(fila, columna)
        if item is None:
            item = ItemOrdenable()
            self.tabla.setItem(fila, columna, item)
        item.setText(texto)
        if orden is not None:
            item.setData(ROL_ORDEN, orden)
        if columna in (COL_TAMANO, COL_RESTANTE):
            item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

    def _ordenar_por(self, columna: int) -> None:
        cabecera = self.tabla.horizontalHeader()
        # Pulsar otra vez la misma columna invierte el orden.
        if cabecera.sortIndicatorSection() == columna and cabecera.sortIndicatorOrder() == Qt.AscendingOrder:
            orden = Qt.DescendingOrder
        else:
            orden = Qt.AscendingOrder
        cabecera.setSortIndicator(columna, orden)
        self.tabla.sortItems(columna, orden)
        # Ocultar una fila va por su NÚMERO, que cambia al ordenar: volvemos a aplicar
        # el filtro de la categoría a las filas en su nuevo sitio.
        self._refrescar_categorias()

    def _seleccionada(self) -> Descarga | None:
        ids = self._ids_seleccionados()
        return self.descargas[ids[0]] if len(ids) == 1 else None

    def abrir_archivo(self) -> None:
        d = self._seleccionada()
        if d is None or d.estado != "completada":
            return
        if not d.ruta or not Path(d.ruta).exists():
            self.statusBar().showMessage(tr("No se encuentra el archivo: se movió, se borró o se "
                                         "descargó con una versión anterior"), 6000)
            return
        # El programa que Windows tenga asociado a ese tipo de archivo.
        QDesktopServices.openUrl(QUrl.fromLocalFile(d.ruta))

    def abrir_contenedora(self) -> None:
        d = self._seleccionada()
        if d is None:
            return
        if d.ruta and Path(d.ruta).exists() and sys.platform == "win32":
            # El Explorador de Windows con el archivo ya seleccionado.
            subprocess.Popen(["explorer", f"/select,{Path(d.ruta)}"])
        else:
            carpeta = Path(d.ruta).parent if d.ruta else Path(d.carpeta)
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(carpeta)))

    def copiar_enlace(self) -> None:
        urls = [self.descargas[i].url for i in self._ids_seleccionados()]
        if urls:
            # Lo apuntamos como "propio" para que el capturador no lo vuelva a capturar.
            self.capturador.texto_propio = "\n".join(urls)
            QApplication.clipboard().setText(self.capturador.texto_propio)
            self.statusBar().showMessage(tr('{n} enlace(s) copiado(s)', n=len(urls)), 3000)

    def ver_formatos(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            self.statusBar().showMessage(tr("Pega primero el enlace de un vídeo"), 3000)
            return
        carpeta = self.carpeta

        def al_elegir(titulo: str, formato: Formato) -> None:
            if self.campo_url.text().strip() == url:
                self.campo_url.clear()
            self._encolar(titulo, url, carpeta, formato, es_video=True)
        self._consultar_formatos(url, al_elegir)

    def _consultar_formatos(self, url: str, al_elegir) -> None:
        """Pregunta a yt-dlp los formatos de `url` (en otro hilo), los muestra y llama a
        al_elegir(título, Formato) con el que elija el usuario."""
        if self.hilo_formatos is not None:
            return   # ya hay una consulta en marcha
        self.boton_formatos.setEnabled(False)
        self.statusBar().showMessage(tr("Consultando los formatos del vídeo…"))
        self.hilo_formatos = HiloFormatos(url)
        self.hilo_formatos.listo.connect(
            lambda titulo, formatos: self._al_listar_formatos(titulo, formatos, al_elegir))
        self.hilo_formatos.fallido.connect(self._al_fallar_formatos)
        self.hilo_formatos.finished.connect(self._al_terminar_formatos)
        self.hilo_formatos.start()

    def _al_listar_formatos(self, titulo: str, formatos: list, al_elegir) -> None:
        self.statusBar().clearMessage()
        if self.cerrando:
            return
        if not formatos:
            QMessageBox.information(self, tr("Formatos"), tr("No se encontró ningún formato descargable."))
            return
        dialogo = DialogoFormatos(titulo, formatos, self)
        if dialogo.exec() != DialogoFormatos.Accepted or dialogo.elegido() is None:
            return
        al_elegir(titulo, formato_elegido(dialogo.elegido()))

    def _al_fallar_formatos(self, mensaje: str) -> None:
        self.statusBar().clearMessage()
        if not self.cerrando:
            QMessageBox.warning(self, tr("No se pudieron leer los formatos"), mensaje)

    def _al_terminar_formatos(self) -> None:
        self.hilo_formatos.deleteLater()
        self.hilo_formatos = None
        self.boton_formatos.setEnabled(True)

    # ---- Ventana de progreso ----

    def _doble_clic(self) -> None:
        d = self._seleccionada()
        if d is not None and d.estado == "completada":
            self.abrir_archivo()
        else:
            self.ver_progreso()

    def ver_progreso(self) -> None:
        ids = self._ids_seleccionados()
        if len(ids) != 1:
            return
        id_descarga = ids[0]
        ventana = self.ventanas_progreso.get(id_descarga)
        if ventana is None:
            ventana = DialogoProgreso(self.descargas[id_descarga], self)
            # WA_DeleteOnClose: al cerrarla, Qt la destruye (no se acumulan ventanas
            # escondidas). "destroyed" nos avisa para olvidarla.
            ventana.setAttribute(Qt.WA_DeleteOnClose)
            ventana.cancelar.connect(lambda: self._cancelar([id_descarga]))
            ventana.destroyed.connect(lambda: self.ventanas_progreso.pop(id_descarga, None))
            self.ventanas_progreso[id_descarga] = ventana
            if id_descarga in self.ultimo_progreso:
                ventana.actualizar(self.ultimo_progreso[id_descarga])
        ventana.show()
        ventana.raise_()
        ventana.activateWindow()

    # ---- Versiones nuevas del programa ----

    def buscar_version(self, silencioso: bool) -> None:
        """silencioso=True (al abrir): solo avisa si HAY versión nueva. False (menú
        Ayuda): también dice si ya está al día o si no se pudo comprobar."""
        if self.hilo_version is not None:
            return
        self.busqueda_manual = not silencioso
        self.hilo_version = HiloBuscarVersion()
        self.hilo_version.encontrada.connect(self._al_encontrar_version)
        if not silencioso:
            self.hilo_version.al_dia.connect(lambda: QMessageBox.information(
                self, tr("Actualizaciones"), tr('Ya tienes la última versión ({version}).', version=__version__)))
            self.hilo_version.fallido.connect(lambda error: QMessageBox.warning(
                self, tr("Actualizaciones"), tr('No se pudo comprobar si hay versiones nuevas:\n{error}', error=error)))
        self.hilo_version.finished.connect(self._al_terminar_busqueda_version)
        self.hilo_version.start()

    def _al_terminar_busqueda_version(self) -> None:
        self.hilo_version.deleteLater()
        self.hilo_version = None

    def _al_encontrar_version(self, nueva) -> None:
        self.version_nueva = nueva
        self.boton_version.setText(tr('⬆ Versión {version} disponible', version=nueva.version))
        self.boton_version.setVisible(True)
        if self.bandeja is not None and not self.isActiveWindow():
            self.bandeja.avisar(tr("Versión nueva del Descargador"),
                                tr('La {version} está disponible. Ábrelo para actualizar.', version=nueva.version))
        if self.busqueda_manual:
            self._mostrar_version_nueva(nueva)   # búsqueda a mano: mostramos ya el diálogo

    def _mostrar_version_nueva(self, nueva) -> None:
        if nueva is None:
            return
        dialogo = DialogoVersionNueva(nueva, se_puede_actualizar=EMPAQUETADO, padre=self)
        dialogo.lista.connect(self._aplicar_version)
        dialogo.exec()

    def _aplicar_version(self, preparada: str) -> None:
        """La versión nueva está lista: cerramos y un script la pone en su sitio.
        `preparada` es el instalador nuevo (si estamos instalados) o la carpeta con el
        .zip descomprimido (si somos portables)."""
        es_instalador = Path(preparada).name == actualizacion_programa.NOMBRE_INSTALADOR
        destino = Path(sys.executable).parent
        # El instalador pide permisos él solo si hacen falta; copiar encima, no.
        if not es_instalador and not os.access(destino, os.W_OK):
            QMessageBox.warning(self, tr("Actualizaciones"),
                                tr('No tengo permiso para escribir en {destino}.\nDescarga la versión '
                                   'nueva desde GitHub y descomprímela a mano.',
                                   destino=destino))
            return
        if self.hilos or self.cola or self.reintentar_en:
            respuesta = QMessageBox.question(
                self, tr("Actualizar"), tr("Hay descargas pendientes. Se detendrán y podrás seguir "
                "con «Reintentar» después de actualizar.\n\n¿Actualizar ahora?"))
            if respuesta != QMessageBox.Yes:
                return
        # Que se sepa qué va a pasar (antes no se veía nada y parecía que no hacía nada).
        QMessageBox.information(self, tr("Actualizar"), tr(
            "La actualización está lista. Al pulsar Aceptar, el Descargador se cerrará y verás "
            "la ventana de instalación. Cuando termine, se abrirá solo con la versión nueva.\n\n"
            "No lo abras mientras tanto.") if es_instalador else tr(
            "La actualización está lista. Al pulsar Aceptar, el Descargador se cerrará, se "
            "actualizará y se volverá a abrir solo en unos segundos."))
        try:
            if es_instalador:
                actualizacion_programa.lanzar_instalador(Path(preparada), Path(sys.executable))
            else:
                actualizacion_programa.lanzar_reemplazo(Path(preparada), destino,
                                                        Path(sys.executable))
        except OSError as error:
            QMessageBox.warning(self, tr("Actualizaciones"), tr('No se pudo actualizar: {error}', error=error))
            return
        self.forzar_salida = True
        self.salir()

    def informar_actualizacion(self, estado: str) -> None:
        """Al abrir tras actualizar: cómo fue. Si falló, se dice (antes se abría la versión
        vieja sin más, y no se sabía por qué)."""
        if estado == "ok":
            self.statusBar().showMessage(tr("Actualizado a la versión {version}", version=__version__), 20000)
            return
        if not estado.startswith("error"):
            return
        codigo = estado.removeprefix("error").strip()
        # singleShot(0): el aviso, cuando la ventana ya se ve.
        QTimer.singleShot(0, lambda: QMessageBox.warning(self, tr("Actualizaciones"), tr(
            "No se pudo instalar la actualización (código {codigo}). Sigues con la versión "
            "{version}.\n\nEl registro de lo que pasó está en:\n{carpeta}\n\nPuedes volver a "
            "intentarlo con Ayuda → Buscar actualizaciones, o descargar el instalador desde la "
            "página del Descargador en GitHub.", codigo=codigo or "?", version=__version__,
            carpeta=actualizacion_programa.CARPETA)))

    def acerca_de(self) -> None:
        version_yt_dlp = self.etiqueta_version.text().removeprefix("yt-dlp ").split(" ")[0]
        DialogoAcercaDe(version_yt_dlp, self).exec()

    def abrir_ayuda(self, seccion: str | None = None) -> None:
        """Una sola ventana de ayuda: si ya está abierta, la traemos al frente."""
        if self.ventana_ayuda is None:
            self.ventana_ayuda = DialogoAyuda(self, seccion)
        self.ventana_ayuda.show()
        self.ventana_ayuda.raise_()
        self.ventana_ayuda.activateWindow()

    def _texto_estado(self, d: Descarga) -> str:
        """El texto de la columna Estado: "Completado ✓" si se comprobó su suma SHA-256, y
        cómo va la descompresión."""
        texto = tr(ESTADOS[d.estado])
        if d.estado != "completada":
            return texto
        if d.verificada:
            texto += " ✓"
        if d.aviso:
            texto += " ⚠"
        id_descarga = next((i for i, otra in self.descargas.items() if otra is d), None)
        match d.descompresion:
            case "esperando":
                texto += tr(" · esperando las demás partes")
            case "descomprimiendo":
                porcentaje = self.porcentaje_descompresion.get(id_descarga, 0)
                texto = tr("Descomprimiendo… {porcentaje}%", porcentaje=porcentaje)
            case "hecho":
                texto += tr(" · descomprimido")
            case "error":
                texto += tr(" · error al descomprimir")
            case "contrasena":
                texto += tr(" · necesita contraseña")
            case "en_espera":
                texto += tr(" · esperando para descomprimir")
        return texto

    # ---- Descomprimir al terminar ----

    def _opciones_descompresion(self) -> OpcionesDescompresion:
        contrasenas = self.ajustes.value(AJUSTE_CONTRASENAS, "", type=str)
        return OpcionesDescompresion(
            subcarpeta=self.ajustes.value(AJUSTE_DESC_SUBCARPETA, True, type=bool),
            borrar=self.ajustes.value(AJUSTE_DESC_BORRAR, False, type=bool),
            contrasenas=[c for c in contrasenas.splitlines() if c.strip()])

    def _grupo_de(self, id_descarga: int) -> list[int]:
        """Las descargas que son partes del mismo comprimido (misma carpeta y mismo nombre
        de grupo: peli.part1.rar, peli.part2.rar...), esta incluida."""
        def clave(d: Descarga):
            nombre = Path(d.ruta).name if d.ruta else (d.nombre or Path(urlparse(d.url).path).name)
            grupo = clave_de_grupo(nombre)
            return (str(Path(d.carpeta)), grupo[0]) if grupo else None
        propia = clave(self.descargas[id_descarga])
        if propia is None:
            return [id_descarga]
        return [i for i, d in self.descargas.items() if clave(d) == propia]

    def _descomprimir_si_toca(self, id_descarga: int, a_mano: bool = False,
                              contrasena: str = "", guardar: bool = False) -> None:
        """Al completarse una descarga: si es un comprimido y ya están TODAS sus partes,
        se descomprime; si faltan partes por bajar, queda "esperando".

        `contrasena`: una que acaba de escribir el usuario (se prueba la primera); si
        funciona y `guardar` es True, se añade a su lista (ver _al_descomprimir)."""
        d = self.descargas[id_descarga]
        if not d.ruta or not es_comprimido(Path(d.ruta).name):
            return
        if not a_mano and not self.ajustes.value(AJUSTE_DESCOMPRIMIR, True, type=bool):
            return
        grupo = self._grupo_de(id_descarga)
        if any(self.descargas[i].estado != "completada" for i in grupo):
            self._marcar_descompresion(grupo, "esperando", "")
            return
        try:
            primero, _ = partes_de(Path(d.ruta))
        except (OSError, ErrorDescompresion) as error:
            self._marcar_descompresion(grupo, "error", str(error))
            return
        if str(primero) in self.descompresiones or str(primero) in self.cola_descompresion:
            return       # ya se está descomprimiendo o esperando (lo pidió otra parte)
        limite = self.ajustes.value(AJUSTE_DESC_A_LA_VEZ, 1, type=int)
        if len(self.descompresiones) >= max(1, limite):
            # Ya hay tantas como se permite a la vez: espera su turno (ver _siguiente_...).
            self.cola_descompresion[str(primero)] = (grupo, contrasena, guardar)
            self._marcar_descompresion(grupo, "en_espera", "")
            return
        self._lanzar_descompresion(primero, grupo, contrasena, guardar)

    def _lanzar_descompresion(self, primero: Path, grupo: list[int], contrasena: str,
                              guardar: bool) -> None:
        opciones = self._opciones_descompresion()
        if contrasena:
            opciones.contrasenas.insert(0, contrasena)
        hilo = HiloDescompresion(primero, opciones)
        hilo.progreso.connect(lambda p, g=grupo: self._al_progresar_descompresion(g, p))
        hilo.terminado.connect(lambda r, g=grupo, c=contrasena if guardar else "":
                               self._al_descomprimir(g, r, c))
        hilo.fallido.connect(lambda m, g=grupo: self._marcar_descompresion(g, "error", m, avisar=True))
        hilo.falta_contrasena.connect(
            lambda m, g=grupo, otra=bool(contrasena): self._falta_contrasena(g, m, otra))
        hilo.finished.connect(lambda c=str(primero): self._al_acabar_descompresion(c))
        self.descompresiones[str(primero)] = hilo
        self._marcar_descompresion(grupo, "descomprimiendo", "")
        hilo.start()

    def _al_acabar_descompresion(self, clave: str) -> None:
        self.descompresiones.pop(clave).deleteLater()
        if self.cerrando:
            return
        # Hay hueco: la siguiente de la cola (la más antigua) empieza.
        limite = max(1, self.ajustes.value(AJUSTE_DESC_A_LA_VEZ, 1, type=int))
        while self.cola_descompresion and len(self.descompresiones) < limite:
            siguiente = next(iter(self.cola_descompresion))
            grupo, contrasena, guardar = self.cola_descompresion.pop(siguiente)
            if Path(siguiente).is_file():
                self._lanzar_descompresion(Path(siguiente), grupo, contrasena, guardar)

    def descomprimir_seleccion(self) -> None:
        d = self._seleccionada()
        if d is not None:
            self._descomprimir_si_toca(next(i for i, o in self.descargas.items() if o is d), a_mano=True)

    def _marcar_descompresion(self, grupo: list[int], estado: str, detalle: str,
                              avisar: bool = False) -> None:
        for i in grupo:
            d = self.descargas.get(i)
            if d is None or d.estado != "completada":
                continue
            d.descompresion, d.descompresion_detalle = estado, detalle
            self.porcentaje_descompresion.pop(i, None)
            self._repintar_estado(i)
        if avisar and estado == "error" and grupo and grupo[0] in self.descargas:
            self._avisar("errores", f"{self.descargas[grupo[0]].nombre}: {detalle}")
        self.temporizador_guardado.start()
        self._actualizar_acciones()

    def _al_progresar_descompresion(self, grupo: list[int], porcentaje: int) -> None:
        for i in grupo:
            if i in self.descargas:
                self.porcentaje_descompresion[i] = porcentaje
                self._repintar_estado(i)

    def _falta_contrasena(self, grupo: list[int], mensaje: str, probada: bool) -> None:
        """Lleva contraseña y no la tenemos. Si estás mirando la ventana, te la pedimos ya;
        si no (está en la bandeja), te avisamos y queda "necesita contraseña" hasta que
        pulses «Descomprimir»."""
        self._marcar_descompresion(grupo, "contrasena", mensaje)
        if not grupo or grupo[0] not in self.descargas:
            return
        if self.isVisible() and not self.isMinimized():
            # singleShot(0): después de terminar de atender esta señal (el diálogo espera).
            QTimer.singleShot(0, lambda: self._pedir_contrasena(grupo[0], incorrecta=probada))
        elif self.bandeja is not None:
            self.bandeja.avisar(tr("Hace falta una contraseña"),
                                tr("{nombre}: abre el Descargador y pulsa «Descomprimir».",
                                   nombre=self.descargas[grupo[0]].nombre))

    def _pedir_contrasena(self, id_descarga: int, incorrecta: bool = False) -> None:
        d = self.descargas.get(id_descarga)
        if d is None:
            return
        dialogo = DialogoContrasena(Path(d.ruta).name, incorrecta, self)
        if dialogo.exec() == DialogoContrasena.Accepted and dialogo.contrasena():
            self._descomprimir_si_toca(id_descarga, a_mano=True, contrasena=dialogo.contrasena(),
                                       guardar=dialogo.guardar.isChecked())

    def _al_descomprimir(self, grupo: list[int], resultado, guardar_contrasena: str = "") -> None:
        # La contraseña que escribiste funcionó (era la que se usó): a tu lista, si querías.
        if guardar_contrasena and resultado.contrasena == guardar_contrasena:
            lista = self.ajustes.value(AJUSTE_CONTRASENAS, "", type=str).splitlines()
            if guardar_contrasena not in lista:
                self.ajustes.setValue(AJUSTE_CONTRASENAS, "\n".join([*lista, guardar_contrasena]))
        borrados = {str(p) for p in resultado.borrados}
        for i in grupo:
            d = self.descargas.get(i)
            if d is not None and d.ruta in borrados:
                d.ruta = str(resultado.destino)   # "Abrir" abre ya lo descomprimido
        # Los comprimidos que se quiso borrar y no se pudo (abiertos en otro programa...):
        # se dice claramente, en la fila (⚠ y motivo) y con un aviso.
        if resultado.no_borrados:
            texto = "\n".join(tr("No se pudo borrar {archivo}: {motivo}", archivo=ruta.name, motivo=motivo)
                              for ruta, motivo in resultado.no_borrados)
            for i in grupo:
                d = self.descargas.get(i)
                if d is not None and texto not in d.aviso:
                    d.aviso = f"{d.aviso}\n{texto}".strip()
            self.statusBar().showMessage(texto.splitlines()[0], 15000)
            if self.bandeja is not None:
                self.bandeja.avisar(tr("No se pudieron borrar los comprimidos"), texto)
        self._marcar_descompresion(grupo, "hecho", str(resultado.destino))
        if grupo and grupo[0] in self.descargas:
            self._avisar("completadas", f"{resultado.destino.name} (descomprimido)")

    def _repintar_estado(self, id_descarga: int) -> None:
        fila = self._fila_de(id_descarga)
        if fila is None:
            return
        d = self.descargas[id_descarga]
        item = self.tabla.item(fila, COL_ESTADO)
        item.setText(self._texto_estado(d))
        item.setToolTip("\n".join(t for t in (d.descompresion_detalle, d.aviso, d.mensaje) if t))

    def comprobar_huella(self) -> None:
        d = self._seleccionada()
        if d is None or d.estado != "completada":
            return
        if not d.ruta or not Path(d.ruta).is_file():
            self.statusBar().showMessage(tr("No se encuentra el archivo descargado"), 5000)
            return
        DialogoHuella(Path(d.ruta), d.huella, self).exec()

    def _poner_estado(self, id_descarga: int, texto: str) -> None:
        """Texto temporal ("Cancelando…") que no cambia el estado guardado."""
        fila = self._fila_de(id_descarga)
        if fila is not None:
            self.tabla.item(fila, COL_ESTADO).setText(texto)

    def _mostrar_carpeta(self) -> None:
        self.etiqueta_carpeta.setText(tr('Carpeta: {carpeta}', carpeta=self.carpeta))
        self.accion_abrir_carpeta.setToolTip(str(self.carpeta))

    def _actualizar_acciones(self) -> None:
        """Activa o desactiva los botones según lo que haya seleccionado.
        Un botón gris que no hace nada es más claro que uno que falla al pulsarlo."""
        ids = self._ids_seleccionados()
        cancelables = [i for i in ids
                       if i in self.cola or i in self.reintentar_en
                       or (i in self.hilos and not self.hilos[i].cancelando)]
        reintentables = [i for i in ids
                         if self.descargas[i].estado in REINTENTABLES and i not in self.hilos]
        self.accion_reintentar.setEnabled(bool(reintentables))
        preparadas = [i for i in (ids or self.descargas) if self.descargas[i].estado == "preparada"]
        self.accion_iniciar.setEnabled(bool(preparadas))
        self.accion_calidad.setEnabled(any(self._calidad_cambiable(i) for i in ids))
        una = self.descargas[ids[0]] if len(ids) == 1 else None
        self.accion_abrir_archivo.setEnabled(una is not None and una.estado == "completada")
        self.accion_abrir_contenedora.setEnabled(una is not None)
        self.accion_copiar_enlace.setEnabled(bool(ids))
        self.accion_abrir_web.setEnabled(bool(ids))
        self.accion_ver_progreso.setEnabled(una is not None)
        self.accion_huella.setEnabled(una is not None and una.estado == "completada")
        self.accion_descomprimir.setEnabled(
            una is not None and una.estado == "completada" and es_comprimido(Path(una.ruta).name)
            and Path(una.ruta).is_file() and una.descompresion != "descomprimiendo")
        self.accion_cancelar.setEnabled(bool(cancelables))
        self.accion_quitar.setEnabled(bool(ids))


def _esperar_o_cortar(hilo: QThread, milisegundos: int = 3000) -> None:
    if not hilo.wait(milisegundos):
        hilo.terminate()
        hilo.wait()
