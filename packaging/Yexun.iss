#ifndef Root
  #error Define Root as the absolute Windows build directory
#endif
#define Version "0.3.0"
[Setup]
AppId={{43B5768A-A5CB-4801-BADC-8885A4039BAC}
AppName=页寻
AppVersion={#Version}
AppVerName=页寻 {#Version}
AppPublisher=Blank-not-black
AppPublisherURL=https://github.com/Blank-not-black/Yexun
AppSupportURL=https://github.com/Blank-not-black/Yexun/issues
AppUpdatesURL=https://github.com/Blank-not-black/Yexun/releases
VersionInfoVersion={#Version}.0
DefaultDirName={localappdata}\Programs\Yexun
DefaultGroupName=页寻
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.17763
WizardStyle=modern
DisableProgramGroupPage=yes
DisableDirPage=yes
DisableWelcomePage=no
AllowNoIcons=yes
DisableReadyPage=yes
SetupIconFile={#Root}\Yexun.ico
UninstallDisplayIcon={app}\Yexun.exe
AppMutex=Local\Yexun.Desktop.Running
CloseApplications=no
RestartApplications=no
OutputDir={#Root}
OutputBaseFilename=Yexun-Setup-{#Version}-x64
Compression=lzma2/fast
SolidCompression=yes
LZMANumBlockThreads=4
SetupLogging=no
UsePreviousTasks=yes

[Languages]
Name: "zh_CN"; MessagesFile: "{#Root}\ChineseSimplified.isl"

[Messages]
WelcomeLabel1=欢迎安装页寻
WelcomeLabel2=用关键词或一句话查找本机文档。%n%n安装包包含运行环境、中文语义模型和本机 OCR 接口。文字识别需要 Windows 对应语言组件。%n%n本次安装仅供当前用户使用。页寻会沿用已有索引，首次打开时可选择要搜索的文件夹。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式"; Flags: unchecked

[Files]
Source: "{#Root}\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\页寻"; Filename: "{app}\Yexun.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\页寻"; Filename: "{app}\Yexun.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\Yexun.exe"; WorkingDir: "{app}"; Description: "打开页寻"; Flags: nowait postinstall skipifsilent
