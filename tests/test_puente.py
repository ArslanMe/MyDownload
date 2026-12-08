"""Pruebas del puente con la extensión del navegador y de la sesión (Referer y cookies)."""
import json
import threading
from http.client import HTTPConnection
from urllib.parse import quote

import pytest

from descargador import __version__, puente
from descargador.motor import archivo
from descargador.motor.descarga import buscar_formato, descargar
from servidor_pruebas import ServidorPruebas, contenido

EXTENSION = "chrome-extension://abcdefghijklmnop"


@pytest.fixture
def buzon():
    recibidos = []
    servidor = puente.ServidorPuente(recibidos.append, puerto=0).arrancar()   # puerto libre
    servidor.recibidos = recibidos
    yield servidor
    servidor.parar()


def pedir(buzon, metodo, ruta, cuerpo=None, origen=EXTENSION, host=None, sitio=None,
          tipo="application/json"):
    """Una petición a mano, controlando cada cabecera (como haría un atacante)."""
    conexion = HTTPConnection("127.0.0.1", buzon.puerto, timeout=5)
    cabeceras = {"Host": host or f"127.0.0.1:{buzon.puerto}"}
    if origen:
        cabeceras["Origin"] = origen
    if sitio:
        cabeceras["Sec-Fetch-Site"] = sitio
    datos = None
    if cuerpo is not None:
        datos = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo).encode()
        cabeceras["Content-Type"] = tipo
    conexion.request(metodo, ruta, body=datos, headers=cabeceras)
    respuesta = conexion.getresponse()
    texto = respuesta.read()
    conexion.close()
    return respuesta, (json.loads(texto) if texto else None)


def test_estado_para_la_extension(buzon):
    respuesta, datos = pedir(buzon, "GET", "/estado")
    assert respuesta.status == 200 and datos == {"programa": "Descargador", "version": __version__}
    assert respuesta.headers["Access-Control-Allow-Origin"] == EXTENSION
    # Firefox también vale.
    respuesta, _ = pedir(buzon, "GET", "/estado", origen="moz-extension://1234-abcd")
    assert respuesta.status == 200
    # Chrome no manda Origin en los GET de una extensión, pero sí "Sec-Fetch-Site: none".
    respuesta, _ = pedir(buzon, "GET", "/estado", origen=None, sitio="none")
    assert respuesta.status == 200


def test_recibe_enlaces_y_filtra_los_raros(buzon):
    respuesta, datos = pedir(buzon, "POST", "/enlaces", {
        "accion": "descargar",
        "enlaces": [{"url": "https://web.com/a.zip", "referer": "https://web.com/",
                     "cookies": "sesion=1", "nombre": "a.zip"},
                    "https://web.com/b.pdf",                     # también vale solo el texto
                    {"url": "file:///C:/Windows/win.ini"},        # nada de archivos locales
                    {"url": "javascript:alert(1)"},
                    {"url": "https://web.com/c.exe", "referer": "javascript:x"}]})
    assert respuesta.status == 200 and datos == {"ok": True, "recibidos": 3}
    (pedido,) = buzon.recibidos
    assert pedido.accion == "descargar"
    assert [e.url for e in pedido.enlaces] == ["https://web.com/a.zip", "https://web.com/b.pdf",
                                               "https://web.com/c.exe"]
    assert pedido.enlaces[0].cookies == "sesion=1" and pedido.enlaces[0].nombre == "a.zip"
    assert pedido.enlaces[2].referer == ""                       # referer raro: fuera


@pytest.mark.parametrize("origen,host,sitio", [
    ("https://web-maliciosa.com", None, "cross-site"),   # una página web: el truco típico
    ("http://127.0.0.1:8080", None, "same-site"),        # una web servida en tu propio PC
    ("null", None, "cross-site"),                        # un iframe "sandbox"
    (EXTENSION, "malicioso.com", "none"),                # DNS rebinding: Host ajeno
])
def test_las_webs_no_pueden_mandar(buzon, origen, host, sitio):
    pedido = {"accion": "descargar", "enlaces": ["https://web.com/virus.exe"]}
    for metodo, ruta, cuerpo in (("POST", "/enlaces", pedido), ("OPTIONS", "/enlaces", None),
                                 ("GET", "/estado", None)):
        respuesta, _ = pedir(buzon, metodo, ruta, cuerpo, origen=origen, host=host, sitio=sitio)
        assert respuesta.status == 403, metodo
    assert buzon.recibidos == []


