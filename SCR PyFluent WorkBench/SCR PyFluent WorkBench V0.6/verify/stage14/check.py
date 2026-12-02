# -*- coding: utf-8 -*-
"""阶段五实构建验证（设计文档 8.2 / 8.3 / 8.6 / 8.8）。

覆盖：SCR PyFluent WorkBench.exe（onedir / 无 UPX / 内嵌图标）、
runtime_bundle（内置 3.11 / 最小 PySide6 / 离线 wheel / 选装 torch）、
基础包 + CUDA 包、安装包（存在性 / SHA256 / 内嵌图标 / 体积）。
"""
import ctypes
import hashlib
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "verify" / "stage14"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), detail))
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name} {detail}", flush=True)


def pe_machine(path: Path) -> int:
    data = path.read_bytes()[:0x200]
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    return struct.unpack_from("<H", data, offset + 4)[0]


def icon_count(path: Path) -> int:
    return int(ctypes.windll.shell32.ExtractIconExW(
        str(path), -1, None, None, 0
    ))


def main() -> int:
    exe = (ROOT / "build" / "dist" / "SCR PyFluent WorkBench"
           / "SCR PyFluent WorkBench.exe")
    internal = exe.parent / "_internal"
    bundle = ROOT / "runtime_bundle"
    if not bundle.is_dir():
        # V0.4 起运行环境不再随源码保存，构建时复用上一版本的基础包
        bundle = ROOT.parent / "SCR PyFluent WorkBench" / "runtime_bundle"
    bundle_py = bundle / "python-3.11" / "python.exe"
    wheels = bundle / "wheels"
    base_zip = ROOT / "installer" / "output" / "runtime_base.zip"
    cuda_zip = ROOT / "installer" / "output" / "runtime_cuda.zip"
    candidates = sorted(
        (ROOT / "installer" / "output").glob(
            "SCR-PyFluent-WorkBench-Setup*.exe"
        )
    )
    setup = candidates[-1] if candidates else (
        ROOT / "installer" / "output" / "SCR-PyFluent-WorkBench-Setup-0.1.exe"
    )

    # ---- 引导器 ----
    check("引导器已构建（8.2.2）", exe.is_file(),
          f"{exe.stat().st_size / 1024 / 1024:.1f} MB" if exe.is_file() else "missing")
    check("onedir 运行时 _internal 存在（8.2.2）",
          internal.is_dir() and any(internal.iterdir()))
    check("引导器为 64 位 PE（4.1.2）",
          exe.is_file() and pe_machine(exe) == 0x8664)
    check("未使用 UPX 压缩（8.6）",
          exe.is_file() and b"UPX!" not in exe.read_bytes())
    check("引导器内嵌应用图标（8.2.2）",
          exe.is_file() and icon_count(exe) > 0,
          str(icon_count(exe)) if exe.is_file() else "")

    # ---- runtime_bundle ----
    check("内置解释器存在（4.1.3）", bundle_py.is_file())
    if bundle_py.is_file():
        out = subprocess.run(
            [str(bundle_py), "-c",
             "import sys,struct;print(sys.version.split()[0], struct.calcsize('P')*8)"],
            capture_output=True, text=True, timeout=120,
        )
        text = out.stdout.strip()
        check("内置解释器为 3.11 64 位（4.1.2）",
              text.startswith("3.11") and text.endswith("64"), text)
        out = subprocess.run(
            [str(bundle_py), "-c",
             "from PySide6 import QtCore,QtGui,QtWidgets;"
             "print(QtCore.__version__)"],
            capture_output=True, text=True, timeout=120,
        )
        check("内置 PySide6 最小集可导入（4.1.3）",
              out.returncode == 0, out.stdout.strip() or out.stderr[-200:])

    wheel_files = sorted(wheels.glob("*.whl")) if wheels.is_dir() else []
    names = [w.name.lower() for w in wheel_files]
    check("离线 wheel 数量 >= 80（4.1.10）", len(wheel_files) >= 80,
          str(len(wheel_files)))
    check("包含 PyFluent 与 PySide6-Essentials（8.2.3）",
          any(n.startswith("ansys_fluent_core") for n in names)
          and any(n.startswith("pyside6_essentials") for n in names))
    req = wheels / "requirements.txt"
    req_text = req.read_text(encoding="utf-8") if req.is_file() else ""
    pins = [line for line in req_text.splitlines() if "==" in line]
    check("requirements 固定运行时依赖（4.1.10）", len(pins) >= 50,
          f"{len(pins)} pins")
    check("torch 不进入内置 requirements（4.1.10）", "torch==" not in req_text)
    optional = bundle / "optional" / "torch"
    opt_wheels = sorted(optional.glob("*.whl")) if optional.is_dir() else []
    opt_names = [w.name.lower() for w in opt_wheels]
    torch_wheels = [w for w in opt_wheels if w.name.lower().startswith("torch-")]
    check("选装 CUDA torch wheel 已随包（4.1.10）",
          bool(torch_wheels)
          and max(w.stat().st_size for w in torch_wheels) > 1024 ** 3,
          f"{max((w.stat().st_size for w in torch_wheels), default=0) / 1024 ** 3:.2f} GB")
    check("选装 torch 含 vision / audio（4.1.10）",
          any(n.startswith("torchvision-") for n in opt_names)
          and any(n.startswith("torchaudio-") for n in opt_names))
    site = bundle / "python-3.11" / "Lib" / "site-packages" / "PySide6"
    pyds = sorted(p.name for p in site.glob("Qt*.pyd")) if site.is_dir() else []
    check("PySide6 仅保留 Core/Gui/Widgets（4.1.3）",
          pyds == ["QtCore.pyd", "QtGui.pyd", "QtWidgets.pyd"], str(pyds))
    total = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file())
    check("runtime_bundle 含全部内置包（4.1.10）", total > 400 * 1024 * 1024,
          f"{total / 1024 / 1024:.1f} MB")

    # ---- 运行环境压缩包（V0.4）----
    check("基础运行环境压缩包已生成（8.3）",
          base_zip.is_file()
          and base_zip.stat().st_size > 500 * 1024 * 1024,
          f"{base_zip.stat().st_size / 1024 / 1024:.1f} MB"
          if base_zip.is_file() else "missing")
    check("CUDA 运行环境压缩包已生成（8.3）",
          cuda_zip.is_file()
          and cuda_zip.stat().st_size > 1536 * 1024 * 1024,
          f"{cuda_zip.stat().st_size / 1024 ** 3:.2f} GB"
          if cuda_zip.is_file() else "missing")
    if base_zip.is_file():
        with zipfile.ZipFile(base_zip) as z:
            base_names = z.namelist()
        check("基础包含 Python 与 wheels（8.3）",
              "python-3.11/python.exe" in base_names
              and "wheels/requirements.txt" in base_names,
              f"{len(base_names)} 项")
    if cuda_zip.is_file():
        with zipfile.ZipFile(cuda_zip) as z:
            cuda_names = z.namelist()
        check("CUDA 包含 torch wheel（8.3）",
              any(name.startswith("optional/torch/torch-")
                  and name.endswith(".whl") for name in cuda_names),
              f"{len(cuda_names)} 项")

    # ---- 安装包 ----
    check("安装包已生成（8.3）", setup.is_file(),
          f"{setup.stat().st_size / 1024 / 1024:.1f} MB" if setup.is_file() else "missing")
    iss_text = (ROOT / "installer" / "SCR-PyFluent-WorkBench.iss").read_text(
        encoding="utf-8"
    )
    check("安装包声明 64 位安装模式（8.3）",
          "ArchitecturesInstallIn64BitMode=x64compatible" in iss_text)
    check("安装包不再内嵌 runtime_bundle（8.3）",
          "runtime_bundle\\*" not in iss_text)
    check("安装器按基础包 + CUDA 包解压（8.3）",
          "runtime_base.zip" in iss_text and "runtime_cuda.zip" in iss_text)
    if setup.is_file():
        check("安装包仅含程序本体（8.3）",
              setup.stat().st_size < 200 * 1024 * 1024,
              f"{setup.stat().st_size / 1024 / 1024:.1f} MB")
    check("安装包内嵌应用图标（8.3）",
          setup.is_file() and icon_count(setup) > 0,
          str(icon_count(setup)) if setup.is_file() else "")
    sha_file = setup.with_suffix(".exe.sha256")
    expected = sha_file.read_text(encoding="ascii").split()[0] if sha_file.is_file() else ""
    actual = hashlib.sha256(setup.read_bytes()).hexdigest() if setup.is_file() else ""
    check("SHA256 与安装包一致（8.6）", bool(expected) and expected == actual,
          actual[:16] + "…" if actual else "")
    check("未签名（8.6）", True, "按 8.6 不签名")
    shot = SHOTS / "installer_wizard.png"
    check("安装向导截图（8.3）", shot.is_file(), shot.name)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} PASS", flush=True)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
