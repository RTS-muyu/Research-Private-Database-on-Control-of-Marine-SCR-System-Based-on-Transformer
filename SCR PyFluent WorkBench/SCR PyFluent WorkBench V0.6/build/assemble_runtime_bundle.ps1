# Assemble runtime_bundle for distribution.
# Design ref: 4.1.3 / 8.2.3
#   1) copy a full CPython 3.11 installation (no site-packages) -> runtime_bundle\python-3.11
#   2) bootstrap pip + PySide6 minimal set (Core/Gui/Widgets) for boot.py animation
#   3) pip download all offline wheels -> runtime_bundle\wheels
#      optional CUDA torch wheels -> runtime_bundle\optional\torch (installed
#      on demand by the torch plugin, not part of the builtin requirements)
# Network is required at build time; the installed product stays offline.
param(
    [string]$Python = "..\..\.venv\Scripts\python.exe",
    [string]$PySide6Version = "6.12.0",
    [string]$PyFluentVersion = "0.43.0",
    [string]$TorchIndex = "https://mirror.sjtu.edu.cn/pytorch-wheels/cu126"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Resolve-Path (Join-Path $PSScriptRoot $Python)).Path

$bundleRoot = Join-Path $root "runtime_bundle"
$target = Join-Path $bundleRoot "python-3.11"
$wheels = Join-Path $bundleRoot "wheels"
$base = (& $py -c "import sys;print(sys.base_prefix)").Trim()
if (-not (Test-Path (Join-Path $base "python.exe"))) {
    Write-Host "Base interpreter not found: $base" -ForegroundColor Red
    exit 1
}

Write-Host "Base Python: $base"
if (Test-Path $target) { Remove-Item -Recurse -Force $target }
New-Item -ItemType Directory -Path $target | Out-Null

# Copy interpreter; third-party site-packages are excluded on purpose.
robocopy $base $target /E /XD "$base\Lib\site-packages" "$base\Lib\test" "$base\Lib\idlelib" "$base\Lib\tkinter" "$base\tcl" "$base\Doc" "$base\Tools" /XF *.pdb /NFL /NDL /NJH /NJS | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Host "robocopy failed: $LASTEXITCODE" -ForegroundColor Red; exit 1 }

$bundlePython = Join-Path $target "python.exe"
& $bundlePython -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { Write-Host "ensurepip failed" -ForegroundColor Red; exit 1 }
& $bundlePython -m pip install --disable-pip-version-check --no-warn-script-location "PySide6-Essentials==$PySide6Version"
if ($LASTEXITCODE -ne 0) { Write-Host "PySide6 install failed" -ForegroundColor Red; exit 1 }

# Prune to the minimal set used by boot.py (5.7.1 animation only).
$sitePackages = Join-Path $target "Lib\site-packages"
$pyside = Join-Path $sitePackages "PySide6"
$keep = @("QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd")
Get-ChildItem $pyside -Filter "Qt*.pyd" | Where-Object {
    $keep -notcontains $_.Name
} | Remove-Item -Force
$pluginDir = Join-Path $pyside "plugins"
if (Test-Path $pluginDir) {
    Get-ChildItem $pluginDir -Directory | Where-Object {
        $_.Name -notin @("platforms", "styles", "imageformats")
    } | Remove-Item -Recurse -Force
}
foreach ($extra in @("translations", "qml", "typesystems", "include", "scripts")) {
    $path = Join-Path $pyside $extra
    if (Test-Path $path) { Remove-Item -Recurse -Force $path }
}
# 2D widget UI only: no software OpenGL fallback or QML toolchain.
foreach ($extra in @("opengl32sw.dll", "qmlls.exe")) {
    $path = Join-Path $pyside $extra
    if (Test-Path $path) { Remove-Item -Force $path }
}

& $bundlePython -c "from PySide6 import QtCore, QtGui, QtWidgets; print('PySide6 minimal OK')"
if ($LASTEXITCODE -ne 0) { Write-Host "PySide6 minimal check failed" -ForegroundColor Red; exit 1 }

