; Inno Setup 6 script for the BTCPuzzle desktop app. Built by packaging\build.ps1, which
; passes /DAppVersion and runs PyInstaller first (input: build\dist\BTCPuzzle\).
; Saved as UTF-8 with BOM so the Chinese names below compile correctly.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#define AppName "比特币谜题 BTCPuzzle"

[Setup]
AppId={{6E0B7C2A-4F1D-4B8E-9C35-2A7D1E5F0B71}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=linglz93
AppPublisherURL=https://github.com/linglz93/btcpuzzle
DefaultDirName={autopf}\BTCPuzzle
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\build\btcpuzzle.ico
UninstallDisplayIcon={app}\BTCPuzzle.exe
; The app holds this mutex while it runs: Setup and the uninstaller ask to close it first,
; so no file is locked (see btcpuzzle/gui/app.py).
AppMutex=BTCPuzzle.AppMutex
OutputDir=..\dist
OutputBaseFilename=BTCPuzzle-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
Name: "zh"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
#endif
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\build\dist\BTCPuzzle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\BTCPuzzle.exe"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\BTCPuzzle.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BTCPuzzle.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[CustomMessages]
en.DataKept=Your search data (found keys, kangaroo progress) was kept in:%n%n%1%n%nDelete that folder yourself if you no longer need it. Never delete a FOUND_KEY file you still need.
#if FileExists(AddBackslash(CompilerPath) + "Languages\ChineseSimplified.isl")
zh.DataKept=你的搜索数据（找到的私钥、袋鼠进度）保留在：%n%n%1%n%n如果不再需要，可以手动删除这个文件夹。如果里面有还需要的 FOUND_KEY 文件，千万不要删除。
#endif

[Code]
// Uninstall: remove the app's settings (language, theme, mode). Found keys and the kangaroo
// progress in %LOCALAPPDATA%\BTCPuzzle are deliberately kept: deleting them could cost
// someone a prize. Say where they are instead.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\linglz93\BTCPuzzle');
    RegDeleteKeyIfEmpty(HKCU, 'Software\linglz93');
    Dir := ExpandConstant('{localappdata}\BTCPuzzle');
    if DirExists(Dir) and not UninstallSilent then
      MsgBox(FmtMessage(CustomMessage('DataKept'), [Dir]), mbInformation, MB_OK);
  end;
end;
