# Ayuda del Descargador

## Primeros pasos

El Descargador baja **vídeos** (de YouTube y de más de 1800 webs) y **cualquier archivo** que tenga un enlace directo: programas (`.exe`, `.msi`), documentos (`.pdf`), comprimidos (`.zip`, `.rar`), imágenes…

1. Copia el enlace en el navegador.
2. Pégalo en el campo de arriba de la pestaña **Descargas**.
3. Elige la **calidad** en el desplegable (solo afecta a los vídeos).
4. Pulsa **Descargar** (o Enter).

La descarga aparece en la lista con su progreso. Cuando termina, **haz doble clic** en ella para abrir el archivo.

Por defecto todo se guarda en `Descargas\Descargador`. Para cambiarlo: **Archivo → Cambiar carpeta…**.

## Instalador o portable

El Descargador se publica de dos formas; elige la que prefieras (las dos son el mismo programa):

- **Instalador** (`Descargador-instalador.exe`): lo instala, sin pedir permisos de administrador, en `%LOCALAPPDATA%\Programs\Descargador`. Crea un acceso en el **menú Inicio** y, si quieres, en el **escritorio**. Se desinstala como cualquier programa, desde **Configuración → Aplicaciones → Aplicaciones instaladas**. Si lo prefieres para todos los usuarios del PC, el asistente te deja elegirlo; entonces sí pide permisos.
- **Portable** (`Descargador-windows.zip`): descomprímelo donde quieras (incluso en un pendrive) y abre `Descargador.exe`. No crea accesos ni aparece en Aplicaciones instaladas. Para quitarlo, borra la carpeta.

Cada uno **se actualiza a su manera**: el instalado ejecuta el instalador nuevo en silencio; el portable copia los archivos nuevos encima. Tus preferencias y tu lista de descargas no se pierden en ningún caso, porque se guardan aparte (ver *Dónde guarda sus datos*). Al desinstalar tampoco se borran, por si vuelves a instalarlo.

### Iniciar con Windows

Con **Opciones → Apariencia → Iniciar con Windows** (o la casilla del instalador), el Descargador se abre solo al entrar en Windows, **escondido en la bandeja**: listo para el programador y para las descargas pendientes, sin ventanas que molesten. Funciona igual en el instalado y en el portable. Si mueves la carpeta del portable, se corrige solo la próxima vez que lo abras.

### Una sola copia abierta

Si el Descargador ya está abierto (por ejemplo, escondido en la bandeja) y lo vuelves a abrir desde el menú Inicio, no se abre otra copia: aparece la ventana de la que ya estaba. Dos copias a la vez se pisarían la lista de descargas.

### Idioma

**Opciones → Apariencia → Idioma**: español, inglés (*English*) o **Automático** (español si Windows está en español; si no, inglés). El cambio se aplica la próxima vez que abres el programa.

## Descargar vídeos

Pega el enlace de un vídeo de YouTube, Vimeo, TikTok, X, Instagram, Twitch… y el programa lo baja con **yt-dlp**.

**Calidad** (desplegable junto al botón Descargar):

- **Mejor calidad**: la máxima disponible (puede ser 4K).
- **Vídeo 1080p / 720p / 480p / 360p**: como mucho esa resolución, en MP4.
- **Solo audio (MP3)**: solo el sonido, convertido a MP3.

**Formatos…**: si quieres un formato concreto, pega el enlace y pulsa **Formatos…**. Verás la lista completa (resolución, códec, tamaño) y podrás elegir uno. Los formatos *Solo vídeo* no traen sonido: el programa les añade el mejor audio automáticamente.

Si el enlace es de un vídeo que está dentro de una lista (`watch?v=…&list=…`), el programa pregunta si quieres **solo ese vídeo** o **toda la lista**.

## Listas y canales

Pega el enlace de una lista de YouTube. El programa lee el índice (sin descargar nada todavía), te dice cuántos vídeos tiene y, si aceptas, añade **cada vídeo como una descarga propia**, en una subcarpeta con el nombre de la lista.

Los vídeos privados o borrados de la lista se saltan solos.

**Canales:** pega el enlace de un canal (`youtube.com/@nombre`) en el **Capturador de enlaces** y verás **un paquete por sección**: **Vídeos**, **Shorts**, **Directos** y **Listas de reproducción** (las que el canal tenga). Marca lo que quieras:

- Los vídeos van a `Canal\Vídeos`, `Canal\Shorts`…
- Cada **lista** es una fila: al añadirla, se leen sus vídeos y van a `Canal\Nombre de la lista`.

