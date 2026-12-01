# MyDownload — Descargador

*[English version](README.en.md)*

Gestor de descargas para **Windows**, al estilo de IDM o JDownloader, escrito en Python con interfaz PySide6.

Pega un enlace y el programa decide cómo bajarlo:

| Tipo de enlace | Qué hace |
|---|---|
| Vídeo de YouTube, Vimeo, TikTok, X… (las [más de 1800 webs](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md) que soporta yt-dlp) | Lo descarga con **yt-dlp** en la calidad elegida |
| Lista de reproducción o canal de YouTube | Lee la lista y añade **cada vídeo** a la cola, en una subcarpeta con el nombre de la lista |
| Enlace directo a un archivo (`.exe`, `.pdf`, `.zip`, imágenes…) | Lo descarga con el **descargador HTTP propio** del programa |
| Otra página web | Intenta encontrar un vídeo incrustado con yt-dlp |

## Funciones

- **Capturador de enlaces** (pestaña propia, como en JDownloader): pega el enlace de una página y verás todos los archivos y vídeos que contiene, agrupados en un paquete con su **tipo, tamaño, servidor y disponibilidad** (se comprueban 8 a la vez, sin descargarlos). Marca lo que quieras y pulsa *Añadir marcados a descargas*.
  - **Panel "Vistas"**: casillas con contador por tipo de archivo, servidor y disponibilidad. Lo que desmarcas se oculta y no se añade a descargas.
  - **Vigilar portapapeles**: al copiar (Ctrl+C) un enlace de vídeo o de archivo en el navegador, aparece solo en el capturador. Las páginas normales no se capturan solas, para no llenarlo de ruido.
  - Puedes pegar **varios enlaces a la vez** (un texto con muchos enlaces): se agrupan en un paquete.
  - Botón derecho: marcar, desmarcar, copiar enlaces (Ctrl+C) y quitar (Supr).
  - **Volúmenes** (`.part1.rar`, `.7z.001`, `.r00`, `.z01`…) agrupados en su propio paquete; los enlaces que **ya están en tu lista** salen desmarcados.
  - **Carpetas "Index of /"** de un servidor, con sus subcarpetas: se descargan con el mismo árbol.
  - **Releases de GitHub**: todos sus archivos con tamaño y suma SHA-256.
- **Extensión del navegador** (Chrome, Edge, Brave, Opera y Firefox; carpeta `extension/`):
  - botón derecho sobre enlaces, vídeos e imágenes → *Descargar con el Descargador*;
  - *Capturar los enlaces de esta página* o *de la selección* → al capturador;
  - casilla para **interceptar las descargas del navegador**, como IDM;
  - manda Referer y cookies, para los archivos que exigen sesión iniciada (no se guardan);
  - si el programa está cerrado, lo abre (`descargador://`).
  - Habla con el programa por `127.0.0.1:9614`, que solo acepta extensiones (no páginas web).
  - Instalación: *Ayuda → Extensión del navegador…*.
