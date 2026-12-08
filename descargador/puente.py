"""El "puente" con la extensión del navegador: un buzón HTTP solo dentro de tu PC (sin Qt).

La extensión no puede llamar directamente a un programa de Windows, pero sí hacer una
petición HTTP. Así que el Descargador escucha en

    http://127.0.0.1:9614

(127.0.0.1 = "este mismo ordenador": desde fuera de tu PC no se puede llegar) y entiende:

    GET  /estado    -> {"programa": "Descargador", "version": "0.3.0"}
                       (la extensión lo usa para saber si el programa está abierto)
    POST /enlaces   <- {"accion": "descargar" | "capturar",
                        "titulo": "Título de la página",          (solo para "capturar")
                        "enlaces": [{"url": "https://...", "nombre": "...",
                                     "referer": "https://...", "cookies": "a=1; b=2"}]}
                       -> {"ok": true, "recibidos": 3}

SEGURIDAD. Cualquier página web que visites también puede intentar hacer peticiones a
127.0.0.1 (es un truco conocido). Para que ninguna web pueda colarte descargas, nos
fijamos en dos cabeceras que pone EL NAVEGADOR (una página no las puede falsificar):

  - Origin: quién hace la petición. Una web pone "https://web.com"; una extensión,
    "chrome-extension://..." o "moz-extension://..." (o nada: Chrome no lo manda en los
    GET de una extensión, y Firefox, según el caso, tampoco).

  1. Un Origin de web -> rechazada (403). Una página web SIEMPRE manda Origin en un POST.
  2. Los POST deben ser JSON. Una web no puede mandar JSON a otro sitio sin una
     "pregunta previa" (OPTIONS), que también lleva Origin: a esa solo contestamos que sí
     a las extensiones. Así, aceptar lo que llega SIN Origin no abre ninguna puerta a
     las webs. (Antes mirábamos también Sec-Fetch-Site, pero Firefox lo pone distinto
     que Chrome en sus extensiones, y el programa no "veía" la extensión de Firefox.)
  3. La cabecera "Host" debe ser 127.0.0.1 o localhost. Así nos protegemos del "DNS
     rebinding" (una web que hace que su dominio apunte a 127.0.0.1).
  4. Límites de tamaño y solo enlaces http(s)://.

(Un programa que ya esté en tu PC sí podría mandarnos enlaces, igual que podría hacer
cualquier otra cosa en tu nombre: eso ya no es cosa de este buzón.)
"""
import json
import re
import socket
import sys
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from descargador import __version__
from descargador.idioma import tr

PUERTO = 9614
MAX_CUERPO = 2 * 1024 * 1024     # 2 MB por petición: sobra para miles de enlaces
MAX_ENLACES = 5000
MAX_COOKIES = 16 * 1024
ACCIONES = ("descargar", "capturar")

# Los esquemas de las extensiones de Chrome/Edge/Brave/Opera y de Firefox.
_ORIGEN_EXTENSION = re.compile(r"^(chrome|moz|ms-browser|safari-web)-extension://[\w.-]+$")
_HOSTS = ("127.0.0.1", "localhost")


@dataclass
class EnlaceRecibido:
    url: str
    nombre: str = ""
    referer: str = ""
    cookies: str = ""


@dataclass
class Pedido:
    accion: str                    # "descargar" o "capturar"
    enlaces: list[EnlaceRecibido] = field(default_factory=list)
    titulo: str = ""


def leer_pedido(datos: object) -> Pedido:
    """Convierte el JSON recibido en un Pedido, comprobándolo todo. ValueError si no vale."""
    if not isinstance(datos, dict) or datos.get("accion") not in ACCIONES:
        raise ValueError(tr("Falta «accion» (descargar o capturar)"))
    crudos = datos.get("enlaces")
    if not isinstance(crudos, list) or not crudos:
        raise ValueError(tr("Falta la lista «enlaces»"))
    enlaces = []
    for crudo in crudos[:MAX_ENLACES]:
        if isinstance(crudo, str):
            crudo = {"url": crudo}
        if not isinstance(crudo, dict):
            continue

        def texto(clave: str, maximo: int = 4096) -> str:
            valor = crudo.get(clave)
            return valor.strip()[:maximo] if isinstance(valor, str) else ""

        url = texto("url", 8192)
        # Solo enlaces web: nada de file://, javascript:, data:...
        if not url.lower().startswith(("http://", "https://")):
            continue
        referer = texto("referer", 8192)
        if not referer.lower().startswith(("http://", "https://")):
            referer = ""
        enlaces.append(EnlaceRecibido(url, texto("nombre", 255), referer,
                                      texto("cookies", MAX_COOKIES)))
    if not enlaces:
        raise ValueError(tr("Ningún enlace válido (solo se admiten http:// y https://)"))
    titulo = datos.get("titulo")
    return Pedido(datos["accion"], enlaces, titulo.strip()[:255] if isinstance(titulo, str) else "")