Si pegas una pestaña concreta (`youtube.com/@nombre/videos`), se trata como una lista normal.

## Subtítulos, carátula y cookies

En **Herramientas → Opciones → Vídeos**:

- **Usar la sesión de**: el programa usa la sesión de tu navegador (sus *cookies*) para bajar vídeos con restricción de edad, privados a los que tienes acceso o de miembros. También hace que YouTube pida menos veces "confirma que no eres un bot". Funciona mejor con **Firefox**: **Chrome y Edge**, en Windows, cifran sus cookies de una forma que yt-dlp a menudo **no puede leer**. Si no se pueden leer, el programa sigue **sin tu sesión** (en vez de fallar) y lo avisa con un ⚠ en la descarga.
- **Cookies importadas → Importar cookies…**: la alternativa cuando el programa no puede leer las cookies del navegador (como hace JDownloader). Instala la extensión **Cookie-Editor** en tu navegador, abre YouTube (o la web que sea) **con tu sesión iniciada**, pulsa el icono de Cookie-Editor → **Export** → *Netscape* o *JSON* (se copia al portapapeles: pégalo en un archivo `.txt` y guárdalo) e impórtalo aquí. Desde ese momento yt-dlp usa esa sesión en todos los vídeos. El programa guarda su propia copia en tu carpeta de usuario (puedes borrar el exportado); **es como tener la sesión iniciada, no la compartas**. **Quitar** la borra. Si un día YouTube vuelve a pedir la edad, exporta e importa otra vez (las sesiones caducan).
- Si un vídeo pide **confirmar la edad** o **que no eres un bot** y no hay sesión, el capturador lo marca como *No comprobado* y la descarga da un error que **explica qué hacer**: importar las cookies o capturar el enlace con la extensión.
- **Descargar subtítulos**: en los idiomas que escribas (por ejemplo `es,en`). Si un vídeo no tiene subtítulos de verdad, se usan los automáticos. Si YouTube no deja bajar los subtítulos (pasa a menudo con los automáticos traducidos: "error 429"), **el vídeo se baja igualmente sin ellos** y el estado muestra un ⚠: pasa el ratón por encima para ver el motivo.
- **Incrustarlos en el vídeo**: van dentro del MP4 como una pista que activas en el reproductor. Si lo desmarcas, se guardan como un archivo `.srt` junto al vídeo.
- **Poner la miniatura como carátula**: la imagen del vídeo queda como portada (también en los MP3), y el título y el autor se guardan dentro del archivo.

## Descargar archivos

Pega el enlace directo de un archivo (por ejemplo `https://web.com/programa.exe`). El programa:

- Usa el **nombre que da el servidor** (aunque el enlace sea algo como `descargar.php?id=7`).
- **Nunca sobrescribe** un archivo que ya tengas: si existe, añade ` (1)`.
- Baja el archivo **en trozos por varias conexiones a la vez** si el servidor lo permite, lo que suele ir mucho más rápido.

Si pegas el enlace de una **página web** (no de un archivo):

- Si es una **página de descarga** (por ejemplo, la de un archivo de **MediaFire**, con su botón *Download*), el programa encuentra el botón y baja **el archivo al que apunta**. No hace falta buscar el enlace "más directo".
- Si no, busca un vídeo en ella. Para ver todos los archivos que contiene, usa el **Capturador de enlaces**.

Algunas webs están protegidas por **Cloudflare** y a veces piden comprobar en el navegador que eres una persona; un programa no puede pasar esa comprobación. Entonces el Descargador te lo dice: ábrela en el navegador (botón derecho sobre la fila → **Abrir en el navegador**, también en el capturador) y usa la **extensión** (botón derecho sobre el botón de descarga → *Descargar enlace con el Descargador*; o, con la casilla de la extensión *Enviar al Descargador las descargas del navegador*, basta con pulsar el botón de descarga).

## Capturador de enlaces

La pestaña **Capturador de enlaces** sirve para ver **todo lo que se puede descargar** en una página antes de elegir.

