; Inno Setup recipe: ISCC installer\logite.iss (after PyInstaller has filled dist\logite)
#define Version Trim(FileRead(FileOpen("..\VERSION")))

[Setup]
#ifdef Preview
; a quick build without the program, to look at the wizard
AppId=logite-preview
#else
AppId={{6B0B8B5E-6E0C-4E0B-9C55-0F2D6C7F5A11}
#endif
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
#ifdef Preview
OutputBaseFilename=preview-setup
#else
OutputBaseFilename=logite-{#Version}-setup
#endif
SetupIconFile=..\logite.ico
UninstallDisplayIcon={app}\logite.exe
; looks: dark like the app, with our own pictures and buttons (see the code below)
WizardStyle=modern dark hidebevels
WizardSizePercent=150,150
WizardBackColor=#1d1b24
WizardImageFile=art\side-welcome.png
WizardImageBackColor=#cdbdff
WizardSmallImageFile=art\small.png
WizardSmallImageBackColor=#1d1b24
DisableWelcomePage=no
DisableReadyPage=yes
ShowLanguageDialog=auto
Compression=lzma2/max
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Messages]
pt.WelcomeLabel1=Seu mouse e teclado, do seu jeito
pt.WelcomeLabel2=O logite muda os botões do mouse e do teclado, abre um anel de atalhos e leva os dois de um computador pro outro.%n%nTestado só com o MX Master 3S e o MX Keys, por Bluetooth, no Windows 11.%n%nFeche o Logi Options+ antes de usar: os dois controlam os mesmos botões.
pt.WizardSelectDir=Onde instalar
pt.SelectDirLabel3=O logite vai pra esta pasta. A sugerida serve pra quase todo mundo.
pt.ClickNext=
pt.WizardSelectTasks=Como você quer usar
pt.SelectTasksLabel2=Abrir com o Windows dá pra mudar depois, no ícone perto do relógio.
pt.WizardInstalling=Instalando
pt.InstallingLabel=Leva menos de um minuto.
pt.FinishedHeadingLabel=Tudo pronto
pt.FinishedLabel=O logite foi instalado. Ao fechar a janela, ele continua no ícone perto do relógio.
pt.FinishedLabelNoIcons=O logite foi instalado. Ao fechar a janela, ele continua no ícone perto do relógio.
pt.ClickFinish=
en.WelcomeLabel1=Your mouse and keyboard, your way
en.WelcomeLabel2=logite changes the buttons of your mouse and keyboard, opens a ring of shortcuts and takes both from one computer to another.%n%nTested only with the MX Master 3S and the MX Keys, over Bluetooth, on Windows 11.%n%nClose Logi Options+ before using it: both control the same buttons.
en.WizardSelectDir=Where to install
en.WizardSelectTasks=How you want to use it
en.SelectTasksLabel2=You can change starting with Windows later, from the tray icon.
en.SelectDirLabel3=logite goes into this folder. The suggested one suits almost everyone.
en.ClickNext=
en.FinishedHeadingLabel=All set
en.FinishedLabel=logite is installed. After you close its window it keeps working from the tray.
en.FinishedLabelNoIcons=logite is installed. After you close its window it keeps working from the tray.
en.ClickFinish=

[CustomMessages]
pt.Startup=Abrir junto com o Windows, no ícone perto do relógio
en.Startup=Start with Windows, in the tray

[Tasks]
Name: "startup"; Description: "{cm:Startup}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; files of the previous version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "art\*.png"; Flags: dontcopy
#ifdef Preview
Source: "art\side-welcome.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion; BeforeInstall: Linger
#else
Source: "..\dist\logite\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
#endif

#ifdef Preview
[Run]
Filename: "{cmd}"; Parameters: "/c exit"; Description: "{cm:LaunchProgram,logite}"; Flags: nowait postinstall skipifsilent runhidden
#else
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
#endif

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

const
  Back = $241B1D;       // #1d1b24, as BGR
  Paper = $FAF3F5;
  Soft = $C2AEB3;
  Track = $33282A;
  Violet = $FF8BA5;
  Away = -3000;         // the standard buttons keep working out of sight, for Enter and Esc

var
  SidePanel: TPanel;
  Side: TBitmapImage;
  NextPic, BackPic, CancelPic, BrowsePic: TBitmapButton;
  Rail, Fill: TPanel;
  Switches: array of TBitmapButton;
  Lists: array of TNewCheckListBox;
  TasksReady, RunReady: Boolean;
  Shown: String;

function DwmSetWindowAttribute(Wnd: HWND; Attribute: Integer; var Value: Integer; Size: Integer): Integer;
  external 'DwmSetWindowAttribute@dwmapi.dll stdcall delayload';

function RedrawWindow(Wnd: HWND; Rect, Region: LongInt; Flags: UINT): BOOL;
  external 'RedrawWindow@user32.dll stdcall';

function Picture(Name: String): String;
begin
  Result := ExpandConstant('{tmp}\') + Name + '.png';
  if not FileExists(Result) then
    ExtractTemporaryFile(Name + '.png');
end;

procedure GoNext(Sender: TObject);
begin
  WizardForm.NextButton.OnClick(WizardForm.NextButton);
end;

procedure GoBack(Sender: TObject);
begin
  WizardForm.BackButton.OnClick(WizardForm.BackButton);
end;

procedure GoCancel(Sender: TObject);
begin
  WizardForm.CancelButton.OnClick(WizardForm.CancelButton);
end;

procedure GoBrowse(Sender: TObject);
begin
  WizardForm.DirBrowseButton.OnClick(WizardForm.DirBrowseButton);
end;

function Pill(Kind, Text: String; Slot: Integer; Click: TNotifyEvent): TBitmapButton;
begin
  Result := TBitmapButton.Create(WizardForm);
  Result.Parent := WizardForm;
  Result.Width := ScaleX(124);
  Result.Height := ScaleY(38);
  Result.Left := WizardForm.ClientWidth - ScaleX(24) - Slot * ScaleX(134) - Result.Width;
  Result.Top := WizardForm.ClientHeight - ScaleY(24) - Result.Height;
  Result.Anchors := [akRight, akBottom];
  Result.BackColor := Back;
  Result.Stretch := True;
  Result.Caption := Text;
  Result.Cursor := crHand;
  Result.PngImage.LoadFromFile(Picture(Kind + '-' + ActiveLanguage));
  Result.OnClick := Click;
end;

procedure Plain(Text: TNewStaticText; Size: Integer; Color: TColor; Bold: Boolean);
begin
  Text.StyleElements := [];
  Text.Color := Back;
  Text.Font.Name := 'Segoe UI';
  Text.Font.Size := Size;
  Text.Font.Color := Color;
  if Bold then
    Text.Font.Style := [fsBold]
  else
    Text.Font.Style := [];
end;

function Strip(Parent: TWinControl; Color: TColor): TPanel;
begin
  Result := TPanel.Create(WizardForm);
  Result.Parent := Parent;
  Result.BevelOuter := bvNone;
  Result.ParentBackground := False;
  Result.StyleElements := [];
  Result.Color := Color;
end;

procedure PaintSwitch(I: Integer);
begin
  if Lists[I].Checked[Switches[I].Tag] then
    Switches[I].PngImage.LoadFromFile(Picture('switch-on'))
  else
    Switches[I].PngImage.LoadFromFile(Picture('switch-off'));
end;

procedure Flip(Sender: TObject);
var
  I: Integer;
begin
  for I := 0 to GetArrayLength(Switches) - 1 do
    if Switches[I] = Sender then
    begin
      Lists[I].Checked[Switches[I].Tag] := not Lists[I].Checked[Switches[I].Tag];
      PaintSwitch(I);
    end;
end;

// Shows the entries of a standard check list as rows with the app's switch. The list itself
// stays hidden and keeps the answers, so /TASKS and earlier choices work as usual.
procedure Rows(List: TNewCheckListBox; X, Y: Integer);
var
  I, N: Integer;
  Text: TNewStaticText;
  Caption: String;
begin
  for I := 0 to List.Items.Count - 1 do
  begin
    N := GetArrayLength(Switches);
    SetArrayLength(Switches, N + 1);
    SetArrayLength(Lists, N + 1);
    Lists[N] := List;
    Switches[N] := TBitmapButton.Create(WizardForm);
    Switches[N].Parent := List.Parent;
    Switches[N].SetBounds(X, Y + I * ScaleY(48), ScaleX(54), ScaleY(32));
    Switches[N].Stretch := True;
    Switches[N].BackColor := Back;
    Switches[N].Tag := I;
    Caption := List.ItemCaption[I];
    StringChangeEx(Caption, '&', '', True);
    Switches[N].Caption := Caption;
    Switches[N].Cursor := crHand;
    Switches[N].OnClick := @Flip;
    PaintSwitch(N);
    Text := TNewStaticText.Create(WizardForm);
    Text.Parent := List.Parent;
    Text.Caption := Caption;
    Plain(Text, 11, Paper, False);
    Text.Left := X + ScaleX(68);
    Text.Top := Y + I * ScaleY(48) + (ScaleY(32) - Text.Height) div 2;
  end;
  List.Visible := False;
end;

procedure InitializeWizard;
var
  Bar: Integer;
  X: Integer;
begin
  // title bar in the color of the window
  Bar := Back;
  if GetWindowsVersion >= $0A0055F0 then
    DwmSetWindowAttribute(WizardForm.Handle, 35, Bar, 4);

  // a panel is a real window: hiding it makes Windows repaint what was below
  SidePanel := Strip(WizardForm, Back);
  SidePanel.SetBounds(0, 0, WizardForm.ClientHeight * 290 div 530, WizardForm.ClientHeight);
  SidePanel.BringToFront;
  Side := TBitmapImage.Create(WizardForm);
  Side.Parent := SidePanel;
  Side.SetBounds(0, 0, SidePanel.Width, SidePanel.Height);
  Side.Stretch := True;

  X := Side.Width + ScaleX(28);
  WizardForm.WizardBitmapImage.Visible := False;
  WizardForm.WizardBitmapImage2.Visible := False;
  Plain(WizardForm.WelcomeLabel1, 20, Paper, True);
  WizardForm.WelcomeLabel1.SetBounds(X, ScaleY(64), WizardForm.ClientWidth - X - ScaleX(28), ScaleY(84));
  Plain(WizardForm.WelcomeLabel2, 11, Soft, False);
  WizardForm.WelcomeLabel2.SetBounds(X, ScaleY(160), WizardForm.ClientWidth - X - ScaleX(28), ScaleY(260));
  Plain(WizardForm.FinishedHeadingLabel, 20, Paper, True);
  WizardForm.FinishedHeadingLabel.SetBounds(X, ScaleY(64), WizardForm.ClientWidth - X - ScaleX(28), ScaleY(44));
  Plain(WizardForm.FinishedLabel, 11, Soft, False);
  WizardForm.FinishedLabel.Left := X;
  WizardForm.FinishedLabel.Top := ScaleY(116);
  WizardForm.FinishedLabel.Width := WizardForm.ClientWidth - X - ScaleX(28);

  Plain(WizardForm.PageNameLabel, 17, Paper, True);
  WizardForm.PageDescriptionLabel.Visible := False;
  WizardForm.PageNameLabel.Left := ScaleX(28);
  WizardForm.PageNameLabel.Top := ScaleY(20);
  WizardForm.PageNameLabel.Height := ScaleY(36);

  // everything on the inner pages lines up with the title
  WizardForm.InnerNotebook.Left := ScaleX(28);
  WizardForm.InnerNotebook.Width := WizardForm.ClientWidth - ScaleX(56);
  X := 0;
  WizardForm.SelectDirBitmapImage.Visible := False;
  WizardForm.SelectDirBrowseLabel.Visible := False;
  Plain(WizardForm.SelectDirLabel, 11, Soft, False);
  WizardForm.SelectDirLabel.SetBounds(X, 0, WizardForm.InnerNotebook.Width - X, ScaleY(28));
  WizardForm.DirEdit.Font.Size := 11;
  WizardForm.DirEdit.SetBounds(X, ScaleY(44), WizardForm.InnerNotebook.Width - X - ScaleX(142), WizardForm.DirEdit.Height);
  BrowsePic := Pill('browse', SetupMessage(msgButtonBrowse), 0, @GoBrowse);
  BrowsePic.Parent := WizardForm.SelectDirPage;
  BrowsePic.Anchors := [akTop, akRight];
  BrowsePic.Left := WizardForm.InnerNotebook.Width - BrowsePic.Width;
  BrowsePic.Top := WizardForm.DirEdit.Top + (WizardForm.DirEdit.Height - BrowsePic.Height) div 2;
  WizardForm.DirBrowseButton.Left := Away;
  Plain(WizardForm.DiskSpaceLabel, 9, Soft, False);
  WizardForm.DiskSpaceLabel.Left := X;
  WizardForm.DiskSpaceLabel.Top := WizardForm.DirEdit.Top + WizardForm.DirEdit.Height + ScaleY(18);
  Plain(WizardForm.SelectTasksLabel, 11, Soft, False);
  WizardForm.SelectTasksLabel.SetBounds(X, 0, WizardForm.InnerNotebook.Width - X, ScaleY(28));
  Plain(WizardForm.StatusLabel, 11, Soft, False);
  WizardForm.StatusLabel.SetBounds(X, 0, WizardForm.InnerNotebook.Width - X, ScaleY(28));
  WizardForm.FilenameLabel.Visible := False;

  // our progress bar, over the standard one
  WizardForm.ProgressGauge.Visible := False;
  Rail := Strip(WizardForm.InstallingPage, Track);
  Rail.SetBounds(X, ScaleY(48), WizardForm.InnerNotebook.Width - X, ScaleY(10));
  Fill := Strip(Rail, Violet);
  Fill.SetBounds(0, 0, 0, Rail.Height);

  BackPic := Pill('back', SetupMessage(msgButtonBack), 2, @GoBack);
  NextPic := Pill('next', SetupMessage(msgButtonNext), 1, @GoNext);
  CancelPic := Pill('cancel', SetupMessage(msgButtonCancel), 0, @GoCancel);
  Shown := 'next';
end;

procedure CurInstallProgressChanged(CurProgress, MaxProgress: Integer);
begin
  if MaxProgress > 0 then
    Fill.Width := Trunc(1.0 * Rail.Width * CurProgress / MaxProgress);
end;

procedure CurPageChanged(CurPageID: Integer);
var
  Kind: String;
begin
  SidePanel.Visible := (CurPageID = wpWelcome) or (CurPageID = wpFinished);
  if CurPageID = wpWelcome then
    Side.PngImage.LoadFromFile(Picture('side-welcome'))
  else if CurPageID = wpFinished then
    Side.PngImage.LoadFromFile(Picture('side-finished'));

  // the lists are filled by now, with the earlier choices already marked
  if (CurPageID = wpSelectTasks) and not TasksReady then
  begin
    TasksReady := True;
    Rows(WizardForm.TasksList, 0, ScaleY(48));
  end;
  if (CurPageID = wpFinished) and WizardForm.RunList.Visible and not RunReady then
  begin
    RunReady := True;
    Rows(WizardForm.RunList, WizardForm.FinishedLabel.Left, ScaleY(196));
  end;

  if CurPageID = wpFinished then
    Kind := 'finish'
  else if (CurPageID = wpSelectTasks) or (WizardForm.NextButton.Caption = SetupMessage(msgButtonInstall)) then
    Kind := 'install'
  else
    Kind := 'next';
  if Kind <> Shown then
  begin
    NextPic.PngImage.LoadFromFile(Picture(Kind + '-' + ActiveLanguage));
    if Kind = 'install' then
      NextPic.Caption := SetupMessage(msgButtonInstall)
    else
      NextPic.Caption := WizardForm.NextButton.Caption;
    Shown := Kind;
  end;
  NextPic.Visible := WizardForm.NextButton.Visible;
  BackPic.Visible := WizardForm.BackButton.Visible;
  CancelPic.Visible := WizardForm.CancelButton.Visible;
  if CurPageID = wpFinished then
    NextPic.Left := CancelPic.Left
  else
    NextPic.Left := CancelPic.Left - ScaleX(134);
  WizardForm.NextButton.Left := Away;
  WizardForm.BackButton.Left := Away;
  WizardForm.CancelButton.Left := Away;
  RedrawWindow(WizardForm.Handle, 0, 0, $0001 or $0004 or $0080);     // invalidate, erase, all children
end;

#ifdef Preview
procedure Linger;     // time to see the progress page
var
  I: Integer;
begin
  for I := 1 to 30 do
  begin
    Sleep(100);
    WizardForm.Refresh;
  end;
end;
#endif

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
