; 高数 AI 学习包 Windows 本地版 离线安装器
; 基础文件全部嵌入安装器，不再在安装过程中联网下载，避免 Inno 下载线程的 12002 超时。

#define AppName "高数 AI 学习包"
#define AppVersion "1.1.8.1"
#define AppExe "GaoshuAI.exe"
#define OutputRoot "D:\dswork\高数ai学习包\dist"
#ifndef SourceRoot
  #define SourceRoot "D:\dsh\tmp\gaoshu_build_1181\GaoshuAI"
#endif

[Setup]
AppId={{A6E1C7D0-5C1E-4A3F-9F70-3A1D1B8C9E03}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={localappdata}\Programs\GaoshuAI
DefaultGroupName={#AppName}
UsePreviousAppDir=yes
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputRoot}
OutputBaseFilename=GaoshuAI-Setup-Offline-1.1.8.1
SetupIconFile=..\desktop\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
DisableWelcomePage=no
DisableReadyPage=no
CloseApplications=force
RestartApplications=no
VersionInfoVersion=1.1.8.1
VersionInfoProductName={#AppName}
VersionInfoDescription=高数 AI 学习包 Windows 本地版离线安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
Source: "{#SourceRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
const
  MinTargetMB = 1536;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  FreeMB, TotalMB: Cardinal;
  TargetRoot: String;
begin
  Result := '';
  TargetRoot := ExtractFileDrive(ExpandConstant('{app}'));
  if GetSpaceOnDisk(TargetRoot, True, FreeMB, TotalMB) then
    if FreeMB < MinTargetMB then begin
      Result := '安装至少需要约 1.5 GB 的可用空间，当前安装盘只剩 ' + IntToStr(FreeMB) + ' MB。请清理磁盘后重试（不需要删除用户数据目录）。';
      Exit;
    end;
end;
