[Setup]
AppId=tech.mnfz.reader
AppName=Mnfz
AppVersion=1.0.0
AppPublisher=Mnfz
AppPublisherURL=https://mnfz.tech
DefaultDirName={localappdata}\Programs\Mnfz
DefaultGroupName=Mnfz
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; 20348 = Server 2022 (CI test machine); Windows 10 stays excluded.
MinVersion=10.0.20348
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
UninstallDisplayIcon={app}\Mnfz.exe
SetupIconFile=..\output\win\Mnfz.ico
OutputDir=..\output\win
OutputBaseFilename=Mnfz-Windows-x64
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
AppMutex=Local\tech.mnfz.reader

[Files]
Source: "..\output\win\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\Mnfz"; Filename: "{app}\Mnfz.exe"
Name: "{userdesktop}\Mnfz"; Filename: "{app}\Mnfz.exe"

[Run]
Filename: "{app}\Mnfz.exe"; Flags: nowait skipifsilent
