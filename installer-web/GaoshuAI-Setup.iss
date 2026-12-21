; 高数 AI 学习包 Windows 本地版 网页安装器
; 安装器很小，运行时从 GitHub Releases 下载本地版压缩包并校验解压。

#define AppName "高数 AI 学习包"
#define AppVersion "1.1.3"
#define AppExe "GaoshuAI.exe"
#define OutputRoot "D:\dswork\高数ai学习包\dist"

[Setup]
AppId={{A6E1C7D0-5C1E-4A3F-9F70-3A1D1B8C9E03}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={localappdata}\Programs\GaoshuAI
DefaultGroupName={#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputRoot}
OutputBaseFilename=GaoshuAI-Setup-1.1.3
SetupIconFile=..\desktop\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
DisableWelcomePage=no
DisableReadyPage=no
CloseApplications=force
RestartApplications=no
VersionInfoVersion=1.1.3.0
VersionInfoProductName={#AppName}
VersionInfoDescription=高数 AI 学习包 Windows 本地版安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
Source: "install.ps1"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{group}\卸载 {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File ""{app}\install.ps1"" ""{app}"""; Flags: waituntilterminated; StatusMsg: "正在下载并安装本地版，请稍候…"
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
