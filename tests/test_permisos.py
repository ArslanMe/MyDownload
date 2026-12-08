"""El aforo de conexiones por servidor, compartido por todas las descargas."""
import tempfile
import threading
from pathlib import Path

from descargador.motor import archivo
from descargador.motor.descarga import buscar_formato, descargar
from servidor_pruebas import ServidorPruebas, contenido


def test_aprende_el_aforo_y_lo_sube_con_el_tiempo(monkeypatch):
    permisos = archivo.PermisosPorServidor()
    parar = threading.Event()
    with permisos.conexion("web.com", parar), permisos.conexion("web.com", parar):
        with permisos.conexion("web.com", parar):
            permisos.rechazo("web.com")       # con 3 abiertas, rechazó: acepta 2
    assert permisos.aforo("web.com") == 2
    assert permisos.aforo("otra.com") is None  # cada servidor, lo suyo
    # Pasado un rato sin rechazos, se prueba con una más. ("Un rato" = -1 s: ya ha pasado
    # seguro. Con 0 s y una pausa corta fallaba a veces en Windows, cuyo reloj avanza a
    # saltos de ~15 ms: podía no haber avanzado nada.)
    monkeypatch.setattr(archivo.PermisosPorServidor, "SUBIR_CADA", -1.0)
    with permisos.conexion("web.com", parar):
        pass
    assert permisos.aforo("web.com") >= 3


def test_varias_descargas_a_un_servidor_que_limita_las_conexiones(monkeypatch):
    """3 archivos x 8 conexiones contra un servidor que solo acepta 4 a la vez: todas
    terminan, y tras los primeros rechazos las conexiones esperan su turno."""
    monkeypatch.setattr(archivo, "PERMISOS", archivo.PermisosPorServidor())
    servidor = ServidorPruebas().arrancar()
    try:
        carpeta, errores = Path(tempfile.mkdtemp()), []

        def una(n):
            try:
                ruta = descargar(f"{servidor.base}/archivo/{n}?kbps=4000&max_conexiones=4",
                                 carpeta, buscar_formato("mejor"), conexiones=8)
                assert ruta.read_bytes() == contenido(n, 1)
            except Exception as error:  # noqa: BLE001
                errores.append(error)
        hilos = [threading.Thread(target=una, args=(n,)) for n in (3_000_000, 3_000_001, 3_000_002)]
        [h.start() for h in hilos]
        [h.join(120) for h in hilos]
        assert not errores, errores
        assert servidor.rechazadas < 15          # antes: muchas más, y descargas casi paradas
        assert archivo.PERMISOS.aforo("127.0.0.1") is not None
    finally:
        servidor.shutdown()
