# -*- coding: utf-8 -*-
"""阶段二补充验证：B 方案真实离线 wheel 安装（6.4）。"""
import shutil
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.plugins import deps  # noqa: E402

lines = []
ok = True


def check(label, cond, detail=""):
    global ok
    ok &= bool(cond)
    lines.append(f"[{'PASS' if cond else 'FAIL'}] {label} {detail}")


def build_wheel(target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    meta = (
        "Metadata-Version: 2.1\n"
        "Name: demo-pkg\n"
        "Version: 1.0.0\n"
    )
    wheel_meta = (
        "Wheel-Version: 1.0\n"
        "Generator: pfwb-test\n"
        "Root-Is-Purelib: true\n"
        "Tag: py3-none-any\n"
    )
    record = (
        "demo_pkg/__init__.py,,\n"
        "demo_pkg-1.0.0.dist-info/METADATA,,\n"
        "demo_pkg-1.0.0.dist-info/WHEEL,,\n"
        "demo_pkg-1.0.0.dist-info/RECORD,,\n"
    )
    with zipfile.ZipFile(target, "w") as zf:
        zf.writestr("demo_pkg/__init__.py", "VALUE = 42\n")
        zf.writestr("demo_pkg-1.0.0.dist-info/METADATA", meta)
        zf.writestr("demo_pkg-1.0.0.dist-info/WHEEL", wheel_meta)
        zf.writestr("demo_pkg-1.0.0.dist-info/RECORD", record)


tmp = Path(tempfile.mkdtemp(prefix="pfwb_deps_"))
plugin = tmp / "demo_plugin"
plugin.mkdir()
(plugin / "manifest.json").write_text("{}", encoding="utf-8")
(plugin / "main.py").write_text("", encoding="utf-8")

check("无 wheels 时跳过安装", deps.install_offline(plugin) is False)

build_wheel(plugin / "wheels" / "demo_pkg-1.0.0-py3-none-any.whl")
check("识别到自带 wheels", deps.has_wheels(plugin))

installed = deps.install_offline(plugin)
check("离线安装返回成功", installed)
check("安装到插件 deps 目录", (deps.deps_dir(plugin) / "demo_pkg" / "__init__.py").is_file())

deps.ensure_on_path(plugin)
import demo_pkg  # noqa: E402

check("deps 挂到 sys.path 后可导入", demo_pkg.VALUE == 42)
site_packages = Path(sysconfig.get_paths()["purelib"])
check("主 venv 未被写入 demo-pkg",
      not (site_packages / "demo_pkg").exists()
      and not list(site_packages.glob("demo_pkg-*.dist-info")))

# 冲突检测：只比较包名，不比较版本
hit = deps.conflicts(["numpy>=1.20", "demo-pkg==1.0"],
                     builtin={"numpy", "demo-pkg"})
check("冲突检测只认包名", hit == ["demo-pkg", "numpy"], f"{hit}")

sys.path[:] = [p for p in sys.path if str(deps.deps_dir(plugin)) != p]
sys.modules.pop("demo_pkg", None)
shutil.rmtree(tmp, ignore_errors=True)

print("\n".join(lines))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
