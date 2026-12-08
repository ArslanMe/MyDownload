"""Pestaña "Capturador de enlaces", al estilo de JDownloader.

Pegas (o copias) enlaces -> se analizan -> aparece un PAQUETE con todo lo descargable
que contienen -> marcas lo que quieres -> "Añadir marcados a descargas".

    ┌────────────────────────────────────────────┬──────────────────┐
    │ ☑ Mi página de descargas      (paquete)    │ Vistas        Nº │
    │     ☑ programa.exe            (enlace)     │ ☑ Ejecutable   1 │
    │     ☐ roto.rar                             │ ☑ 127.0.0.1    2 │
    └────────────────────────────────────────────┴──────────────────┘
       árbol de paquetes (QTreeWidget)            panel Vistas (vistas.py)

Lo que el panel Vistas oculta NO se añade a descargas: solo lo visible y marcado.
"""
from collections import Counter
from typing import Callable

from dataclasses import replace

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador.motor.capturador import (
    Captura,
    Enlace,
    agrupar_volumenes,
    estado_de,
    extraer_enlaces,
    formatear_tamano,
    parece_descargable,
)
from descargador.ui import tema
from descargador.ui.hilo_capturador import HiloCapturador
from descargador.ui.vistas import PanelVistas
from descargador.idioma import N_, tr

COLUMNAS = [N_("Nombre"), N_("Tipo"), N_("Tamaño"), N_("Servidor"), N_("Disponibilidad")]
COL_NOMBRE, COL_TIPO, COL_TAMANO, COL_SERVIDOR, COL_DISPONIBLE = range(len(COLUMNAS))
AJUSTE_EMPEZAR_YA = "capturador/empezar_ya"
ROL_ENLACE = Qt.UserRole   # en cada fila de enlace guardamos su objeto Enlace
ROL_URLS = Qt.UserRole + 7   # los enlaces de un paquete provisional (aún sin analizar)


def _colores() -> tuple[QColor, QColor]:
    """Verde y rojo para "En línea"/"Fuera de línea". Sobre fondo oscuro, los tonos
    oscuros apenas se leen: usamos versiones claras de los mismos colores."""
    if tema.es_oscuro():
        return QColor("#81c784"), QColor("#ef9a9a")
    return QColor("#2e7d32"), QColor("#c62828")

AJUSTE_PORTAPAPELES = "capturador/vigilar_portapapeles"


