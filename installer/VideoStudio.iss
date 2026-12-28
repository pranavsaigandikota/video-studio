; Makes Video-Studio-Setup.exe: iscc /DAppVersion=1.0.0 installer\VideoStudio.iss
; It holds only Video Studio itself, about 1 MB. ComfyUI, the models and the rest come from their makers when "Set up Video Studio.bat"
; runs, because they are 160 GB and some may not be passed on.
#ifndef AppVersion
#define AppVersion "0.0.0"
#endif

[Setup]
AppId={{B5B4B0E9-7C1D-4C7E-9D0B-56E1F2A7C0D4}
AppName=Video Studio
AppPublisher=Video Studio contributors
AppPublisherURL=https://github.com/pranavsaigandikota/video-studio
AppVersion={#AppVersion}
DefaultDirName={%USERPROFILE}\VideoStudio
DisableDirPage=no
DisableProgramGroupPage=yes
DefaultGroupName=Video Studio
OutputDir=..\dist
OutputBaseFilename=Video-Studio-Setup
UninstallDisplayName=Video Studio
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
; uv keeps its Python behind a folder link, and everything started from here would inherit the block on those
#if Ver >= 0x06070000
RedirectionGuard=no
#endif

[Messages]
SelectDirDesc=Where should Video Studio, its models and your films go?
SelectDirLabel3=Everything goes into this one folder. Choose a disk with at least 150 GB free (220 GB with every option), best a fast SSD.

[Files]
Source: "..\*"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\studio\*"; DestDir: "{app}\studio"; Excludes: "__pycache__,sounds"; Flags: ignoreversion recursesubdirs
Source: "..\tests\*"; DestDir: "{app}\tests"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs
Source: "..\docs\*"; DestDir: "{app}\docs"; Flags: ignoreversion recursesubdirs

[Tasks]
Name: "desktopicon"; Description: "Put a Video Studio icon on the desktop"

[Icons]
Name: "{group}\Video Studio"; Filename: "{app}\Start Video Studio.bat"; WorkingDir: "{app}"
Name: "{group}\Stop Video Studio"; Filename: "{app}\Stop Video Studio.bat"; WorkingDir: "{app}"
Name: "{group}\Set up or repair Video Studio"; Filename: "{app}\Set up Video Studio.bat"; WorkingDir: "{app}"
Name: "{group}\How to use Video Studio"; Filename: "{app}\HOW TO USE.md"
Name: "{autodesktop}\Video Studio"; Filename: "{app}\Start Video Studio.bat"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Set up Video Studio.bat"; WorkingDir: "{app}"; Description: "Get ComfyUI, the voices and the models now (about 130 GB, can be stopped and continued)"; Flags: postinstall shellexec skipifsilent

[Code]
var
  RemoveModels: Boolean;

{ Films, uploads and scripts are never removed. A silent uninstall keeps the downloads too. }
function InitializeUninstall(): Boolean;
begin
  Result := True;
  if UninstallSilent then Exit;
  RemoveModels := MsgBox('Also delete ComfyUI and the downloaded models?' + #13#10 + 'Your films stay either way. Close Video Studio first.',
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
