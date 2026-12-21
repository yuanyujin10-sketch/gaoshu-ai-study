; 高数 AI 学习包 Windows 本地版安装器
; 使用 D:\Tools\InnoSetup\ISCC.exe 编译

#define AppName "高数 AI 学习包"
#define AppVersion "1.0.0"
#define AppPublisher "高数 AI 学习包"
#define AppExe "GaoshuAI.exe"
#define SourceRoot "D:\dsh\tmp\gaoshu_local_build\GaoshuAI"
#define OutputRoot "D:\dswork\高数ai学习包\dist"

[Setup]
AppId={{7F6D0B1E-4D5B-4E78-9A2A-7A5C3C7D8E01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\GaoshuAI
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputRoot}
OutputBaseFilename=高数AI学习包-Windows本地版-Setup
SetupIconFile=..\desktop\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no
DisableReadyPage=no
CloseApplications=no
RestartApplications=no
VersionInfoVersion=1.0.0.0
VersionInfoProductName={#AppName}
VersionInfoDescription=高数 AI 学习包 Windows 本地版安装程序

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标："; Flags: checkedonce

[Files]
Source: "{#SourceRoot}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "启动 {#AppName}"; Flags: nowait postinstall skipifsilent
