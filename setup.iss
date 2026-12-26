; Makes dist\Bolo-Setup.exe with Inno Setup 6. Run build.cmd, which calls this with the version.
; It installs for the current user only, so Windows asks for no administrator.
[Setup]
AppId={{6F6B7C0E-5B1C-4C57-9F0B-B0105A12026D}
AppName=Bolo
AppVersion={#Version}
AppPublisher=GowipeNo1
AppPublisherURL=https://github.com/GowipeNo1/bolo
PrivilegesRequired=lowest
DefaultDirName={autopf}\Bolo
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
WizardStyle=modern
SetupIconFile=bolo.ico
UninstallDisplayIcon={app}\Bolo.exe
CloseApplications=no
Compression=lzma2/max
SolidCompression=yes
OutputDir=dist
OutputBaseFilename=Bolo-Setup

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Bolo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Bolo"; Filename: "{app}\Bolo.exe"

[Run]
Filename: "{app}\Bolo.exe"; Description: "Start Bolo"; Flags: nowait postinstall skipifsilent

[Code]
procedure QuitBolo;
var
  Code: Integer;
begin
  if FileExists(ExpandConstant('{app}\Bolo.exe')) then
    Exec(ExpandConstant('{app}\Bolo.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitBolo;
  Result := '';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  if Step = usUninstall then
    QuitBolo;
  if Step <> usPostUninstall then
    Exit;
  RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Bolo');
  Data := ExpandConstant('{userappdata}\Bolo');
  if DirExists(Data) and (SuppressibleMsgBox('Delete your Sarvam key, your names and the log from this computer too?',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES) then
  begin
    DeleteFile(Data + '\.env');
    DeleteFile(Data + '\names.txt');
    DeleteFile(Data + '\bolo.log');
    DeleteFile(Data + '\bolo.log.1');
    RemoveDir(Data);
  end;
end;
