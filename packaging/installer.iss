; Inno Setup script: builds dist/HandsFree-Setup-<version>.exe
; Per-user install (no admin prompt), Start menu entry, optional autostart.
#define AppVersion "1.0.0"

[Setup]
AppId={{8C6B1E7A-4F3D-4B7E-9A51-6A1F2D9C0E11}
AppName=HandsFree
AppVersion={#AppVersion}
AppVerName=HandsFree {#AppVersion}
AppPublisher=Ayushman Kumar
AppPublisherURL=https://github.com/ayushmankumar7/HandsFree
AppSupportURL=https://github.com/ayushmankumar7/HandsFree/issues
DefaultDirName={localappdata}\Programs\HandsFree
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=HandsFree-Setup-{#AppVersion}
SetupIconFile=..\docs\assets\handsfree.ico
UninstallDisplayIcon={app}\HandsFree.exe
UninstallDisplayName=HandsFree
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=force

[Tasks]
Name: "autostart"; Description: "Start HandsFree when I sign in to Windows"; GroupDescription: "Options:"
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "..\dist\HandsFree\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\HandsFree"; Filename: "{app}\HandsFree.exe"
Name: "{userdesktop}\HandsFree"; Filename: "{app}\HandsFree.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "HandsFree"; \
  ValueData: """{app}\HandsFree.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\HandsFree.exe"; Description: "Launch HandsFree now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/f /im HandsFree.exe"; Flags: runhidden; RunOnceId: "KillHandsFree"

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\HandsFree\cuda"

[Messages]
FinishedLabel=HandsFree is installed and running in your system tray.%n%nClick into any text box and press Ctrl + Shift + Space to start talking.
