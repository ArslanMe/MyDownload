"""Diálogo "Opciones": reintentos, limitador de velocidad, apariencia y bandeja.

Un QDialog es una ventana secundaria. exec() la muestra y ESPERA a que el usuario pulse
Aceptar o Cancelar; devuelve QDialog.Accepted o QDialog.Rejected. Este diálogo no
guarda nada por sí mismo: solo muestra unos valores y devuelve los que el usuario
elija. Quien lo abre (la ventana principal) decide qué hacer con ellos.
"""
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QRadioButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from descargador.motor import cookies
from descargador.motor.descarga import NAVEGADORES
from descargador.ui.tema import TEMAS
from descargador.idioma import IDIOMAS, tr


@dataclass
class ValoresOpciones:
    reintentos: int          # reintentos automáticos por descarga (0 = ninguno)
    espera: int              # segundos antes de cada reintento
    limitar: bool            # limitador de velocidad activado
    limite_kb: int           # KB/s para TODAS las descargas juntas
    tema: str                # "automatico", "claro" u "oscuro"
    bandeja: bool            # al cerrar la ventana, seguir en la bandeja
    avisar: bool             # notificación al terminar (o fallar) cada descarga
    navegador: str = ""      # cookies de este navegador para los vídeos ("" = ninguno)
    subtitulos: bool = False
    idiomas: str = "es,en"
    incrustar: bool = True   # subtítulos dentro del MP4 (si no, .srt al lado)
    caratula: bool = True    # miniatura y datos dentro del archivo
    buscar_versiones: bool = True   # al abrir, mirar si hay una versión nueva del programa
    # Abrir el programa (en la bandeja) al entrar en Windows. None = no disponible (con
    # "python main.py" no se puede: solo con Descargador.exe).
    iniciar_con_windows: bool | None = None
    extension: bool = True   # recibir enlaces de la extensión del navegador
    descomprimir: bool = True       # descomprimir .zip, .rar, .7z... al terminar
    desc_subcarpeta: bool = True    # en una carpeta con su nombre (si no, al lado)
    desc_borrar: bool = False       # borrar los comprimidos si todo fue bien
    contrasenas: str = ""           # una por línea, para los comprimidos con contraseña
    idioma: str = "automatico"      # "automatico" (el de Windows), "es" o "en"
    desc_a_la_vez: int = 1          # cuántos comprimidos se descomprimen a la vez


