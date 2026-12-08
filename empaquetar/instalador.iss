; Receta del instalador del Descargador para Inno Setup 6 (https://jrsoftware.org/isinfo.php).
;
; No se usa a mano: la usa construir.ps1 DESPUÉS de crear dist\Descargador con PyInstaller:
;     ISCC.exe /DVersion=0.3.8 empaquetar\instalador.iss
; Resultado: dist\Descargador-instalador.exe
;
; Un .iss es como un .ini: secciones [Así] con líneas "Clave=valor" o con parámetros
; separados por ";". Las líneas que empiezan por ";" son comentarios.
; Las rutas relativas (..\dist) son relativas a ESTE archivo (la carpeta empaquetar).

; La versión llega desde construir.ps1 (sale de descargador/__init__.py). Si se compila a
; mano sin indicarla, ponemos una de relleno.
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
; AppId identifica al programa en Windows: con el MISMO AppId, un instalador nuevo
; actualiza el que ya había (no instala otro al lado). NO cambiarlo nunca.
; (La llave doble "{{" es para escribir una "{" literal.)
AppId={{8C2F5E3A-4B7D-4E21-9A6F-3D1C0B7E5A92}
AppName=Descargador
AppVersion={#Version}
AppVerName=Descargador {#Version}
AppPublisher=Raudel Camacho
AppPublisherURL=https://github.com/ArslanMe/MyDownload
AppSupportURL=https://github.com/ArslanMe/MyDownload/issues
AppUpdatesURL=https://github.com/ArslanMe/MyDownload/releases
VersionInfoVersion={#Version}
; Elige solo el idioma del asistente según Windows; solo pregunta si no encaja ninguno.
ShowLanguageDialog=auto

; Permisos: por defecto instala SOLO PARA TI, sin pedir administrador (PrivilegesRequired=
; lowest), en %LOCALAPPDATA%\Programs\Descargador. Así el propio programa puede
; actualizarse sin ventanas de permisos. Si alguien prefiere instalarlo para todos los
; usuarios (en Archivos de programa), el asistente le deja elegir (dialog) y también
; desde la línea de órdenes (commandline: /ALLUSERS o /CURRENTUSER).
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
; {autopf} = Archivos de programa (para todos) o %LOCALAPPDATA%\Programs (solo para ti).
DefaultDirName={autopf}\Descargador
DisableProgramGroupPage=yes
; El inicio con Windows va en HKCU (tu usuario) también si se instala para todos:
; Inno avisaría al compilar de que eso es raro; aquí es lo que queremos.
UsedUserAreasWarning=no

LicenseFile=..\LICENSE
SetupIconFile=icono.ico
UninstallDisplayIcon={app}\Descargador.exe
UninstallDisplayName=Descargador
WizardStyle=modern
OutputDir=..\dist
OutputBaseFilename=Descargador-instalador
; LZMA2 "sólido": comprime todos los archivos juntos (el instalador ocupa bastante menos).
Compression=lzma2/max
SolidCompression=yes

; Solo Windows 10/11 de 64 bits (como el .exe).
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; El Descargador crea este "mutex" mientras está abierto (ui/instancia.py). Si lo
; encuentra, el instalador (y el desinstalador) te pide que lo cierres antes de seguir.
AppMutex=DescargadorEnMarcha
; Por eso no hace falta que Windows intente cerrarlo por su cuenta (Restart Manager):
; al estar en la bandeja, cerrar la ventana no lo cerraría de verdad.
CloseApplications=no

[Languages]
; El asistente sale en el idioma de Windows: español si Windows está en español; si no,
; en inglés (el primero de la lista es el que se usa cuando no encaja ninguno).
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
; Nuestros propios textos, en cada idioma ("en." para inglés, "es." para español).
en.TareaInicio=Start Descargador with Windows (hidden in the tray)
es.TareaInicio=Iniciar el Descargador con Windows (escondido en la bandeja)
en.GrupoOpciones=Options:
es.GrupoOpciones=Opciones:

[Tasks]
; Casillas que el asistente ofrece. "unchecked" = vienen desmarcadas.
Name: "escritorio"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "inicio"; Description: "{cm:TareaInicio}"; GroupDescription: "{cm:GrupoOpciones}"; Flags: unchecked

[InstallDelete]
; Antes de copiar la versión nueva, borramos la carpeta interna de la anterior: así no se
; quedan archivos viejos que la nueva ya no usa. (Lo del usuario está en otra carpeta.)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; Todo lo que PyInstaller dejó en dist\Descargador, con sus subcarpetas.
; ignoreversion: copiar siempre, sin comparar versiones de archivo.
Source: "..\dist\Descargador\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; {autoprograms} = el menú Inicio (el tuyo o el de todos, según cómo se instale).
Name: "{autoprograms}\Descargador"; Filename: "{app}\Descargador.exe"
; Check: NoEsActualizacion -> al actualizar no lo volvemos a crear si lo habías borrado.
Name: "{autodesktop}\Descargador"; Filename: "{app}\Descargador.exe"; Tasks: escritorio; Check: NoEsActualizacion

[Registry]
; "Iniciar con Windows": lo mismo que hace la casilla de Opciones (instalacion.py).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Descargador"; ValueData: """{app}\Descargador.exe"" --minimizado"; Tasks: inicio; Check: NoEsActualizacion

[Run]
; La casilla "Abrir el Descargador" de la última página. skipifsilent: en las
; actualizaciones automáticas (silenciosas) lo vuelve a abrir el propio programa.
Filename: "{app}\Descargador.exe"; Description: "{cm:LaunchProgram,Descargador}"; Flags: nowait postinstall skipifsilent

[Code]
{ Pascal, el lenguaje de los scripts de Inno Setup. Los comentarios van entre llaves. }

{ El actualizador del programa ejecuta el instalador con /ACTUALIZAR. Inno ignora los
  parámetros que no conoce, pero nosotros podemos leerlos con GetCmdTail. }
function NoEsActualizacion: Boolean;
begin
  Result := Pos('/ACTUALIZAR', Uppercase(GetCmdTail)) = 0;
end;

{ Al desinstalar: quitamos "Iniciar con Windows" y los enlaces "descargador://" (los
  registra el propio programa, para la extensión del navegador) si apuntan a ESTA
  instalación. Si apuntan a otra copia (un portable), los dejamos: son de esa copia. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Valor: String;
begin
  if CurUninstallStep = usPostUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Descargador', Valor) then
      if Pos(Lowercase(ExpandConstant('{app}\Descargador.exe')), Lowercase(Valor)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Descargador');
  if CurUninstallStep = usPostUninstall then
    if RegQueryStringValue(HKCU, 'Software\Classes\descargador\shell\open\command', '', Valor) then
      if Pos(Lowercase(ExpandConstant('{app}\Descargador.exe')), Lowercase(Valor)) > 0 then
        RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Classes\descargador');
end;
