; Inno Setup recipe: ISCC installer\logite.iss (after PyInstaller has filled dist\logite)
#define Version Trim(FileRead(FileOpen("..\VERSION")))

[Setup]
AppId={{6B0B8B5E-6E0C-4E0B-9C55-0F2D6C7F5A11}
AppName=logite
AppVersion={#Version}
AppPublisher=Pedroophss
AppPublisherURL=https://github.com/Pedroophss/logite
AppSupportURL=https://github.com/Pedroophss/logite/issues
DefaultDirName={autopf}\logite
DisableProgramGroupPage=yes
; for this user only: no administrator password
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=logite-{#Version}-setup
SetupIconFile=..\logite.ico
UninstallDisplayIcon={app}\logite.exe
DisableWelcomePage=no
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
pt.Startup=Abrir junto com o Windows, no ícone perto do relógio
en.Startup=Start with Windows, in the tray
pt.Devices=Testado só com o MX Master 3S e o MX Keys, por Bluetooth, no Windows 11. Feche o Logi Options+ antes de usar: os dois controlam os mesmos botões.
en.Devices=Tested only with the MX Master 3S and the MX Keys, over Bluetooth, on Windows 11. Close Logi Options+ before using it: both control the same buttons.

[Tasks]
Name: "startup"; Description: "{cm:Startup}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; files of the previous version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\logite\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\logite"; Filename: "{app}\logite.exe"; AppUserModelID: "logite"
Name: "{autodesktop}\logite"; Filename: "{app}\logite.exe"; AppUserModelID: "logite"; Tasks: desktopicon

[Registry]
; the same entry the tray menu turns on and off
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "logite"; ValueData: """{app}\logite.exe"" --hidden"; Tasks: startup

[Run]
Filename: "{app}\logite.exe"; Description: "{cm:LaunchProgram,logite}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; ends logite properly, so the devices get their buttons back
Filename: "{app}\logite.exe"; Parameters: "--quit"; RunOnceId: "quit"

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure InitializeWizard;
begin
  WizardForm.WelcomeLabel2.Caption := WizardForm.WelcomeLabel2.Caption + #13#10#13#10 + CustomMessage('Devices');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if FileExists(ExpandConstant('{app}\logite.exe')) then
    Exec(ExpandConstant('{app}\logite.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Entry: String;
begin
  // the tray menu may have added it; leave alone one that points to another copy of logite
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKEY_CURRENT_USER, RunKey, 'logite', Entry) then
      if Pos(Lowercase(ExpandConstant('{app}\logite.exe')), Lowercase(Entry)) > 0 then
        RegDeleteValue(HKEY_CURRENT_USER, RunKey, 'logite');
end;