- **Descomprimir al terminar** (con 7-Zip incluido): `.zip`, `.rar`, `.7z`, `.tar`… y los partidos en partes, cuando están todas. En una carpeta con su nombre, probando tus contraseñas y, si quieres, borrando los comprimidos. También a mano: botón derecho → *Descomprimir*.
- **Sumas de comprobación**: si se conoce la SHA-256 de un archivo (p. ej. en una Release de GitHub), se comprueba sola al terminar (**Completado ✓**). Y con *Comprobar suma (SHA-256)…* calculas la de cualquier descarga (MD5, SHA-1, SHA-256 o SHA-512) y la comparas con la que publica la web.
- **Varias conexiones por descarga** (archivos normales): si el servidor lo permite, el archivo se baja en trozos por varias conexiones a la vez (8 por defecto, ajustable de 1 a 16 en la barra). En servidores que limitan la velocidad de cada conexión, va varias veces más rápido.
- **Reanudar**: una descarga cancelada, cortada o interrumpida al cerrar el programa sigue **por donde iba** con *Reintentar*, sin volver a bajar lo que ya tenía, **también los vídeos**. Antes de continuar un archivo se comprueba que no ha cambiado en el servidor; si cambió, empieza de cero.
- **Programador** (*Descargas → Programador…*): empezar a una hora los días elegidos, parar a otra y, al terminar, cerrar el programa, suspender, hibernar o apagar el equipo (con una cuenta atrás de 60 s que se puede cancelar). También "al terminar las descargas actuales, solo esta vez". **Pausar cola** detiene todo sin perder lo bajado.
- **Reintentos automáticos**: si una descarga falla por un corte o un error del servidor, se reintenta sola tras una cuenta atrás (3 veces, cada 30 s, por defecto), siguiendo por donde iba. Los errores que no se arreglan solos (enlace inexistente, vídeo privado…) no se reintentan.
- **Limitador de velocidad**: el botón *Limitar velocidad* frena todas las descargas juntas (archivos y vídeos) a la velocidad elegida en *Opciones*, para seguir navegando o en videollamadas mientras descargas. Se aplica al momento, también a las descargas en marcha.
- **Categorías** a la izquierda, como en IDM: Todas, Sin terminar, Terminadas, Vídeo, Música, Documentos, Programas, Comprimidos, Imágenes y Otros, con su contador.
- **Icono en la bandeja** (junto al reloj): cerrar la ventana la esconde y las descargas siguen; avisa cuando terminan o fallan (agrupando los avisos). Para salir, *Salir* en el menú del icono. Se puede desactivar en *Opciones*.
- **Modo oscuro**: *Automático* (sigue a Windows, incluso si lo cambias con el programa abierto), *Claro* u *Oscuro*, en *Opciones*.
- **Calidad**: mejor calidad, 1080p, 720p, 480p, 360p o solo audio (MP3). Con **Formatos…** se ven todos los formatos de un vídeo (resolución, códec, tamaño) y se elige uno concreto.
- **Subtítulos y carátula** (*Opciones → Vídeos*): subtítulos en los idiomas elegidos, dentro del MP4 o como `.srt` al lado; miniatura como carátula (también en los MP3) y título y autor dentro del archivo.
- **Sesión del navegador** (*Opciones → Vídeos*): usa las cookies de Firefox, Chrome, Edge… para vídeos con restricción de edad o de miembros, y para que YouTube pida menos veces "confirma que no eres un bot".
- **Ayuda integrada** (*Ayuda → Ayuda del Descargador* o **F1**): una guía de todas las funciones, por secciones y con buscador (sin importar tildes ni mayúsculas). Su texto está en `descargador/recursos/ayuda.md` (y en inglés, `ayuda.en.md`).
- **En español o en inglés** (*Opciones → Apariencia → Idioma*; "Automático" sigue a Windows): la interfaz, los mensajes, la ayuda, el instalador y la extensión del navegador. Las traducciones están en `descargador/recursos/idiomas/en.json`, y una prueba avisa si algún texto se queda sin traducir.
- **Ventana de progreso** (doble clic en una descarga sin terminar, o *Ver progreso*): tamaño, velocidad, tiempo restante, si es reanudable y **los trozos que baja cada conexión**, dibujados en una barra y en una tabla, como en IDM.
- **Se actualiza solo**: al abrir comprueba si hay una versión nueva en *Releases* y, si la hay, la ofrece con sus novedades; *Actualizar ahora* la descarga (comprobando su huella SHA-256), cierra el programa, la instala encima y lo vuelve a abrir. También en *Ayuda → Buscar actualizaciones*.
- **Lista de descargas completa**: columnas de tamaño, tiempo restante y fecha; se ordena pulsando el título de cada columna; **doble clic abre el archivo**; botón derecho con *Abrir archivo*, *Abrir carpeta contenedora* y *Copiar enlace*.
- **Cola de descargas**: eliges cuántas descargas van a la vez (1–10); las demás esperan "En cola".
- **Cancelar, quitar y reintentar**: con la barra de herramientas o el botón derecho del ratón. Las descargas canceladas no dejan archivos a medias.
- **La lista se guarda al cerrar**: las descargas pendientes quedan "Detenidas" y siguen con *Reintentar* la próxima vez.
- **Carpeta de destino** configurable (por defecto `Descargas\Descargador`).
- **Nombres correctos**: usa el nombre que propone el servidor (`descargar.php?id=7` → `Guía año 2026.pdf`) y nunca sobrescribe un archivo: si ya existe, añade ` (1)`.
- **yt-dlp se actualiza solo**: al abrir, busca una versión nueva en PyPI y la usa a partir del siguiente arranque.

## Descargar el programa

En la pestaña **Releases** del repositorio hay dos formas de conseguirlo (es el mismo programa):

| | **Instalador** — `Descargador-instalador.exe` | **Portable** — `Descargador-windows.zip` |
|---|---|---|
| Cómo | Ábrelo y sigue el asistente | Descomprímelo donde quieras y abre `Descargador.exe` |
| Dónde | `%LOCALAPPDATA%\Programs\Descargador` (sin permisos de administrador; o para todos los usuarios, si lo eliges) | Donde lo descomprimas (también un pendrive) |
| Accesos | Menú Inicio, y escritorio si quieres | Ninguno |
| Iniciar con Windows | Casilla en el asistente (o en Opciones) | En Opciones |
| Actualizar | Automático: ejecuta el instalador nuevo en silencio | Automático: copia los archivos nuevos encima |
| Quitarlo | Configuración → Aplicaciones | Borrar la carpeta |

