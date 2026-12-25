; SPDX-License-Identifier: GPL-3.0-or-later
; Installer per Windows (Inno Setup 6): iscc /DAppVersion=1.5.0 packaging\windows\LeaderKit.iss
; Prima serve dist\LeaderKit-<versione>.drfx (tools/build_fx.py). Crea dist\LeaderKit-<versione>-windows-setup.exe.
; Per l'utente corrente, senza privilegi di amministratore: copia il .drfx nei template di Fusion, dove lo mette
; Resolve aprendo un .drfx, e toglie le versioni vecchie. Timeline, preset utente e immagini di Genera restano.
#ifndef AppVersion
  #error Manca /DAppVersion=<versione>
#endif
#define Fusion "{userappdata}\Blackmagic Design\DaVinci Resolve\Support\Fusion"

[Setup]
AppId={{6E0C6B0B-6A55-4B0F-9E6E-3C1D5B8A7F42}
AppName=LeaderKit
AppVersion={#AppVersion}
AppPublisher=Mecena
DefaultDirName={localappdata}\LeaderKit
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
LicenseFile=..\..\LICENSE
OutputDir=..\..\dist
OutputBaseFilename=LeaderKit-{#AppVersion}-windows-setup
Compression=lzma2
SolidCompression=yes

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[InstallDelete]
; un solo LeaderKit tra gli effetti: come postinstall su Mac
Type: files; Name: "{#Fusion}\Templates\LeaderKit*.drfx"
Type: filesandordirs; Name: "{#Fusion}\Templates\Edit\Generators\LeaderKit"
Type: files; Name: "{#Fusion}\Scripts\Utility\LeaderKit.py"
Type: filesandordirs; Name: "{#Fusion}\LeaderKit\leaderkit"
Type: filesandordirs; Name: "{#Fusion}\LeaderKit\presets"
Type: files; Name: "{#Fusion}\LeaderKit\VERSION"

[Files]
Source: "..\..\dist\LeaderKit-{#AppVersion}.drfx"; DestDir: "{#Fusion}\Templates"; DestName: "LeaderKit.drfx"; Flags: ignoreversion

[Messages]
it.FinishedLabelNoIcons=LeaderKit è installato. Riavvia DaVinci Resolve: lo trovi in Effetti › Generators › LeaderKit.
