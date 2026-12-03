# Build the Windows desktop app and installer.
#   .\installer\build_app.ps1
# Needs: poetry install --all-extras (PyInstaller) and Inno Setup 6 (winget install JRSoftware.InnoSetup)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "== PyInstaller"
poetry run pyinstaller --noconfirm --clean installer/RuleGateGR.spec
if ($LASTEXITCODE -ne 0) { throw "pyinstaller failed" }

Write-Host "== selftest"
& ".\dist\RuleGateGR\RuleGateGR-cli.exe" --version
& ".\dist\RuleGateGR\RuleGateGR.exe" --selftest
if ($LASTEXITCODE -ne 0) { throw "gui selftest failed" }

$iscc = @("C:\Program Files (x86)\Inno Setup 6\ISCC.exe", "C:\Program Files\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    Write-Host "== Inno Setup"
    & $iscc "installer\RuleGateGR.iss"
    if ($LASTEXITCODE -ne 0) { throw "iscc failed" }
    Get-ChildItem dist\RuleGateGR-Setup-*.exe | Select-Object Name, Length
} else {
    Write-Host "Inno Setup not found: zipping the folder instead"
    Compress-Archive -Force -Path dist\RuleGateGR\* -DestinationPath dist\RuleGateGR-0.3.0-win64.zip
}
