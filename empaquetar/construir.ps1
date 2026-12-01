<#
Construye Descargador.exe (con FFmpeg y Deno incluidos), lo comprime en un .zip (la
versión portable) y crea el instalador.

Uso, desde la carpeta del proyecto y con el entorno virtual activado:

    .\empaquetar\construir.ps1

Resultado:
    dist\Descargador\Descargador.exe      el programa (ábrelo con doble clic)
    dist\Descargador-windows.zip          versión PORTABLE: lo mismo, comprimido
    dist\Descargador-instalador.exe       el INSTALADOR (hecho con Inno Setup)
    dist\Descargador-extension.zip        la extensión del navegador (también va dentro
                                         del programa: Ayuda -> Extensión del navegador)

El instalador necesita Inno Setup 6. Si no lo tienes, instálalo una vez con:
    winget install JRSoftware.InnoSetup
Sin él se construyen el .exe y el .zip igualmente, y solo se avisa (salvo con
-ExigirInstalador, que lo usa GitHub para no publicar una versión sin instalador).

La primera vez descarga FFmpeg y Deno (unos 150 MB); se guardan en
empaquetar\dependencias\descargas y no se vuelven a bajar.
Para forzar versiones nuevas de FFmpeg/Deno, borra esa carpeta.
#>
param(
    # Enlace que la autoprueba descarga de verdad para comprobar el .exe.
    [string]$UrlPrueba = "https://www.7-zip.org/a/7z2301-x64.exe",
    # Fallar si no se encuentra Inno Setup (en vez de solo avisar).
    [switch]$ExigirInstalador
)

# Si cualquier comando falla, el script se detiene (en vez de seguir y dar un .exe roto).
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # la barra de Invoke-WebRequest lo hace MUY lento

# $PSScriptRoot es la carpeta de este script (empaquetar); su padre es la raíz del proyecto.
$raiz = Split-Path $PSScriptRoot
Set-Location $raiz

$deps = Join-Path $PSScriptRoot "dependencias"
$bin = Join-Path $deps "bin"
$ruedas = Join-Path $deps "yt-dlp"
$cache = Join-Path $deps "descargas"
New-Item -ItemType Directory -Force $bin, $ruedas, $cache | Out-Null

# Ejecuta un programa externo y se detiene si falla. (ErrorActionPreference solo vigila
# los comandos de PowerShell; para programas como python hay que mirar $LASTEXITCODE.)
function Ejecutar([string]$programa, [string[]]$argumentos) {
    & $programa @argumentos
    if ($LASTEXITCODE -ne 0) { throw "Falló: $programa $($argumentos -join ' ')" }
}

# Baja un archivo, con hasta 3 intentos: los servidores de descargas (también los de
# GitHub) fallan a veces un momento, y no queremos que eso estropee la construcción.
function Bajar([string]$url, [string]$destino) {
    for ($intento = 1; ; $intento++) {
        try {
            Invoke-WebRequest $url -OutFile $destino
            return
        } catch {
            Remove-Item $destino -ErrorAction SilentlyContinue
            if ($intento -ge 3) { throw }
            Write-Warning "Falló la descarga de $url (intento $intento): $($_.Exception.Message). Reintentando..."
            Start-Sleep -Seconds (5 * $intento)
        }
    }
}

# Descarga un .zip (si no está ya en la caché), lo descomprime y copia los .exe pedidos a bin\.
function Preparar-Programa([string]$nombre, [string]$url, [string[]]$ejecutables) {
    $zip = Join-Path $cache "$nombre.zip"
    if (-not (Test-Path $zip)) {
        Write-Host "Descargando $nombre..."
        Bajar $url $zip
    }
    $carpeta = Join-Path $cache $nombre
    Expand-Archive $zip -DestinationPath $carpeta -Force
    foreach ($exe in $ejecutables) {
        # Dentro del zip el .exe puede estar en una subcarpeta: lo buscamos.
        $ruta = Get-ChildItem $carpeta -Recurse -Filter $exe | Select-Object -First 1
        if (-not $ruta) { throw "No se encontró $exe dentro de $zip" }
        Copy-Item $ruta.FullName $bin -Force
    }
}

Write-Host "`n== 1/6 Dependencias de Python ==" -ForegroundColor Cyan
Ejecutar python @("-m", "pip", "install", "--upgrade", "pyinstaller", "-r", "requirements.txt")

Write-Host "`n== 2/6 FFmpeg, Deno y 7-Zip ==" -ForegroundColor Cyan
# FFmpeg: la compilación que publica el propio proyecto yt-dlp (con arreglos para yt-dlp).
Preparar-Programa "ffmpeg" `
    "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip" `
    @("ffmpeg.exe", "ffprobe.exe")
Preparar-Programa "deno" `
    "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip" `
    @("deno.exe")

