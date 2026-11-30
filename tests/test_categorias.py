"""Pruebas de las categorías de la lista (lógica pura)."""
import pytest

from descargador import categorias
from descargador.historial import Descarga


def descarga(url="https://web.com/x", nombre="", directo=True, formato="720p",
             estado="en_cola", es_video=None):
    return Descarga(url=url, nombre=nombre or url, carpeta=".", formato=formato,
                    estado=estado, directo=directo, es_video=es_video)


@pytest.mark.parametrize("nombre, esperada", [
    ("instalador.exe", "Programas"), ("setup.MSI", "Programas"),
    ("manual.pdf", "Documentos"), ("subs.srt", "Documentos"),
    ("fotos.zip", "Comprimidos"), ("peli.part1.rar", "Comprimidos"),
    ("foto.jpg", "Imágenes"), ("cancion.flac", "Música"), ("clip.mkv", "Vídeo"),
    ("datos.bin", "Otros"),
])
def test_por_extension(nombre, esperada):
    assert categorias.categoria_de(descarga(nombre=nombre)) == esperada


def test_sin_nombre_aun_usa_la_extension_del_enlace():
    d = descarga(url="https://web.com/descargas/app-1.2.exe?token=abc", directo=False,
                 es_video=False)
    assert categorias.categoria_de(d) == "Programas"


def test_videos_de_yt_dlp_segun_la_calidad():
    video = descarga(url="https://youtu.be/abc", directo=False, es_video=True)
    audio = descarga(url="https://youtu.be/abc", directo=False, es_video=True, formato="mp3")
    assert categorias.categoria_de(video) == "Vídeo"
    assert categorias.categoria_de(audio) == "Música"


def test_descargas_antiguas_sin_es_video_preguntan_a_yt_dlp():
    d = descarga(url="https://www.youtube.com/watch?v=jNQXAC9IVRw", directo=False)
    assert categorias.categoria_de(d) == "Vídeo"


def test_pertenece_por_estado():
    hecha = descarga(nombre="a.exe", estado="completada")
    pendiente = descarga(nombre="b.exe", estado="error")
    assert categorias.pertenece(hecha, categorias.TERMINADAS)
    assert not categorias.pertenece(pendiente, categorias.TERMINADAS)
    assert categorias.pertenece(pendiente, categorias.SIN_TERMINAR)
    assert categorias.pertenece(hecha, categorias.TODAS)
    assert categorias.pertenece(hecha, "Programas") and not categorias.pertenece(hecha, "Vídeo")
