# Build the Windows installer.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 [-Python <path to python.exe>]
#
# Needs: the runtime packages (requirements.txt) plus PyInstaller and PySide6
# (packaging\requirements.txt) in that Python, and Inno Setup 6 for the last step
# (winget install JRSoftware.InnoSetup). Without Inno Setup you still get the
# ready-to-run folder build\dist\BTCPuzzle\.
#
# Output: dist\BTCPuzzle-Setup-<version>.exe

param([string]$Python = "python")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Invoke-Step([string]$Name, [scriptblock]$Block) {
    Write-Host "==> $Name" -ForegroundColor Cyan
    & $Block
    if ($LASTEXITCODE) { throw "$Name failed (exit code $LASTEXITCODE)" }
}

# A conda environment keeps OpenSSL, libffi, ... in Library\bin. Put that on PATH (as
# "conda activate" would) so PyInstaller finds and bundles them; without them the bundled
# Python has no RIPEMD-160 (hashlib) and no ctypes.
$PyPrefix = (& $Python -c "import sys; print(sys.prefix)").Trim()
foreach ($dir in "$PyPrefix\Library\bin", $PyPrefix) {
    if (Test-Path $dir) { $env:PATH = "$dir;$env:PATH" }
}

$Version = (& $Python -c "import btcpuzzle; print(btcpuzzle.__version__)").Trim()
if ($LASTEXITCODE) { throw "Cannot import btcpuzzle with $Python" }
Write-Host "btcpuzzle $Version"

if (-not (Test-Path btcpuzzle\feedback.json)) {
    Write-Warning "btcpuzzle\feedback.json not found: the message form of this build will be disabled (see README, 'Feedback form')."
}

Invoke-Step "Unit tests" { & $Python -m unittest discover -s tests }
Invoke-Step "Icon" { & $Python packaging\make_icon.py build\btcpuzzle.ico }
Invoke-Step "PyInstaller" {
    & $Python -m PyInstaller --noconfirm --clean --log-level WARN `
        --distpath build\dist --workpath build\work packaging\btcpuzzle.spec
}
Invoke-Step "Smoke test of the bundled CLI" { & build\dist\BTCPuzzle\btcpuzzle-cli.exe brute-cpu --test }

$Iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $Iscc) {
    $Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
              "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
              "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc) {
    Write-Warning "Inno Setup 6 not found, skipping the installer. The app is ready in build\dist\BTCPuzzle\ (run BTCPuzzle.exe)."
    Write-Warning "Install it with: winget install JRSoftware.InnoSetup"
    exit 0
}
Invoke-Step "Installer" { & $Iscc /Qp "/DAppVersion=$Version" packaging\installer.iss }
Write-Host "Done: dist\BTCPuzzle-Setup-$Version.exe" -ForegroundColor Green
