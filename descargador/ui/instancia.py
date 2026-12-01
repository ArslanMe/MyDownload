"""Una sola copia del Descargador abierta a la vez.

¿Por qué? Con "Iniciar con Windows" el programa ya está abierto (escondido en la bandeja)
y es fácil volver a abrirlo desde el menú Inicio sin darse cuenta. Dos copias a la vez
escribirían el mismo historial y se pisarían.

¿Cómo? Con un "canal local" de Qt (QLocalServer / QLocalSocket): en Windows es una
tubería con nombre ("named pipe"), en Linux un archivo especial. Funciona como un
servidor web en miniatura que solo se ve dentro de este PC:

  1. Al arrancar, intentamos CONECTARNOS al canal "Descargador-<usuario>".
  2. Si alguien contesta, ya hay una copia abierta: le enviamos "mostrar" (para que
     traiga su ventana al frente), esperamos su "ok" y esta copia se cierra sin abrir
     nada. (Esperar el "ok" importa: en Windows, si colgáramos nada más escribir, la
     primera copia podría no llegar a leer el mensaje.)
  3. Si nadie contesta, somos la primera: CREAMOS el canal y escuchamos. Cada vez que
     una copia nueva nos escribe "mostrar", contestamos "ok" y emitimos la señal
     `mostrar_pedido`.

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
RECIBIDO = b"ok\n"
ESPERA_MS = 2000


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
        socket.waitForReadyRead(ESPERA_MS)      # el "ok" de la primera (o se acaba el tiempo)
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
            # Leemos cuando llegue el mensaje (puede tardar unos milisegundos). Conectamos
            # a un MÉTODO (no a una lambda): si este objeto desaparece, Qt corta la
            # conexión solo y no queda ninguna función apuntando a algo ya borrado.
            socket.readyRead.connect(self._leer)
            socket.disconnected.connect(socket.deleteLater)
            self._leer(socket)        # por si el mensaje ya había llegado

    def _leer(self, socket: QLocalSocket | None = None) -> None:
        # sender(): el socket que emitió readyRead (cuando nos llama Qt).
        socket = socket or self.sender()
        while socket.canReadLine():
            if bytes(socket.readLine()) == ORDEN_MOSTRAR:
                socket.write(RECIBIDO)
                socket.flush()
                self.mostrar_pedido.emit()

    def cerrar(self) -> None:
        if self.servidor is not None:
            self.servidor.close()

    def _crear_mutex(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes
        # Basta con crearlo y guardarlo: Windows lo borra solo cuando el programa termina.
        self._mutex = ctypes.windll.kernel32.CreateMutexW(None, False, NOMBRE_MUTEX)
