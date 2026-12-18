# Construit l'exécutable portable Windows et, si Inno Setup est présent, l'installateur.
# Usage : powershell -NoProfile -ExecutionPolicy Bypass -File packaging/windows/build_windows.ps1

$ErrorActionPreference = "Stop"

$Racine = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Version = (Select-String -Path (Join-Path $Racine "pyproject.toml") -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value
$Python = Join-Path $Racine ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { $Python = "python" }
$Sortie = Join-Path $Racine "dist\windows"
$Travail = Join-Path $Racine "build\pyinstaller"
New-Item -ItemType Directory -Force -Path $Sortie | Out-Null

& $Python -m PyInstaller --noconfirm --clean --distpath $Sortie --workpath $Travail (Join-Path $PSScriptRoot "grabpool.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué." }

$Exe = Join-Path $Sortie "Grabpool.exe"
if (-not (Test-Path $Exe)) { throw "Exécutable introuvable : $Exe" }

$Iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($Iscc) {
    & $Iscc (Join-Path $PSScriptRoot "grabpool.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup a échoué." }
    Write-Host "Installateur : $(Join-Path $Sortie "Grabpool-$Version-installer.exe")"
} else {
    Write-Host "Inno Setup (ISCC.exe) introuvable : installateur non construit."
}

$Portable = Join-Path $Sortie "Grabpool-$Version-portable.exe"
Move-Item -Force $Exe $Portable
Write-Host "Exécutable portable : $Portable"
