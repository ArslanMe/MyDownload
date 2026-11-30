<#
Construye Descargador.exe (con FFmpeg y Deno incluidos) y lo comprime en un .zip.

Uso, desde la carpeta del proyecto y con el entorno virtual activado:

    .\empaquetar\construir.ps1

Resultado:
    dist\Descargador\Descargador.exe      el programa (ábrelo con doble clic)
    dist\Descargador-windows.zip          lo mismo, comprimido para repartirlo

La primera vez descarga FFmpeg y Deno (unos 150 MB); se guardan en
empaquetar\dependencias\descargas y no se vuelven a bajar.
Para forzar versiones nuevas de FFmpeg/Deno, borra esa carpeta.
#>
param(
    # Enlace que la autoprueba descarga de verdad para comprobar el .exe.
    [string]$UrlPrueba = "https://www.7-zip.org/a/7z2301-x64.exe"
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

# Descarga un .zip (si no está ya en la caché), lo descomprime y copia los .exe pedidos a bin\.
function Preparar-Programa([string]$nombre, [string]$url, [string[]]$ejecutables) {
    $zip = Join-Path $cache "$nombre.zip"
    if (-not (Test-Path $zip)) {
        Write-Host "Descargando $nombre..."
        Invoke-WebRequest $url -OutFile $zip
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

Write-Host "`n== 1/5 Dependencias de Python ==" -ForegroundColor Cyan
Ejecutar python @("-m", "pip", "install", "--upgrade", "pyinstaller", "-r", "requirements.txt")

Write-Host "`n== 2/5 FFmpeg y Deno ==" -ForegroundColor Cyan
# FFmpeg: la compilación que publica el propio proyecto yt-dlp (con arreglos para yt-dlp).
Preparar-Programa "ffmpeg" `
    "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip" `
    @("ffmpeg.exe", "ffprobe.exe")
Preparar-Programa "deno" `
    "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip" `
    @("deno.exe")

Write-Host "`n== 3/5 Ruedas (.whl) de yt-dlp ==" -ForegroundColor Cyan
# Exactamente las versiones instaladas en este entorno, para que coincidan con lo que
# PyInstaller ha analizado. El actualizador las sustituirá por otras más nuevas.
Remove-Item (Join-Path $ruedas "*") -Force -ErrorAction SilentlyContinue
$v = python -c "import importlib.metadata as m; print(m.version('yt-dlp'))"
$ve = python -c "import importlib.metadata as m; print(m.version('yt-dlp-ejs'))"
Ejecutar python @("-m", "pip", "download", "--no-deps", "--only-binary=:all:",
                  "-d", $ruedas, "yt-dlp==$v", "yt-dlp-ejs==$ve")

Write-Host "`n== 4/5 PyInstaller ==" -ForegroundColor Cyan
Ejecutar python @("-m", "PyInstaller", "--noconfirm", "--clean", "empaquetar\descargador.spec")

Write-Host "`n== 5/5 Autoprueba y .zip ==" -ForegroundColor Cyan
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

$tamano = "{0:N0} MB" -f ((Get-Item $zip).Length / 1MB)
Write-Host "`nListo: $exe" -ForegroundColor Green
Write-Host "Zip para repartir: $zip ($tamano)" -ForegroundColor Green