# Offline wheels for runtime\venv (S5). Existing wheels are kept so a failed
# download can be resumed manually without re-fetching everything.
New-Item -ItemType Directory -Force -Path $wheels | Out-Null
$optional = Join-Path $bundleRoot "optional\torch"
New-Item -ItemType Directory -Force -Path $optional | Out-Null
# 选装组件：torch 三件套单独存放，不进入内置 requirements，由插件按需安装。
Get-ChildItem $wheels -Filter "torch*.whl" -File | Move-Item -Destination $optional -Force
& $py -m pip download --only-binary=:all: --dest $wheels `
    "ansys-fluent-core==$PyFluentVersion" "PySide6-Essentials==$PySide6Version"
if ($LASTEXITCODE -ne 0) { Write-Host "pip download failed" -ForegroundColor Red; exit 1 }

# 4) Embed every distribution installed on this machine.
#    CUDA torch goes to runtime_bundle\optional\torch instead of wheels.
#    System interpreter supplies user packages; venv wins on version conflicts so
#    the tested PyFluent stack is preserved. pip/setuptools/wheel are excluded.
function Get-Freeze([string]$exe) {
    & $exe -m pip list --disable-pip-version-check --format=freeze 2>$null
}
$installed = [ordered]@{}
foreach ($line in (Get-Freeze (Join-Path $base "python.exe"))) {
    if ($line -match '^([^=]+)==(.+)$') {
        $installed[$matches[1].ToLower()] = "$($matches[1])==$($matches[2])"
    }
}
foreach ($line in (Get-Freeze $py)) {
    if ($line -match '^([^=]+)==(.+)$') {
        $installed[$matches[1].ToLower()] = "$($matches[1])==$($matches[2])"
    }
}
foreach ($skip in @("pip", "setuptools", "wheel")) { $installed.Remove($skip) }
# 首次启动只安装运行时真正需要的包；开发/构建工具、PySide6 可选模块、
# 大型 ML 包不随包安装，用户脚本需要时可通过 user_wheel 补装。
$exclude = @(
    "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile",
    "pywin32-ctypes", "pyside6", "pyside6-addons", "pyside6-webengine",
    "pyside6-pdf", "xgboost", "scikit-learn", "numba", "llvmlite",
    "joblib", "threadpoolctl", "modelscope", "modelscope-hub",
    "huggingface-hub", "hf-xet", "narwhals", "httpx2", "httpcore2",
    "h11", "anyio", "tqdm", "zstandard", "cloudpickle", "scipy",
    "matplotlib", "contourpy", "cycler", "fonttools", "kiwisolver",
    "pyparsing", "pypdf", "python-docx", "python-pptx", "openpyxl",
    "xlsxwriter", "et-xmlfile", "lxml"
)
foreach ($name in $exclude) { $installed.Remove($name) }
$requirements = @($installed.Values)
$torchReq = $requirements | Where-Object { $_ -match '^(torch|torchvision|torchaudio)==' }
$otherReq = $requirements | Where-Object { $_ -notmatch '^(torch|torchvision|torchaudio)==' }
# 内置 requirements 不含 torch：torch 由「Torch 运行时（CUDA）」插件按需安装。
$reqFile = Join-Path $wheels "requirements.txt"
Set-Content -Path $reqFile -Value $otherReq -Encoding ascii
$otherFile = Join-Path $env:TEMP "pfs_other_requirements.txt"
Set-Content -Path $otherFile -Value $otherReq -Encoding ascii

Write-Host "Downloading $($otherReq.Count) PyPI wheels..."
& $py -m pip download --only-binary=:all: --no-deps --dest $wheels -r $otherFile
if ($LASTEXITCODE -ne 0) { Write-Host "PyPI wheel download failed" -ForegroundColor Red; exit 1 }

if ($torchReq.Count -gt 0) {
    $torchFile = Join-Path $env:TEMP "pfs_torch_requirements.txt"
    Set-Content -Path $torchFile -Value $torchReq -Encoding ascii
    Write-Host "Downloading $($torchReq.Count) CUDA torch wheels (optional)..."
    & $py -m pip download --only-binary=:all: --no-deps --dest $optional `
        --index-url $TorchIndex -r $torchFile
    if ($LASTEXITCODE -ne 0) { Write-Host "torch wheel download failed" -ForegroundColor Red; exit 1 }
}
Remove-Item $otherFile, (Join-Path $env:TEMP "pfs_torch_requirements.txt") -ErrorAction SilentlyContinue

Write-Host "runtime_bundle ready: $bundleRoot"
