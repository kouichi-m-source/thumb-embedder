; thumb-embedder のインストーラー。CI で ISCC に AppVersion / SourceDir / OutputDir を渡す
[Setup]
AppId={{7C0B6B0E-3D0A-4C55-9C3E-5B8E2F4A91D7}
AppName=thumb-embedder
AppVersion={#AppVersion}
AppPublisher=kouichi-m-source
AppPublisherURL=https://github.com/kouichi-m-source/thumb-embedder
; 管理者権限を使わず、自分のユーザーの中に入れる
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\thumb-embedder
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=thumb-embedder-{#AppVersion}-setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\thumb-embedder.exe
WizardStyle=modern
SetupIconFile=..\assets\icon.ico

[Languages]
Name: "japanese"; MessagesFile: "compiler:Languages\Japanese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[InstallDelete]
; 上書きインストールで古い部品が残らないようにする
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\thumb-embedder"; Filename: "{app}\thumb-embedder.exe"
Name: "{autodesktop}\thumb-embedder"; Filename: "{app}\thumb-embedder.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\thumb-embedder.exe"; Parameters: "--make-folders"; Flags: runhidden waituntilterminated
Filename: "{app}\thumb-embedder.exe"; Description: "{cm:LaunchProgram,thumb-embedder}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 消すのはアプリの設定だけ。「ビデオ」の中の動画・画像・出力は残す
Type: files; Name: "{userappdata}\thumb-embedder\settings.json"
Type: dirifempty; Name: "{userappdata}\thumb-embedder"