1. Pega el enlace de una página y pulsa **Analizar**.
2. Aparece un **paquete** con sus archivos y vídeos: tipo, tamaño, servidor y si está **en línea** (se comprueba sin descargarlos). **Fuera de línea** solo significa que el archivo o el vídeo no está (borrado, privado…). Si no se pudo comprobar (por ejemplo, YouTube pide "confirma que no eres un bot"), dice **No comprobado** y sigue marcado: pasa el ratón por encima para ver el motivo.
3. Marca lo que quieras (la casilla del paquete marca o desmarca todo).
4. Pulsa **Añadir marcados a descargas**.
5. En la pestaña **Descargas** aparecen como **Sin empezar** (y seleccionadas). Si quieres, cambia la calidad de cada vídeo: botón derecho → **Calidad** (o **Formatos concretos…** para uno). Después pulsa **Iniciar** en la barra de herramientas (sin nada seleccionado, inicia todas las que estén sin empezar).

Si prefieres que empiecen en seguida, marca **Empezar a descargar en seguida**, junto al botón de añadir.

**Panel Vistas** (a la derecha): casillas por **tipo de archivo**, **servidor** y **disponibilidad**, con su contador. Lo que desmarcas se oculta y **no se añade** a descargas.

**Vigilar portapapeles**: con la casilla activada, cada vez que copias (Ctrl+C) un enlace de un vídeo o de un archivo en cualquier programa, aparece solo en el capturador. Las páginas normales (una noticia, un buscador…) no se capturan solas.

Puedes pegar **varios enlaces a la vez** (un texto con muchos enlaces): se agrupan en un solo paquete.

Con el botón derecho: marcar o desmarcar la selección, **copiar enlaces** (Ctrl+C) y **quitar** (Supr).

### Enlaces especiales que el capturador entiende

- **Archivos partidos en volúmenes** (`peli.part1.rar`, `peli.part2.rar`…, `datos.7z.001`, `.002`…, `viejo.rar` + `viejo.r00`…, `copia.zip` + `copia.z01`…): cada grupo va a **su propio paquete** ("peli (3 partes)"), para marcarlos o desmarcarlos todos de una vez. Hacen falta todas las partes para descomprimir.
- **Ya en tu lista**: si un enlace ya está en la lista de descargas, sale **en cursiva y desmarcado**, para no bajarlo dos veces. Puedes marcarlo igualmente si quieres.
- **Carpetas de un servidor** (las páginas "Index of /…"): se leen también sus **subcarpetas** (hasta 3 niveles) y al descargar se crea **el mismo árbol de carpetas** dentro de una carpeta con el nombre de la del servidor.
- **Releases de GitHub** (`github.com/usuario/proyecto/releases/tag/v1.0` o `…/releases/latest`): aparecen todos sus archivos con su **tamaño** y su **suma SHA-256**, que se comprueba sola al terminar la descarga.

## Descomprimir al terminar

Cuando termina de bajar un **comprimido** (`.zip`, `.rar`, `.7z`, `.tar`, `.tar.gz`…), el Descargador lo descomprime solo, como JDownloader. Lo hace con **7-Zip**, que va incluido.

- **Archivos partidos en partes** (`peli.part1.rar`, `peli.part2.rar`…, `datos.7z.001`, `.002`…, `viejo.rar` + `viejo.r00`…, `copia.zip` + `copia.z01`…): espera a que estén **todas** bajadas. Mientras tanto, el estado dice **"esperando las demás partes"**.
- **Dónde:** por defecto, en una **carpeta con el nombre del archivo** (`peli.part1.rar` → carpeta `peli`). Si dentro solo hay una cosa (un vídeo, o una carpeta), la deja tal cual, sin carpetas repetidas. Nunca pisa nada: si ya existe, añade "(1)".
- **Estado:** *Descomprimiendo… 45%*, y al acabar **"Completado · descomprimido"**. Si falla, **"error al descomprimir"**; pasa el ratón por encima para ver el motivo (contraseña incorrecta, faltan partes, archivo dañado…).
- **A mano:** botón derecho → **Descomprimir** (también si la opción automática está desactivada, o para repetir).
- **Contraseñas:** en **Opciones → Descomprimir** puedes escribir tus contraseñas habituales, una por línea. Se prueban solas, una a una. Se guardan en este equipo sin cifrar.
- **Si lleva contraseña y ninguna de tu lista sirve**, el programa te la **pide** (si estás mirando la ventana; si está en la bandeja, te avisa y el estado dice "necesita contraseña": pulsa **Descomprimir** para escribirla). Si es correcta y dejas marcada la casilla, **se guarda** en tu lista para la próxima vez.
- **Borrar los comprimidos** al terminar bien: opcional (desactivado de serie). Si se borran, *Abrir archivo* abre ya lo descomprimido. Si alguno **no se puede borrar** (por ejemplo, porque está abierto en otro programa o el antivirus lo está revisando), te avisa y la fila muestra un ⚠ con el archivo y el motivo: así sabes que sigue ahí.
- **Descomprimir a la vez**: de serie, **de uno en uno** (los demás esperan su turno: "esperando para descomprimir"). Es lo más rápido en un disco normal y no frena las descargas; en un SSD rápido puedes subirlo.