Los dos incluyen Python, FFmpeg, Deno y 7-Zip: no hace falta instalar nada más.

> La primera vez, Windows SmartScreen puede avisar de que el programa "no es reconocido",
> porque no está firmado digitalmente. Pulsa **Más información → Ejecutar de todas formas**.

## Usarlo desde el código fuente

### Requisitos

- **Windows 10/11**
- **Python 3.12** o superior
- **[FFmpeg](https://ffmpeg.org/download.html)** en el PATH (para unir vídeo y audio y para convertir a MP3)
- **[Deno](https://deno.com/)** en el PATH (yt-dlp lo necesita para YouTube)

### Instalación

```powershell
git clone https://github.com/ArslanMe/MyDownload.git
cd MyDownload
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Uso

```powershell
python main.py
```

### Pruebas automáticas

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

Las pruebas (`tests/`) descargan de verdad desde un servidor local que provoca fallos a voluntad (`tests/servidor_pruebas.py`): conexiones lentas, cortes, límite de conexiones, servidores sin trozos y archivos que cambian. Comprueban que el archivo descargado es idéntico byte a byte y que al reanudar no se repite lo ya bajado. En GitHub se ejecutan solas en Windows en cada pull request (**Actions → Pruebas**).

### Construir el .exe

```powershell
.\empaquetar\construir.ps1
```

El script descarga FFmpeg y Deno (solo la primera vez), construye `dist\Descargador\Descargador.exe` con PyInstaller, lo **prueba** (`Descargador.exe --autoprueba`, que comprueba yt-dlp, FFmpeg, Deno y hace una descarga real), crea el portable `dist\Descargador-windows.zip` y el instalador `dist\Descargador-instalador.exe`.

El instalador se hace con [Inno Setup 6](https://jrsoftware.org/isinfo.php) (receta: `empaquetar\instalador.iss`). Si no lo tienes, instálalo una vez con `winget install JRSoftware.InnoSetup`; sin él se crean el `.exe` y el `.zip` igualmente.

También se construye solo en GitHub (**Actions → Construir .exe**) en cada pull request. Allí, además, `empaquetar\probar_instalador.ps1` instala el programa en silencio, lo prueba, lo actualiza encima y lo desinstala, comprobando que no queda nada.

### Publicar una versión

**Es automático:** sube el número de versión en `descargador/__init__.py` (por ejemplo `__version__ = "0.4.0"`) dentro del PR y fusiónalo. Al llegar a `main`, GitHub Actions ve que aún no existe la Release `v0.4.0` y entonces:

1. construye el `.exe`, lo prueba y prueba el instalador;
2. crea la etiqueta `v0.4.0` y publica la Release con `Descargador-instalador.exe`, `Descargador-windows.zip` y `Descargador-extension.zip`, y unas notas con los PR fusionados desde la versión anterior.

Tarda unos 15 minutos. Si fusionas un PR **sin** cambiar la versión, no se publica nada (ni se construye): así decides tú cuándo sale una versión.

**A mano** (por si alguna vez hace falta): *Releases → Draft a new release*, etiqueta `v` + la versión de `__init__.py`, *Create new tag on publish* sobre `main`, y *Publish release*; o desde la terminal con `git tag v0.4.0` y `git push origin v0.4.0`. La etiqueta debe coincidir con `__version__`: si no, GitHub Actions se niega a publicar, porque el programa se creería de otra versión.

**Cómo sigue actualizándose yt-dlp dentro del .exe:** yt-dlp no va "congelado" dentro del ejecutable, sino como un archivo `.whl` junto a él. Al arrancar, el programa usa el más nuevo entre ese y el que haya descargado el actualizador.

## Estructura del código

```
main.py                        Punto de entrada: activa el yt-dlp más nuevo y abre la ventana
tests/                         Pruebas automáticas (pytest) y servidor de pruebas con fallos
extension/                     La extensión del navegador (Manifest V3):
                                 manifest.json   qué es y qué permisos pide
                                 fondo.js        menús, interceptar descargas y hablar con el programa
                                 ventana.html/js la ventanita del icono
empaquetar/                    Construcción del .exe, el .zip y el instalador (construir.ps1,
                               descargador.spec, instalador.iss, probar_instalador.ps1, icono)
descargador/
├── config.py                  Carpetas por defecto (descargas y datos del programa)
├── entorno.py                 Al arrancar el .exe: FFmpeg/Deno en el PATH y registro de errores
├── autoprueba.py              Comprobación sin ventana (--autoprueba)
├── historial.py               Guarda/carga la lista de descargas (JSON)
├── categorias.py              Categorías de la lista (Vídeo, Programas, Terminadas…)
├── programador.py             Qué está programado y cuándo toca empezar o parar
├── actualizacion_programa.py  Buscar, descargar e instalar versiones nuevas del programa
├── instalacion.py             ¿Instalado o portable?, "Iniciar con Windows" y descargador://
├── puente.py                  Buzón HTTP en 127.0.0.1:9614 para la extensión del navegador
├── idioma.py                  tr("texto"): traduce al idioma elegido (recursos/idiomas/*.json)
├── sistema.py                 Apagar, suspender o hibernar Windows
├── motor/                     Lógica de descarga, SIN interfaz (se puede usar desde un script)
│   ├── descarga.py            Decide el motor (yt-dlp o HTTP) y define las calidades
│   ├── archivo.py             Descargador HTTP propio: varias conexiones y reanudación
│   ├── segmentos.py           Planificador: qué trozo del archivo baja cada conexión
│   ├── limitador.py           Limitador de velocidad global ("cubo de fichas")
│   ├── listas.py              Lee listas de reproducción y canales
│   ├── capturador.py          Busca enlaces en una página (y en carpetas "Index of" y Releases
│   │                          de GitHub), agrupa volúmenes y comprueba tamaño/disponibilidad
│   ├── huellas.py             Sumas de comprobación (SHA-256, SHA-1, MD5, SHA-512)
│   ├── descomprimir.py        Descomprimir con 7-Zip: contraseñas, volúmenes, sin pisar nada
│   └── actualizador.py        Actualización automática de yt-dlp
└── ui/                        Interfaz PySide6
    ├── ventana_principal.py   Ventana, pestañas, tabla de descargas, cola y acciones
    ├── capturador.py          Pestaña "Capturador de enlaces"
    ├── vistas.py              Panel "Vistas" (filtros por tipo, servidor y disponibilidad)
    ├── opciones.py            Diálogo "Opciones" (reintentos, limitador, tema y bandeja)
    ├── tema.py                Tema claro/oscuro, siguiendo a Windows
    ├── bandeja.py             Icono en la bandeja del sistema y notificaciones
    ├── programador.py         Diálogos del programador y de la cuenta atrás
    ├── formatos.py            Diálogo "Formatos…" de un vídeo
    ├── progreso.py            Ventana de progreso con los trozos de cada conexión
    ├── huella.py              Diálogo "Comprobar suma…"
    ├── instancia.py           Una sola copia abierta (canal local + mutex para el instalador)
    ├── puente.py              Pasa los pedidos de la extensión a la ventana (señal de Qt)
    ├── extension.py           Diálogo "Extensión del navegador" y su carpeta fija
    ├── ayuda.py               Ventana de ayuda (lee recursos/ayuda.md o ayuda.en.md)
    ├── acerca.py              "Acerca del Descargador": versión, autor y licencias
    ├── actualizacion.py       Aviso de versión nueva y su descarga
    ├── hilo_capturador.py     Analiza y comprueba enlaces en segundo plano (en paralelo)
    ├── hilo_descarga.py       Cada descarga corre en su propio hilo
    ├── hilo_descompresion.py  Descomprime en segundo plano (7-Zip)
    ├── hilo_analisis.py       Lee listas en segundo plano
    └── hilo_actualizacion.py  Busca actualizaciones de yt-dlp en segundo plano
```

## Dónde guarda sus datos

| Qué | Dónde |
|---|---|
| Preferencias (calidad, carpeta, descargas a la vez, conexiones, reintentos, límite de velocidad, tema, bandeja, categoría elegida, programación, cola en pausa, opciones de vídeo, vigilar portapapeles) | Registro de Windows: `HKEY_CURRENT_USER\Software\Descargador` |
| Lista de descargas | `%LOCALAPPDATA%\Descargador\descargas.json` |
| Versiones nuevas de yt-dlp | `%LOCALAPPDATA%\Descargador\yt-dlp\` |
| Registro de avisos y errores (solo el .exe) | `%LOCALAPPDATA%\Descargador\registro.txt` |

## Licencias

El `.exe` incluye [FFmpeg](https://ffmpeg.org/) (licencia GPL), [Deno](https://deno.com/) (MIT), [7-Zip](https://www.7-zip.org/) (LGPL, con la restricción de unRAR: no se puede usar su código para crear archivos .rar), [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense) y [PySide6/Qt](https://www.qt.io/qt-for-python) (LGPL). Si repartes el programa, respeta sus licencias.
