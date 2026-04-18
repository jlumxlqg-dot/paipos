; Inno Setup 脚本 - 烤肉收银系统
; 由 GitHub Actions 自动调用：ISCC.exe installer\setup.iss

#define MyAppName "烤肉收银"
#define MyAppExeName "PaiPos.exe"
#define MyAppVersion "0.1.0"
#define MyAppPublisher "Restaurant POS"

[Setup]
AppId={{B5B8E6A6-4F2A-4DAE-9B7E-2E3B1AEE3F11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName=C:\PaiPos
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputBaseFilename=烤肉收银_安装包_v{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加图标:"; Flags: checkedonce
Name: "autorun"; Description: "开机自动启动"; GroupDescription: "其他:"; Flags: checkedonce

[Files]
Source: "..\dist\PaiPos\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\config.default.json"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{app}\data"; Permissions: users-modify
Name: "{app}\data\backups"; Permissions: users-modify

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{commondesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autorun

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 注意：不删除 data\，避免误删营业数据
Type: filesandordirs; Name: "{app}\__pycache__"
