; Script Inno Setup : installateur Windows de Grabpool.
; Construit par packaging/windows/build_windows.ps1 (ISCC.exe).
; Installation personnalisée : langue de l'interface, dossier, raccourcis.

#define MyAppName "Grabpool"
#define MyAppVersion "0.1"
#define MyAppPublisher "David HARPUTOGLU (aidé par IA)"
#define MyAppURL "https://github.com/davidharputoglu/grabpool"
#define MyAppExeName "Grabpool.exe"

[Setup]
AppId={{8E2F4B7A-5C1D-4F0E-9A3B-6D7C8E9F0A1B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\Grabpool
DefaultGroupName=Grabpool
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist\windows
OutputBaseFilename=Grabpool-{#MyAppVersion}-installer
SetupIconFile=..\..\assets\logo\logo.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "portuguese"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\windows\Grabpool.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Grabpool"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Désinstaller Grabpool"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Grabpool"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,Grabpool}"; Flags: nowait postinstall skipifsilent

[Code]
function LangueChoisie(): String;
begin
  Result := 'fr';
  if ActiveLanguage = 'english' then Result := 'en'
  else if ActiveLanguage = 'spanish' then Result := 'es'
  else if ActiveLanguage = 'italian' then Result := 'it'
  else if ActiveLanguage = 'portuguese' then Result := 'pt'
  else if ActiveLanguage = 'arabic' then Result := 'ar'
  else if ActiveLanguage = 'turkish' then Result := 'tr';
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Dossier, Fichier, Contenu: String;
begin
  if CurStep = ssPostInstall then
  begin
    Dossier := ExpandConstant('{userprofile}\.grabpool');
    ForceDirectories(Dossier);
    Fichier := Dossier + '\config.json';
    if not FileExists(Fichier) then
    begin
      Contenu := '{' + #13#10 + '  "language": "' + LangueChoisie() + '"' + #13#10 + '}' + #13#10;
      SaveStringToFile(Fichier, Contenu, False);
    end;
  end;
end;
