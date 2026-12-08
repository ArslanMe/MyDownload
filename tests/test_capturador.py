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


# ---------------------------------------------------------------- vídeos: ¿existen?
@pytest.mark.parametrize("error,disponible,estado", [
    ("ERROR: [youtube] abc: Video unavailable. This video has been removed by the uploader",
     False, "Fuera de línea"),
    ("ERROR: [youtube] abc: Private video. Sign in if you've been granted access", False, "Fuera de línea"),
    # No dicen nada del vídeo: no es "fuera de línea", es "no se pudo comprobar".
    ("ERROR: [youtube] abc: Sign in to confirm you’re not a bot. Use --cookies-from-browser",
     None, "No comprobado"),
    ("ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271",
     None, "No comprobado"),
    ("ERROR: Unable to download webpage: <urlopen error [Errno 11001] getaddrinfo failed>",
     None, "No comprobado"),
])
def test_comprobar_video_distingue_los_errores(monkeypatch, error, disponible, estado):
    def falla(url, procesar=True, sesion=None):
        raise RuntimeError(error)
    monkeypatch.setattr(capturador, "info_de_video", falla)
    enlace = capturador._enlace_video("https://youtu.be/abc", "https://youtu.be/abc")
    capturador._comprobar_video(enlace)
    assert enlace.disponible is disponible
    assert capturador.estado_de(enlace) == estado and enlace.detalle


def test_sin_cookies_si_no_se_pueden_leer():
    from descargador.motor.descarga import con_o_sin_cookies
    llamadas, avisos = [], []

    def preguntar(opciones):
        llamadas.append("cookiesfrombrowser" in opciones)
        if "cookiesfrombrowser" in opciones:
            raise RuntimeError("ERROR: Failed to decrypt with DPAPI. See  https://github.com/yt-dlp/yt-dlp/issues/10927")
        return {"title": "ok"}
    assert con_o_sin_cookies(preguntar, {"cookiesfrombrowser": ("chrome",)}, avisos.append) == {"title": "ok"}
    assert llamadas == [True, False] and "Sin la sesión del navegador" in avisos[0]

    # El aviso anti-bots de YouTube también nombra las cookies, pero NO es un fallo al
    # leerlas: no se repite (sin cookies sería aún peor).
    def anti_bots(opciones):
        raise RuntimeError("Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies")
    with pytest.raises(RuntimeError, match="not a bot"):
        con_o_sin_cookies(anti_bots, {"cookiesfrombrowser": ("firefox",)})


# ---------------------------------------------------------------- canales de YouTube
def test_canal_en_secciones(monkeypatch):
    """Un canal: un paquete por sección (Vídeos, Shorts, Directos, Listas), cada vídeo a
    "Canal/Sección" y cada lista como una fila de tipo "Lista de reproducción"."""
    from descargador.motor import listas

    def video(n):
        return {"_type": "url", "url": f"https://www.youtube.com/watch?v=v{n:010d}", "title": f"Vídeo {n}"}
    pestanas = {
        "videos": {"channel": "Mi Canal", "entries": [video(1), video(2)]},
        "shorts": {"channel": "Mi Canal", "entries": [video(3)]},
        "playlists": {"channel": "Mi Canal", "entries": [
            {"_type": "url", "url": "https://www.youtube.com/playlist?list=PLuno", "title": "Recetas"}]},
    }

    def indice(url):
        pestana = url.rsplit("/", 1)[-1]
        if pestana not in pestanas:
            raise RuntimeError("This channel does not have a streams tab")   # como yt-dlp
        return pestanas[pestana]
    monkeypatch.setattr(listas, "_indice", indice)

    assert listas.es_canal("https://www.youtube.com/@MiCanal")
    assert not listas.es_canal("https://www.youtube.com/@MiCanal/videos")   # una pestaña: lista normal
    captura = capturador.capturar("https://www.youtube.com/@MiCanal")
    assert captura.titulo == "Mi Canal" and captura.es_lista
    titulos = [t for t, _ in captura.grupos]
    assert titulos == ["Mi Canal · Vídeos (2)", "Mi Canal · Shorts (1)",
                       "Mi Canal · Listas de reproducción (1)"]          # sin "Directos": no tiene
    recetas = captura.enlaces[captura.grupos[2][1][0]]
    assert recetas.tipo == capturador.TIPO_LISTA and recetas.nombre == "Recetas" and recetas.disponible
    assert captura.enlaces[0].carpeta_relativa == "Vídeos" and captura.enlaces[2].carpeta_relativa == "Shorts"