def test_un_formulario_web_no_cuela(buzon):
    """Un <form> de una web puede mandar texto sin "pregunta previa", pero no JSON."""
    respuesta, _ = pedir(buzon, "POST", "/enlaces", b'{"accion":"descargar","enlaces":["https://x/a"]}',
                         origen=None, sitio="none", tipo="text/plain")
    assert respuesta.status == 415 and buzon.recibidos == []


def test_pregunta_previa_de_la_extension(buzon):
    respuesta, _ = pedir(buzon, "OPTIONS", "/enlaces")
    assert respuesta.status == 204
    assert respuesta.headers["Access-Control-Allow-Origin"] == EXTENSION
    assert "Content-Type" in respuesta.headers["Access-Control-Allow-Headers"]


@pytest.mark.parametrize("cuerpo", [b"esto no es json", {"accion": "borrar_todo", "enlaces": ["https://a"]},
                                    {"accion": "descargar", "enlaces": []},
                                    {"accion": "descargar", "enlaces": ["ftp://x"]}])
def test_pedidos_mal_formados(buzon, cuerpo):
    respuesta, datos = pedir(buzon, "POST", "/enlaces", cuerpo)
    assert respuesta.status == 400 and datos["error"]
    assert buzon.recibidos == []


def test_puerto_ocupado():
    primero = puente.ServidorPuente(lambda p: None, puerto=0)
    try:
        with pytest.raises(OSError):
            puente.ServidorPuente(lambda p: None, puerto=primero.puerto)
    finally:
        primero.server_close()


# --------------------------------------------------------------------------------------
# Referer y cookies en la descarga
# --------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def web():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


def test_cookies_y_referer_llegan(web, tmp_path):
    url = f"{web.base}/archivo/300000?cookie=sesion%3Dabc&referer={quote(web.base + '/pagina', safe='')}"
    with pytest.raises(Exception, match="403"):
        descargar(url, tmp_path / "a", buscar_formato("mejor"))          # sin sesión: no
    sesion = archivo.Sesion(referer=f"{web.base}/pagina", cookies="sesion=abc; tema=oscuro")
    # Varias conexiones: CADA trozo debe llevar la sesión (si no, el servidor da 403).
    ruta = descargar(url, tmp_path / "b", buscar_formato("mejor"), conexiones=4, sesion=sesion)
    assert ruta.read_bytes() == contenido(300000, 1)


def test_las_cookies_no_salen_del_servidor(web, tmp_path):
    """127.0.0.1 redirige a localhost (otro "servidor"): allí no deben llegar cookies."""
    puerto = web.server_address[1]
    destino = f"http://localhost:{puerto}/archivo/200000?sin_cookies=1"
    url = f"{web.base}/redirigir?a={quote(destino, safe='')}"
    sesion = archivo.Sesion(cookies="sesion=secreta")
    ruta = descargar(url, tmp_path, buscar_formato("mejor"), conexiones=4, sesion=sesion)
    assert ruta.read_bytes() == contenido(200000, 1)


def test_sesion_para_otro_servidor():
    sesion = archivo.Sesion("https://web.com/", "a=1")
    assert sesion.para("https://web.com/x", "https://web.com/y") is sesion
    assert sesion.para("https://web.com/x", "https://cdn.com/y") == archivo.Sesion("https://web.com/")


def test_hilo_del_servidor_no_bloquea(buzon):
    """Varias peticiones a la vez (ThreadingHTTPServer): ninguna espera a otra."""
    errores = []

    def una():
        try:
            assert pedir(buzon, "GET", "/estado")[0].status == 200
        except Exception as error:  # noqa: BLE001
            errores.append(error)
    hilos = [threading.Thread(target=una) for _ in range(10)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert errores == []


def test_extension_de_firefox_sin_origin(buzon):
    """Firefox puede no mandar Origin (ni Sec-Fetch-Site: none) desde su extensión: sin
    Origin se acepta (una web siempre lo manda en un POST, y su pregunta previa también)."""
    respuesta, _ = pedir(buzon, "GET", "/estado", origen=None, sitio="cross-site")
    assert respuesta.status == 200
    respuesta, datos = pedir(buzon, "POST", "/enlaces", {"accion": "descargar", "enlaces": ["https://a.com/x.zip"]},
                             origen=None, sitio="cross-site")
    assert respuesta.status == 200 and datos["recibidos"] == 1
