"""Panel "Vistas" del capturador, como el de JDownloader: filtros con casillas.

    Vistas                       Nº
    ☑ Tipos de archivo
        ☑ Ejecutable             12
        ☐ Imagen                  3     <- desmarcado: las imágenes se ocultan
    ☑ Servidores
        ☑ github.com             54
    ☑ Disponibilidad
        ☑ En línea               60
        ☑ Fuera de línea          1

Este panel no sabe nada de enlaces: recibe unos CONTEOS para dibujarse y avisa con
una señal cuando el usuario cambia una casilla. Quien lo usa decide qué ocultar.
"""
from collections import Counter

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHeaderView, QTreeWidget, QTreeWidgetItem
from descargador.idioma import N_, tr

# (clave interna, título visible). La clave es la que usa el capturador.
GRUPOS = [("tipo", N_("Tipos de archivo")), ("servidor", N_("Servidores")),
          ("estado", N_("Disponibilidad"))]


class PanelVistas(QTreeWidget):
    filtros_cambiados = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderLabels([tr("Vistas"), "Nº"])
        self.setRootIsDecorated(False)       # sin flechitas de desplegar: siempre abierto
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.setMinimumWidth(220)
        # Lo que el usuario ha desmarcado: {"tipo": {"Imagen"}, "servidor": set(), ...}
        # Se guarda aparte de los elementos del árbol porque el árbol se redibuja entero
        # cada vez que cambian los conteos, y no queremos perder lo que había elegido.
        self.ocultos: dict[str, set[str]] = {clave: set() for clave, _ in GRUPOS}
        self.itemChanged.connect(self._al_cambiar)

    def actualizar(self, conteos: dict[str, Counter]) -> None:
        """Redibuja el panel con los conteos actuales, respetando lo desmarcado."""
        # Mientras reconstruimos, cada setCheckState() dispararía itemChanged como si lo
        # hubiera pulsado el usuario. blockSignals(True) silencia esas señales.
        self.blockSignals(True)
        self.clear()
        for clave, titulo in GRUPOS:
            if not conteos[clave]:
                continue
            grupo = QTreeWidgetItem([tr(titulo)])
            grupo.setFlags(grupo.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsAutoTristate)
            fuente = grupo.font(0)
            fuente.setBold(True)
            grupo.setFont(0, fuente)
            self.addTopLevelItem(grupo)
            # most_common() ordena de más a menos frecuente, como JDownloader.
            for valor, cantidad in conteos[clave].most_common():
                # tr(valor): los tipos y estados se traducen; un servidor se queda igual.
                fila = QTreeWidgetItem([tr(valor), str(cantidad)])
                fila.setFlags(fila.flags() | Qt.ItemIsUserCheckable)
                fila.setData(0, Qt.UserRole, (clave, valor))
                fila.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                visible = valor not in self.ocultos[clave]
                fila.setCheckState(0, Qt.Checked if visible else Qt.Unchecked)
                grupo.addChild(fila)
            grupo.setExpanded(True)
        self.blockSignals(False)

    def _al_cambiar(self, item: QTreeWidgetItem, columna: int) -> None:
        datos = item.data(0, Qt.UserRole)
        if columna != 0 or datos is None:
            return  # es la cabecera de un grupo: Qt ya ha cambiado sus hijos uno a uno
        clave, valor = datos
        if item.checkState(0) == Qt.Unchecked:
            self.ocultos[clave].add(valor)
        else:
            self.ocultos[clave].discard(valor)
        self.filtros_cambiados.emit()

    def esta_oculto(self, valores: dict[str, str]) -> bool:
        """¿Debe ocultarse un enlace con estos valores ({"tipo": ..., "servidor": ...})?
        Basta con que UNO de sus valores esté desmarcado."""
        return any(valores[clave] in self.ocultos[clave] for clave, _ in GRUPOS)
