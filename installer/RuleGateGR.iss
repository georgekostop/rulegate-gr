; Inno Setup script for RuleGate GR (Windows installer).
;   1. poetry run pyinstaller --noconfirm --clean installer/RuleGateGR.spec
;   2. ISCC.exe installer\RuleGateGR.iss
; Output: dist\RuleGateGR-Setup-0.3.0.exe
; Chromium (~150 MB) is NOT bundled: the app offers a one-click download on first run.

#define AppName "RuleGate GR"
#define AppVersion "0.3.0"
#define AppPublisher "Georgios Kostopoulos"
#define AppURL "https://github.com/georgekostop/rulegate-gr"
#define AppExe "RuleGateGR.exe"
#define AppCopyright "© 2026 Georgios Kostopoulos"

[Setup]
AppId={{7C1E7B6A-6B0E-4F3B-9E1B-RULEGATEGR01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright={#AppCopyright}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoCopyright={#AppCopyright}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
DefaultDirName={autopf}\RuleGate GR
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\dist
OutputBaseFilename=RuleGateGR-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#AppName}
ChangesEnvironment=yes

[Languages]
; Greek is an "unofficial" Inno language: shipped here (from github.com/jrsoftware/issrc Files/Languages/Unofficial)
Name: "greek"; MessagesFile: "Greek.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "addpath"; Description: "Προσθήκη της εντολής RuleGateGR-cli στο PATH"; GroupDescription: "Γραμμή εντολών:"

[Files]
Source: "..\dist\RuleGateGR\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\rulegate_gr\data\guide\index.html"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\rulegate_gr\data\guide\img\*.png"; DestDir: "{app}\docs\img"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Φάκελος αναφορών"; Filename: "{userdocs}\RuleGateGR"
Name: "{group}\Οδηγός χρήσης"; Filename: "{app}\docs\index.html"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; \
  Tasks: addpath; Check: NeedsAddPath(ExpandConstant('{app}'))

[Run]
Filename: "{app}\{#AppExe}"; Description: "Εκκίνηση {#AppName}"; Flags: nowait postinstall skipifsilent
Filename: "{app}\docs\index.html"; Description: "Άνοιγμα του οδηγού χρήσης"; Flags: shellexec nowait postinstall skipifsilent unchecked

[Code]
function NeedsAddPath(Param: string): boolean;
var
  OrigPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + Uppercase(Param) + ';', ';' + Uppercase(OrigPath) + ';') = 0;
end;
