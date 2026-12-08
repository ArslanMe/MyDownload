"""¿Instalado o portable? e "Iniciar con Windows" (sin Qt).

El Descargador se reparte de dos maneras:

  * Instalador (Descargador-instalador.exe, hecho con Inno Setup): copia el programa en
    %LOCALAPPDATA%\\Programs\\Descargador, crea accesos directos y un desinstalador
    ("unins000.exe", junto al .exe). Se actualiza ejecutando el instalador nuevo.
  * Portable (Descargador-windows.zip): se descomprime donde quieras y ya está. Se
    actualiza copiando los archivos nuevos encima.

¿Cómo sabe el programa cuál es? Mirando si junto a él está el desinstalador.

"Iniciar con Windows": Windows abre al entrar en tu sesión todo lo que esté apuntado en
esta clave del registro (la de TU usuario, así que no hacen falta permisos):

    HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run
        Descargador = "C:\\...\\Descargador.exe" --minimizado

--minimizado hace que arranque escondido en la bandeja, sin abrir la ventana.

Enlaces "descargador://": la extensión del navegador los usa para ABRIR el programa
cuando está cerrado. Igual que "mailto:" abre tu correo, Windows mira en el registro qué
programa abre cada esquema:

    HKEY_CURRENT_USER\\Software\\Classes\\descargador
        (predeterminado) = "URL:Descargador"
        URL Protocol     = ""
        shell\\open\\command\\(predeterminado) = "C:\\...\\Descargador.exe" "%1"

("%1" es el enlace entero, que llega como argumento; el programa no necesita leerlo:
solo se abre, o trae al frente la copia que ya estaba abierta.)
"""
import sys
from pathlib import Path

from descargador.entorno import EMPAQUETADO
from descargador.idioma import tr

# La carpeta del .exe (None si corremos con "python main.py").
CARPETA_PROGRAMA = Path(sys.executable).parent if EMPAQUETADO else None

CLAVE_INICIO = r"Software\Microsoft\Windows\CurrentVersion\Run"
NOMBRE_INICIO = "Descargador"
ARGUMENTO_MINIMIZADO = "--minimizado"

# Solo tiene sentido con el .exe y en Windows: desde el código fuente, Windows tendría que
# abrir "python main.py", y eso depende de tu entorno virtual.
INICIO_DISPONIBLE = EMPAQUETADO and sys.platform == "win32"


def es_instalado(carpeta: Path | None = CARPETA_PROGRAMA) -> bool:
    """True si el programa se instaló con el instalador (hay un unins000.exe al lado)."""
    return carpeta is not None and any(carpeta.glob("unins*.exe"))


def orden_de_inicio(exe: Path) -> str:
    # Comillas alrededor de la ruta: puede tener espacios (C:\Users\Ana María\...).
    return f'"{exe}" {ARGUMENTO_MINIMIZADO}'


def _leer_inicio() -> str | None:
    """Lo que hay apuntado en el registro, o None si no hay nada."""
    import winreg   # solo existe en Windows: lo importamos aquí, no arriba
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO) as clave:
            valor, _tipo = winreg.QueryValueEx(clave, NOMBRE_INICIO)
            return valor
    except FileNotFoundError:
        return None


def inicio_con_windows() -> bool:
    return INICIO_DISPONIBLE and _leer_inicio() is not None


def poner_inicio_con_windows(activar: bool, exe: Path) -> None:
    """Apunta (o borra) el programa en la lista de "abrir al iniciar sesión".
    Lanza OSError si el registro no se deja tocar (lo decide quien llama)."""
    if not INICIO_DISPONIBLE:
        raise OSError(tr("«Iniciar con Windows» solo funciona con Descargador.exe"))
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_INICIO) as clave:
        if activar:
            winreg.SetValueEx(clave, NOMBRE_INICIO, 0, winreg.REG_SZ, orden_de_inicio(exe))
        else:
            try:
                winreg.DeleteValue(clave, NOMBRE_INICIO)
            except FileNotFoundError:
                pass   # ya no estaba: nada que hacer


ESQUEMA = "descargador"
CLAVE_ESQUEMA = rf"Software\Classes\{ESQUEMA}"


def orden_de_protocolo(exe: Path) -> str:
    return f'"{exe}" "%1"'


def registrar_protocolo(exe: Path) -> None:
    """Apunta "descargador://" a ESTE .exe (si ya apuntaba aquí, no toca nada)."""
    if not INICIO_DISPONIBLE:
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CLAVE_ESQUEMA + r"\shell\open\command") as clave:
            if winreg.QueryValueEx(clave, "")[0] == orden_de_protocolo(exe):
                return
    except OSError:
        pass   # no estaba registrado (o no se pudo leer): lo registramos
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_ESQUEMA) as clave:
            winreg.SetValueEx(clave, "", 0, winreg.REG_SZ, "URL:Descargador")
            winreg.SetValueEx(clave, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_ESQUEMA + r"\DefaultIcon") as clave:
            winreg.SetValueEx(clave, "", 0, winreg.REG_SZ, f'"{exe}",0')
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLAVE_ESQUEMA + r"\shell\open\command") as clave:
            winreg.SetValueEx(clave, "", 0, winreg.REG_SZ, orden_de_protocolo(exe))
    except OSError:
        pass   # sin esto solo falla "abrir el programa desde la extensión"


def esperar_a_que_termine(pid: int, segundos: float = 20) -> None:
    """Espera (como mucho `segundos`) a que termine el proceso `pid`. Lo usa el programa
    al reiniciarse: la copia nueva espera a que la vieja acabe de cerrarse."""
    import time
    if sys.platform == "win32":
        import ctypes
        sincronizar = 0x00100000            # SYNCHRONIZE: permiso para "esperar a" un proceso
        manejador = ctypes.windll.kernel32.OpenProcess(sincronizar, False, pid)
        if manejador:                       # 0 = ya no existe (o no se pudo abrir)
            ctypes.windll.kernel32.WaitForSingleObject(manejador, int(segundos * 1000))
            ctypes.windll.kernel32.CloseHandle(manejador)
        return
    import os
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            os.kill(pid, 0)                 # la señal 0 no hace nada: solo pregunta "¿existes?"
        except OSError:
            return
        time.sleep(0.2)


def reparar_inicio(exe: Path) -> None:
    """Si el inicio con Windows está activado pero apunta a otro sitio (moviste la carpeta
    del portable, o se instaló en otra), lo corregimos para que apunte a ESTE .exe."""
    if not INICIO_DISPONIBLE:
        return
    try:
        actual = _leer_inicio()
        if actual is not None and actual != orden_de_inicio(exe):
            poner_inicio_con_windows(True, exe)
    except OSError:
        pass   # no es grave: como mucho, al iniciar Windows no se abrirá solo
