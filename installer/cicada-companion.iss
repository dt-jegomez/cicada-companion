; Inno Setup 6 script: builds Cicada-Companion-Setup.exe (a few MB). Compile with installer\build.ps1.
; It copies the companion's code; installer\install-deps.ps1 then downloads Python, PyTorch, llama.cpp and the models.
; Per-user install (no administrator), so the .venv, the models and .env are writable by the program.

#define AppName "Cicada Companion"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{6F0E3B1A-5C2D-4E8B-9A47-C1C1DA0C0A11}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Cicada Companion
DefaultDirName={localappdata}\Programs\CicadaCompanion
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Cicada-Companion-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
; A reinstall over a running companion would fail to replace files in .venv. The tray holds this mutex
; (companion/tray.py MUTEX_NAME), so Setup and the uninstaller ask the user to quit it first.
CloseApplications=no
AppMutex=CicadaCompanionTray
; Inno Setup 6.5+ turns on Windows' RedirectionGuard by default, and the processes Setup starts inherit it: they can
; no longer follow junctions made by a normal user. uv keeps each Python as a junction
; (%APPDATA%\uv\python\cpython-3.11-windows-x86_64-none), so install-deps.ps1 failed with "untrusted mount point
; (os error 448)". The guard protects elevated installers from path-redirection attacks; Setup and install-deps.ps1
; run as the user (PrivilegesRequired=lowest), so there is no elevated process of ours to redirect. The only elevated
; step, the optional VB-Cable driver, is a separate process Windows starts after a UAC prompt, from a download
; checked against a pinned SHA-256.
RedirectionGuard=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "voice"; Description: "Instalar mi voz clonada (PyTorch y Chatterbox: unos 4 GB más)"; GroupDescription: "Componentes:"
Name: "vbcable"; Description: "Instalar VB-Audio Virtual Cable si falta (pide permiso de administrador y reiniciar Windows)"; GroupDescription: "Componentes:"; Flags: unchecked
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"
Name: "startup"; Description: "Iniciar el companion al entrar en Windows"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "..\companion\*"; DestDir: "{app}\companion"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs
Source: "..\scripts\install.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\start.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "..\scripts\smoke-test.ps1"; DestDir: "{app}\scripts"; Flags: ignoreversion
Source: "install-deps.ps1"; DestDir: "{app}\installer"; Flags: ignoreversion
Source: "..\requirements.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements-cuda.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\requirements-voice.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\.env.example"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
; What belongs to the user is never overwritten by an update.
Source: "..\glossary.example.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\voices\README.md"; DestDir: "{app}\voices"; Flags: ignoreversion

[Icons]
; pythonw.exe: no console. The tray (companion/tray.py) runs the server hidden and writes its log to logs\companion.log.
Name: "{group}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m companion.tray"; WorkingDir: "{app}"; IconFilename: "{app}\companion\panel\static\icon.ico"; Comment: "Arranca el companion junto al reloj; el panel está en http://127.0.0.1:8765/"
Name: "{group}\{#AppName} (consola)"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\start.ps1"" -Console"; WorkingDir: "{app}"; IconFilename: "{app}\companion\panel\static\icon.ico"; Comment: "Arranca el companion en una ventana con el registro a la vista, para diagnosticar"
Name: "{group}\Carpeta de voces"; Filename: "{app}\voices"
Name: "{group}\Reparar o reinstalar componentes"; Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\installer\install-deps.ps1"""; WorkingDir: "{app}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m companion.tray"; WorkingDir: "{app}"; IconFilename: "{app}\companion\panel\static\icon.ico"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m companion.tray"; WorkingDir: "{app}"; IconFilename: "{app}\companion\panel\static\icon.ico"; Tasks: startup

[Run]
; Checked by default. Skipped when the dependencies failed: the error box in [Code] already told the user what to do.
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m companion.tray"; WorkingDir: "{app}"; Description: "Iniciar {#AppName} ahora"; Flags: postinstall nowait skipifsilent; Check: DepsOk

[UninstallDelete]
; Created after the install, so Inno does not know them. Your voices, glossary.txt and .env stay.
Type: filesandordirs; Name: "{app}\.venv"
Type: filesandordirs; Name: "{app}\tools"
Type: filesandordirs; Name: "{app}\llama"
Type: filesandordirs; Name: "{app}\models-llm"
Type: filesandordirs; Name: "{app}\models"
Type: files; Name: "{app}\install.log"
Type: filesandordirs; Name: "{app}\logs"

[Code]
var
  DepsSucceeded: Boolean;

function DepsOk: Boolean;
begin
  Result := DepsSucceeded and FileExists(ExpandConstant('{app}\.venv\Scripts\pythonw.exe'));
end;

function DepsFlags: string;
begin
  Result := '';
  if not WizardIsTaskSelected('voice') then Result := Result + ' -NoVoice';
  if WizardIsTaskSelected('vbcable') then Result := Result + ' -VBCable';
end;

{ A visible console: the download of several GB shows its progress there. }
procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
  App: string;
begin
  if CurStep <> ssPostInstall then Exit;
  App := ExpandConstant('{app}');
  WizardForm.StatusLabel.Caption := 'Descargando Python, PyTorch, llama.cpp y los modelos (varios GB)...';
  DepsSucceeded := Exec('powershell.exe',
              '-NoProfile -ExecutionPolicy Bypass -File "' + App + '\installer\install-deps.ps1" -AppDir "' + App + '"' + DepsFlags,
              App, SW_SHOW, ewWaitUntilTerminated, ResultCode) and (ResultCode = 0);
  if not DepsSucceeded then
    MsgBox('Los archivos se copiaron, pero una descarga o un modelo falló.' + #13#10 +
           'Mira el detalle en ' + App + '\install.log' + #13#10 +
           'y ejecuta "Reparar o reinstalar componentes" desde el menú Inicio cuando lo hayas resuelto.',
           mbError, MB_OK);
end;