class ServidorPuente(ThreadingHTTPServer):
    """El servidor. `al_recibir` se llama con cada Pedido válido, DESDE EL HILO DEL
    SERVIDOR: quien lo use con Qt debe pasarlo al hilo principal (ver ui/puente.py)."""

    daemon_threads = True
    # "Reuse address" significa cosas distintas según el sistema:
    #   - Linux: poder volver a abrir el puerto justo después de cerrarlo (si no, queda
    #     "reservado" un minuto, en TIME_WAIT). Inofensivo: lo activamos.
    #   - Windows: ¡dejar que DOS programas escuchen en el mismo puerto! (uno le robaría
    #     los mensajes al otro). Ahí lo desactivamos y pedimos el puerto en EXCLUSIVA.
    allow_reuse_address = sys.platform != "win32"

    def server_bind(self) -> None:
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def __init__(self, al_recibir: Callable[[Pedido], None], puerto: int = PUERTO) -> None:
        super().__init__(("127.0.0.1", puerto), _Manejador)
        self.al_recibir = al_recibir

    @property
    def puerto(self) -> int:
        return self.server_address[1]

    def arrancar(self) -> "ServidorPuente":
        threading.Thread(target=self.serve_forever, name="puente", daemon=True).start()
        return self

    def parar(self) -> None:
        self.shutdown()
        self.server_close()


class _Manejador(BaseHTTPRequestHandler):
    server: ServidorPuente
    protocol_version = "HTTP/1.1"

    def log_message(self, *args) -> None:
        pass   # sin mensajes en la consola por cada petición

    # ---- Comprobaciones de seguridad ----

    def _de_la_extension(self) -> bool:
        """¿Viene de una extensión (y no de una página web)? Ver "SEGURIDAD" arriba."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]")
        if host not in _HOSTS:
            return False
        origen = self.headers.get("Origin")
        return origen is None or bool(_ORIGEN_EXTENSION.match(origen))

    def _origen_permitido(self) -> str | None:
        """Para la respuesta: el Origin de la extensión, para la cabecera CORS (puede no
        haberlo: Chrome no lo manda en los GET). None si la petición no es de la extensión."""
        if not self._de_la_extension():
            return None
        return self.headers.get("Origin") or ""

    def _responder(self, estado: int, datos: dict, origen: str | None = None) -> None:
        cuerpo = json.dumps(datos).encode("utf-8")
        if estado >= 400:
            # Tras un error cerramos la conexión: si no leímos lo que nos mandaban, lo que
            # queda por leer se tomaría por una petición nueva.
            self.close_connection = True
        self.send_response(estado)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        if origen:
            # CORS: le decimos al navegador que ESTA extensión puede leer la respuesta.
            self.send_header("Access-Control-Allow-Origin", origen)
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(cuerpo)

    # ---- Peticiones ----

    def do_OPTIONS(self) -> None:
        """La "pregunta previa" (preflight) que hace el navegador antes de un POST con
        JSON: "¿puedo mandarte esto?". Solo decimos que sí a las extensiones."""
        origen = self._origen_permitido()
        if not origen:
            self._responder(403, {"error": tr("Solo para la extensión del Descargador")})
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origen)
        self.send_header("Access-Control-Allow-Methods", "GET, POST")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        origen = self._origen_permitido()
        if origen is None:
            self._responder(403, {"error": tr("Solo para la extensión del Descargador")})
        elif self.path != "/estado":
            self._responder(404, {"error": "No existe"}, origen)
        else:
            self._responder(200, {"programa": "Descargador", "version": __version__}, origen)

    def do_POST(self) -> None:
        origen = self._origen_permitido()
        if origen is None:
            self._responder(403, {"error": tr("Solo para la extensión del Descargador")})
            return
        if self.path != "/enlaces":
            self._responder(404, {"error": "No existe"}, origen)
            return
        if self.headers.get_content_type() != "application/json":
            self._responder(415, {"error": tr("Se esperaba JSON")}, origen)
            return
        try:
            longitud = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            longitud = -1
        if not 0 < longitud <= MAX_CUERPO:
            self._responder(413, {"error": tr("Petición vacía o demasiado grande")}, origen)
            return
        try:
            pedido = leer_pedido(json.loads(self.rfile.read(longitud)))
        except (ValueError, UnicodeDecodeError) as error:   # JSONDecodeError es un ValueError
            self._responder(400, {"error": str(error)}, origen)
            return
        self.server.al_recibir(pedido)
        self._responder(200, {"ok": True, "recibidos": len(pedido.enlaces)}, origen)