Todo esto se cambia en **Opciones → Descomprimir**.

## Sumas de comprobación (SHA-256)

Una **suma de comprobación** (o *huella*, *hash*) es un código que sale del contenido del archivo: si cambia un solo byte, la suma es completamente distinta. Muchas webs publican la suma de sus archivos para que compruebes que lo descargado es **exactamente** lo que publicaron (ni dañado por el camino, ni cambiado por otro).

- **Automática**: cuando la suma se conoce (p. ej. en una Release de GitHub), el programa la comprueba al terminar. Si coincide, el estado es **Completado ✓**. Si no coincide, la descarga queda en **Error** ("La suma de comprobación no coincide") y no se reintenta sola: no abras ese archivo.
- **A mano**: botón derecho sobre una descarga completada → **Comprobar suma (SHA-256)…** (también en el menú Descargas). Se calcula la suma del archivo; pega la que publica la web y verás **✓ Coincide** en verde o **✗ NO coincide** en rojo. Al pegarla se elige solo el algoritmo por su longitud (**MD5**, **SHA-1**, **SHA-256** o **SHA-512**). Con **Copiar** te llevas la suma calculada.

## Extensión del navegador

Con la extensión, el navegador (Chrome, Edge, Brave, Opera o Firefox) le manda los enlaces al Descargador sin copiar ni pegar.

**Instalarla:** menú **Ayuda → Extensión del navegador…**, botón **Preparar la carpeta**, y sigue los pasos de esa ventana. En Chrome y Edge se carga con el **Modo de desarrollador → Cargar descomprimida**. En Firefox, de momento, solo como complemento temporal (se quita al cerrar Firefox).

**Usarla:**

- **Botón derecho sobre un enlace → Descargar enlace con el Descargador.** Va directo a la cola.
- **Botón derecho sobre un vídeo, audio o imagen → Descargar con el Descargador.** Si el vídeo es de los que la web arma por trozos (YouTube y casi todas), se manda la página y yt-dlp saca el vídeo.
- **Botón derecho en la página → Capturar los enlaces de esta página.** Aparecen en el **Capturador de enlaces**, con lo que tú ves (también en páginas en las que has iniciado sesión).
- **Selecciona un trozo de la página → Capturar los enlaces seleccionados.** Solo los de ese trozo, incluidos los enlaces escritos como texto.
- **Icono del Descargador** en la barra: dice si el programa está abierto, **descarga la página** (para vídeos) o **captura sus enlaces**.
- **Enviar al Descargador las descargas del navegador** (casilla en el icono, desactivada de serie): cuando el navegador empieza a descargar algo, se cancela allí y lo baja el Descargador, como hace IDM. Si el programa está cerrado, lo descarga el navegador como siempre.

**Sesión iniciada:** la extensión manda también la página de la que vienes (*Referer*) y tus **cookies de esa web**, para que bajen los archivos que exigen haber iniciado sesión. Las cookies solo se mandan al servidor del enlace (nunca a otro al que redirija) y **no se guardan**: se olvidan al terminar la descarga o al cerrar el programa. Al **capturar los enlaces de una página**, cada enlace va con tus cookies de su web: así el capturador comprueba y baja, por ejemplo, un vídeo de YouTube con **límite de edad** con tu sesión. (En una página de YouTube se descartan los enlaces de navegación —inicio, suscripciones, canales—: solo quedan los vídeos y las listas.)

**Si el programa está cerrado**, la extensión lo abre (el navegador pregunta *¿Abrir Descargador?*; puedes marcar que lo permita siempre) y manda los enlaces cuando está listo.

**Seguridad:** el programa escucha solo dentro de tu PC (`127.0.0.1:9614`) y rechaza lo que venga de páginas web, así que ninguna web puede colarte descargas. Se puede desactivar en **Opciones → Descargas → Recibir enlaces de la extensión del navegador**.

## La lista de descargas

**Columnas**: Nombre, Tamaño, Progreso, Velocidad, Tiempo restante, Estado, Formato y fecha en que se añadió. **Pulsa el título** de una columna para ordenar por ella; pulsa otra vez para invertir el orden.

