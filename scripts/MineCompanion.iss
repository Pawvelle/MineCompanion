; Inno Setup 7.1.1. Windows on Arm emulates the x64 wizard only.
#define ClientDir "{app}\versions\" + PayloadVersion
#define ClientExe ClientDir + "\MineCompanion.exe"

[Setup]
AppId=com.minecompanion.desktop
AppName=MineCompanion
AppVersion={#ReleaseVersion}
AppVerName=MineCompanion {#ReleaseTag}
LicenseFile={#PayloadRoot}\_internal\licenses\python.txt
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
english.Runtime=Microsoft Visual C++ is required. Download the verified installer directly from Microsoft?%n%nReview the Microsoft terms in its window. Windows may request administrator approval for this system component.
chinese.Runtime=需要 Microsoft Visual C++ 运行库。要从微软官网下载并校验安装程序吗？%n%n请在微软安装窗口中查看许可条款。安装此系统组件时，Windows 可能要求管理员授权。
english.RuntimeDownload=Downloading Microsoft Visual C++
chinese.RuntimeDownload=正在下载 Microsoft Visual C++ 运行库
english.RuntimeMissing=The required Microsoft Visual C++ runtime is missing or out of date. Run setup interactively to install it.
chinese.RuntimeMissing=缺少兼容的 Microsoft Visual C++ 运行库。请重新打开安装向导，按提示完成安装。
english.RuntimeFailed=Could not download or verify the Microsoft installer. Check your connection, then retry.
chinese.RuntimeFailed=无法下载或验证微软安装程序。请检查网络后重试。
english.RuntimeRestart=Restart Windows to finish installing Microsoft Visual C++, then open MineCompanion setup again.
chinese.RuntimeRestart=请重启 Windows 完成 Microsoft Visual C++ 安装，再重新打开 MineCompanion 安装向导。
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
var
  RuntimeDownload: TDownloadWizardPage;

procedure InitializeWizard;
begin
  RuntimeDownload := CreateDownloadPage(CustomMessage('RuntimeDownload'),
    'download.visualstudio.microsoft.com', nil);
  RuntimeDownload.ShowBaseNameInsteadOfUrl := True;
end;

function HasRuntimeFile(const Name: String): Boolean;
var
  Major, Minor, Revision, Build: Word;
begin
  Result := GetVersionComponents(ExpandConstant('{sys}\') + Name,
    Major, Minor, Revision, Build);
  if Result then begin
    Log(Format('System %s %d.%d.%d.%d', [Name, Major, Minor, Revision, Build]));
    Result := (Major = 14) and (Minor >= 44);
  end;
end;

function RuntimeReady: Boolean;
begin
  { Setup runs in 64-bit mode. Inspect the OS system directory, never PATH. }
  Result := HasRuntimeFile('vcruntime140.dll') and
    HasRuntimeFile('msvcp140.dll') and HasRuntimeFile('msvcp140_1.dll') and
    HasRuntimeFile('msvcp140_2.dll');
#if HostArchitecture == "x64os"
  Result := Result and IsX64OS and HasRuntimeFile('vcruntime140_1.dll');
#else
  Result := Result and IsArm64;
#endif
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  VerifyOnly: Boolean;
  RuntimeFile: String;
  ExitCode: Integer;
begin
  VerifyOnly := WizardSilent and (ExpandConstant('{param:VerifyRedistOnly|0}') = '1');
  Result := CustomMessage('RuntimeMissing');
  if not VerifyOnly then begin
    if RuntimeReady then begin
      Result := '';
      Exit;
    end;
    { Never consent to third-party terms or run a prerequisite silently. }
    if WizardSilent then Exit;
    if MsgBox(CustomMessage('Runtime'), mbConfirmation,
        MB_YESNO or MB_DEFBUTTON2) <> IDYES then Exit;
  end;
  Result := CustomMessage('RuntimeFailed');
  RuntimeFile := ExpandConstant('{tmp}\VC_redist.exe');
  try
    RuntimeDownload.Clear;
    RuntimeDownload.Add('{#RedistUrl}', 'VC_redist.exe', '{#RedistHash}');
    RuntimeDownload.Show;
    try
      RuntimeDownload.Download;
    finally
      RuntimeDownload.Hide;
    end;
    if CompareText(GetSHA256OfFile(RuntimeFile), '{#RedistHash}') <> 0 then Exit;
  except
    Log('Microsoft download or SHA-256 verification failed');
    Exit;
  end;
  if VerifyOnly then begin
    Log('MineCompanion verified Microsoft download {#RedistHash}');
    Result := 'Download verification complete';
    Exit;
  end;
  Result := CustomMessage('RuntimeMissing');
  if not Exec(RuntimeFile, '/install /norestart', ExpandConstant('{tmp}'),
      SW_SHOWNORMAL, ewWaitUntilTerminated, ExitCode) then Exit;
  if (ExitCode = 3010) or (ExitCode = 1641) then begin
    NeedsRestart := True;
    Result := CustomMessage('RuntimeRestart');
    Exit;
  end;
  if RuntimeReady then Result := '';
end;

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
