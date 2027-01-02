; Per-user installer for the Windows desktop build.
;
;   iscc /DProductVersion=3.1.0 /DOutDir=C:\path\to\dist /DSourceDir=C:\path\to\dist packaging\windows-installer.iss
;
; PrivilegesRequired=lowest is the whole point: the app writes to per-user
; folders, so it never needs an administrator, and it never installs anything
; into Program Files where the data would become read-only.
;
; SourceDir is where the built binaries are, and it is passed rather than
; assumed: a relative path is resolved against the compiler's working
; directory, and every path a user builds in can contain spaces.

#ifndef ProductVersion
  #error ProductVersion is required: pass /DProductVersion=<version>
#endif
#ifndef OutDir
  #define OutDir "..\dist"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist"
#endif

#define AppName "Proxy Workbench"
#define AppPublisher "Proxy Workbench contributors"
; The same address as PROJECT_URL in proxy_workbench/base/branding.py. A test compares them.
#define AppUrl "https://github.com/DavidVoitenko/proxy-workbench"
#define AppExeName "proxy-workbench-gui.exe"
#define AppCliExeName "proxy-workbench-cli.exe"

[Setup]
AppId={{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}
AppName={#AppName}
AppVersion={#ProductVersion}
AppVerName={#AppName} {#ProductVersion}
AppPublisher={#AppPublisher}
; Shown by Windows in the list of installed programs.
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
; Bind the exact GUI (already signed before ISCC) to this signed setup version.
VersionInfoProductName={#AppName}
#ifdef ProductNumericVersion
VersionInfoVersion={#ProductNumericVersion}
#endif
VersionInfoProductTextVersion={#ProductVersion}
VersionInfoDescription=Proxy Workbench GUI SHA256 {#GetSHA256OfFile(AddBackslash(SourceDir) + AppExeName)}
RestartApplications=no
; The desktop host must stop its listeners and return the proxy itself.
CloseApplications=no
DefaultDirName={localappdata}\Programs\Proxy Workbench
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir="{#OutDir}"
#ifdef NativeArm64
#include "windows-arm64.iss"
#else
OutputBaseFilename=proxy-workbench-{#ProductVersion}-windows-x64-setup
; The payload is x64 even on Windows 11 Arm64 (x64 emulation).
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Made by packaging/icon/build.py. Paths are relative to this script.
SetupIconFile=icon\workbench.ico
WizardSmallImageFile=icon\wizard-small.bmp
; Per-user install: no elevation prompt, no machine-wide writes.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=
#ifdef CiFilesOnly
; A second, temporary CI build exercises the same [Files] installation
; without modifying the runner's registry, shortcuts or running apps.
Uninstallable=no
CreateUninstallRegKey=no
UsePreviousAppDir=no
#else
UninstallDisplayIcon={app}\{#AppExeName}
; The "addtopath" task edits the user's Path. Without this, Explorer is never
; told about the change and a new console does not find the command until the
; user signs out and back in.
ChangesEnvironment=yes
#endif

; The language of Windows, for every start anew: nobody is asked, and a silent update stays silent. Without this a copy that
; an older setup has installed would go on in English for ever.
ShowLanguageDialog=no
UsePreviousLanguage=no

; packaging/windows_languages.py writes the list for a release. A check of the files alone needs English only.
#ifndef LanguagesFile
  #define LanguagesFile AddBackslash(SourcePath) + "windows-english.iss"
#endif
#include LanguagesFile

#ifndef CiFilesOnly
[Tasks]
Name: "addtopath"; Description: "{cm:AddPath}"; GroupDescription: "{cm:PathGroup}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
#endif

[Files]
; The note about where data goes ships with the installed program as well as
; in the portable zip: it is the only place a user is told that a per-user
; folder is used and that portable mode has to be asked for.
Source: "{#SourceDir}\proxy-workbench-gui.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\proxy-workbench-cli.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\portable-README.txt"; DestDir: "{app}"; Flags: ignoreversion
; The network component, Mihomo: the unchanged archive of its authors, its
; licence and the address of its source (packaging/pack_core.py). It lies openly
; beside the programs, so an antivirus that dislikes it takes only this file.
Source: "{#SourceDir}\core\mihomo-*"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]
; The component of an older version has another name and would stay for ever.
#ifdef CiFilesOnly
Type: files; Name: "{app}\mihomo-*"
#else
Type: files; Name: "{app}\mihomo-windows-amd64-v*.zip"
Type: files; Name: "{app}\mihomo-windows-arm64-v*.zip"
#endif

#ifndef CiFilesOnly
[Icons]
; These names are the same in every language: guides name them, and an update would leave the ones of another language behind.
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
; Windows has no menu bar item and the GUI executable has no console, so this
; is the way to stop the running application without the Task Manager.
Name: "{group}\Quit {#AppName}"; Filename: "{app}\{#AppExeName}"; Parameters: "--quit"
; The command line shortcuts open a console that stays open and show the CLI's
; help in it.  They must not point at the GUI executable: it is a windowed
; program, so "--help" there prints to nowhere and the shortcut does nothing
; visible.  Starting the console CLI directly would close its window as soon as
; the help has been printed, hence cmd /k.
Name: "{group}\{#AppName} command line"; Filename: "{cmd}"; Parameters: "/k """"{app}\{#AppCliExeName}"" --help"""; WorkingDir: "{%USERPROFILE}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon
Name: "{autodesktop}\{#AppName} command line"; Filename: "{cmd}"; Parameters: "/k """"{app}\{#AppCliExeName}"" --help"""; WorkingDir: "{%USERPROFILE}"; Tasks: desktopicon

[Registry]
; Only remove a Path entry that Setup actually added, including after an update.
Root: HKCU; Subkey: "Software\Proxy Workbench"; ValueType: string; ValueName: "AddedPath"; \
  ValueData: "{app}"; Check: NeedsAddPath(ExpandConstant('{app}')); Tasks: addtopath; Flags: uninsdeletevalue uninsdeletekeyifempty
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; \
  ValueData: "{olddata};{app}"; Check: NeedsAddPath(ExpandConstant('{app}')); Tasks: addtopath; Flags: preservestringtype

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent; Check: OrdinaryInstall
; Off unless the person ticks it. The browser opens as the person, never from a silent install or an update.
Filename: "{#AppUrl}"; Description: "{cm:OpenProject}"; Flags: shellexec nowait postinstall skipifsilent unchecked; Check: OrdinaryInstall

[UninstallRun]
; A running application holds its executable open and it could not be removed.
; "--quit" waits until the instance has let go, and does nothing if none runs.
; "--uninstall" keeps it from installing a new version on its way out.
Filename: "{app}\{#AppExeName}"; Parameters: "--quit --uninstall"; Flags: runhidden waituntilterminated; RunOnceId: "QuitProxyWorkbench"
; After a power cut the system proxy still points at the closed port, and an
; encrypted DNS or the start with Windows would stay for ever. Once the program
; is gone, nothing else gives the settings back. Each step is checked again, and
; without anything to give back it changes nothing and creates no folder. PutBack
; below has usually done it already and has told about a failure.
Filename: "{app}\{#AppCliExeName}"; Parameters: "unblock undo --yes"; Flags: runhidden waituntilterminated; RunOnceId: "RestoreSystemProxy"

[UninstallDelete]
; The old program beside the new one, when the app was not started again after an update.
Type: filesandordirs; Name: "{app}\.{#AppExeName}.update"

[Code]
// The Desktop watcher owns the only restart prompt for a verified handoff.
function OrdinaryInstall: Boolean;
begin
  Result := ExpandConstant('{param:PWBUPDATE|0}') <> '1';
end;

// A one-file launcher can still hold the image after Desktop releases its profile.
function ImageBusy(Name: string): Boolean;
var
  Probe: TFileStream;
begin
  Result := False;
  if not FileExists(Name) then exit;
  try
    Probe := TFileStream.Create(Name, fmOpenReadWrite or fmShareDenyNone);
    Probe.Free;
  except
    Result := True;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Gui, Helper: string;
  Code, Attempt: Integer;
begin
  Result := '';
  if ImageBusy(ExpandConstant('{app}\{#AppCliExeName}')) then begin
    Result := CustomMessage('WaitCommand');
    exit;
  end;
  Gui := ExpandConstant('{app}\{#AppExeName}');
  if not ImageBusy(Gui) then exit;
  Result := CustomMessage('QuitFirst');
  if not OrdinaryInstall then exit;
  if WizardSilent then begin
    if ExpandConstant('{param:PWBQUIT|0}') <> '1' then exit;
  end else
    if MsgBox(CustomMessage('CloseToUpdate'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then exit;
  // Use the installer payload. Never execute a file found in the chosen folder.
  Helper := ExpandConstant('{tmp}\{#AppCliExeName}');
  if not FileExists(Helper) then ExtractTemporaryFile('{#AppCliExeName}');
  if not Exec(Helper, '--quit --for-setup "' + Gui + '"', ExpandConstant('{tmp}'), SW_HIDE,
              ewWaitUntilTerminated, Code) or (Code <> 0) then exit;
  for Attempt := 1 to 300 do begin
    if not ImageBusy(Gui) then begin
      Result := '';
      exit;
    end;
    Sleep(100);
  end;
end;

function NeedsAddPath(Param: string): boolean;
var
  OrigPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + Uppercase(Param) + ';', ';' + Uppercase(OrigPath) + ';') = 0;
end;

// [Registry] can only delete the whole Path, so the uninstaller takes out its own
// entry. Every other character stays, including the empty entries of other programs.
// RegWriteStringValue preserves an existing REG_EXPAND_SZ and leaves REG_SZ literal.
procedure RemoveFromPath(Param: string);
var
  Rest, Entry, Kept: string;
  Last: Integer;
  Found: Boolean;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Rest) then
    exit;
  Kept := '';
  Found := False;
  repeat
    Last := Pos(';', Rest);
    Entry := Copy(Rest, 1, Last - 1);
    if Last = 0 then
      Entry := Rest;
    if Uppercase(Entry) = Uppercase(Param) then
      Found := True
    else
      Kept := Kept + ';' + Entry;
    Rest := Copy(Rest, Last + 1, Length(Rest));
  until Last = 0;
  if not Found then
    exit;
  Delete(Kept, 1, 1);
  if Kept = '' then
    RegDeleteValue(HKEY_CURRENT_USER, 'Environment', 'Path')
  else
    RegWriteStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Kept);
end;

// Run one of our own programs without a window and wait. Anything but 0 is a failure.
function RunOwn(Name, Parameters: string): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{app}\') + Name, Parameters, '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

// Refuse to remove the program while its privileged helper service cannot be removed.
function InitializeUninstall(): Boolean;
begin
  Result := True;
  if not RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\ProxyWorkbenchHelper')
     and not DirExists(ExpandConstant('{commonpf}\proxy-workbench-helper')) then
    exit;
  if not UninstallSilent then
    if MsgBox(CustomMessage('HelperRemove'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
    begin
      Result := False;
      exit;
    end;
  RunOwn('{#AppExeName}', '--quit --uninstall');
  if not RunOwn('{#AppCliExeName}', 'unblock undo --only helper --yes') then
  begin
    if not UninstallSilent then
      MsgBox(CustomMessage('HelperKept') + #13#10 + #13#10 +
             'sc.exe delete ProxyWorkbenchHelper' + #13#10 +
             'Remove-Item -Recurse -Force "$env:ProgramFiles\proxy-workbench-helper"',
             mbError, MB_OK);
    Result := False;
  end;
end;

// The same steps as the page "Remove everything from this computer". The data goes
// only after a yes, "No" is the default, and a silent removal keeps it without a question.
procedure PutBack;
var
  Parameters: string;
begin
  Parameters := 'unblock undo --yes';
  if not UninstallSilent then
    if MsgBox(CustomMessage('DeleteData') + #13#10 + #13#10 + CustomMessage('DeleteHint'),
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      Parameters := 'unblock undo --everything --yes';
  RunOwn('{#AppExeName}', '--quit --uninstall');
  if not RunOwn('{#AppCliExeName}', Parameters) then
    if not UninstallSilent then
      MsgBox(FmtMessage(CustomMessage('NotBack'), ['%LOCALAPPDATA%\proxy-workbench']) + #13#10 + #13#10 +
             'ProxyWorkbenchHelper: sc.exe delete ProxyWorkbenchHelper', mbInformation, MB_OK);
end;

// The line that gives the proxy back at the next sign-in after a power cut. PutBack takes it out with the record of the
// session. If the settings belong to another program by now, the record stays, but this program is gone and cannot run it.
procedure ForgetReturn;
var
  Line: string;
begin
  if RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\RunOnce',
                         'ProxyWorkbenchReturnProxy', Line)
     and (Pos(AnsiUppercase(ExpandConstant('{app}\')), AnsiUppercase(Line)) > 0) then
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\RunOnce', 'ProxyWorkbenchReturnProxy');
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Added: string;
begin
  if CurUninstallStep <> usUninstall then exit;
  PutBack;
  ForgetReturn;
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Proxy Workbench', 'AddedPath', Added)
     or (CompareText(Added, ExpandConstant('{app}')) <> 0) then exit;
  if CurUninstallStep = usUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
#endif
