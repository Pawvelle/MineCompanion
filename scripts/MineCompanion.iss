; Inno Setup 7.1.1. Windows on Arm emulates the x64 wizard only.
#define ClientDir "{app}\versions\" + PayloadVersion
#define ClientExe ClientDir + "\MineCompanion.exe"

[Setup]
AppId=com.minecompanion.desktop
AppName=MineCompanion
AppVersion={#ReleaseVersion}
AppVerName=MineCompanion {#ReleaseTag}
AppPublisher=MineCompanion
AppPublisherURL=https://github.com/Pawvelle/MineCompanion
DefaultDirName={localappdata}\Programs\MineCompanion
DefaultGroupName=MineCompanion
AllowNoIcons=yes
UsePreviousAppDir=yes
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed={#HostArchitecture}
ArchitecturesInstallIn64BitMode={#HostArchitecture}
MinVersion=10.0.22000
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
SetupIconFile={#ProductIcon}
UninstallDisplayIcon={#ClientExe}
VersionInfoVersion={#ReleaseVersion}.0
VersionInfoProductName=MineCompanion
OutputBaseFilename={#PackageName}
CloseApplications=yes
RestartApplications=no
#ifdef SignBuild
SignTool=MineCompanionStore
SignedUninstaller=yes
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "chinese"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[CustomMessages]
english.Cleanup=Also delete this user's launcher settings, base memory file, inference log and smoke test report?%n%nModels, per-world memories, backups, system credentials and Minecraft files will be kept.
chinese.Cleanup=同时删除此用户的启动器设置、基础记忆文件、推理日志和启动测试报告吗？%n%n将保留模型、各世界的记忆、备份、系统凭据及 Minecraft 文件。
english.Kept=Some files could not be removed. They remain in your MineCompanion data folder.
chinese.Kept=有些文件无法删除，仍保存在 MineCompanion 数据目录中。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
; Keep the previous release intact if extraction is cancelled. Inno tracks all
; versions for uninstall. Never delete the user's installation tree recursively.
Source: "{#PayloadRoot}\*"; DestDir: "{#ClientDir}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MineCompanion"; Filename: "{#ClientExe}"; WorkingDir: "{#ClientDir}"; AppUserModelID: "com.minecompanion.desktop"
Name: "{userdesktop}\MineCompanion"; Filename: "{#ClientExe}"; WorkingDir: "{#ClientDir}"; Tasks: desktopicon; AppUserModelID: "com.minecompanion.desktop"

[Run]
Filename: "{#ClientExe}"; Description: "{cm:LaunchProgram,MineCompanion}"; Flags: postinstall nowait skipifsilent

[Code]
function IsOrdinaryPath(const Path: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if FindFirst(Path, Entry) then begin
    { Refuse symbolic links and directory junctions. }
    Result := (Entry.Attributes and $400) = 0;
    FindClose(Entry);
  end;
end;

function ClearFile(const BaseDir, SubDir, FileName: String): Boolean;
var
  Folder, Target: String;
begin
  Folder := ExpandConstant(BaseDir + '\MineCompanion');
  Target := Folder + SubDir + '\' + FileName;
  Result := True;
  if FileExists(Target) then
    Result := IsOrdinaryPath(Folder) and IsOrdinaryPath(Folder + SubDir)
      and IsOrdinaryPath(Target) and DeleteFile(Target);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Success: Boolean;
begin
  if (CurUninstallStep <> usPostUninstall) or UninstallSilent then Exit;
  if MsgBox(CustomMessage('Cleanup'), mbConfirmation,
      MB_YESNO or MB_DEFBUTTON2) <> IDYES then Exit;
  Success := ClearFile('{userappdata}', '', 'launcher-config.json');
  if not ClearFile('{localappdata}', '', 'memory.json') then Success := False;
  if not ClearFile('{localappdata}', '\Logs', 'llama.log') then Success := False;
  if not ClearFile('{localappdata}', '\Cache', 'smoke.json') then Success := False;
  if not Success then MsgBox(CustomMessage('Kept'), mbInformation, MB_OK);
end;
