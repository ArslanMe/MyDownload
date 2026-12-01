"""Diálogo "Opciones": reintentos, limitador de velocidad, apariencia y bandeja.

Un QDialog es una ventana secundaria. exec() la muestra y ESPERA a que el usuario pulse
Aceptar o Cancelar; devuelve QDialog.Accepted o QDialog.Rejected. Este diálogo no
guarda nada por sí mismo: solo muestra unos valores y devuelve los que el usuario
elija. Quien lo abre (la ventana principal) decide qué hacer con ellos.
"""
from dataclasses import dataclass

from PySide6.QtWidgets import (
    QCheckBox,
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

from descargador.motor.descarga import NAVEGADORES
from descargador.ui.tema import TEMAS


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


class DialogoOpciones(QDialog):
    def __init__(self, valores: ValoresOpciones, padre=None) -> None:
        super().__init__(padre)
        self.setWindowTitle("Opciones")

        # --- Reintentos ---
        self.reintentos = QSpinBox()
        self.reintentos.setRange(0, 10)
        self.reintentos.setValue(valores.reintentos)
        # setSpecialValueText: lo que se muestra en lugar del valor mínimo (aquí, 0).
        self.reintentos.setSpecialValueText("Desactivados")
        self.espera = QSpinBox()
        self.espera.setRange(5, 3600)
        self.espera.setSuffix(" s")
        self.espera.setValue(valores.espera)

        grupo_reintentos = QGroupBox("Reintentos automáticos")
        # QFormLayout: el diseño típico de formulario, "etiqueta: control" por filas.
        formulario = QFormLayout(grupo_reintentos)
        formulario.addRow("Reintentos por descarga:", self.reintentos)
        formulario.addRow("Esperar antes de reintentar:", self.espera)
        nota = QLabel("Si una descarga falla por un corte o un error del servidor, se vuelve a "
                      "intentar sola, siguiendo por donde iba. Los errores que no se arreglan "
                      "solos (enlace inexistente, vídeo privado…) no se reintentan.")
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Limitador ---
        self.limitar = QCheckBox("Limitar la velocidad de todas las descargas juntas")
        self.limitar.setChecked(valores.limitar)
        self.limite = QSpinBox()
        self.limite.setRange(16, 1_000_000)   # _ separa miles: 1_000_000 = 1000000
        self.limite.setSingleStep(128)
        self.limite.setSuffix(" KB/s")
        self.limite.setValue(valores.limite_kb)
        self.limite.setEnabled(valores.limitar)
        # Al marcar o desmarcar la casilla, se activa o desactiva el campo de velocidad.
        self.limitar.toggled.connect(self.limite.setEnabled)

        grupo_limite = QGroupBox("Limitador de velocidad")
        formulario = QFormLayout(grupo_limite)
        formulario.addRow(self.limitar)
        formulario.addRow("Velocidad máxima:", self.limite)
        nota = QLabel("Útil para seguir navegando o en videollamadas mientras descargas. "
                      "Un buen punto de partida: dos tercios de la velocidad de tu conexión "
                      "(1 MB/s ≈ 1024 KB/s).")
        nota.setWordWrap(True)
        formulario.addRow(nota)

        # --- Apariencia y bandeja ---
        self.tema = QComboBox()
        for clave, texto in TEMAS.items():
            self.tema.addItem(texto, clave)
        self.tema.setCurrentIndex(list(TEMAS).index(valores.tema))
        self.bandeja = QCheckBox("Al cerrar la ventana, seguir en la bandeja (junto al reloj)")
        self.bandeja.setChecked(valores.bandeja)
        self.avisar = QCheckBox("Avisar cuando termine o falle cada descarga")
        self.avisar.setChecked(valores.avisar)

        self.buscar_versiones = QCheckBox("Al abrir, comprobar si hay una versión nueva del programa")
        self.buscar_versiones.setChecked(valores.buscar_versiones)
        self.iniciar_con_windows = QCheckBox("Iniciar con Windows (escondido en la bandeja)")
        self.iniciar_con_windows.setChecked(bool(valores.iniciar_con_windows))
        if valores.iniciar_con_windows is None:
            self.iniciar_con_windows.setEnabled(False)
            self.iniciar_con_windows.setToolTip("Solo con Descargador.exe (no desde el código fuente)")

        self.extension = QCheckBox("Recibir enlaces de la extensión del navegador")
        self.extension.setChecked(valores.extension)
        self.extension.setToolTip("Escucha en 127.0.0.1 (solo dentro de este PC). Para "
                                  "instalar la extensión: Ayuda → Extensión del navegador…")
        grupo_navegador = QGroupBox("Navegador")
        QFormLayout(grupo_navegador).addRow(self.extension)

        grupo_aspecto = QGroupBox("Apariencia y bandeja")
        formulario = QFormLayout(grupo_aspecto)
        formulario.addRow("Tema:", self.tema)
        formulario.addRow(self.bandeja)
        formulario.addRow(self.avisar)
        formulario.addRow(self.buscar_versiones)
        formulario.addRow(self.iniciar_con_windows)

        # --- Vídeos ---
        self.navegador = QComboBox()
        for clave, texto in NAVEGADORES.items():
            self.navegador.addItem(texto, clave)
        self.navegador.setCurrentIndex(list(NAVEGADORES).index(valores.navegador)
                                       if valores.navegador in NAVEGADORES else 0)
        self.subtitulos = QCheckBox("Descargar subtítulos")
        self.subtitulos.setChecked(valores.subtitulos)
        self.idiomas = QLineEdit(valores.idiomas)
        self.idiomas.setPlaceholderText("es,en")
        self.idiomas.setToolTip("Códigos de idioma separados por comas: es, en, fr, pt…")
        self.incrustar = QCheckBox("Incrustarlos en el vídeo (si no, se guardan como .srt al lado)")
        self.incrustar.setChecked(valores.incrustar)
        for control in (self.idiomas, self.incrustar):
            control.setEnabled(valores.subtitulos)
            self.subtitulos.toggled.connect(control.setEnabled)
        self.caratula = QCheckBox("Poner la miniatura como carátula y guardar título y autor "
                                  "dentro del archivo")
        self.caratula.setChecked(valores.caratula)

        grupo_videos = QGroupBox("Vídeos")
        formulario = QFormLayout(grupo_videos)
        formulario.addRow("Usar la sesión de:", self.navegador)
        nota = QLabel("Con tu sesión del navegador se pueden bajar vídeos con restricción de edad "
                      "o de miembros, y YouTube pide menos veces «confirma que no eres un bot». "
                      "Funciona mejor con Firefox; con Chrome y Edge hay que cerrar el navegador "
                      "antes, y a veces Windows no deja leer sus cookies.")
        nota.setWordWrap(True)
        formulario.addRow(nota)
        formulario.addRow(self.subtitulos)
        formulario.addRow("Idiomas:", self.idiomas)
        formulario.addRow(self.incrustar)
        formulario.addRow(self.caratula)

        # --- Descomprimir ---
        self.descomprimir = QCheckBox("Descomprimir al terminar (.zip, .rar, .7z, .tar… y sus partes)")
        self.descomprimir.setChecked(valores.descomprimir)
        self.desc_subcarpeta = QRadioButton("En una carpeta con el nombre del archivo")
        al_lado = QRadioButton("En la misma carpeta que el archivo")
        (self.desc_subcarpeta if valores.desc_subcarpeta else al_lado).setChecked(True)
        self.desc_borrar = QCheckBox("Borrar los comprimidos si se descomprimen bien")
        self.desc_borrar.setChecked(valores.desc_borrar)
        self.contrasenas = QPlainTextEdit(valores.contrasenas)
        self.contrasenas.setPlaceholderText("Una contraseña por línea")
        self.contrasenas.setTabChangesFocus(True)

        grupo_descomprimir = QGroupBox("Descomprimir")
        formulario = QFormLayout(grupo_descomprimir)
        formulario.addRow(self.descomprimir)
        formulario.addRow(self.desc_subcarpeta)
        formulario.addRow(al_lado)
        formulario.addRow(self.desc_borrar)
        nota = QLabel("Si un archivo partido en varias partes aún se está bajando, se espera a "
                      "tenerlas todas. «Descomprimir» (botón derecho) lo hace a mano.")
        nota.setWordWrap(True)
        formulario.addRow(nota)
        grupo_contrasenas = QGroupBox("Contraseñas")
        columna_contrasenas = QVBoxLayout(grupo_contrasenas)
        explicacion = QLabel("Para los comprimidos con contraseña: se prueban todas, una a una. "
                             "Se guardan en este equipo sin cifrar.")
        explicacion.setWordWrap(True)
        columna_contrasenas.addWidget(explicacion)
        columna_contrasenas.addWidget(self.contrasenas)

        # Botones estándar Aceptar/Cancelar (con los textos del idioma del sistema).
        botones = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botones.accepted.connect(self.accept)   # accept() cierra devolviendo Accepted
        botones.rejected.connect(self.reject)

        # Con tantos grupos el diálogo no cabría a lo alto: los repartimos en pestañas.
        pestanas = QTabWidget()
        for titulo, grupos in (("Descargas", [grupo_reintentos, grupo_limite, grupo_navegador]),
                               ("Vídeos", [grupo_videos]),
                               ("Descomprimir", [grupo_descomprimir, grupo_contrasenas]),
                               ("Apariencia", [grupo_aspecto])):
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
                               self.desc_borrar.isChecked(), self.contrasenas.toPlainText().strip())
