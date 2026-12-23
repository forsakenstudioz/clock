; Inno Setup script for Desktop Clock
; Compile with Inno Setup 6 (free): https://jrsoftware.org/isinfo.php
; build.bat does this for you after building the app.

#define MyAppName "Desktop Clock"
#ifndef MyAppVersion
  #define MyAppVersion "1.3.0"
#endif
#define MyAppExe "DesktopClock.exe"

[Setup]
AppId={{67B7197D-AD65-4A29-8EBA-1FD8E2ED3E76}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppName}
; Installs for the current user, no admin needed. Default folder:
; C:\Users\<you>\AppData\Local\Programs\DesktopClock  (you can change it)
PrivilegesRequired=lowest
DefaultDirName={autopf}\DesktopClock
DisableDirPage=no
UsePreviousAppDir=yes
DisableProgramGroupPage=yes
OutputDir=installer
OutputBaseFilename=DesktopClockSetup
SetupIconFile=clock.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName={#MyAppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Lets setup/uninstall close the running clock first.
AppMutex=DesktopClockMutex
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start Desktop Clock when Windows starts"; GroupDescription: "Startup:"

[Files]
Source: "dist\DesktopClock\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
; Settings, alarms and error log live here (kept when you update).
Name: "{app}\data"; Permissions: users-modify

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autoprograms}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DesktopClock"; ValueData: """{app}\{#MyAppExe}"""; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Open Desktop Clock now"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { Remove "Start with Windows", even if it was turned on from the clock's menu }
    RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'DesktopClock');

    DataDir := ExpandConstant('{app}\data');
    if DirExists(DataDir) and (not UninstallSilent) then
      if MsgBox('Also delete your clock settings and alarms?' #13#10#13#10 +
                'Choose No to keep them for a future reinstall.',
                mbConfirmation, MB_YESNO) = IDYES then
        DelTree(DataDir, True, True, True);

    RemoveDir(ExpandConstant('{app}'));
  end;
end;
