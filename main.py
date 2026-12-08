"""Punto de entrada: `python main.py` (o Descargador.exe).

Opciones:
    python main.py --autoprueba informe.txt [enlace_de_prueba]
        comprueba una instalación sin abrir la ventana
    python main.py --minimizado
        arranca escondido en la bandeja (lo usa "Iniciar con Windows")
    Descargador.exe descargador://abrir
        lo usa la extensión del navegador para abrir el programa si está cerrado
"""
import sys
from pathlib import Path

from descargador import entorno


def elegir_idioma(app):
    """Carga el idioma elegido en Opciones ("automatico" = el de Windows) y la traducción
    de Qt para sus propios textos (botones Sí/No/Cancelar, menús de copiar y pegar...).
    El QTranslator se crea con la aplicación como "padre": así vive tanto como ella (si
    se borrara, Qt dejaría de traducir)."""
    from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator

    from descargador import idioma

    preferido = QSettings().value("apariencia/idioma", "automatico")
    codigo = idioma.elegir(idioma.del_sistema(QLocale.system().name())
                           if preferido == "automatico" else preferido)
    traductor = QTranslator(app)
    if traductor.load(f"qtbase_{codigo}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(traductor)


def main() -> int:
    # -1. Lo primero de todo: PATH con FFmpeg/Deno incluidos y registro si no hay consola.
    entorno.preparar()

    # 0. ANTES de que nada importe yt_dlp: elegimos qué yt-dlp usar (el de serie o uno
    #    más nuevo descargado en una sesión anterior) y lo ponemos en sys.path.
    from descargador.motor import actualizador
    version_yt_dlp = actualizador.activar()

    if len(sys.argv) >= 3 and sys.argv[1] == "--autoprueba":
        from descargador.autoprueba import ejecutar
        url_prueba = sys.argv[3] if len(sys.argv) > 3 else None
        return ejecutar(sys.argv[2], url_prueba, version_yt_dlp)

    # Importamos Qt y la ventana AQUÍ y no arriba del archivo a propósito: la ventana
    # importa el motor, y el motor importa yt_dlp. Si estuviera arriba, yt_dlp se
    # cargaría antes del paso 0 y la actualización no tendría efecto.
    from PySide6.QtWidgets import QApplication

    from descargador import instalacion
    from descargador.ui.extension import actualizar_copia
    from descargador.ui.instancia import InstanciaUnica
    from descargador.ui.ventana_principal import VentanaPrincipal

    app = QApplication(sys.argv)                   # 1. Exactamente un QApplication
    # Nombre del programa: QSettings lo usa para saber DÓNDE guardar las preferencias.
    app.setOrganizationName("Descargador")
    app.setApplicationName("Descargador")
    # El idioma, ANTES de crear ninguna ventana: los textos se traducen al crearlas.
    elegir_idioma(app)

    # ¿Se está actualizando AHORA? (Lo abriste mientras el instalador trabaja.) Si
    # arrancáramos, el instalador no podría sustituir los archivos: avisamos y salimos.
    from descargador import actualizacion_programa
    estado_actualizacion = actualizacion_programa.estado_actualizacion()
    if estado_actualizacion == "instalando":
        from PySide6.QtWidgets import QMessageBox
        from descargador.idioma import tr
        QMessageBox.information(None, "Descargador", tr(
            "Se está instalando la actualización del Descargador. Cuando termine, se abrirá "
            "solo con la versión nueva (suele tardar menos de un minuto)."))
        return 0

    # Reinicio (p. ej. para usar un yt-dlp nuevo): la copia anterior aún se está cerrando.
    # La esperamos; si no, "una sola copia abierta" creería que sigue ahí.
    if "--esperar" in sys.argv:
        try:
            instalacion.esperar_a_que_termine(int(sys.argv[sys.argv.index("--esperar") + 1]))
        except (IndexError, ValueError):
            pass

    # ¿Ya hay una copia abierta? Le pedimos que se muestre y esta no abre nada más.
    instancia = InstanciaUnica()
    if instancia.avisar_a_la_primera():
        return 0
    instancia.escuchar()
    # Si "Iniciar con Windows" apunta a otra carpeta (moviste el portable), lo corregimos.
    instalacion.reparar_inicio(Path(sys.executable))
    # Que "descargador://" (lo usa la extensión del navegador) abra ESTE .exe.
    instalacion.registrar_protocolo(Path(sys.executable))
    # Si preparaste la carpeta de la extensión y esta versión trae otra, la ponemos al día.
    actualizar_copia()

    # Con el icono en la bandeja, esconder la ventana no debe cerrar el programa (Qt lo
    # cierra por defecto al cerrarse la última ventana). La ventana sale explícitamente
    # con QApplication.quit() cuando el usuario elige "Salir".
    app.setQuitOnLastWindowClosed(False)
    ventana = VentanaPrincipal(version_yt_dlp)     # 2. Creamos la ventana…
    instancia.mostrar_pedido.connect(ventana.mostrar)
    # 3. …la mostramos (salvo con --minimizado: entonces se queda en la bandeja)…
    ventana.arrancar(minimizado=instalacion.ARGUMENTO_MINIMIZADO in sys.argv)
    # ¿Cómo fue la última actualización? (Si la hubo: "ok" o "error <código>".)
    if estado_actualizacion:
        ventana.informar_actualizacion(estado_actualizacion)
    return app.exec()                              # 4. …y entramos en el bucle de eventos


if __name__ == "__main__":
    sys.exit(main())
