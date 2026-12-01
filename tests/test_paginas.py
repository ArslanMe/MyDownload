"""Páginas de descarga (MediaFire y similares) y la comprobación de Cloudflare."""
import base64

import pytest

from descargador.motor import paginas
from descargador.motor.capturador import capturar
from descargador.motor.descarga import buscar_formato, descargar, es_error_definitivo
from servidor_pruebas import ServidorPruebas, contenido

# Lo esencial del HTML de verdad de una página de MediaFire (diciembre de 2026).
MEDIAFIRE = """<html><head><title>LINKAWA by BlizzBoyGames</title></head><body>
<a href="/upgrade/">Upgrade</a> <a href="https://www.mediafire.com/download/app">Get the app</a>
<a class="input popsok" aria-label="Download file"
   href="https://download1503.mediafire.com/a8vxt37kb/72az6y3qezlybk7/LINKAWA+by+BlizzBoyGames.rar"
   id="downloadButton" rel="nofollow">
      Download (1.66GB)
</a></body></html>"""
PAGINA = "https://www.mediafire.com/file/72az6y3qezlybk7/LINKAWA_by_BlizzBoyGames.rar?action=check"


def test_mediafire():
    assert paginas.enlace_directo(PAGINA, MEDIAFIRE) == \
        "https://download1503.mediafire.com/a8vxt37kb/72az6y3qezlybk7/LINKAWA+by+BlizzBoyGames.rar"


def test_mediafire_con_el_enlace_escondido():
    directo = "https://download9.mediafire.com/x/y/archivo.zip"
    escondido = base64.b64encode(directo.encode()).decode()
    html = f'<a id="downloadButton" href="javascript:void(0)" data-scrambled-url="{escondido}">Download</a>'
    assert paginas.enlace_directo(PAGINA, html) == directo


def test_boton_de_cualquier_web():
    html = """<a href="/app">Descargar la app</a> <a href="/menu">Descargas</a>
              <a class="btn btn-download" href="/files/instalador-2.1.exe">Descargar ahora</a>"""
    assert paginas.enlace_directo("https://web.com/programa", html) == "https://web.com/files/instalador-2.1.exe"
    # Sin botón de descarga que lleve a un archivo: nada (no adivinamos).
    assert paginas.enlace_directo("https://web.com/", '<a href="/app">Descargar la app</a>') is None


@pytest.fixture(scope="module")
def web():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


def test_pegar_la_pagina_baja_el_archivo_del_boton(web, tmp_path):
    ruta = descargar(f"{web.base}/pagina-descarga", tmp_path, buscar_formato("mejor"))
    assert ruta.read_bytes() == contenido(300000, 1)


def test_el_capturador_ve_el_boton(monkeypatch):
    """En la página de MediaFire el capturador encuentra el .rar del botón (aunque viniera
    escondido en base64)."""
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    directo = "https://download9.mediafire.com/x/y/LINKAWA.rar"
    html = (f'<title>LINKAWA</title><a id="downloadButton" href="javascript:void(0)" '
            f'data-scrambled-url="{base64.b64encode(directo.encode()).decode()}">Download</a>')

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            cuerpo = html.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)
    # Nuestro servidor es 127.0.0.1, no mediafire.com: hacemos que cuente como MediaFire.
    monkeypatch.setattr(paginas, "_es_mediafire", lambda url: True)
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    try:
        captura = capturar(f"http://127.0.0.1:{servidor.server_address[1]}/file/abc")
    finally:
        servidor.shutdown()
    assert captura.titulo == "LINKAWA"
    assert [e.url for e in captura.enlaces] == [directo]
    assert captura.enlaces[0].tipo == "Comprimido"


def test_cloudflare_se_explica_y_no_se_reintenta(web, tmp_path):
    with pytest.raises(ValueError, match="Cloudflare") as error:
        descargar(f"{web.base}/cloudflare", tmp_path, buscar_formato("mejor"))
    assert es_error_definitivo(str(error.value))
