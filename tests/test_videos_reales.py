"""Subtítulos, carátula y formatos con vídeo DE VERDAD (generado con FFmpeg).

Sin internet: un servidor local sirve un vídeo real, unos subtítulos y una miniatura,
y yt-dlp los procesa con nuestros postprocesadores. Luego ffprobe (que viene con FFmpeg)
nos dice qué pistas tiene el archivo final.
"""
import functools
import json
import shutil
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from descargador.motor import descarga
from descargador.motor.descarga import (
    FormatoDisponible,
    OpcionesVideo,
    _descargar_con_yt_dlp,
    buscar_formato,
    formato_elegido,
)

# Si FFmpeg no está instalado, estas pruebas se saltan (no fallan).
pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                                reason="hace falta FFmpeg")

SUBTITULOS = "1\n00:00:00,500 --> 00:00:02,000\nHola, esto es una prueba\n"


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    """Crea un vídeo, una miniatura y unos subtítulos, y los sirve por HTTP."""
    carpeta = tmp_path_factory.mktemp("web")
    ffmpeg = ["ffmpeg", "-loglevel", "error", "-y"]
    subprocess.run(ffmpeg + ["-f", "lavfi", "-i", "testsrc=size=320x240:rate=10",
                             "-f", "lavfi", "-i", "sine=frequency=440", "-t", "3",
                             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                             str(carpeta / "video.mp4")], check=True)
    subprocess.run(ffmpeg + ["-f", "lavfi", "-i", "testsrc=size=320x180", "-frames:v", "1",
                             str(carpeta / "miniatura.jpg")], check=True)
    (carpeta / "subs.srt").write_text(SUBTITULOS, encoding="utf-8")
    # functools.partial "rellena" un argumento por adelantado: un manejador que sirve
    # siempre esa carpeta.
    manejador = functools.partial(SimpleHTTPRequestHandler, directory=str(carpeta))
    manejador.log_message = lambda *a: None
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{servidor.server_address[1]}/"
    servidor.shutdown()


def info(base):
    return {"id": "prueba", "title": "Vídeo de prueba", "ext": "mp4", "url": base + "video.mp4",
            "extractor": "generic", "extractor_key": "Generic", "webpage_url": base,
            "subtitles": {"es": [{"url": base + "subs.srt", "ext": "srt"}]},
            "thumbnails": [{"url": base + "miniatura.jpg", "id": "0"}]}


def pistas(ruta):
    """Las pistas de un archivo según ffprobe: ["video", "audio", "subtitle", "caratula"]."""
    salida = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(ruta)],
                            capture_output=True, text=True, check=True).stdout
    return ["caratula" if s.get("disposition", {}).get("attached_pic") else s["codec_type"]
            for s in json.loads(salida)["streams"]]


def bajar(web, carpeta, formato, opciones, monkeypatch):
    monkeypatch.setattr(descarga, "OPCIONES_VIDEO", opciones)
    return _descargar_con_yt_dlp(web + "video.mp4", carpeta, formato, lambda p: None,
                                 info_prefabricada=info(web))


def test_subtitulos_y_caratula_dentro_del_mp4(web, tmp_path, monkeypatch):
    ruta = bajar(web, tmp_path, buscar_formato("720p"),
                 OpcionesVideo(subtitulos=True, idiomas="es", incrustar_subtitulos=True,
                               caratula=True), monkeypatch)
    assert ruta is not None and ruta.suffix == ".mp4" and ruta.exists()
    assert sorted(pistas(ruta)) == ["audio", "caratula", "subtitle", "video"]
    assert [p.name for p in tmp_path.iterdir()] == [ruta.name]     # sin .srt ni .jpg sueltos


