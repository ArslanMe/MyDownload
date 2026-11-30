"""Pestaña "Capturador de enlaces", al estilo de JDownloader.

Pegas un enlace -> se analiza -> aparece un PAQUETE con todo lo descargable que
contiene -> marcas lo que quieres -> "Añadir marcados a descargas".

Usamos un QTreeWidget (árbol) en vez de una tabla porque hay dos niveles:
    ☑ Mi página de descargas         (paquete)
        ☑ programa.exe               (enlace)
        ☐ roto.rar
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from descargador.motor.capturador import Captura, Enlace, formatear_tamano
from descargador.ui.hilo_capturador import HiloCapturador

COLUMNAS = ["Nombre", "Tipo", "Tamaño", "Servidor", "Disponibilidad"]
COL_NOMBRE, COL_TIPO, COL_TAMANO, COL_SERVIDOR, COL_DISPONIBLE = range(len(COLUMNAS))
ROL_ENLACE = Qt.UserRole   # en cada fila de enlace guardamos su objeto Enlace

VERDE, ROJO = QColor("#2e7d32"), QColor("#c62828")


class PanelCapturador(QWidget):
    # Señal hacia la ventana principal: lista de (Enlace, subcarpeta o "").
    anadir_a_descargas = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        # Para cada hilo: su paquete y las filas de sus enlaces (en el orden de la
        # Captura, así el "índice" que manda el hilo es la posición en esta lista).
        self.paquetes: dict[HiloCapturador, tuple[QTreeWidgetItem, list[QTreeWidgetItem]]] = {}
        self.hilos: set[HiloCapturador] = set()

        self.campo_url = QLineEdit()
        self.campo_url.setPlaceholderText(
            "Pega el enlace de una página, un archivo, un vídeo o una lista y pulsa Analizar")
        self.campo_url.setClearButtonEnabled(True)
        self.boton_analizar = QPushButton("Analizar")

        self.arbol = QTreeWidget()
        self.arbol.setHeaderLabels(COLUMNAS)
        self.arbol.setSelectionMode(QTreeWidget.ExtendedSelection)
        cabecera = self.arbol.header()
        cabecera.setStretchLastSection(False)
        cabecera.setSectionResizeMode(COL_NOMBRE, QHeaderView.Stretch)
        for col in (COL_TIPO, COL_TAMANO, COL_SERVIDOR, COL_DISPONIBLE):
            cabecera.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        self.resumen = QLabel()
        self.boton_limpiar = QPushButton("Vaciar capturador")
        self.boton_anadir = QPushButton("Añadir marcados a descargas")
        self.boton_anadir.setDefault(True)

        fila_superior = QHBoxLayout()
        fila_superior.addWidget(self.campo_url)
        fila_superior.addWidget(self.boton_analizar)
        fila_inferior = QHBoxLayout()
        fila_inferior.addWidget(self.resumen)
        fila_inferior.addStretch()      # un "muelle" que empuja los botones a la derecha
        fila_inferior.addWidget(self.boton_limpiar)
        fila_inferior.addWidget(self.boton_anadir)

        disposicion = QVBoxLayout(self)  # pasar "self" = este layout es el del panel
        disposicion.addLayout(fila_superior)
        disposicion.addWidget(self.arbol)
        disposicion.addLayout(fila_inferior)

        self.boton_analizar.clicked.connect(self.analizar)
        self.campo_url.returnPressed.connect(self.analizar)
        self.boton_limpiar.clicked.connect(self.vaciar)
        self.boton_anadir.clicked.connect(self.anadir_marcados)
        # itemChanged salta cuando cambia cualquier cosa de una fila, incluida su casilla.
        self.arbol.itemChanged.connect(self._actualizar_resumen)
        self._actualizar_resumen()

    # ---- Analizar ----

    def analizar(self) -> None:
        url = self.campo_url.text().strip()
        if not url:
            return
        self.campo_url.clear()

        # Mientras se analiza, un paquete provisional con el enlace, para que se vea
        # que algo está pasando.
        provisional = QTreeWidgetItem([url, "", "", "", "Analizando…"])
        self.arbol.addTopLevelItem(provisional)

        hilo = HiloCapturador(url)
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
            return  # el usuario vació el capturador mientras se analizaba
        self.arbol.takeTopLevelItem(indice)

        if not captura.enlaces:
            vacio = QTreeWidgetItem([captura.titulo, "", "", "", "Nada descargable"])
            self.arbol.insertTopLevelItem(indice, vacio)
            return

        paquete = QTreeWidgetItem([captura.titulo])
        # ItemIsAutoTristate: la casilla del paquete refleja a sus hijos
        # (todos marcados ☑, ninguno ☐, algunos ▣) y al pulsarla los cambia a todos.
        paquete.setFlags(paquete.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
        paquete.setData(COL_NOMBRE, Qt.UserRole, captura)
        fuente = paquete.font(COL_NOMBRE)
        fuente.setBold(True)
        paquete.setFont(COL_NOMBRE, fuente)

        self.arbol.blockSignals(True)   # sin avisos de itemChanged mientras montamos
        filas = []
        for enlace in captura.enlaces:
            fila = QTreeWidgetItem()
            fila.setFlags(fila.flags() | Qt.ItemIsUserCheckable)
            fila.setCheckState(COL_NOMBRE, Qt.Checked)
            self._pintar(fila, enlace)
            paquete.addChild(fila)
            filas.append(fila)
        self.arbol.insertTopLevelItem(indice, paquete)
        paquete.setExpanded(True)
        self.arbol.blockSignals(False)

        self.paquetes[hilo] = (paquete, filas)
        self._pintar_paquete(paquete)
        self._actualizar_resumen()

    def _al_comprobar(self, hilo: HiloCapturador, indice: int, enlace: Enlace) -> None:
        if hilo not in self.paquetes:
            return  # paquete ya quitado o añadido a descargas
        paquete, filas = self.paquetes[hilo]
        fila = filas[indice]
        if fila.parent() is None:
            return  # esta fila ya se añadió a descargas
        # Cada setText() dispararía itemChanged -> _actualizar_resumen(), que recorre todo
        # el árbol. Bloqueamos esos avisos mientras pintamos y actualizamos una sola vez.
        self.arbol.blockSignals(True)
        self._pintar(fila, enlace)
        if enlace.disponible is False:
            fila.setCheckState(COL_NOMBRE, Qt.Unchecked)  # no tiene sentido descargarlo
        self._pintar_paquete(paquete)
        self.arbol.blockSignals(False)
        self._actualizar_resumen()

    def _al_fallar(self, provisional: QTreeWidgetItem, mensaje: str) -> None:
        if self.arbol.indexOfTopLevelItem(provisional) < 0:
            return
        provisional.setText(COL_DISPONIBLE, "Error")
        provisional.setForeground(COL_DISPONIBLE, QBrush(ROJO))
        provisional.setToolTip(COL_DISPONIBLE, mensaje)
        provisional.setToolTip(COL_NOMBRE, mensaje)

    def _al_terminar(self, hilo: HiloCapturador) -> None:
        self.hilos.discard(hilo)
        hilo.deleteLater()

    # ---- Añadir y vaciar ----

    def anadir_marcados(self) -> None:
        seleccion = []
        for i in reversed(range(self.arbol.topLevelItemCount())):  # al revés: vamos quitando
            paquete = self.arbol.topLevelItem(i)
            captura: Captura | None = paquete.data(COL_NOMBRE, Qt.UserRole)
            if captura is None:
                continue  # paquete provisional o con error
            subcarpeta = captura.titulo if captura.es_lista else ""
            marcados = [paquete.child(j) for j in range(paquete.childCount())
                        if paquete.child(j).checkState(COL_NOMBRE) == Qt.Checked]
            # insert(0, ...) para conservar el orden de la pantalla aunque recorramos al revés.
            seleccion[0:0] = [(f.data(COL_NOMBRE, ROL_ENLACE), subcarpeta) for f in marcados]
            # Como en JDownloader: lo añadido sale del capturador.
            for fila in marcados:
                paquete.removeChild(fila)
            if paquete.childCount() == 0:
                self._quitar_paquete(paquete)
            else:
                self._pintar_paquete(paquete)

        if seleccion:
            self.anadir_a_descargas.emit(seleccion)
        self._actualizar_resumen()

    def vaciar(self) -> None:
        self.detener_todo()
        self.paquetes.clear()
        # No usamos arbol.clear(): DESTRUIRÍA las filas en C++, y si un hilo aún en marcha
        # avisara después sobre una de ellas, Python fallaría ("C++ object already deleted").
        # takeTopLevelItem() las saca del árbol sin destruirlas; Python las libera cuando
        # ya nadie las usa.
        while self.arbol.topLevelItemCount():
            self.arbol.takeTopLevelItem(0)
        self._actualizar_resumen()

    def detener_todo(self) -> None:
        for hilo in self.hilos:
            hilo.detener()

    def _quitar_paquete(self, paquete: QTreeWidgetItem) -> None:
        for hilo, (p, _) in list(self.paquetes.items()):
            if p is paquete:
                hilo.detener()
                del self.paquetes[hilo]
        self.arbol.takeTopLevelItem(self.arbol.indexOfTopLevelItem(paquete))  # ver vaciar()

    # ---- Pintar filas ----

    def _pintar(self, fila: QTreeWidgetItem, enlace: Enlace) -> None:
        fila.setData(COL_NOMBRE, ROL_ENLACE, enlace)
        fila.setText(COL_NOMBRE, enlace.nombre)
        fila.setToolTip(COL_NOMBRE, enlace.url)
        fila.setText(COL_TIPO, enlace.tipo)
        fila.setText(COL_TAMANO, formatear_tamano(enlace.tamano))
        fila.setTextAlignment(COL_TAMANO, Qt.AlignRight | Qt.AlignVCenter)
        fila.setText(COL_SERVIDOR, enlace.servidor)
        if enlace.disponible is None:
            fila.setText(COL_DISPONIBLE, "Comprobando…" if not enlace.es_video_web or
                         enlace.nombre == enlace.url else "—")
            fila.setForeground(COL_DISPONIBLE, QBrush())
        else:
            fila.setText(COL_DISPONIBLE, "En línea" if enlace.disponible else "Fuera de línea")
            fila.setForeground(COL_DISPONIBLE, QBrush(VERDE if enlace.disponible else ROJO))
        fila.setToolTip(COL_DISPONIBLE, enlace.detalle)

    def _pintar_paquete(self, paquete: QTreeWidgetItem) -> None:
        enlaces = [paquete.child(j).data(COL_NOMBRE, ROL_ENLACE) for j in range(paquete.childCount())]
        total = sum(e.tamano or 0 for e in enlaces)
        en_linea = sum(e.disponible is True for e in enlaces)
        fuera = sum(e.disponible is False for e in enlaces)
        paquete.setText(COL_TIPO, f"{len(enlaces)} enlace(s)")
        paquete.setText(COL_TAMANO, formatear_tamano(total) if total else "—")
        paquete.setTextAlignment(COL_TAMANO, Qt.AlignRight | Qt.AlignVCenter)
        partes = [f"{en_linea} en línea"] if en_linea else []
        if fuera:
            partes.append(f"{fuera} fuera")
        paquete.setText(COL_DISPONIBLE, ", ".join(partes))

    def _actualizar_resumen(self) -> None:
        marcados, tamano = 0, 0
        for i in range(self.arbol.topLevelItemCount()):
            paquete = self.arbol.topLevelItem(i)
            for j in range(paquete.childCount()):
                fila = paquete.child(j)
                if fila.checkState(COL_NOMBRE) == Qt.Checked:
                    marcados += 1
                    tamano += (fila.data(COL_NOMBRE, ROL_ENLACE).tamano or 0)
        texto = f"{marcados} marcado(s)"
        if tamano:
            texto += f" · {formatear_tamano(tamano)}"
        self.resumen.setText(texto)
        self.boton_anadir.setEnabled(marcados > 0)
