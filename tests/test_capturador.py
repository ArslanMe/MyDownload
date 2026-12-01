"""Pruebas del capturador (Releases de GitHub, carpetas "Index of", volúmenes) y de las
sumas de comprobación (SHA-256)."""
import hashlib
import json
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from descargador.motor import capturador, huellas
from descargador.motor.capturador import Enlace, agrupar_volumenes
from descargador.motor.descarga import descargar
from servidor_pruebas import ServidorPruebas, contenido


def arrancar(servidor):
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_address[1]}"


# ---------------------------------------------------------------- huellas
def test_calcular_y_comparar(tmp_path):
    ruta = tmp_path / "a.bin"
    ruta.write_bytes(b"hola" * 1000)
    esperada = hashlib.sha256(b"hola" * 1000).hexdigest()
    assert huellas.calcular(ruta) == esperada
    # Lo que se pega de una web suele traer mayúsculas, espacios y el nombre del archivo.
    assert huellas.coincide(ruta, f"SHA256 (a.bin) = {esperada.upper()}")
    assert not huellas.coincide(ruta, "0" * 64)
    assert huellas.algoritmo_por_longitud(hashlib.md5(b"x").hexdigest()) == "md5"
    with pytest.raises(ValueError):
        huellas.coincide(ruta, "esto no es una suma")


def test_calcular_se_puede_cancelar(tmp_path):
    ruta = tmp_path / "grande.bin"
    ruta.write_bytes(bytes(3 * 1024 * 1024))
    with pytest.raises(InterruptedError):
        huellas.calcular(ruta, cancelar=lambda: True)


@pytest.fixture(scope="module")
def servidor():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


def test_descarga_con_huella_correcta_e_incorrecta(servidor, tmp_path):
    datos = contenido(300_000, 1)
    buena = hashlib.sha256(datos).hexdigest()
    ruta = descargar(f"{servidor.base}/archivo/300000", tmp_path / "a", "mejor", huella_esperada=buena)
    assert ruta.read_bytes() == datos
    with pytest.raises(ValueError, match="no coincide"):
        descargar(f"{servidor.base}/archivo/300000", tmp_path / "b", "mejor", huella_esperada="0" * 64)


# ---------------------------------------------------------------- volúmenes
def enlaces(*nombres):
    return [Enlace(url=f"http://x/{n}", nombre=n, tipo="Comprimido", servidor="x") for n in nombres]


def test_agrupar_volumenes():
    lista = enlaces("peli.part1.rar", "leeme.txt", "peli.part2.rar", "peli.part3.rar",
                    "datos.7z.001", "datos.7z.002", "viejo.rar", "viejo.r00", "viejo.r01",
                    "solo.zip.001")
    grupos, resto = agrupar_volumenes(lista)
    titulos = {titulo: [lista[i].nombre for i in indices] for titulo, indices in grupos}
    assert titulos == {
        "peli (3 partes)": ["peli.part1.rar", "peli.part2.rar", "peli.part3.rar"],
        "datos.7z (2 partes)": ["datos.7z.001", "datos.7z.002"],
        "viejo (3 partes)": ["viejo.rar", "viejo.r00", "viejo.r01"],
    }
    # Un único volumen no es un paquete: se queda con los demás archivos.
    assert [lista[i].nombre for i in resto] == ["leeme.txt", "solo.zip.001"]


# ---------------------------------------------------------------- Releases de GitHub
class _ApiFalsa(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path != "/repos/yo/proyecto/releases/tags/v1.2":
            self.send_error(404)
            return
        cuerpo = json.dumps({"tag_name": "v1.2", "assets": [
            {"name": "app.zip", "size": 1234, "digest": "sha256:" + "ab" * 32,
             "browser_download_url": "https://github.com/yo/proyecto/releases/download/v1.2/app.zip"},
            {"name": "notas", "size": 10, "digest": None,
             "browser_download_url": "https://github.com/yo/proyecto/releases/download/v1.2/notas"},
        ]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)


def test_release_de_github(monkeypatch):
    api = ThreadingHTTPServer(("127.0.0.1", 0), _ApiFalsa)
    monkeypatch.setattr(capturador, "API_GITHUB", arrancar(api))
    try:
        captura = capturador.capturar("https://github.com/yo/proyecto/releases/tag/v1.2")
    finally:
        api.shutdown()
    assert captura.titulo == "proyecto v1.2"
    app, notas = captura.enlaces
    assert (app.nombre, app.tamano, app.huella, app.disponible) == ("app.zip", 1234, "ab" * 32, True)
    assert notas.huella == "" and notas.tipo == "Archivo"


# ---------------------------------------------------------------- carpetas "Index of"
def test_carpeta_index_of_con_subcarpetas(tmp_path):
    (tmp_path / "pub" / "docs" / "viejos").mkdir(parents=True)
    (tmp_path / "pub" / "programa.exe").write_bytes(b"1")
    (tmp_path / "pub" / "docs" / "manual.pdf").write_bytes(b"2")
    (tmp_path / "pub" / "docs" / "viejos" / "LEEME").write_bytes(b"3")
    (tmp_path / "fuera.txt").write_bytes(b"no")
    # El servidor de Python pone el título "Directory listing for /pub/".
    servidor = ThreadingHTTPServer(("127.0.0.1", 0),
                                   partial(SimpleHTTPRequestHandler, directory=str(tmp_path)))
    servidor.RequestHandlerClass.log_message = lambda *a: None
    base = arrancar(servidor)
    try:
        captura = capturador.capturar(f"{base}/pub/")
    finally:
        servidor.shutdown()
    encontrados = {(e.carpeta_relativa, Path(e.url).name) for e in captura.enlaces}
    assert encontrados == {("", "programa.exe"), ("docs", "manual.pdf"), ("docs/viejos", "LEEME")}
    assert captura.titulo == "pub"
