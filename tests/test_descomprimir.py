"""Pruebas de "descomprimir al terminar", con 7-Zip de verdad."""
import os
import random
import subprocess
import zipfile
from pathlib import Path

import pytest

from descargador.motor import descomprimir as dc
from descargador.motor.descomprimir import ErrorDescompresion, OpcionesDescompresion

pytestmark = pytest.mark.skipif(dc.buscar_7z() is None, reason="hace falta 7-Zip")


def comprimir(destino: Path, archivos: dict[str, bytes], *opciones: str) -> None:
    """Crea un comprimido con 7-Zip (formato según la extensión de destino)."""
    origen = destino.parent / f"_origen_{destino.name}"
    for nombre, datos in archivos.items():
        (origen / nombre).parent.mkdir(parents=True, exist_ok=True)
        (origen / nombre).write_bytes(datos)
    subprocess.run([dc.buscar_7z(), "a", "-y", *opciones, str(destino.resolve()), "."],
                   cwd=origen, check=True, capture_output=True)


DATOS = {"leeme.txt": b"hola", "fotos/uno.jpg": b"\xff\xd8" * 500, "fotos/dos.jpg": b"\x00" * 900}


def contenido(carpeta: Path) -> dict[str, bytes]:
    return {str(r.relative_to(carpeta)).replace(os.sep, "/"): r.read_bytes()
            for r in carpeta.rglob("*") if r.is_file()}


def test_clave_de_grupo():
    assert dc.clave_de_grupo("Peli.part2.rar") == ("peli.rar", 2)
    assert dc.clave_de_grupo("datos.7z.001") == ("datos.7z", 1)
    assert dc.clave_de_grupo("viejo.rar") == ("viejo.rar", -1)
    assert dc.clave_de_grupo("viejo.r00") == ("viejo.rar", 0)
    assert dc.clave_de_grupo("copia.z01") == ("copia.zip", 1)
    assert dc.clave_de_grupo("app.tar.gz") == ("app.tar.gz", -1)
    assert dc.clave_de_grupo("manual.pdf") is None
    assert dc.nombre_base(Path("Peli.part1.rar")) == "Peli"
    assert dc.nombre_base(Path("Datos.7z.001")) == "Datos"
    assert dc.nombre_base(Path("App.tar.gz")) == "App"


def test_zip_en_su_carpeta(tmp_path):
    archivo = tmp_path / "Vacaciones.zip"
    with zipfile.ZipFile(archivo, "w") as z:
        for nombre, datos in DATOS.items():
            z.writestr(nombre, datos)
    progreso = []
    resultado = dc.descomprimir(archivo, al_progresar=progreso.append)
    assert resultado.destino == tmp_path / "Vacaciones"
    assert contenido(resultado.destino) == DATOS
    assert archivo.exists() and resultado.contrasena is None
    assert not list(tmp_path.glob(".descomprimiendo-*"))         # sin restos temporales
    # Otra vez: no pisa la primera, crea "Vacaciones (1)".
    assert dc.descomprimir(archivo).destino == tmp_path / "Vacaciones (1)"


def test_misma_carpeta_y_una_sola_cosa_dentro(tmp_path):
    archivo = tmp_path / "x.7z"
    comprimir(archivo, DATOS)
    (tmp_path / "leeme.txt").write_bytes(b"ya estaba")
    resultado = dc.descomprimir(archivo, OpcionesDescompresion(subcarpeta=False))
    assert resultado.destino == tmp_path
    assert (tmp_path / "leeme.txt").read_bytes() == b"ya estaba"  # no se pisa…
    assert (tmp_path / "leeme (1).txt").read_bytes() == b"hola"  # …se renombra
    # Con una sola carpeta dentro no se mete en otra igual ("peli/peli/…").
    solo = tmp_path / "solo" / "peli.zip"
    solo.parent.mkdir()
    comprimir(solo, {"peli/peli.mkv": b"video"})
    assert dc.descomprimir(solo).destino == solo.parent / "peli"
    assert (solo.parent / "peli" / "peli.mkv").read_bytes() == b"video"


@pytest.mark.parametrize("cifrar_nombres", [False, True])
def test_contrasena_de_la_lista(tmp_path, cifrar_nombres):
    archivo = tmp_path / "secreto.7z"
    comprimir(archivo, DATOS, "-pclave123", *(["-mhe=on"] if cifrar_nombres else []))
    with pytest.raises(ErrorDescompresion, match="contraseña"):
        dc.descomprimir(archivo, OpcionesDescompresion(contrasenas=["otra", "tampoco"]))
    assert not list(tmp_path.glob(".descomprimiendo-*"))
    resultado = dc.descomprimir(archivo, OpcionesDescompresion(contrasenas=["otra", "clave123"]))
    assert resultado.contrasena == "clave123"
    assert contenido(resultado.destino) == DATOS


def test_volumenes_y_borrar(tmp_path):
    grande = random.Random(1).randbytes(300_000)    # aleatorio: no se comprime
    archivo = tmp_path / "pelicula.7z"
    comprimir(archivo, {"pelicula.mkv": grande}, "-v100k")
    partes = sorted(tmp_path.glob("pelicula.7z.*"))
    assert len(partes) >= 3
    primero, todas = dc.partes_de(partes[-1])          # cualquiera de las partes vale
    assert primero == partes[0] and todas == partes
    resultado = dc.descomprimir(partes[1], OpcionesDescompresion(borrar=True))
    assert (tmp_path / "pelicula.mkv").read_bytes() == grande
    assert sorted(resultado.borrados) == partes and not any(p.exists() for p in partes)


def test_falta_una_parte(tmp_path):
    archivo = tmp_path / "datos.7z"
    comprimir(archivo, {"datos.bin": random.Random(2).randbytes(250_000)}, "-v100k")
    sorted(tmp_path.glob("datos.7z.*"))[-1].unlink()
    with pytest.raises(ErrorDescompresion, match="Faltan partes|dañado"):
        dc.descomprimir(tmp_path / "datos.7z.001")
    assert not (tmp_path / "datos.bin").exists()


def test_archivo_danado(tmp_path):
    archivo = tmp_path / "roto.zip"
    archivo.write_bytes(b"PK\x03\x04 esto no es un zip de verdad" * 10)
    with pytest.raises(ErrorDescompresion):
        dc.descomprimir(archivo)


def test_avisa_si_no_puede_borrar_un_comprimido(tmp_path, monkeypatch):
    """Una parte "abierta en otro programa" (en Windows: PermissionError) no se borra:
    el resultado lo dice, con el motivo, y las demás sí se borran."""
    import pathlib
    archivo = tmp_path / "fotos.7z"
    comprimir(archivo, {"a.bin": random.Random(3).randbytes(250_000)}, "-v100k")
    partes = sorted(tmp_path.glob("fotos.7z.*"))
    bloqueada = partes[1]
    original = pathlib.Path.unlink

    def unlink(self, *a, **k):
        if self == bloqueada:
            raise PermissionError(32, "El proceso no tiene acceso al archivo")
        return original(self, *a, **k)
    monkeypatch.setattr(pathlib.Path, "unlink", unlink)
    monkeypatch.setattr(dc.time, "sleep", lambda s: None)      # sin esperar los reintentos
    resultado = dc.descomprimir(partes[0], OpcionesDescompresion(borrar=True))
    assert [p for p, _ in resultado.no_borrados] == [bloqueada]
    assert "abierto en otro programa" in resultado.no_borrados[0][1]
    assert bloqueada.exists() and not partes[0].exists() and not partes[2].exists()