# 7-Zip (para "descomprimir al terminar"): SIEMPRE la última versión, porque abre archivos
# bajados de internet y cada versión arregla fallos de seguridad. Lo publica su autor en
# GitHub (ip7z/7zip). El instalador de 7-Zip es a su vez un .7z: con el pequeño 7zr.exe
# sacamos de él solo 7z.exe y 7z.dll (el .dll trae los formatos: .zip, .rar, .tar...).
# ¿Cuál es la última? ".../releases/latest" redirige a ".../releases/tag/26.01": el número
# está al final de la dirección a la que llegamos. (Sin usar la API de GitHub, que limita
# las consultas anónimas y fallaría a veces en GitHub Actions.)
$respuesta = Invoke-WebRequest "https://github.com/ip7z/7zip/releases/latest" -UseBasicParsing
$final = $respuesta.BaseResponse.ResponseUri                       # Windows PowerShell 5
if (-not $final) { $final = $respuesta.BaseResponse.RequestMessage.RequestUri }   # PowerShell 7
$version7z = ($final.AbsoluteUri -split "/")[-1]                   # "26.01"
$descargas7z = "https://github.com/ip7z/7zip/releases/download/$version7z"
$instalador7z = Join-Path $cache "7z-$version7z-x64.exe"
$siete_r = Join-Path $cache "7zr-$version7z.exe"
if (-not ((Test-Path $instalador7z) -and (Test-Path $siete_r))) {
    Write-Host "Descargando 7-Zip $version7z..."
    Bajar "$descargas7z/7z$($version7z -replace '\.', '')-x64.exe" $instalador7z
    Bajar "$descargas7z/7zr.exe" $siete_r
}
Ejecutar $siete_r @("e", "-y", "-o$bin", $instalador7z, "7z.exe", "7z.dll")
Write-Host "7-Zip $version7z listo"

Write-Host "`n== 3/6 Ruedas (.whl) de yt-dlp ==" -ForegroundColor Cyan
# Exactamente las versiones instaladas en este entorno, para que coincidan con lo que
# PyInstaller ha analizado. El actualizador las sustituirá por otras más nuevas.
Remove-Item (Join-Path $ruedas "*") -Force -ErrorAction SilentlyContinue
$v = python -c "import importlib.metadata as m; print(m.version('yt-dlp'))"
$ve = python -c "import importlib.metadata as m; print(m.version('yt-dlp-ejs'))"
Ejecutar python @("-m", "pip", "download", "--no-deps", "--only-binary=:all:",
                  "-d", $ruedas, "yt-dlp==$v", "yt-dlp-ejs==$ve")

Write-Host "`n== 4/6 PyInstaller ==" -ForegroundColor Cyan
Ejecutar python @("-m", "PyInstaller", "--noconfirm", "--clean", "empaquetar\descargador.spec")

Write-Host "`n== 5/6 Autoprueba y .zip ==" -ForegroundColor Cyan
$exe = Join-Path $raiz "dist\Descargador\Descargador.exe"
$informe = Join-Path $raiz "dist\autoprueba.txt"
# Start-Process -Wait espera a que termine; un .exe de ventana no escribe en la consola,
# por eso la autoprueba deja su resultado en un archivo.
$proceso = Start-Process $exe -ArgumentList @("--autoprueba", "`"$informe`"", $UrlPrueba) `
    -Wait -PassThru
Get-Content $informe
if ($proceso.ExitCode -ne 0) { throw "La autoprueba del .exe ha fallado (ver arriba)" }

$zip = Join-Path $raiz "dist\Descargador-windows.zip"
Compress-Archive -Path (Join-Path $raiz "dist\Descargador") -DestinationPath $zip -Force
# La extensión, comprimida aparte (con sus archivos en la raíz del .zip: así lo piden las
# tiendas de extensiones de Chrome, Edge y Firefox).
Compress-Archive -Path (Join-Path $raiz "extension\*") -DestinationPath (Join-Path $raiz "dist\Descargador-extension.zip") -Force

Write-Host "`n== 6/6 Instalador (Inno Setup) ==" -ForegroundColor Cyan
# ISCC.exe es el compilador de Inno Setup "de consola". Lo buscamos en el PATH y donde lo
# dejan sus instaladores (para todos los usuarios o, con winget, solo para el tuyo).
$iscc = @(
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
    (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
$instalador = Join-Path $raiz "dist\Descargador-instalador.exe"
Remove-Item $instalador -ErrorAction SilentlyContinue   # que no quede uno de antes
if ($iscc) {
    # La versión del instalador es la del programa (descargador/__init__.py).
    $version = python -c "import descargador; print(descargador.__version__)"
    Ejecutar $iscc @("/Q", "/DVersion=$version", (Join-Path $PSScriptRoot "instalador.iss"))
} elseif ($ExigirInstalador) {
    throw "No se encontró Inno Setup 6 (ISCC.exe)"
} else {
    Write-Warning "No se encontró Inno Setup 6: no se crea el instalador. Instálalo con «winget install JRSoftware.InnoSetup»."
}

$tamano = "{0:N0} MB" -f ((Get-Item $zip).Length / 1MB)
Write-Host "`nListo: $exe" -ForegroundColor Green
Write-Host "Portable: $zip ($tamano)" -ForegroundColor Green
if (Test-Path $instalador) {
    $tamano = "{0:N0} MB" -f ((Get-Item $instalador).Length / 1MB)
    Write-Host "Instalador: $instalador ($tamano)" -ForegroundColor Green
}