class PanelCapturador(QWidget):
    # Señales hacia la ventana principal.
    anadir_a_descargas = Signal(object)   # lista de (Enlace, subcarpeta o "")
    aviso = Signal(str)                   # un mensaje para la barra de estado
    nuevos_del_portapapeles = Signal()    # para marcar la pestaña con "(1)", "(2)"...

    def __init__(self) -> None:
        super().__init__()
        # Para cada hilo: su paquete y las filas de sus enlaces (en el orden de la
        # Captura, así el "índice" que manda el hilo es la posición en esta lista).
        # Para cada hilo: sus paquetes (uno principal + uno por cada archivo partido en
        # volúmenes) y las filas de sus enlaces en el orden de la Captura.
        self.paquetes: dict[HiloCapturador, tuple[list[QTreeWidgetItem], list[QTreeWidgetItem]]] = {}
        # La ventana principal pone aquí cómo saber si un enlace ya está en su lista.
        self.ya_en_lista: Callable[[Enlace], bool] = lambda enlace: False
        self.hilos: set[HiloCapturador] = set()
        # Enlaces ya capturados del portapapeles (Windows a veces avisa dos veces de
        # la misma copia, y no queremos dos paquetes iguales).
        self.vistos_portapapeles: set[str] = set()
        # Texto que copiamos NOSOTROS ("Copiar enlaces"): no hay que capturarlo.
        self.texto_propio = ""
        self.ajustes = QSettings()

        self.campo_url = QLineEdit()
        self.campo_url.setPlaceholderText(
            tr('Pega uno o varios enlaces (página, archivo, vídeo o lista) y pulsa '
               'Analizar'))
        self.campo_url.setClearButtonEnabled(True)
        self.boton_analizar = QPushButton(tr("Analizar"))
        self.casilla_portapapeles = QCheckBox(tr("Vigilar portapapeles"))
        self.casilla_portapapeles.setToolTip(
            tr("Captura automáticamente los enlaces de vídeos y archivos que copies "
            "(Ctrl+C) en el navegador o en cualquier programa"))
        self.casilla_portapapeles.setChecked(
            self.ajustes.value(AJUSTE_PORTAPAPELES, True, type=bool))

        self.arbol = QTreeWidget()
        self.arbol.setHeaderLabels([tr(c) for c in COLUMNAS])
        self.arbol.setSelectionMode(QTreeWidget.ExtendedSelection)
        cabecera = self.arbol.header()
        cabecera.setStretchLastSection(False)
        cabecera.setSectionResizeMode(COL_NOMBRE, QHeaderView.Stretch)
        for col in (COL_TIPO, COL_TAMANO, COL_SERVIDOR, COL_DISPONIBLE):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        self.vistas = PanelVistas()

        # QSplitter: dos zonas separadas por una barra que el usuario puede arrastrar.
        divisor = QSplitter(Qt.Horizontal)
        divisor.addWidget(self.arbol)
        divisor.addWidget(self.vistas)
        divisor.setStretchFactor(0, 3)   # al agrandar la ventana, el árbol crece 3 veces
        divisor.setStretchFactor(1, 1)   # más que el panel Vistas
        divisor.setSizes([700, 250])

        self.resumen = QLabel()
        self.boton_limpiar = QPushButton(tr("Vaciar capturador"))
        self.boton_anadir = QPushButton(tr("Añadir marcados a descargas"))
        self.boton_anadir.setDefault(True)
        # Si no está marcada, lo añadido queda "Sin empezar": así puedes elegir la calidad
        # de cada vídeo antes de pulsar «Iniciar» en la pestaña Descargas.
        self.empezar_ya = QCheckBox(tr("Empezar a descargar en seguida"))
        self.empezar_ya.setToolTip(tr("Si no, quedan «Sin empezar» en Descargas: elige la calidad "
                                      "de cada vídeo (botón derecho → Calidad) y pulsa «Iniciar»."))
        self.empezar_ya.setChecked(QSettings().value(AJUSTE_EMPEZAR_YA, False, type=bool))
        self.empezar_ya.toggled.connect(lambda activo: QSettings().setValue(AJUSTE_EMPEZAR_YA, activo))

        fila_superior = QHBoxLayout()
        fila_superior.addWidget(self.campo_url)
        fila_superior.addWidget(self.boton_analizar)
        fila_superior.addWidget(self.casilla_portapapeles)
        fila_inferior = QHBoxLayout()
        fila_inferior.addWidget(self.resumen)
        fila_inferior.addStretch()      # un "muelle" que empuja los botones a la derecha
        fila_inferior.addWidget(self.boton_limpiar)
        fila_inferior.addWidget(self.empezar_ya)
        fila_inferior.addWidget(self.boton_anadir)

        disposicion = QVBoxLayout(self)  # pasar "self" = este layout es el del panel
        disposicion.addLayout(fila_superior)
        disposicion.addWidget(divisor)
        disposicion.addLayout(fila_inferior)

        self._crear_menu()

        # Refresco "con retardo" (debounce), igual que el guardado del historial: si
        # llegan 50 comprobaciones seguidas, recalculamos conteos y filtros una sola vez.
        self.temporizador_refresco = QTimer(self)
        self.temporizador_refresco.setSingleShot(True)
        self.temporizador_refresco.setInterval(150)
        self.temporizador_refresco.timeout.connect(self._refrescar)

        self.boton_analizar.clicked.connect(self.analizar)
        self.campo_url.returnPressed.connect(self.analizar)
        self.boton_limpiar.clicked.connect(self.vaciar)
        self.boton_anadir.clicked.connect(self.anadir_marcados)
        self.casilla_portapapeles.toggled.connect(
            lambda activo: self.ajustes.setValue(AJUSTE_PORTAPAPELES, activo))
        # itemChanged salta cuando cambia cualquier cosa de una fila, incluida su casilla.
        self.arbol.itemChanged.connect(self._actualizar_resumen)
        self.vistas.filtros_cambiados.connect(self._aplicar_filtros)
        # El portapapeles del sistema avisa con dataChanged cada vez que copias algo,
        # en cualquier programa, mientras el Descargador esté abierto.
        QApplication.clipboard().dataChanged.connect(self._al_cambiar_portapapeles)
        self._refrescar()

    def _crear_menu(self) -> None:
        """Menú del botón derecho sobre el árbol (mismo sistema que en Descargas)."""
        marcar = QAction(tr("Marcar selección"), self)
        marcar.triggered.connect(lambda: self._marcar_seleccion(Qt.Checked))
        desmarcar = QAction(tr("Desmarcar selección"), self)
        desmarcar.triggered.connect(lambda: self._marcar_seleccion(Qt.Unchecked))
        copiar = QAction(tr("Copiar enlaces"), self)
        copiar.setShortcut(QKeySequence.Copy)            # Ctrl+C
        copiar.setShortcutContext(Qt.WidgetShortcut)     # solo con el foco en el árbol
        copiar.triggered.connect(self._copiar_seleccion)
        abrir = QAction(tr("Abrir en el navegador"), self)
        abrir.triggered.connect(self._abrir_en_el_navegador)
        quitar = QAction(tr("Quitar del capturador"), self)
        quitar.setShortcut(QKeySequence.Delete)          # Supr
        quitar.setShortcutContext(Qt.WidgetShortcut)
        quitar.triggered.connect(self._quitar_seleccion)

        self.arbol.setContextMenuPolicy(Qt.ActionsContextMenu)
        separador = QAction(self)
        separador.setSeparator(True)
        self.arbol.addActions([marcar, desmarcar, separador, copiar, abrir, quitar])

    # ---- Analizar ----

    def analizar(self) -> None:
        texto = self.campo_url.text().strip()
        if not texto:
            return
        self.campo_url.clear()
        # Si se pegó un texto con varios enlaces, los sacamos todos; si no, usamos el
        # texto tal cual (p. ej. "web.com/archivo.zip" sin "https://" también vale).
        urls = extraer_enlaces(texto) or [texto]
        self._analizar_urls(urls)

    def _al_cambiar_portapapeles(self) -> None:
        if not self.casilla_portapapeles.isChecked():
            return
        texto = QApplication.clipboard().text()
        if not texto or texto == self.texto_propio:
            return
        nuevos = [u for u in extraer_enlaces(texto)
                  if parece_descargable(u) and u not in self.vistos_portapapeles]
        if not nuevos:
            return
        self.vistos_portapapeles.update(nuevos)
        self._analizar_urls(nuevos)
        self.aviso.emit(tr("Capturado del portapapeles: {n} enlace(s)", n=len(nuevos)))
        self.nuevos_del_portapapeles.emit()

    def capturar_de_pagina(self, titulo: str, urls: list[str],
                           sesiones: dict[str, tuple[str, str]] | None = None) -> None:
        """Enlaces que ya vienen sacados de una página (los manda la extensión del
        navegador): se clasifican y comprueban, sin volver a leer la página. `sesiones`:
        {enlace: (referer, cookies)} para comprobarlos y bajarlos con tu sesión."""
        self._analizar_urls(urls, titulo, sesiones)

    def _analizar_urls(self, urls: list[str], titulo_pagina: str | None = None,
                       sesiones: dict[str, tuple[str, str]] | None = None) -> None:
        # Mientras se analiza, un paquete provisional, para que se vea que algo pasa.
        titulo = titulo_pagina or (urls[0] if len(urls) == 1 else tr("{n} enlaces", n=len(urls)))
        provisional = QTreeWidgetItem([titulo, "", "", "", tr("Analizando…")])
        provisional.setToolTip(COL_NOMBRE, "\n".join(urls[:50]))
        provisional.setData(COL_NOMBRE, ROL_URLS, urls)   # para copiarlos o abrirlos si falla
        self.arbol.addTopLevelItem(provisional)

        hilo = HiloCapturador(urls, titulo_pagina, sesiones)
        # "h=hilo" fija el valor DENTRO de la lambda. Sin eso, todas las lambdas creadas
        # en bucle verían el último "hilo" (las lambdas leen la variable al ejecutarse).
        hilo.capturado.connect(lambda c, h=hilo: self._al_capturar(h, c, provisional))
        hilo.comprobado.connect(lambda i, e, h=hilo: self._al_comprobar(h, i, e))
        hilo.fallido.connect(lambda msg: self._al_fallar(provisional, msg))
        hilo.finished.connect(lambda h=hilo: self._al_terminar(h))
        self.hilos.add(hilo)
        hilo.start()

    def _al_capturar(self, hilo: HiloCapturador, captura: Captura, provisional: QTreeWidgetItem) -> None:
        indice = self.arbol.indexOfTopLevelItem(provisional)
        if indice < 0:
            return  # el usuario vació o quitó el paquete mientras se analizaba
        self.arbol.takeTopLevelItem(indice)

        if not captura.enlaces:
            vacio = QTreeWidgetItem([captura.titulo, "", "", "", tr("Nada descargable")])
            self.arbol.insertTopLevelItem(indice, vacio)
            return

        # Los archivos partidos en volúmenes (peli.part1.rar, part2...) van cada uno a su
        # propio paquete, para marcarlos o desmarcarlos de una vez. El resto, al principal.
        if captura.grupos:
            # Ya viene repartida (las secciones de un canal): un paquete por sección.
            grupos = list(captura.grupos)
        else:
            grupos, resto = agrupar_volumenes(captura.enlaces)
            if resto:
                grupos.insert(0, (captura.titulo, resto))

        self.arbol.blockSignals(True)   # sin avisos de itemChanged mientras montamos
        filas: list[QTreeWidgetItem | None] = [None] * len(captura.enlaces)
        paquetes = []
        for posicion, (titulo, indices) in enumerate(grupos):
            paquete = self._nuevo_paquete(titulo, captura)
            for i in indices:
                enlace = captura.enlaces[i]
                # ¿Ya está en la lista de descargas? Sale desmarcado (y se ve en las Vistas).
                enlace.ya_en_lista = self.ya_en_lista(enlace)
                fila = QTreeWidgetItem()
                fila.setFlags(fila.flags() | Qt.ItemIsUserCheckable)
                fila.setCheckState(COL_NOMBRE, Qt.Unchecked if enlace.ya_en_lista else Qt.Checked)
                self._pintar(fila, enlace)
                paquete.addChild(fila)
                filas[i] = fila
            self.arbol.insertTopLevelItem(indice + posicion, paquete)
            paquete.setExpanded(True)
            paquetes.append(paquete)
        self.arbol.blockSignals(False)

        self.paquetes[hilo] = (paquetes, filas)
        for paquete in paquetes:
            self._pintar_paquete(paquete)
        self.temporizador_refresco.start()

    def _nuevo_paquete(self, titulo: str, captura: Captura) -> QTreeWidgetItem:
        paquete = QTreeWidgetItem([titulo])
        # ItemIsAutoTristate: la casilla del paquete refleja a sus hijos
        # (todos marcados ☑, ninguno ☐, algunos ▣) y al pulsarla los cambia a todos.
        paquete.setFlags(paquete.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
        # La Captura de la que sale (la misma para todos sus paquetes): dice a qué
        # subcarpeta van sus archivos al descargarlos.
        paquete.setData(COL_NOMBRE, Qt.UserRole, captura)
        fuente = paquete.font(COL_NOMBRE)
        fuente.setBold(True)
        paquete.setFont(COL_NOMBRE, fuente)
        return paquete

    def _al_comprobar(self, hilo: HiloCapturador, indice: int, enlace: Enlace) -> None:
        if hilo not in self.paquetes:
            return  # paquete ya quitado o añadido a descargas
        _, filas = self.paquetes[hilo]
        fila = filas[indice]
        paquete = fila.parent()
        if paquete is None:
            return  # esta fila ya se quitó o se añadió a descargas
        # La copia comprobada no sabe que ya estaba en la lista: se lo decimos.
        enlace.ya_en_lista = fila.data(COL_NOMBRE, ROL_ENLACE).ya_en_lista
        # Cada setText() dispararía itemChanged -> _actualizar_resumen(), que recorre todo
        # el árbol. Bloqueamos esos avisos mientras pintamos y refrescamos una sola vez.
        self.arbol.blockSignals(True)
        self._pintar(fila, enlace)
        if enlace.disponible is False:
            fila.setCheckState(COL_NOMBRE, Qt.Unchecked)  # no tiene sentido descargarlo
        self._pintar_paquete(paquete)
        self.arbol.blockSignals(False)
        self.temporizador_refresco.start()

    def _al_fallar(self, provisional: QTreeWidgetItem, mensaje: str) -> None:
        if self.arbol.indexOfTopLevelItem(provisional) < 0:
            return
        provisional.setText(COL_DISPONIBLE, tr("Error"))
        provisional.setForeground(COL_DISPONIBLE, QBrush(_colores()[1]))
        provisional.setToolTip(COL_DISPONIBLE, mensaje)
        provisional.setToolTip(COL_NOMBRE, mensaje)

    def _al_terminar(self, hilo: HiloCapturador) -> None:
        self.hilos.discard(hilo)
        hilo.deleteLater()

    # ---- Añadir, quitar y vaciar ----

    def anadir_marcados(self) -> None:
        seleccion = []
        for paquete in self._paquetes_con_captura():
            captura: Captura = paquete.data(COL_NOMBRE, Qt.UserRole)
            subcarpeta = captura.titulo if captura.es_lista else ""
            # Solo lo VISIBLE y marcado: lo que ocultan las Vistas no se descarga.
            marcados = [f for f in _hijos(paquete)
                        if not f.isHidden() and f.checkState(COL_NOMBRE) == Qt.Checked]
            seleccion += [(f.data(COL_NOMBRE, ROL_ENLACE), subcarpeta) for f in marcados]
            self._quitar_filas(paquete, marcados)  # como en JDownloader: lo añadido sale

        if seleccion:
            self.anadir_a_descargas.emit(seleccion)
        self._refrescar()

    def vaciar(self) -> None:
        self.detener_todo()
        self.paquetes.clear()
        # No usamos arbol.clear(): DESTRUIRÍA las filas en C++, y si un hilo aún en marcha
        # avisara después sobre una de ellas, Python fallaría ("C++ object already deleted").
        # takeTopLevelItem() las saca del árbol sin destruirlas; Python las libera cuando
        # ya nadie las usa.
        while self.arbol.topLevelItemCount():
            self.arbol.takeTopLevelItem(0)
        self._refrescar()

    def detener_todo(self) -> None:
        for hilo in self.hilos:
            hilo.detener()

    def _quitar_seleccion(self) -> None:
        for item in self.arbol.selectedItems():
            padre = item.parent()
            if padre is None:
                if self.arbol.indexOfTopLevelItem(item) >= 0:
                    self._quitar_paquete(item)        # un paquete entero
            elif self.arbol.indexOfTopLevelItem(padre) >= 0:
                self._quitar_filas(padre, [item])     # un enlace suelto
        self._refrescar()

    def _quitar_filas(self, paquete: QTreeWidgetItem, filas: list[QTreeWidgetItem]) -> None:
        for fila in filas:
            paquete.removeChild(fila)
        if paquete.childCount() == 0:
            self._quitar_paquete(paquete)
        else:
            self._pintar_paquete(paquete)

    def _quitar_paquete(self, paquete: QTreeWidgetItem) -> None:
        for hilo, (lista, _) in list(self.paquetes.items()):
            if any(p is paquete for p in lista):
                lista[:] = [p for p in lista if p is not paquete]
                if not lista:            # ya no le queda ningún paquete a ese análisis
                    hilo.detener()
                    del self.paquetes[hilo]
        self.arbol.takeTopLevelItem(self.arbol.indexOfTopLevelItem(paquete))  # ver vaciar()

    def _marcar_seleccion(self, estado: Qt.CheckState) -> None:
        for item in self.arbol.selectedItems():
            # Marcar un paquete marca sus hijos (gracias a ItemIsAutoTristate).
            if item.flags() & Qt.ItemIsUserCheckable:
                item.setCheckState(COL_NOMBRE, estado)

    def _urls_seleccion(self) -> list[str]:
        """Los enlaces de lo seleccionado: filas, paquetes enteros y también los paquetes
        que fallaron al analizarse (los que dicen "Error")."""
        urls = []
        for item in self.arbol.selectedItems():
            filas = [item] if item.parent() else _hijos(item)
            for fila in filas:
                enlace = fila.data(COL_NOMBRE, ROL_ENLACE)
                if enlace and enlace.url not in urls:
                    urls.append(enlace.url)
            for url in item.data(COL_NOMBRE, ROL_URLS) or []:
                if url not in urls:
                    urls.append(url)
        return urls

    def _abrir_en_el_navegador(self) -> None:
        """Abre lo seleccionado en el navegador. Sirve, por ejemplo, cuando la web pide
        comprobar que eres una persona (Cloudflare): allí lo pasas y descargas con la
        extensión. Como mucho 10 pestañas de golpe."""
        for url in self._urls_seleccion()[:10]:
            QDesktopServices.openUrl(QUrl(url))

    def _copiar_seleccion(self) -> None:
        urls = self._urls_seleccion()
        if urls:
            # Recordamos el texto para que la vigilancia del portapapeles no lo capture.
            self.texto_propio = "\n".join(urls)
            QApplication.clipboard().setText(self.texto_propio)
            self.aviso.emit(tr("{n} enlace(s) copiado(s)", n=len(urls)))

    # ---- Vistas, filtros y resumen ----

    def _refrescar(self) -> None:
        """Recalcula los conteos del panel Vistas, reaplica los filtros y el resumen."""
        conteos = {"tipo": Counter(), "servidor": Counter(), "estado": Counter()}
        for paquete in self._paquetes_con_captura():
            for fila in _hijos(paquete):
                # Counter suma 1 a cada clave: Counter({"Ejecutable": 12, "Imagen": 3})
                for clave, valor in _valores(fila.data(COL_NOMBRE, ROL_ENLACE)).items():
                    conteos[clave][valor] += 1
        self.vistas.actualizar(conteos)
        self._aplicar_filtros()

    def _aplicar_filtros(self) -> None:
        for paquete in self._paquetes_con_captura():
            visibles = 0
            for fila in _hijos(paquete):
                oculto = self.vistas.esta_oculto(_valores(fila.data(COL_NOMBRE, ROL_ENLACE)))
                fila.setHidden(oculto)
                visibles += not oculto
            paquete.setHidden(visibles == 0)  # paquete sin nada visible: fuera de la vista
        self._actualizar_resumen()

    def _actualizar_resumen(self) -> None:
        marcados, tamano, ocultos = 0, 0, 0
        for paquete in self._paquetes_con_captura():
            for fila in _hijos(paquete):
                if fila.isHidden():
                    ocultos += 1
                elif fila.checkState(COL_NOMBRE) == Qt.Checked:
                    marcados += 1
                    tamano += fila.data(COL_NOMBRE, ROL_ENLACE).tamano or 0
        texto = tr("{n} marcado(s)", n=marcados)
        if tamano:
            texto += f" · {formatear_tamano(tamano)}"
        if ocultos:
            texto += tr("  ({n} oculto(s) por las Vistas)", n=ocultos)
        self.resumen.setText(texto)
        self.boton_anadir.setEnabled(marcados > 0)

    def _paquetes_con_captura(self) -> list[QTreeWidgetItem]:
        """Los paquetes de verdad (no los provisionales "Analizando…" ni los de error)."""
        items = [self.arbol.topLevelItem(i) for i in range(self.arbol.topLevelItemCount())]
        return [p for p in items if p.data(COL_NOMBRE, Qt.UserRole) is not None]

    # ---- Pintar filas ----

    def repintar_colores(self) -> None:
        """Tras cambiar el tema: vuelve a pintar cada fila con los colores nuevos."""
        self.arbol.blockSignals(True)
        for paquete in self._paquetes_con_captura():
            for fila in _hijos(paquete):
                self._pintar(fila, fila.data(COL_NOMBRE, ROL_ENLACE))
        self.arbol.blockSignals(False)

    def _pintar(self, fila: QTreeWidgetItem, enlace: Enlace) -> None:
        fila.setData(COL_NOMBRE, ROL_ENLACE, enlace)
        fila.setText(COL_NOMBRE, enlace.nombre)
        aviso = tr("Ya está en tu lista de descargas") + "\n" if enlace.ya_en_lista else ""
        huella = f"\nSHA-256: {enlace.huella}" if enlace.huella else ""
        fila.setToolTip(COL_NOMBRE, f"{aviso}{enlace.url}{huella}")
        fuente = fila.font(COL_NOMBRE)
        fuente.setItalic(enlace.ya_en_lista)      # en cursiva: ya lo tienes
        fila.setFont(COL_NOMBRE, fuente)
        fila.setText(COL_TIPO, tr(enlace.tipo))
        fila.setText(COL_TAMANO, formatear_tamano(enlace.tamano))
        fila.setTextAlignment(COL_TAMANO, Qt.AlignRight | Qt.AlignVCenter)
        fila.setText(COL_SERVIDOR, enlace.servidor)
        if enlace.disponible is None and enlace.detalle:
            fila.setText(COL_DISPONIBLE, tr("No comprobado"))     # el motivo, en el tooltip
            fila.setForeground(COL_DISPONIBLE, QBrush())
        elif enlace.disponible is None:
            fila.setText(COL_DISPONIBLE, tr("Comprobando…") if not enlace.es_video_web or
                         enlace.nombre == enlace.url else "—")
            fila.setForeground(COL_DISPONIBLE, QBrush())
        else:
            verde, rojo = _colores()
            fila.setText(COL_DISPONIBLE, tr(estado_de(replace(enlace, ya_en_lista=False))))
            fila.setForeground(COL_DISPONIBLE, QBrush(verde if enlace.disponible else rojo))
        fila.setToolTip(COL_DISPONIBLE, enlace.detalle)

    def _pintar_paquete(self, paquete: QTreeWidgetItem) -> None:
        enlaces = [f.data(COL_NOMBRE, ROL_ENLACE) for f in _hijos(paquete)]
        total = sum(e.tamano or 0 for e in enlaces)
        en_linea = sum(e.disponible is True for e in enlaces)
        fuera = sum(e.disponible is False for e in enlaces)
        paquete.setText(COL_TIPO, tr('{n} enlace(s)', n=len(enlaces)))
        paquete.setText(COL_TAMANO, formatear_tamano(total) if total else "—")
        paquete.setTextAlignment(COL_TAMANO, Qt.AlignRight | Qt.AlignVCenter)
        partes = [tr("{n} en línea", n=en_linea)] if en_linea else []
        if fuera:
            partes.append(tr("{n} fuera", n=fuera))
        paquete.setText(COL_DISPONIBLE, ", ".join(partes))


def _hijos(paquete: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    return [paquete.child(j) for j in range(paquete.childCount())]


def _valores(enlace: Enlace) -> dict[str, str]:
    """Los valores de un enlace para cada grupo del panel Vistas."""
    return {"tipo": enlace.tipo, "servidor": enlace.servidor, "estado": estado_de(enlace)}
