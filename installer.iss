; installer.iss — Habitat Rural (Annexe 05/06)
; يُبنى آلياً من GitHub Actions عبر:
;   ISCC.exe /DAppVersion=1.0.<run_number> installer.iss
; ⚠️ احفظ هذا الملف بترميز UTF-8 with BOM (لأن فيه نصوصاً عربية)

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName      "Habitat Rural"
#define AppExe       "HabitatRural.exe"
#define AppPublisher "Habitat Rural"

[Setup]
; ⚠️ غيّر هذا GUID مرة واحدة فقط ثم اتركه ثابتاً (هوية التطبيق في الويندوز)
AppId={{B7C3B0F2-5F2A-4C6E-9E3B-1A2D3C4B5A60}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\HabitatRural
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=dist\installer
OutputBaseFilename=HabitatRural-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=assets\app.ico

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات:"

[Dirs]
Name: "{app}\templates"

[Files]
Source: "dist\HabitatRural\*"; DestDir: "{app}"; \
  Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}";                    Filename: "{app}\{#AppExe}"
Name: "{group}\إلغاء تثبيت {#AppName}";        Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}";              Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "تشغيل {#AppName}"; \
  Flags: nowait postinstall skipifsilent
