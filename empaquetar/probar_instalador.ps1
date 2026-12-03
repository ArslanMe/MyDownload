<#
Prueba el instalador de verdad (lo usa GitHub Actions después de construir.ps1):

  1. Instala en silencio, solo para el usuario, en una carpeta de pruebas.
  2. Comprueba que están el .exe y el desinstalador, que Windows lo apunta en
     "Aplicaciones instaladas" con la versión correcta, y pasa la autoprueba del .exe
     INSTALADO.
  3. Vuelve a instalar encima con /ACTUALIZAR, como hace la actualización automática, y
     comprueba que no ha activado "Iniciar con Windows" (se pidió solo en la primera).
  4. Actualiza COMO LO HACE EL PROGRAMA (actualizacion_programa.lanzar_instalador, con
     el instalador real y su ventana de progreso) y comprueba que deja el estado "ok".
  5. Desinstala en silencio y comprueba que no queda nada (ni el inicio con Windows).

Uso:  .\empaquetar\probar_instalador.ps1
#>
$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot
$instalador = Join-Path $raiz "dist\Descargador-instalador.exe"
$carpeta = Join-Path $env:TEMP "DescargadorPruebaInstalador"
$informe = Join-Path $raiz "dist\autoprueba-instalado.txt"
$version = python -c "import descargador; print(descargador.__version__)"
# La clave que Inno Setup crea en "Aplicaciones instaladas": el AppId + "_is1".
$clave = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{8C2F5E3A-4B7D-4E21-9A6F-3D1C0B7E5A92}_is1"
$run = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"

function Instalar([string[]]$extra) {
    $argumentos = @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER",
                    "/DIR=`"$carpeta`"", "/LOG=`"$(Join-Path $raiz 'dist\instalador.log')`"") + $extra
    $p = Start-Process $instalador -ArgumentList $argumentos -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "El instalador terminó con el código $($p.ExitCode)" }
}

function Comprobar([bool]$condicion, [string]$que) {
    if (-not $condicion) { throw "FALLO: $que" }
    Write-Host "  bien: $que"
}

Write-Host "== 1. Instalar (con «Iniciar con Windows») ==" -ForegroundColor Cyan
Remove-Item $carpeta -Recurse -Force -ErrorAction SilentlyContinue
Instalar @("/TASKS=`"inicio`"")
$exe = Join-Path $carpeta "Descargador.exe"
Comprobar (Test-Path $exe) "está Descargador.exe"
Comprobar (Test-Path (Join-Path $carpeta "unins000.exe")) "está el desinstalador"
Comprobar ((Get-ItemProperty $clave).DisplayVersion -eq $version) "Windows lo conoce, versión $version"
$inicio = (Get-ItemProperty $run -ErrorAction SilentlyContinue).Descargador
Comprobar ($inicio -eq "`"$exe`" --minimizado") "se inicia con Windows: $inicio"

Write-Host "== 2. Autoprueba del .exe instalado ==" -ForegroundColor Cyan
$p = Start-Process $exe -ArgumentList @("--autoprueba", "`"$informe`"") -Wait -PassThru
Get-Content $informe
Comprobar ($p.ExitCode -eq 0) "autoprueba del .exe instalado"

Write-Host "== 3. Actualizar encima (como la actualización automática) ==" -ForegroundColor Cyan
Remove-ItemProperty $run -Name Descargador     # como si lo hubieras desactivado en Opciones
Set-Content (Join-Path $carpeta "_internal\sobrante.txt") "de una versión vieja"
Instalar @("/ACTUALIZAR")
Comprobar (Test-Path $exe) "sigue Descargador.exe"
Comprobar (-not (Test-Path (Join-Path $carpeta "_internal\sobrante.txt"))) "se limpió lo de la versión vieja"
Comprobar ($null -eq (Get-ItemProperty $run -ErrorAction SilentlyContinue).Descargador) "respeta que quitaste el inicio con Windows"

Write-Host "== 4. Actualizar como lo hace el programa ==" -ForegroundColor Cyan
# El script borra el instalador al terminar bien: le damos una copia.
$copia = Join-Path $env:TEMP "Descargador-instalador-prueba.exe"
Copy-Item $instalador $copia -Force
$pruebaActualizar = @'
import subprocess, sys, time
from pathlib import Path
from descargador import actualizacion_programa as ap
programa = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3)"])  # "el programa que se cierra"
ap.lanzar_instalador(Path(sys.argv[1]), exe=None, proceso=programa.pid)
limite = time.time() + 600
while time.time() < limite:
    estado = ap.estado_actualizacion()
    if estado not in (None, "instalando"):
        print("ESTADO", estado)
        sys.exit(0 if estado == "ok" else 1)
    time.sleep(2)
print("ESTADO: tiempo agotado")
sys.exit(1)
'@
$archivoPrueba = Join-Path $env:TEMP "probar_actualizar.py"
Set-Content -LiteralPath $archivoPrueba -Value $pruebaActualizar -Encoding utf8
$env:PYTHONPATH = $raiz            # para que encuentre el paquete "descargador"
python $archivoPrueba $copia
$codigoActualizar = $LASTEXITCODE
Get-Content (Join-Path $env:LOCALAPPDATA "Descargador\actualizacion\instalar.log") -ErrorAction SilentlyContinue
Comprobar ($codigoActualizar -eq 0) "la actualización del programa termina con estado ok"
Comprobar ((Get-ItemProperty $clave).DisplayVersion -eq $version) "sigue instalada, versión $version"
Comprobar (-not (Test-Path $copia)) "el instalador usado se borró"

Write-Host "== 5. Desinstalar ==" -ForegroundColor Cyan
Set-ItemProperty $run -Name Descargador -Value "`"$exe`" --minimizado"   # activado desde Opciones
Start-Process (Join-Path $carpeta "unins000.exe") -ArgumentList @("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART") -Wait
# El desinstalador se copia a sí mismo a una carpeta temporal y sigue desde allí (no puede
# borrarse estando en marcha), así que el -Wait de arriba vuelve antes de que acabe.
$limite = (Get-Date).AddSeconds(120)
while (((Test-Path $exe) -or (Test-Path $clave)) -and (Get-Date) -lt $limite) {
    Start-Sleep -Seconds 1
}
Start-Sleep -Seconds 2   # lo último que hace: quitar el inicio con Windows
Comprobar (-not (Test-Path $exe)) "se borró el programa"
Comprobar (-not (Test-Path $clave)) "ya no sale en Aplicaciones instaladas"
Comprobar ($null -eq (Get-ItemProperty $run -ErrorAction SilentlyContinue).Descargador) "se quitó el inicio con Windows"

Write-Host "`nRESULTADO DEL INSTALADOR: TODO BIEN" -ForegroundColor Green