# ---------------------------------------------------------------- tu sesión (cookies)
def test_comprobar_video_con_la_sesion_de_la_extension(monkeypatch):
    """Las cookies que manda la extensión llegan a yt-dlp como cabeceras."""
    vistas = []

    def info(url, procesar=True, sesion=None):
        vistas.append(sesion)
        return {"title": "Vídeo con límite de edad"}
    monkeypatch.setattr(capturador, "info_de_video", info)
    enlace = capturador._enlace_video("https://youtu.be/abc", "https://youtu.be/abc")
    enlace.referer, enlace.cookies = "https://www.youtube.com/", "SID=1; HSID=2"
    capturador._comprobar_video(enlace)
    assert enlace.disponible is True
    assert vistas[0].cookies == "SID=1; HSID=2" and vistas[0].referer == "https://www.youtube.com/"

    from descargador.motor.descarga import _cabeceras_de_sesion
    assert _cabeceras_de_sesion(vistas[0]) == {"Referer": "https://www.youtube.com/",
                                               "Cookie": "SID=1; HSID=2"}


def test_explicar_errores_de_sesion():
    from descargador.motor.descarga import con_o_sin_cookies, es_error_definitivo, explicar_error
    edad = "ERROR: [youtube] abc: Sign in to confirm your age. This video may be inappropriate for some users."
    assert "límite de edad" in explicar_error(edad) and "Importar cookies" in explicar_error(edad)
    assert "bot" in explicar_error("Sign in to confirm you’re not a bot")
    assert explicar_error("HTTP Error 404: Not Found") is None

    def falla(opciones):
        raise RuntimeError(edad)
    with pytest.raises(RuntimeError) as error:
        con_o_sin_cookies(falla, {})
    # El mensaje explica qué hacer, conserva el original y no se reintenta (no serviría).
    assert "límite de edad" in str(error.value) and "inappropriate" in str(error.value)
    assert es_error_definitivo(str(error.value))
    assert not es_error_definitivo("Sign in to confirm you’re not a bot")


NETSCAPE = """# Netscape HTTP Cookie File
.youtube.com\tTRUE\t/\tTRUE\t2000000000\tSID\tabc
#HttpOnly_.youtube.com\tTRUE\t/\tTRUE\t2000000000\tHSID\tdef
línea rota
"""

JSON_COOKIE_EDITOR = [
    {"domain": ".youtube.com", "hostOnly": False, "path": "/", "secure": True,
     "expirationDate": 2000000000.5, "name": "SID", "value": "abc"},
    {"domain": "www.youtube.com", "hostOnly": True, "path": "/", "secure": True,
     "session": True, "name": "PREF", "value": "hl=es"},     # de sesión: sin caducidad
    {"domain": "x.com", "value": "sin nombre"},              # no vale: se salta
]


@pytest.mark.parametrize("texto,esperadas", [
    (NETSCAPE, 2),
    (json.dumps(JSON_COOKIE_EDITOR), 2),
    ("\ufeff" + json.dumps({"cookies": JSON_COOKIE_EDITOR}), 2),   # con BOM y envueltas
])
def test_importar_cookies(tmp_path, monkeypatch, texto, esperadas):
    from http.cookiejar import MozillaCookieJar
    from descargador.motor import cookies
    monkeypatch.setattr(cookies, "ARCHIVO_COOKIES", tmp_path / "datos" / "cookies.txt")
    exportado = tmp_path / "exportado.txt"
    exportado.write_text(texto, encoding="utf-8")

    assert not cookies.hay_cookies() and cookies.cuantas() == 0
    assert cookies.importar_cookies(exportado) == esperadas
    assert cookies.cuantas() == esperadas
    # yt-dlp lo lee con MozillaCookieJar: tiene que entenderlo igual.
    frasco = MozillaCookieJar(str(cookies.ARCHIVO_COOKIES))
    frasco.load(ignore_discard=True)
    assert {c.name for c in frasco} >= {"SID"}
    assert all(c.domain.endswith("youtube.com") for c in frasco)

    # Cada llamada a yt-dlp usa una copia que se borra al acabar.
    with cookies.copia_temporal() as copia:
        assert Path(copia).read_text() == cookies.ARCHIVO_COOKIES.read_text()
    assert not Path(copia).exists()

    cookies.quitar_cookies()
    assert not cookies.hay_cookies()
    with cookies.copia_temporal() as copia:
        assert copia is None


def test_importar_cookies_no_validas(tmp_path, monkeypatch):
    from descargador.motor import cookies
    monkeypatch.setattr(cookies, "ARCHIVO_COOKIES", tmp_path / "cookies.txt")
    for texto in ("hola, esto no son cookies", "[1, 2, 3]", "{roto"):
        exportado = tmp_path / "x.txt"
        exportado.write_text(texto, encoding="utf-8")
        with pytest.raises(ValueError):
            cookies.importar_cookies(exportado)
    assert not cookies.hay_cookies()


def test_yt_dlp_recibe_las_cookies_importadas(tmp_path, monkeypatch):
    from descargador.motor import cookies
    from descargador.motor.descarga import con_o_sin_cookies
    monkeypatch.setattr(cookies, "ARCHIVO_COOKIES", tmp_path / "cookies.txt")
    exportado = tmp_path / "e.txt"
    exportado.write_text(NETSCAPE, encoding="utf-8")
    cookies.importar_cookies(exportado)
    vistas = []
    con_o_sin_cookies(lambda o: vistas.append(Path(o["cookiefile"]).read_text()), {})
    assert "SID\tabc" in vistas[0]