class DialogoOpciones(QDialog):
    def __init__(self, valores: ValoresOpciones, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle(tr("Opciones"))

        # --- Reintentos ---
        self.reintentos = QSpinBox()
        self.reintentos.setRange(0, 10)
        self.reintentos.setValue(valores.reintentos)
        # setSpecialValueText: lo que se muestra en lugar del valor mínimo (aquí, 0).
        self.reintentos.setSpecialValueText(tr("Desactivados"))
        self.espera = QSpinBox()
        self.espera.setRange(5, 3600)
        self.espera.setSuffix(" s")
        self.espera.setValue(valores.espera)

        grupo_reintentos = QGroupBox(tr("Reintentos automáticos"))
        # QFormLayout: el diseño típico de formulario, "etiqueta: control" por filas.
        formulario = QFormLayout(grupo_reintentos)
        formulario.addRow(tr("Reintentos por descarga:"), self.reintentos)
        formulario.addRow(tr("Esperar antes de reintentar:"), self.espera)
        nota = QLabel(tr("Si una descarga falla por un corte o un error del servidor, se vuelve a "
                      "intentar sola, siguiendo por donde iba. Los errores que no se arreglan "
                      "solos (enlace inexistente, vídeo privado…) no se reintentan."))
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Limitador ---
        self.limitar = QCheckBox(tr("Limitar la velocidad de todas las descargas juntas"))
        self.limitar.setChecked(valores.limitar)
        self.limite = QSpinBox()
        self.limite.setRange(16, 1_000_000)   # _ separa miles: 1_000_000 = 1000000
        self.limite.setSingleStep(128)
        self.limite.setSuffix(tr(" KB/s"))
        self.limite.setValue(valores.limite_kb)
        self.limite.setEnabled(valores.limitar)
        # Al marcar o desmarcar la casilla, se activa o desactiva el campo de velocidad.
        self.limitar.toggled.connect(self.limite.setEnabled)

        grupo_limite = QGroupBox(tr("Limitador de velocidad"))
        formulario = QFormLayout(grupo_limite)
        formulario.addRow(self.limitar)
        formulario.addRow(tr("Velocidad máxima:"), self.limite)
        nota = QLabel(tr("Útil para seguir navegando o en videollamadas mientras descargas. "
                      "Un buen punto de partida: dos tercios de la velocidad de tu conexión "
                      "(1 MB/s ≈ 1024 KB/s)."))
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Apariencia y bandeja ---
        self.idioma = QComboBox()
        self.idioma.addItem(tr("Automático (como Windows)"), "automatico")
        for codigo, nombre in IDIOMAS.items():
            self.idioma.addItem(nombre, codigo)      # cada idioma, en su propio idioma
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(valores.idioma)))
        self.tema = QComboBox()
        for clave, texto in TEMAS.items():
            self.tema.addItem(tr(texto), clave)
        self.tema.setCurrentIndex(list(TEMAS).index(valores.tema))
        self.bandeja = QCheckBox(tr("Al cerrar la ventana, seguir en la bandeja (junto al reloj)"))
        self.bandeja.setChecked(valores.bandeja)
        self.avisar = QCheckBox(tr("Avisar cuando termine o falle cada descarga"))
        self.avisar.setChecked(valores.avisar)

        self.buscar_versiones = QCheckBox(tr("Al abrir, comprobar si hay una versión nueva del programa"))
        self.buscar_versiones.setChecked(valores.buscar_versiones)
        self.iniciar_con_windows = QCheckBox(tr("Iniciar con Windows (escondido en la bandeja)"))
        self.iniciar_con_windows.setChecked(bool(valores.iniciar_con_windows))
        if valores.iniciar_con_windows is None:
            self.iniciar_con_windows.setEnabled(False)
            self.iniciar_con_windows.setToolTip(tr("Solo con Descargador.exe (no desde el código fuente)"))

        self.extension = QCheckBox(tr("Recibir enlaces de la extensión del navegador"))
        self.extension.setChecked(valores.extension)
        self.extension.setToolTip(tr("Escucha en 127.0.0.1 (solo dentro de este PC). Para "
                                  "instalar la extensión: Ayuda → Extensión del navegador…"))
        grupo_navegador = QGroupBox(tr("Navegador"))
        QFormLayout(grupo_navegador).addRow(self.extension)

        grupo_aspecto = QGroupBox(tr("Apariencia y bandeja"))
        formulario = QFormLayout(grupo_aspecto)
        formulario.addRow(tr("Tema:"), self.tema)
        formulario.addRow(tr("Idioma:"), self.idioma)
        self.aviso_idioma = QLabel(tr("El idioma cambia la próxima vez que abras el programa."))
        self.aviso_idioma.setWordWrap(True)
        self.aviso_idioma.setVisible(False)
        self.idioma.currentIndexChanged.connect(
            lambda: self.aviso_idioma.setVisible(self.idioma.currentData() != valores.idioma))
        formulario.addRow(self.aviso_idioma)
        formulario.addRow(self.bandeja)
        formulario.addRow(self.avisar)
        formulario.addRow(self.buscar_versiones)
        formulario.addRow(self.iniciar_con_windows)

        # --- Vídeos ---
        self.navegador = QComboBox()
        for clave, texto in NAVEGADORES.items():
            self.navegador.addItem(tr(texto), clave)
        self.navegador.setCurrentIndex(list(NAVEGADORES).index(valores.navegador)
                                       if valores.navegador in NAVEGADORES else 0)
        self.subtitulos = QCheckBox(tr("Descargar subtítulos"))
        self.subtitulos.setChecked(valores.subtitulos)
        self.idiomas = QLineEdit(valores.idiomas)
        self.idiomas.setPlaceholderText("es,en")
        self.idiomas.setToolTip(tr("Códigos de idioma separados por comas: es, en, fr, pt…"))
        self.incrustar = QCheckBox(tr("Incrustarlos en el vídeo (si no, se guardan como .srt al lado)"))
        self.incrustar.setChecked(valores.incrustar)
        for control in (self.idiomas, self.incrustar):
            control.setEnabled(valores.subtitulos)
            self.subtitulos.toggled.connect(control.setEnabled)
        self.caratula = QCheckBox(tr("Poner la miniatura como carátula y guardar título y autor "
                                  "dentro del archivo"))
        self.caratula.setChecked(valores.caratula)

        grupo_videos = QGroupBox(tr("Vídeos"))
        formulario = QFormLayout(grupo_videos)
        formulario.addRow(tr("Usar la sesión de:"), self.navegador)
        nota = QLabel(tr("Con tu sesión del navegador se pueden bajar vídeos con restricción de edad "
                      "o de miembros, y YouTube pide menos veces «confirma que no eres un bot». "
                      "Funciona mejor con Firefox; con Chrome y Edge hay que cerrar el navegador "
                      "antes, y a veces Windows no deja leer sus cookies."))
        nota.setWordWrap(True)
        formulario.addRow(nota)
        # Cookies importadas (Cookie-Editor...). Esto NO espera a "Aceptar": importar o
        # quitar se hace en el momento, como copiar un archivo.
        self.estado_cookies = QLabel()
        importar = QPushButton(tr("Importar cookies…"))
        importar.setToolTip(tr("Un archivo exportado con Cookie-Editor u otra extensión "
                               "(formato Netscape «cookies.txt» o JSON)."))
        importar.clicked.connect(self._importar_cookies)
        self.quitar_cookies = QPushButton(tr("Quitar"))
        self.quitar_cookies.clicked.connect(self._quitar_cookies)
        fila = QHBoxLayout()
        fila.addWidget(self.estado_cookies, 1)
        fila.addWidget(importar)
        fila.addWidget(self.quitar_cookies)
        formulario.addRow(tr("Cookies importadas:"), fila)
        self._mostrar_cookies()
        formulario.addRow(self.subtitulos)
        formulario.addRow(tr("Idiomas:"), self.idiomas)
        formulario.addRow(self.incrustar)
        formulario.addRow(self.caratula)

        # --- Descomprimir ---
        self.descomprimir = QCheckBox(tr("Descomprimir al terminar (.zip, .rar, .7z, .tar… y sus partes)"))
        self.descomprimir.setChecked(valores.descomprimir)
        self.desc_subcarpeta = QRadioButton(tr("En una carpeta con el nombre del archivo"))
        al_lado = QRadioButton(tr("En la misma carpeta que el archivo"))
        (self.desc_subcarpeta if valores.desc_subcarpeta else al_lado).setChecked(True)
        self.desc_a_la_vez = QSpinBox()
        self.desc_a_la_vez.setRange(1, 4)
        self.desc_a_la_vez.setValue(valores.desc_a_la_vez)
        self.desc_a_la_vez.setToolTip(tr("De uno en uno es lo más rápido en un disco normal y no "
                                         "frena las descargas; varios a la vez, en un SSD rápido."))
        self.desc_borrar = QCheckBox(tr("Borrar los comprimidos si se descomprimen bien"))
        self.desc_borrar.setChecked(valores.desc_borrar)
        self.contrasenas = QPlainTextEdit(valores.contrasenas)
        self.contrasenas.setPlaceholderText(tr("Una contraseña por línea"))
        self.contrasenas.setTabChangesFocus(True)

        grupo_descomprimir = QGroupBox(tr("Descomprimir"))
        formulario = QFormLayout(grupo_descomprimir)
        formulario.addRow(self.descomprimir)
        formulario.addRow(self.desc_subcarpeta)
        formulario.addRow(al_lado)
        formulario.addRow(tr("Descomprimir a la vez:"), self.desc_a_la_vez)
        formulario.addRow(self.desc_borrar)
        nota = QLabel(tr("Si un archivo partido en varias partes aún se está bajando, se espera a "
                      "tenerlas todas. «Descomprimir» (botón derecho) lo hace a mano."))
        nota.setWordWrap(True)
        formulario.addRow(nota)
        grupo_contrasenas = QGroupBox(tr("Contraseñas"))
        columna_contrasenas = QVBoxLayout(grupo_contrasenas)
        explicacion = QLabel(tr("Para los comprimidos con contraseña: se prueban todas, una a una. "
                             "Se guardan en este equipo sin cifrar."))
        explicacion.setWordWrap(True)
        columna_contrasenas.addWidget(explicacion)
        columna_contrasenas.addWidget(self.contrasenas)

        # Botones estándar Aceptar/Cancelar (con los textos del idioma del sistema).
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)   # accept() cierra devolviendo Accepted
        botones.rejected.connect(self.reject)

        # Con tantos grupos el diálogo no cabría a lo alto: los repartimos en pestañas.
        pestanas = QTabWidget()
        for titulo, grupos in ((tr("Descargas"), [grupo_reintentos, grupo_limite, grupo_navegador]),
                               (tr("Vídeos"), [grupo_videos]),
                               (tr("Descomprimir"), [grupo_descomprimir, grupo_contrasenas]),
                               (tr("Apariencia"), [grupo_aspecto])):
            pagina = QWidget()
            columna = QVBoxLayout(pagina)
            for grupo in grupos:
                columna.addWidget(grupo)
            columna.addStretch()    # el espacio sobrante, abajo (no entre los grupos)
            pestanas.addTab(pagina, titulo)

        disposicion = QVBoxLayout(self)
        disposicion.addWidget(pestanas)
        disposicion.addWidget(botones)
        self.setMinimumWidth(520)

    # ---- Cookies importadas ----

    def _mostrar_cookies(self) -> None:
        total = cookies.cuantas()
        self.estado_cookies.setText(tr("{n} cookies", n=total) if total else tr("Ninguna"))
        self.quitar_cookies.setEnabled(cookies.hay_cookies())

    def _importar_cookies(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(
            self, tr("Importar cookies"), "",
            tr("Cookies (*.txt *.json);;Todos los archivos (*)"))
        if not ruta:
            return
        try:
            total = cookies.importar_cookies(Path(ruta))
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, tr("Importar cookies"),
                                tr("No se pudieron importar: {error}", error=error))
            return
        self._mostrar_cookies()
        QMessageBox.information(
            self, tr("Importar cookies"),
            tr("Importadas {n} cookies. Ya puedes borrar el archivo exportado: el Descargador "
               "guarda su propia copia.", n=total))

    def _quitar_cookies(self) -> None:
        cookies.quitar_cookies()
        self._mostrar_cookies()

    def valores(self) -> ValoresOpciones:
        return ValoresOpciones(self.reintentos.value(), self.espera.value(),
                               self.limitar.isChecked(), self.limite.value(),
                               self.tema.currentData(), self.bandeja.isChecked(),
                               self.avisar.isChecked(), self.navegador.currentData(),
                               self.subtitulos.isChecked(), self.idiomas.text().strip() or "es,en",
                               self.incrustar.isChecked(), self.caratula.isChecked(),
                               self.buscar_versiones.isChecked(),
                               self.iniciar_con_windows.isChecked()
                               if self.iniciar_con_windows.isEnabled() else None,
                               self.extension.isChecked(),
                               self.descomprimir.isChecked(), self.desc_subcarpeta.isChecked(),
                               self.desc_borrar.isChecked(), self.contrasenas.toPlainText().strip(),
                               self.idioma.currentData(), self.desc_a_la_vez.value())
