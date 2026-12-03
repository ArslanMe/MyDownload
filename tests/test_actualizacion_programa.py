"""Pruebas de la actualización del propio programa, con una "API de GitHub" local."""
import hashlib
import io
import json
import subprocess
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from descargador import actualizacion_programa as ap


def zip_en_memoria(archivos: dict[str, bytes]) -> bytes:
    """Un .zip hecho en memoria (io.BytesIO es un "archivo" que vive en la RAM)."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w") as z:
        for nombre, contenido in archivos.items():
            z.writestr(nombre, contenido)
    return memoria.getvalue()


ZIP_BUENO = zip_en_memoria({"Descargador/Descargador.exe": b"exe nuevo",
                            "Descargador/_internal/datos.txt": b"datos nuevos"})


class ApiFalsa(ThreadingHTTPServer):
    """Responde /releases/latest con lo que pongamos en self.release, y /zip con self.zip."""

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Manejador)
        self.zip = ZIP_BUENO
        self.release = {}

    @property
    def base(self):
        return f"http://127.0.0.1:{self.server_address[1]}"

    def publicar(self, etiqueta, zip_=ZIP_BUENO, huella=None, **extra):
        self.zip = zip_
        self.release = {"tag_name": etiqueta, "body": "- Novedad", "html_url": "https://x",
                        "assets": [{"name": ap.NOMBRE_ZIP, "size": len(zip_),
                                    "browser_download_url": f"{self.base}/zip",
                                    "digest": "sha256:" + (huella or hashlib.sha256(zip_).hexdigest())}],
                        **extra}


class _Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        cuerpo = self.server.zip if self.path == "/zip" else json.dumps(self.server.release).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(ap, "CARPETA", tmp_path / "actualizacion")
    s = ApiFalsa()
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def buscar(api, actual="0.2.0"):
    return ap.buscar_version_nueva(actual, url=f"{api.base}/releases/latest")


def test_comparar_versiones():
    assert ap.a_tupla("V0.10.0") > ap.a_tupla("0.9.9")     # como texto saldría al revés
    assert ap.a_tupla("v1.0.0") == ap.a_tupla("1.0.0")


def test_detecta_solo_versiones_nuevas(api):
    api.publicar("v0.3.0")
    nueva = buscar(api)
    assert (nueva.version, nueva.tamano, nueva.notas) == ("0.3.0", len(ZIP_BUENO), "- Novedad")
    api.publicar("V0.2.0")
    assert buscar(api) is None                              # la misma
    api.publicar("v0.1.0")
    assert buscar(api) is None                              # más vieja
    api.publicar("v0.9.0", prerelease=True)
    assert buscar(api) is None                              # versión de pruebas: no
    api.publicar("v0.9.0")
    api.release["assets"] = []
    assert buscar(api) is None                              # aún sin .zip


def test_descargar_y_preparar(api):
    api.publicar("v0.3.0")
    zip_ = ap.descargar(buscar(api))
    carpeta = ap.preparar(zip_)
    assert (carpeta / "Descargador.exe").read_bytes() == b"exe nuevo"
    assert (carpeta / "_internal" / "datos.txt").exists()


def test_huella_equivocada_se_rechaza(api):
    api.publicar("v0.3.0", huella="0" * 64)
    with pytest.raises(ValueError, match="huella"):
        ap.descargar(buscar(api))
    assert not list(ap.CARPETA.glob("*.zip*"))              # no queda nada a medias


def test_zip_con_trampa_se_rechaza(api, tmp_path):
    trampa = tmp_path / "trampa.zip"
    trampa.write_bytes(zip_en_memoria({"Descargador/Descargador.exe": b"x",
                                       "../../fuera.txt": "te pillé".encode()}))
    with pytest.raises(ValueError, match="no permitida"):
        ap.preparar(trampa)
    assert not (tmp_path / "fuera.txt").exists()


def test_zip_sin_exe_se_rechaza(api, tmp_path):
    vacio = tmp_path / "vacio.zip"
    vacio.write_bytes(zip_en_memoria({"leeme.txt": b"hola"}))
    with pytest.raises(ValueError, match="Descargador.exe"):
        ap.preparar(vacio)


@pytest.mark.skipif(sys.platform != "win32", reason="el reemplazo usa PowerShell y robocopy")
def test_script_de_reemplazo_en_windows(api, tmp_path):
    """El script de verdad: espera a que acabe un proceso, copia encima y respeta lo ajeno."""
    origen = tmp_path / "nueva" / "Descargador"
    (origen / "_internal").mkdir(parents=True)
    (origen / "Descargador.exe").write_text("nuevo")
    (origen / "_internal" / "datos.txt").write_text("nuevo")
    destino = tmp_path / "instalado"
    (destino / "_internal").mkdir(parents=True)
    (destino / "Descargador.exe").write_text("viejo")
    (destino / "mis_notas.txt").write_text("del usuario")
    # Un proceso que tarda 3 s en terminar hace de "programa que se está cerrando".
    proceso = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])
    registro = ap.lanzar_reemplazo(origen, destino, exe=None, proceso=proceso.pid)
    limite = time.monotonic() + 90
    while time.monotonic() < limite:
        if registro.exists() and "Actualizado" in registro.read_text(encoding="utf-8", errors="replace"):
            break
        time.sleep(1)
    # Si falla, que el error cuente qué pasó: el registro del script y lo que escribió
    # PowerShell (incluidos sus errores, si el script ni siquiera arrancó).
    salida = registro.with_name("reemplazar.salida.txt")
    texto = "\n".join(f"--- {r.name}:\n" + r.read_text(encoding="utf-8", errors="replace")
                      for r in (registro, salida) if r.exists())
    assert (destino / "Descargador.exe").read_text() == "nuevo", texto
    assert (destino / "_internal" / "datos.txt").read_text() == "nuevo"
    assert (destino / "mis_notas.txt").read_text() == "del usuario"   # no se borra lo ajeno
    assert proceso.poll() is not None                                  # esperó a que acabara


# --------------------------------------------------------------------------------------
# Instalado o portable: cada uno baja lo suyo
# --------------------------------------------------------------------------------------

def publicar_con_instalador(api, instalador=b"MZ instalador"):
    api.publicar("v0.3.0")
    api.release["assets"].append({"name": ap.NOMBRE_INSTALADOR, "size": len(instalador),
                                  "browser_download_url": f"{api.base}/zip",
                                  "digest": "sha256:" + hashlib.sha256(instalador).hexdigest()})


def test_instalado_baja_el_instalador_y_portable_el_zip(api):
    publicar_con_instalador(api)
    instalado = ap.buscar_version_nueva("0.2.0", url=f"{api.base}/releases/latest", instalado=True)
    assert instalado.es_instalador and instalado.nombre == ap.NOMBRE_INSTALADOR
    portable = buscar(api)
    assert not portable.es_instalador and portable.nombre == ap.NOMBRE_ZIP
    # Una Release antigua, solo con .zip: el instalado también puede usarlo.
    api.publicar("v0.3.0")
    antigua = ap.buscar_version_nueva("0.2.0", url=f"{api.base}/releases/latest", instalado=True)
    assert antigua.nombre == ap.NOMBRE_ZIP


def test_descargar_el_instalador(api):
    publicar_con_instalador(api)
    nueva = ap.buscar_version_nueva("0.2.0", url=f"{api.base}/releases/latest", instalado=True)
    api.zip = b"MZ instalador"          # la API falsa sirve en /zip lo que pongamos aquí
    ruta = ap.descargar(nueva)
    assert ruta.name == ap.NOMBRE_INSTALADOR and ruta.read_bytes() == b"MZ instalador"


@pytest.mark.skipif(sys.platform != "win32", reason="el script usa PowerShell")
def test_script_del_instalador_en_windows(api, tmp_path):
    """El script de verdad, con un "instalador" falso (un .bat) que apunta lo que recibe."""
    recibido = tmp_path / "recibido.txt"
    instalador = tmp_path / "falso.bat"
    instalador.write_text(f'@echo %* > "{recibido}"\n@exit /b 0\n')
    proceso = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(2)"])
    registro = ap.lanzar_instalador(instalador, exe=None, proceso=proceso.pid)
    limite = time.monotonic() + 90
    while time.monotonic() < limite and not (registro.exists() and "Actualizado" in
                                             registro.read_text(encoding="utf-8", errors="replace")):
        time.sleep(1)
    salida = registro.with_name("instalar.salida.txt")
    texto = "\n".join(f"--- {r.name}:\n" + r.read_text(encoding="utf-8", errors="replace")
                      for r in (registro, salida) if r.exists())
    assert recibido.exists(), texto
    argumentos = recibido.read_text()
    # /SILENT: sin preguntas pero CON ventana de progreso (se ve que se está instalando).
    assert "/SILENT" in argumentos and "/VERYSILENT" not in argumentos and "/ACTUALIZAR" in argumentos
    assert proceso.poll() is not None                   # esperó a que el programa se cerrara
    assert not instalador.exists()                      # y borró el instalador usado
    assert ap.estado_actualizacion() == "ok"            # y dejó dicho cómo fue
    assert ap.estado_actualizacion() is None            # (se lee una sola vez)


def test_estado_de_la_actualizacion(api):
    """Lo que el programa lee al abrirse: "instalando" (se está instalando ahora mismo),
    o cómo fue la última ("ok", "error 5"), una sola vez."""
    import os
    estado = ap.archivo_estado()
    estado.parent.mkdir(parents=True, exist_ok=True)
    assert ap.estado_actualizacion() is None
    estado.write_text("instalando", encoding="utf-8")
    assert ap.estado_actualizacion() == "instalando" and estado.exists()   # se queda
    # Un "instalando" de hace mucho es de un intento que se cortó: se olvida.
    viejo = estado.stat().st_mtime - ap.CADUCA - 60
    os.utime(estado, (viejo, viejo))
    assert ap.estado_actualizacion() is None and not estado.exists()
    estado.write_text("error 5\r\n", encoding="utf-8-sig")              # así lo escribe PowerShell
    assert ap.estado_actualizacion() == "error 5"
    assert ap.estado_actualizacion() is None
