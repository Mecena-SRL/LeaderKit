# SPDX-License-Identifier: GPL-3.0-or-later
# Solo per la CI: installa sopra versioni vecchie finte e controlla che resti solo il LeaderKit nuovo, con i dati utente.
$ErrorActionPreference = 'Stop'
if (-not $env:CI) { throw 'Solo in CI: scrive nella cartella Fusion dell''utente.' }
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Fusion = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion'
$Tpl = Join-Path $Fusion 'Templates'
$User = Join-Path $Fusion 'LeaderKit\presets-user'
New-Item -ItemType Directory -Force $Tpl, $User | Out-Null
foreach ($f in 'LeaderKit.drfx', 'LeaderKit-1.1.0.drfx', 'Altro.drfx') { Set-Content (Join-Path $Tpl $f) 'vecchio' }
Set-Content (Join-Path $User 'mio.json') '{}'
$Setup = (Get-ChildItem (Join-Path $Root 'dist\*-windows-setup.exe'))[0].FullName
$p = Start-Process $Setup '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART' -Wait -PassThru
if ($p.ExitCode) { throw "installazione: $($p.ExitCode)" }
$names = (Get-ChildItem $Tpl -Filter *.drfx | Sort-Object Name).Name -join ','
if ($names -ne 'Altro.drfx,LeaderKit.drfx') { throw "template: $names" }
$new = (Get-FileHash (Join-Path $Tpl 'LeaderKit.drfx')).Hash
if ($new -ne (Get-FileHash (Get-ChildItem (Join-Path $Root 'dist\LeaderKit-*.drfx'))[0].FullName).Hash) { throw 'drfx diverso' }
$un = Join-Path $env:LOCALAPPDATA 'LeaderKit\unins000.exe'
Start-Process $un '/VERYSILENT /SUPPRESSMSGBOXES' -Wait
Start-Sleep 3
if (Test-Path (Join-Path $Tpl 'LeaderKit.drfx')) { throw 'disinstallazione: LeaderKit.drfx resta' }
if (-not (Test-Path (Join-Path $User 'mio.json'))) { throw 'preset utente persi' }
if (-not (Test-Path (Join-Path $Tpl 'Altro.drfx'))) { throw 'tolto un effetto di altri' }
Write-Host 'Installer Windows: ok'
