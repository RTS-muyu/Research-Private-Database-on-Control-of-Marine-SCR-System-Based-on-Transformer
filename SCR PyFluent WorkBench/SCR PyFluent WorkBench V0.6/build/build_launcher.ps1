# Build the thin launcher (SCR PyFluent WorkBench.exe) with PyInstaller onedir.
# Design ref: 8.2.1 / 8.2.2 / 8.6 (upx disabled, no signing).
param(
    [string]$Python = "..\..\.venv\Scripts\python.exe"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Resolve-Path (Join-Path $PSScriptRoot $Python)).Path

& $py -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "PyInstaller is not installed." -ForegroundColor Red
    Write-Host "Install it first:  $py -m pip install pyinstaller"
    exit 1
}

$dist = Join-Path $PSScriptRoot "dist"
$work = Join-Path $PSScriptRoot "work"
$spec = Join-Path $PSScriptRoot "spec"
$icon = Join-Path $root "assets\app.ico"
New-Item -ItemType Directory -Force -Path $dist, $work, $spec | Out-Null
if (-not (Test-Path $icon)) {
    Write-Host "App icon not found: $icon (run build\make_icon.py)" -ForegroundColor Red
    exit 1
}

& $py -m PyInstaller `
    --noconfirm --clean --onedir --windowed `
    --name "SCR PyFluent WorkBench" --noupx --icon $icon `
    --distpath $dist --workpath $work --specpath $spec `
    (Join-Path $root "launcher.py")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$exe = Join-Path $dist "SCR PyFluent WorkBench\SCR PyFluent WorkBench.exe"
if (-not (Test-Path $exe)) {
    Write-Host "Build failed: $exe not found" -ForegroundColor Red
    exit 1
}
Write-Host "Launcher ready: $exe"
