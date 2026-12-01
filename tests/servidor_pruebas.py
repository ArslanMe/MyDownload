"""Servidor HTTP de pruebas que admite trozos (Range) y provoca fallos a voluntad.

Rutas:  /archivo/<bytes>?opciones
    kbps=N            velocidad máxima POR CONEXIÓN (como muchos servidores reales)
    max_conexiones=N  a partir de N conexiones a la vez responde 503 ("ocupado")
    sin_rangos=1      ignora Range y no anuncia "Accept-Ranges" (servidor antiguo)
    cortes=P          en cada bloque enviado, probabilidad P de cortar la conexión
    version=K         contenido y ETag distintos para cada K (simula un archivo que cambia)
    fallar_primeras=N las N primeras peticiones a esta ruta responden 500 (servidor caído
                      un rato: sirve para probar los reintentos automáticos)
    cookie=X          responde 403 si la petición no trae la cookie X ("sesion=abc")
    sin_cookies=1     responde 400 si la petición trae CUALQUIER cookie
    referer=X         responde 403 si el Referer no es X

        /redirigir?a=<url>   responde 302 hacia <url>
        /pagina-descarga     una página con menú y un botón "Download" (como MediaFire)
        /cloudflare          la página de Cloudflare "comprueba que eres una persona"

El contenido es "aleatorio" pero repetible (misma ruta y versión -> mismos bytes), así
las pruebas pueden comparar el archivo descargado con el original.
"""
import hashlib
import random
import re
import threading
import time
from functools import cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BLOQUE = 16 * 1024


@cache
def contenido(tamano: int, version: int) -> bytes:
    return random.Random(f"{tamano}-{version}").randbytes(tamano)


def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


class ServidorPruebas(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _Manejador)   # puerto 0 = uno libre cualquiera
        self.candado = threading.Lock()
        self.bytes_enviados = 0
        self.conexiones = 0
        self.max_simultaneas = 0
        self.rechazadas = 0
        self.peticiones_con_rango = 0
        self.peticiones_por_ruta: dict[str, int] = {}

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"

    def arrancar(self) -> "ServidorPruebas":
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def reiniciar_contadores(self) -> None:
        with self.candado:
            self.bytes_enviados = self.max_simultaneas = self.rechazadas = 0
            self.peticiones_con_rango = 0


class _Manejador(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # silencio: no ensuciar la salida de las pruebas

    def _html(self, estado, html, cabeceras=None):
        cuerpo = html.encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        for nombre, valor in (cabeceras or {}).items():
            self.send_header(nombre, valor)
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        servidor: ServidorPruebas = self.server
        partes = urlparse(self.path)
        if partes.path == "/pagina-descarga":
            self._html(200, """<html><title>Archivo</title><body>
                <a href="/">Inicio</a> <a href="/app">Descargar nuestra app</a>
                <a class="input popsok" aria-label="Download file" id="downloadButton"
                   href="/archivo/300000" download>Download (293 KB)</a></body></html>""")
            return
        if partes.path == "/cloudflare":
            self._html(403, "<title>Just a moment...</title>Enable JavaScript and cookies",
                       {"cf-mitigated": "challenge", "Server": "cloudflare"})
            return
        if partes.path == "/redirigir":
            self.send_response(302)
            self.send_header("Location", parse_qs(partes.query)["a"][0])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        m = re.fullmatch(r"/archivo/(\d+)", partes.path)
        if not m:
            self.send_error(404)
            return
        opciones = {k: v[0] for k, v in parse_qs(partes.query).items()}
        tamano = int(m.group(1))
        version = int(opciones.get("version", 1))
        datos = contenido(tamano, version)
        etag = f'"v{version}-{huella(datos)[:12]}"'
        sin_rangos = opciones.get("sin_rangos") == "1"

        with servidor.candado:
            n = servidor.peticiones_por_ruta.get(self.path, 0) + 1
            servidor.peticiones_por_ruta[self.path] = n
        if n <= int(opciones.get("fallar_primeras", 0)):
            self.send_error(500, "Fallo provocado")
            return
        cookies = self.headers.get("Cookie") or ""
        if "cookie" in opciones and opciones["cookie"] not in cookies:
            self.send_error(403, "Hay que iniciar sesión")
            return
        if opciones.get("sin_cookies") == "1" and cookies:
            self.send_error(400, "Me han llegado cookies que no son mías")
            return
        if "referer" in opciones and self.headers.get("Referer") != opciones["referer"]:
            self.send_error(403, "Solo desde nuestra página")
            return

        with servidor.candado:
            limite = int(opciones.get("max_conexiones", 0))
            if limite and servidor.conexiones >= limite:
                servidor.rechazadas += 1
                ocupado = True
            else:
                ocupado = False
                servidor.conexiones += 1
                servidor.max_simultaneas = max(servidor.max_simultaneas, servidor.conexiones)
        if ocupado:
            self.send_error(503, "Demasiadas conexiones")
            return

        try:
            inicio, fin, estado = 0, tamano - 1, 200
            rango = self.headers.get("Range")
            if_range = self.headers.get("If-Range")
            if rango and not sin_rangos and (if_range is None or if_range == etag):
                r = re.fullmatch(r"bytes=(\d+)-(\d*)", rango)
                inicio = int(r.group(1))
                fin = min(int(r.group(2)), tamano - 1) if r.group(2) else tamano - 1
                estado = 206
                with servidor.candado:
                    servidor.peticiones_con_rango += 1

            self.send_response(estado)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(fin - inicio + 1))
            self.send_header("Content-Disposition", f'attachment; filename="prueba-{tamano}.bin"')
            if not sin_rangos:
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("ETag", etag)
            if estado == 206:
                self.send_header("Content-Range", f"bytes {inicio}-{fin}/{tamano}")
            self.end_headers()

            kbps = float(opciones.get("kbps", 0))
            cortes = float(opciones.get("cortes", 0))
            posicion = inicio
            while posicion <= fin:
                trozo = datos[posicion:min(posicion + BLOQUE, fin + 1)]
                if cortes and posicion > inicio and random.random() < cortes:
                    return  # cortamos sin terminar: el cliente verá la conexión rota
                self.wfile.write(trozo)
                posicion += len(trozo)
                with servidor.candado:
                    servidor.bytes_enviados += len(trozo)
                if kbps:
                    time.sleep(len(trozo) / (kbps * 1024))
        except (BrokenPipeError, ConnectionResetError):
            pass  # el cliente colgó (p. ej. porque otra conexión le "robó" el trozo)
        finally:
            self.close_connection = True
            with servidor.candado:
                servidor.conexiones -= 1
