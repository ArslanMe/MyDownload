# MyDownload — Descargador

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
- **Calidad**: mejor calidad, 1080p, 720p, 480p, 360p o solo audio (MP3).
- **Cola de descargas**: eliges cuántas descargas van a la vez (1–10); las demás esperan "En cola".
- **Cancelar, quitar y reintentar**: con la barra de herramientas o el botón derecho del ratón. Las descargas canceladas no dejan archivos a medias.
- **La lista se guarda al cerrar**: las descargas pendientes quedan "Detenidas" y siguen con *Reintentar* la próxima vez.
- **Carpeta de destino** configurable (por defecto `Descargas\Descargador`).
- **Nombres correctos**: usa el nombre que propone el servidor (`descargar.php?id=7` → `Guía año 2026.pdf`) y nunca sobrescribe un archivo: si ya existe, añade ` (1)`.
- **yt-dlp se actualiza solo**: al abrir, busca una versión nueva en PyPI y la usa a partir del siguiente arranque.

## Requisitos

- **Windows 10/11**
- **Python 3.12** o superior
- **[FFmpeg](https://ffmpeg.org/download.html)** en el PATH (para unir vídeo y audio y para convertir a MP3)
- **[Deno](https://deno.com/)** en el PATH (yt-dlp lo necesita para YouTube)

## Instalación

```powershell
git clone https://github.com/ArslanMe/MyDownload.git
cd MyDownload
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Uso

```powershell
python main.py
```

## Estructura del código

```
main.py                        Punto de entrada: activa el yt-dlp más nuevo y abre la ventana
descargador/
├── config.py                  Carpetas por defecto (descargas y datos del programa)
├── historial.py               Guarda/carga la lista de descargas (JSON)
├── motor/                     Lógica de descarga, SIN interfaz (se puede usar desde un script)
│   ├── descarga.py            Decide el motor (yt-dlp o HTTP) y define las calidades
│   ├── archivo.py             Descargador HTTP propio para archivos normales
│   ├── listas.py              Lee listas de reproducción y canales
│   ├── capturador.py          Busca enlaces en una página y comprueba tamaño/disponibilidad
│   └── actualizador.py        Actualización automática de yt-dlp
└── ui/                        Interfaz PySide6
    ├── ventana_principal.py   Ventana, pestañas, tabla de descargas, cola y acciones
    ├── capturador.py          Pestaña "Capturador de enlaces"
    ├── vistas.py              Panel "Vistas" (filtros por tipo, servidor y disponibilidad)
    ├── hilo_capturador.py     Analiza y comprueba enlaces en segundo plano (en paralelo)
    ├── hilo_descarga.py       Cada descarga corre en su propio hilo
    ├── hilo_analisis.py       Lee listas en segundo plano
    └── hilo_actualizacion.py  Busca actualizaciones de yt-dlp en segundo plano
```

## Dónde guarda sus datos

| Qué | Dónde |
|---|---|
| Preferencias (calidad, carpeta, descargas a la vez, vigilar portapapeles) | Registro de Windows: `HKEY_CURRENT_USER\Software\Descargador` |
| Lista de descargas | `%LOCALAPPDATA%\Descargador\descargas.json` |
| Versiones nuevas de yt-dlp | `%LOCALAPPDATA%\Descargador\yt-dlp\` |

## Próximos pasos

- **Ejecutable `.exe`** con PyInstaller, para usarlo sin abrir la terminal.
