; 高数 AI 学习包 Windows 本地版 网页安装器（历史配置）
; 1.1.5 起主发布使用 GaoshuAI-Setup-Offline.iss；本配置保留作旧在线安装器参考，未随 1.1.5 发布。
; 安装器很小，运行时从主机镜像下载本地版压缩包并校验解压。

#define AppName "高数 AI 学习包"
#define AppVersion "1.1.4"
#define AppExe "GaoshuAI.exe"
#define OutputRoot "D:\dswork\高数ai学习包\dist"
#ifndef PayloadUrl
  #define PayloadUrl "https://viberteach.com/downloads/GaoshuAI-InstallerPayload-1.1.4.zip"
#endif
#ifndef PayloadSha256
  #define PayloadSha256 "9B746AB4FB1134100040A6588925210EF0C2E9C7BDCB005E58A0B446F4BBFF3B"
#endif
#define PayloadFileSize 492399945
#define PayloadExtractSize 854392895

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
OutputBaseFilename=GaoshuAI-Setup-1.1.4.2
SetupIconFile=..\desktop\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/fast
SolidCompression=no
ArchiveExtraction=full
WizardStyle=modern
DisableWelcomePage=no
DisableReadyPage=no
CloseApplications=force
RestartApplications=no
VersionInfoVersion=1.1.4.2
VersionInfoProductName={#AppName}
VersionInfoDescription=高数 AI 学习包 Windows 本地版安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
Source: "{#PayloadUrl}"; DestName: "local.zip"; DestDir: "{app}"; \
  ExternalSize: {#PayloadExtractSize}; Hash: "{#PayloadSha256}"; \
  Flags: external download extractarchive recursesubdirs ignoreversion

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
  MinTempMB = 768;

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
  if GetSpaceOnDisk(ExpandConstant('{tmp}'), True, FreeMB, TotalMB) then
    if FreeMB < MinTempMB then begin
      Result := '下载和解压所需的临时空间不足：至少需要约 768 MB，当前临时目录所在磁盘只剩 ' + IntToStr(FreeMB) + ' MB。请清理磁盘后重试。';
      Exit;
    end;
end;