def test_subtitulos_sueltos_en_srt(web, tmp_path, monkeypatch):
    ruta = bajar(web, tmp_path, buscar_formato("720p"),
                 OpcionesVideo(subtitulos=True, idiomas="es", incrustar_subtitulos=False,
                               caratula=False), monkeypatch)
    assert sorted(pistas(ruta)) == ["audio", "video"]
    srt = tmp_path / "Vídeo de prueba.es.srt"
    assert srt.exists() and "Hola" in srt.read_text(encoding="utf-8")


def test_mp3_con_caratula(web, tmp_path, monkeypatch):
    ruta = bajar(web, tmp_path, buscar_formato("mp3"), OpcionesVideo(caratula=True), monkeypatch)
    assert ruta.suffix == ".mp3"
    assert sorted(pistas(ruta)) == ["audio", "caratula"]


# --------------------------------------------------------------------------------------
# Sin FFmpeg: cookies y formatos (aquí basta con comprobar las opciones que se generan)
# --------------------------------------------------------------------------------------

def test_cookies_del_navegador(monkeypatch):
    monkeypatch.setattr(descarga, "OPCIONES_VIDEO", OpcionesVideo(navegador="firefox"))
    assert descarga._opciones_comunes()["cookiesfrombrowser"] == ("firefox",)
    monkeypatch.setattr(descarga, "OPCIONES_VIDEO", OpcionesVideo(navegador=""))
    assert "cookiesfrombrowser" not in descarga._opciones_comunes()


def test_formato_elegido():
    solo_video = FormatoDisponible("137", "Solo vídeo", 1080, 60, "avc1", "mp4", None, None)
    elegido = formato_elegido(solo_video)
    assert elegido.selector == "137+bestaudio[ext=m4a]/137+bestaudio"   # se le añade audio
    assert elegido.nombre == "1080p60 avc1 (+ mejor audio)"
    audio = formato_elegido(FormatoDisponible("251", "Solo audio", 0, None, "opus", "webm", None, None))
    assert (audio.selector, audio.id) == ("251", "propio_audio")


def test_listar_formatos_ordena_y_descarta_storyboards(monkeypatch):
    monkeypatch.setattr(descarga, "info_de_video", lambda url: {"title": "T", "formats": [
        {"format_id": "sb0", "vcodec": "none", "acodec": "none", "ext": "mhtml"},
        {"format_id": "18", "vcodec": "avc1.42", "acodec": "mp4a.40", "height": 360, "ext": "mp4", "tbr": 500},
        {"format_id": "137", "vcodec": "avc1.64", "acodec": "none", "height": 1080, "ext": "mp4", "tbr": 4000},
        {"format_id": "140", "vcodec": "none", "acodec": "mp4a.40", "ext": "m4a", "tbr": 129},
    ]})
    titulo, formatos = descarga.listar_formatos("https://x")
    assert titulo == "T"
    assert [(f.id, f.tipo, f.codecs) for f in formatos] == [
        ("137", "Solo vídeo", "avc1"), ("18", "Vídeo + audio", "avc1 + mp4a"), ("140", "Solo audio", "mp4a")]


def test_si_fallan_los_subtitulos_se_baja_sin_ellos(web, tmp_path, monkeypatch):
    """Como cuando YouTube corta los subtítulos automáticos (error 429): el vídeo se baja
    igualmente, sin subtítulos, y llega un aviso con el motivo."""
    monkeypatch.setattr(descarga, "OPCIONES_VIDEO",
                        OpcionesVideo(subtitulos=True, idiomas="es", caratula=False))
    roto = info(web)
    roto["subtitles"] = {"es": [{"url": web + "no-existe.srt", "ext": "srt"}]}
    avisos = []
    ruta = _descargar_con_yt_dlp(web + "video.mp4", tmp_path, buscar_formato("720p"),
                                 lambda p: avisos.append(p.parte) if p.estado == "aviso" else None,
                                 info_prefabricada=roto)
    assert ruta.exists() and sorted(pistas(ruta)) == ["audio", "video"]
    assert len(avisos) == 1 and "Sin subtítulos" in avisos[0] and "404" in avisos[0]