**Categorías** (a la izquierda): Todas, Sin terminar, Terminadas, Vídeo, Música, Documentos, Programas, Comprimidos, Imágenes y Otros, cada una con su contador.

**Doble clic** en una descarga:

- Terminada: **abre el archivo**.
- Sin terminar: abre su **ventana de progreso**.

**Botón derecho** (y menú **Descargas**): Ver progreso, Abrir archivo, Abrir carpeta contenedora, Copiar enlace, Reintentar, Cancelar y Quitar de la lista (tecla **Supr**). Puedes seleccionar varias con **Ctrl** o **Mayús**.

**Quitar de la lista** no borra los archivos ya descargados; sí borra lo que estuviera a medias.

La lista **se guarda al cerrar**: lo que estaba pendiente aparece como **Detenida** la próxima vez.

## Ventana de progreso

Haz doble clic en una descarga sin terminar (o botón derecho → **Ver progreso**). Verás:

- Tamaño, cuánto lleva, velocidad y tiempo restante.
- **Reanudable**: si la descarga puede seguir por donde iba si se corta.
- **Los trozos que baja cada conexión**: una barra con el archivo entero, donde cada trozo se va rellenando, y una tabla con el detalle de cada uno.

Cerrar esta ventana **no** detiene la descarga. Para pararla, usa **Cancelar descarga**.

## Cola, conexiones y velocidad

En la barra de herramientas:

- **A la vez**: cuántas descargas se bajan al mismo tiempo (las demás esperan **En cola**).
- **Conexiones**: cuántas conexiones usa cada archivo (de 1 a 16). Más conexiones suele ir más rápido, pero algunos servidores no lo permiten; el programa se adapta solo. Muchas webs de descargas solo aceptan **unas pocas conexiones a la vez desde tu PC**: en cuanto el servidor rechaza una, el programa aprende cuántas acepta y **reparte ese cupo entre todas las descargas de ese servidor** (las conexiones que sobran esperan su turno en vez de insistir). Por eso, con esas webs, bajar varios archivos a la vez no va más rápido que de uno en uno: el límite es del servidor.
- **Pausar cola**: detiene todo lo que está en marcha (sin perder lo bajado) y no arranca nada más hasta que lo vuelvas a pulsar.
- **Limitar velocidad**: frena todas las descargas juntas, para seguir navegando o en videollamadas mientras descargas. La velocidad se elige en **Opciones → Descargas**.

## Reanudar y reintentos

- **Cancelar** una descarga **no** pierde lo bajado: con **Reintentar**, sigue por donde iba. Lo mismo si se corta internet o si cierras el programa a mitad.
- Antes de seguir, el programa comprueba que el archivo del servidor no ha cambiado. Si cambió, empieza de cero (nunca mezcla dos versiones).
- **Reintentos automáticos**: si una descarga falla por un corte o un error del servidor, se vuelve a intentar sola tras una cuenta atrás ("Reintento 1/3 en 25 s"). Los errores que no se arreglan solos (enlace inexistente, vídeo privado…) no se reintentan. Se ajusta en **Opciones → Descargas**.

## Programador

**Descargas → Programador…** sirve para descargar a una hora (por ejemplo, de noche):

- **Empezar a las** una hora, los **días** que marques.
- **Detener a las** otra hora (opcional).
- Al empezar, puede **reintentar también** las descargas detenidas o con error.
- **Al terminar**: no hacer nada, cerrar el programa, **suspender**, **hibernar** o **apagar** el equipo.

También puedes elegir qué hacer **al terminar las descargas actuales, solo esta vez**, sin programar nada.

Antes de apagar o suspender aparece una **cuenta atrás de 60 segundos** con un botón **Cancelar** (Enter también cancela).

El programa tiene que estar abierto a esa hora (puede estar en la bandeja). No despierta al equipo si está suspendido.

## Bandeja del sistema y avisos

El Descargador pone un icono en la **bandeja** (junto al reloj de Windows):

- **Cerrar la ventana la esconde**; las descargas siguen. Un clic en el icono la vuelve a abrir.
- Para **salir de verdad**: **Salir** en el menú del icono, o **Archivo → Salir**.
- Al pasar el ratón por el icono ves cuántas descargas hay en marcha y a qué velocidad.
- Cuando una descarga **termina o falla** y no estás mirando la ventana, aparece un aviso de Windows.

Todo esto se puede desactivar en **Opciones → Apariencia**.

## Apariencia: modo oscuro

