"""Pruebas de las descargas que hace yt-dlp: reanudar y descartar lo bajado a medias."""
import pytest

from descargador.motor.descarga import _descargar_con_yt_dlp, buscar_formato, descartar_parcial
from servidor_pruebas import ServidorPruebas, contenido, huella

MB = 1024 * 1024


class Cancelado(Exception):
    pass


@pytest.fixture(autouse=True)
def sin_caratula(monkeypatch):
    """Los "vídeos" del servidor de pruebas son bytes al azar: FFmpeg no puede escribirles
    carátula ni datos (título, autor...). Con vídeos de verdad sí (ver test_videos_reales)."""
    from descargador.motor.descarga import OPCIONES_VIDEO
    monkeypatch.setattr(OPCIONES_VIDEO, "caratula", False)


@pytest.fixture(scope="module")
def servidor():
    s = ServidorPruebas().arrancar()
    yield s
    s.shutdown()


def bajar(url, carpeta, cancelar_al=None):
    def al_progresar(p):
        if cancelar_al is not None and p.porcentaje and p.porcentaje >= cancelar_al:
            raise Cancelado()
    _descargar_con_yt_dlp(url, carpeta, buscar_formato("720p"), al_progresar)


def test_cancelar_y_reanudar_un_video(servidor, tmp_path):
    tamano = 4 * MB
    url = f"{servidor.base}/archivo/{tamano}?kbps=2048&x=video.mp4"
    servidor.reiniciar_contadores()
    with pytest.raises(Cancelado):
        bajar(url, tmp_path, cancelar_al=40)
    restos = [p.name for p in tmp_path.iterdir()]
    assert any(n.endswith(".part") for n in restos), restos       # lo bajado se conserva
    assert any(n.endswith(".temporales") for n in restos), restos # y las notas

    bajar(url, tmp_path)
    finales = [p for p in tmp_path.iterdir()]
    assert len(finales) == 1, finales                              # sin restos ni notas
    assert huella(finales[0].read_bytes()) == huella(contenido(tamano, 1))
    # El servidor no ha tenido que mandar el vídeo dos veces.
    assert servidor.bytes_enviados < tamano * 1.4, servidor.bytes_enviados / MB


def test_quitar_borra_lo_bajado_a_medias(servidor, tmp_path):
    url = f"{servidor.base}/archivo/{4 * MB}?kbps=2048&x=otro.mp4"
    with pytest.raises(Cancelado):
        bajar(url, tmp_path, cancelar_al=30)
    assert list(tmp_path.iterdir())
    assert descartar_parcial(url, tmp_path)
    assert not list(tmp_path.iterdir())
