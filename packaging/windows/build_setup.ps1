# SPDX-License-Identifier: GPL-3.0-or-later
# Crea dist\LeaderKit-<versione>-windows-setup.exe (serve Inno Setup 6 e Python 3).
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
python (Join-Path $Root 'tools\build_fx.py')
if ($LASTEXITCODE) { throw 'build_fx.py non riuscito' }
$Version = (python -c "import sys; sys.path.insert(0, sys.argv[1]); import leaderkit; print(leaderkit.__version__)" (Join-Path $Root 'src')).Trim()
$cmd = Get-Command iscc -ErrorAction SilentlyContinue
$iscc = if ($cmd) { $cmd.Source } else { "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
if (-not (Test-Path -LiteralPath $iscc)) { choco install innosetup -y --no-progress; if ($LASTEXITCODE) { throw 'Inno Setup non trovato' } }
& $iscc "/DAppVersion=$Version" (Join-Path $PSScriptRoot 'LeaderKit.iss')
if ($LASTEXITCODE) { throw 'Inno Setup non riuscito' }