En **Opciones → Apariencia → Tema**:

- **Automático**: sigue a Windows (si cambias Windows a oscuro con el programa abierto, cambia en el momento).
- **Claro** u **Oscuro**: fijos.

## Actualizaciones

- **yt-dlp** (el motor de los vídeos) se actualiza solo: el programa busca una versión nueva **al abrirse y cada 6 horas**. Cuando la descarga, aparece **"⟳ Reiniciar para usar yt-dlp X"** abajo en la barra de estado (y un aviso): púlsalo y el programa se cierra y se vuelve a abrir ya con la versión nueva. Mantenerlo al día es importante: **cuando YouTube cambia algo, los vídeos dejan de detectarse hasta que yt-dlp publica un arreglo** (suele tardar uno o dos días), y con esto lo tendrás en cuanto salga. **Deno** y **FFmpeg** se ponen al día con cada versión nueva del propio programa.
- **El propio programa**: si hay una versión nueva, aparece **"⬆ Versión X disponible"** abajo en la barra de estado. Al pulsarlo ves las novedades y el botón **Actualizar ahora**: el programa descarga la versión nueva (el instalador si lo instalaste, el `.zip` si es portable), comprueba que llega bien, se cierra, se actualiza y se vuelve a abrir. Si lo instalaste, verás la **ventana de progreso del instalador**: espera a que termine (no abras el programa mientras tanto; si lo haces, te dirá que se está instalando). Al abrirse dice **"Actualizado a la versión X"**; si algo falló, te avisa con el motivo y dónde está el registro.
- **Ayuda → Buscar actualizaciones ahora…** comprueba en el momento el programa **y yt-dlp**.
- **Ayuda → Buscar actualizaciones al iniciar** activa o desactiva la comprobación automática al abrir.

## Atajos de teclado

| Atajo | Qué hace |
|---|---|
| **F1** | Abre esta ayuda |
| **Enter** (en el campo del enlace) | Descargar / Analizar |
| **Supr** (en la lista) | Quitar las descargas seleccionadas |
| **Ctrl+A** (en la lista) | Seleccionar todas |
| **Ctrl+C** (en el capturador) | Copiar los enlaces seleccionados |
| **Alt+A**, **Alt+D**, **Alt+H**, **Alt+Y** | Abrir los menús Archivo, Descargas, Herramientas y Ayuda |

## Problemas frecuentes

**"Sign in to confirm you're not a bot" (YouTube)**: YouTube desconfía de algunas descargas. Activa **Opciones → Vídeos → Usar la sesión de** con el navegador donde tengas YouTube abierto (mejor Firefox).

**Error 403 o "Video unavailable"**: el vídeo puede ser privado, tener restricción de edad o estar bloqueado en tu país. Prueba con la sesión del navegador. Si es un error general de YouTube, suele arreglarse con una versión nueva de yt-dlp, que el programa instala solo al abrirlo.

**Windows dice "Windows protegió su PC" al abrir el programa**: es porque el programa no está firmado digitalmente. Pulsa **Más información → Ejecutar de todas formas**.

**El antivirus avisa**: es habitual con programas hechos con PyInstaller que no están firmados. Puedes comprobar que tu copia es la oficial descargándola solo desde la página de *Releases* del proyecto en GitHub.

**Una descarga se queda en "Error"**: pasa el ratón por encima de la palabra **Error** para ver el motivo, y prueba **Reintentar**.

**El archivo de un enlace no aparece en el capturador**: algunas páginas crean sus enlaces con JavaScript y no se ven en su código; y los enlaces sin extensión (`descargar.php?id=7`) no se listan. Pega ese enlace directamente en la pestaña Descargas.

## Dónde guarda sus datos

| Qué | Dónde |
|---|---|
| Lo descargado | La carpeta elegida (por defecto `Descargas\Descargador`) |
| Preferencias | Registro de Windows: `HKEY_CURRENT_USER\Software\Descargador` |
| Lista de descargas | `%LOCALAPPDATA%\Descargador\descargas.json` |
| Versiones nuevas de yt-dlp | `%LOCALAPPDATA%\Descargador\yt-dlp\` |
| Registro de avisos y errores | `%LOCALAPPDATA%\Descargador\registro.txt` |
| El programa instalado | `%LOCALAPPDATA%\Programs\Descargador` (o `Archivos de programa\Descargador` si se instaló para todos) |

Para abrir `%LOCALAPPDATA%`, pégalo en la barra de direcciones del Explorador de archivos.
