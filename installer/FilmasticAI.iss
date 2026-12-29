; Makes FilmasticAI-Setup.exe: iscc /DAppVersion=1.0.0 installer\FilmasticAI.iss
; It holds only FilmasticAI itself, about 1 MB. ComfyUI, the models and the rest come from their makers when "Set up FilmasticAI.bat"
; runs, because they are 160 GB and some may not be passed on.
#ifndef AppVersion
#define AppVersion "0.0.0"
#endif

[Setup]
; Never change the AppId: Windows and the setup know earlier installs by it, also those from when the app was called Video Studio
AppId={{B5B4B0E9-7C1D-4C7E-9D0B-56E1F2A7C0D4}
AppName=FilmasticAI
AppPublisher=FilmasticAI contributors
AppPublisherURL=https://github.com/pranavsaigandikota/FilmasticAI
AppVersion={#AppVersion}
DefaultDirName={code:FirstFolder}
DisableDirPage=no
DisableProgramGroupPage=yes
DefaultGroupName=FilmasticAI
; An update would otherwise stay in the old Start menu folder, "Video Studio"
UsePreviousGroup=no
OutputDir=..\dist
OutputBaseFilename=FilmasticAI-Setup
UninstallDisplayName=FilmasticAI
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
; uv keeps its Python behind a folder link, and everything started from here would inherit the block on those
#if Ver >= 0x06070000
RedirectionGuard=no
#endif

[Messages]
SelectDirDesc=Where should FilmasticAI, its models and your films go?
SelectDirLabel3=Everything goes into this one folder. Choose a disk with at least 150 GB free (220 GB with every option), best a fast SSD.

; What an update from Video Studio would leave twice. Only these files by name, never a folder with anything in it.
[InstallDelete]
Type: files; Name: "{app}\Set up Video Studio.bat"
Type: files; Name: "{app}\Start Video Studio.bat"
Type: files; Name: "{app}\Stop Video Studio.bat"
Type: files; Name: "{autodesktop}\Video Studio.lnk"
Type: files; Name: "{autoprograms}\Video Studio\Video Studio.lnk"
Type: files; Name: "{autoprograms}\Video Studio\Stop Video Studio.lnk"
Type: files; Name: "{autoprograms}\Video Studio\Set up or repair Video Studio.lnk"
Type: files; Name: "{autoprograms}\Video Studio\How to use Video Studio.lnk"
Type: dirifempty; Name: "{autoprograms}\Video Studio"

[Files]
Source: "..\*"; DestDir: "{app}"; Excludes: "pyproject.toml"; Flags: ignoreversion
Source: "..\studio\*"; DestDir: "{app}\studio"; Excludes: "__pycache__,sounds"; Flags: ignoreversion recursesubdirs
Source: "..\tests\*"; DestDir: "{app}\tests"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs

[Tasks]
Name: "desktopicon"; Description: "Put a FilmasticAI icon on the desktop"

[Icons]
Name: "{group}\FilmasticAI"; Filename: "{app}\Start FilmasticAI.bat"; WorkingDir: "{app}"
Name: "{group}\Stop FilmasticAI"; Filename: "{app}\Stop FilmasticAI.bat"; WorkingDir: "{app}"
Name: "{group}\Set up or repair FilmasticAI"; Filename: "{app}\Set up FilmasticAI.bat"; WorkingDir: "{app}"
Name: "{group}\How to use FilmasticAI"; Filename: "{app}\HOW TO USE.md"
Name: "{autodesktop}\FilmasticAI"; Filename: "{app}\Start FilmasticAI.bat"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Set up FilmasticAI.bat"; WorkingDir: "{app}"; Description: "Get ComfyUI, the voices and the models now (about 130 GB, can be stopped and continued)"; Flags: postinstall shellexec skipifsilent

[Code]
var
  RemoveModels: Boolean;

{ An update always stays in its folder. This is for a first install: a folder from Video Studio, for example from the ZIP or left by an
  uninstall, may still hold 130 GB of models, so that one is suggested. }
function FirstFolder(Param: String): String;
var
  Old: String;
begin
  Result := ExpandConstant('{%USERPROFILE}\FilmasticAI');
  Old := ExpandConstant('{%USERPROFILE}\VideoStudio');
  if not DirExists(Result) and (FileExists(Old + '\studio\server.py') or DirExists(Old + '\models')) then
    Result := Old;
end;

{ Films, uploads and scripts are never removed. A silent uninstall keeps the downloads too. }
function InitializeUninstall(): Boolean;
begin
  Result := True;
  if UninstallSilent then Exit;
  RemoveModels := MsgBox('Also delete ComfyUI and the downloaded models?' + #13#10 + 'Your films stay either way. Close FilmasticAI first.',
    mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and RemoveModels then
  begin
    DelTree(ExpandConstant('{app}\app'), True, True, True);
    DelTree(ExpandConstant('{app}\models'), True, True, True);
    DelTree(ExpandConstant('{app}\tools'), True, True, True);
    DelTree(ExpandConstant('{app}\downloads'), True, True, True);
  end;
end;
