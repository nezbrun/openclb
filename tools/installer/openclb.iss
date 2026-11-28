; Inno Setup script for the openclb Windows installer. Built by tools/build_installer.py, which passes:
;   /DAppVersion=<ver>  /DSourceDir=<unzipped openclb-<ver>-win64 folder>  /DOutputDir=<dist>
; The installer holds exactly the files of dist/openclb-<ver>-win64.zip.

#ifndef AppVersion
  #error AppVersion not defined: build with tools/build_installer.py
#endif

[Setup]
; Never change AppId: it is how a newer installer finds and replaces an older install.
AppId={{C56610C2-FDF9-4BBF-8222-F999AFC82937}
AppName=openclb
AppVersion={#AppVersion}
AppVerName=openclb {#AppVersion}
AppPublisher=nezbrun
AppPublisherURL=https://github.com/nezbrun/openclb
AppSupportURL=https://github.com/nezbrun/openclb
AppUpdatesURL=https://github.com/nezbrun/openclb/releases
; Per-user by default (no administrator rights); the user can choose "all users" instead.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\openclb
DefaultGroupName=openclb
DisableProgramGroupPage=yes
LicenseFile={#SourceDir}\LICENSE
OutputDir={#OutputDir}
OutputBaseFilename=openclb-{#AppVersion}-win64-setup
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesEnvironment=yes
UninstallDisplayIcon={app}\openclb.exe
UninstallDisplayName=openclb {#AppVersion}
WizardStyle=modern

[Tasks]
Name: addtopath; Description: "Add openclb to the PATH (so MPLAB X pre-build steps and terminals can run ""openclb"")"

[InstallDelete]
; An upgrade replaces the whole bundled runtime, so no files from an older version are left behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\openclb README"; Filename: "{app}\README.md"
Name: "{group}\openclb releases"; Filename: "https://github.com/nezbrun/openclb/releases"
Name: "{group}\Uninstall openclb"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\openclb.exe"; Parameters: "selftest"; Description: "Run openclb selftest now"; Flags: postinstall unchecked shellexec waituntilterminated

[Code]
const
  UserEnvKey = 'Environment';
  SystemEnvKey = 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment';

function EnvRoot: Integer;
begin
  if IsAdminInstallMode then Result := HKEY_LOCAL_MACHINE else Result := HKEY_CURRENT_USER;
end;

function EnvKey: String;
begin
  if IsAdminInstallMode then Result := SystemEnvKey else Result := UserEnvKey;
end;

{ Position of Dir in the ;-separated Path (case-insensitive, trailing \ ignored), or 0. }
function PathIndex(const Path, Dir: String): Integer;
begin
  Result := Pos(';' + Uppercase(RemoveBackslashUnlessRoot(Dir)) + ';',
                ';' + Uppercase(Path) + ';');
  if Result = 0 then
    Result := Pos(';' + Uppercase(AddBackslash(Dir)) + ';', ';' + Uppercase(Path) + ';');
end;

procedure AddToPath(const Dir: String);
var
  Path: String;
begin
  if not RegQueryStringValue(EnvRoot, EnvKey, 'Path', Path) then Path := '';
  if PathIndex(Path, Dir) > 0 then Exit;
  if (Path <> '') and (Copy(Path, Length(Path), 1) <> ';') then Path := Path + ';';
  Path := Path + Dir;
  { REG_EXPAND_SZ, as Windows keeps it, so %VARIABLES% in other entries still expand }
  RegWriteExpandStringValue(EnvRoot, EnvKey, 'Path', Path);
end;

procedure RemoveFromPath(const Dir: String);
var
  Path, Upper, Item: String;
  Parts: TArrayOfString;
  I, N: Integer;
  NewPath: String;
begin
  if not RegQueryStringValue(EnvRoot, EnvKey, 'Path', Path) then Exit;
  N := 0;
  SetArrayLength(Parts, 0);
  Upper := Path + ';';
  while Length(Upper) > 0 do begin
    I := Pos(';', Upper);
    Item := Copy(Upper, 1, I - 1);
    Delete(Upper, 1, I);
    if (Item <> '') and
       (CompareText(RemoveBackslashUnlessRoot(Item), RemoveBackslashUnlessRoot(Dir)) <> 0) then begin
      SetArrayLength(Parts, N + 1);
      Parts[N] := Item;
      N := N + 1;
    end;
  end;
  NewPath := '';
  for I := 0 to N - 1 do begin
    if NewPath <> '' then NewPath := NewPath + ';';
    NewPath := NewPath + Parts[I];
  end;
  if NewPath <> Path then RegWriteExpandStringValue(EnvRoot, EnvKey, 'Path', NewPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('addtopath') then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;
