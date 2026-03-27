#define MyAppName "Robo OB Manager"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Seu Nome/Empresa"
#define MyAppURL "https://gcsoftwares.com"
#define MyAppExeName "RoboOBManager.exe"

[Setup]
AppId={{8E3B9C3C-5C8E-4A2F-9E2C-FA4B3F0D2C2A}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={pf}\RoboOB
DefaultGroupName=Robo OB
DisableDirPage=no
DisableProgramGroupPage=no
OutputDir=dist
OutputBaseFilename=RoboOBInstaller
Compression=lzma
SolidCompression=yes
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
SetupLogging=yes

[Languages]
Name: "portuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "dist\RoboOBManager\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}";
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Executar {#MyAppName}"; Flags: nowait postinstall skipifsilent

