"""Una sola copia del Descargador abierta a la vez.

¿Por qué? Con "Iniciar con Windows" el programa ya está abierto (escondido en la bandeja)
y es fácil volver a abrirlo desde el menú Inicio sin darse cuenta. Dos copias a la vez
escribirían el mismo historial y se pisarían.

¿Cómo? Con un "canal local" de Qt (QLocalServer / QLocalSocket): en Windows es una
tubería con nombre ("named pipe"), en Linux un archivo especial. Funciona como un
servidor web en miniatura que solo se ve dentro de este PC:

  1. Al arrancar, intentamos CONECTARNOS al canal "Descargador-<usuario>".
  2. Si alguien contesta, ya hay una copia abierta: le enviamos "mostrar" (para que
     traiga su ventana al frente) y esta copia se cierra sin abrir nada.
  3. Si nadie contesta, somos la primera: CREAMOS el canal y escuchamos. Cada vez que
     una copia nueva nos escribe "mostrar", emitimos la señal `mostrar_pedido`.

Además, en Windows creamos un "mutex con nombre" (DescargadorEnMarcha). El instalador
lo busca (AppMutex en instalador.iss) para pedirte que cierres el programa antes de
instalar o desinstalar, en vez de fallar al no poder sobrescribir el .exe.
"""
import getpass
import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

NOMBRE_MUTEX = "DescargadorEnMarcha"
ORDEN_MOSTRAR = b"mostrar\n"
ESPERA_MS = 1000


def nombre_del_canal() -> str:
    # Con el usuario en el nombre: en un PC compartido, cada uno tiene su copia.
    try:
        usuario = getpass.getuser()
    except Exception:  # noqa: BLE001 - sin usuario conocido, un nombre fijo sirve igual
        usuario = "usuario"
    return f"Descargador-{usuario}"


class InstanciaUnica(QObject):
    mostrar_pedido = Signal()

    def __init__(self, nombre: str | None = None, padre=None) -> None:
        super().__init__(padre)
        self.nombre = nombre or nombre_del_canal()
        self.servidor: QLocalServer | None = None
        self._mutex = None

    def avisar_a_la_primera(self) -> bool:
        """Si ya hay una copia abierta, le pide que se muestre y devuelve True."""
        socket = QLocalSocket()
        socket.connectToServer(self.nombre)
        if not socket.waitForConnected(ESPERA_MS):
            return False
        socket.write(ORDEN_MOSTRAR)
        socket.waitForBytesWritten(ESPERA_MS)
        socket.disconnectFromServer()
        return True

    def escuchar(self) -> None:
        """Somos la primera copia: abrimos el canal para atender a las siguientes."""
        self.servidor = QLocalServer(self)
        # Solo el usuario actual puede conectarse (no otros usuarios del mismo PC).
        self.servidor.setSocketOptions(QLocalServer.UserAccessOption)
        if not self.servidor.listen(self.nombre):
            # En Linux, si el programa se cerró de golpe, queda el archivo del canal
            # anterior y listen() falla: lo borramos y probamos otra vez.
            QLocalServer.removeServer(self.nombre)
            self.servidor.listen(self.nombre)
        self.servidor.newConnection.connect(self._al_conectarse)
        self._crear_mutex()

    def _al_conectarse(self) -> None:
        while self.servidor.hasPendingConnections():
            socket = self.servidor.nextPendingConnection()
            # La otra copia escribe nada más conectarse: esperamos su mensaje aquí mismo
            # (como mucho 1 s, y solo cuando alguien abre otra copia). Así no queda nada
            # pendiente que Qt tenga que avisarnos más tarde.
            if socket.canReadLine() or socket.waitForReadyRead(ESPERA_MS):
                if bytes(socket.readLine()) == ORDEN_MOSTRAR:
                    self.mostrar_pedido.emit()
            socket.disconnectFromServer()
            socket.deleteLater()      # que Qt lo borre cuando termine con él

    def cerrar(self) -> None:
        if self.servidor is not None:
            self.servidor.close()

    def _crear_mutex(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes
        # Basta con crearlo y guardarlo: Windows lo borra solo cuando el programa termina.
        self._mutex = ctypes.windll.kernel32.CreateMutexW(None, False, NOMBRE_MUTEX)
