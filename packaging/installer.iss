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

; Found keys and the kangaroo progress live in %LOCALAPPDATA%\BTCPuzzle and are
; deliberately NOT removed on uninstall.
