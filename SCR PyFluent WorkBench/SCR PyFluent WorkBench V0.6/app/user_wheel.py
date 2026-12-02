# -*- coding: utf-8 -*-
"""user_wheel 补充依赖（设计文档 4.1.4 S5a / 6.9）。

逐个解析 wheel 包名：已装即跳过，缺失的用离线方式补装。
单个失败只记录，不阻断启动。
"""
import subprocess
import sys
from pathlib import Path

from app.plugins.manifest import normalize_package


def user_wheel_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "user_wheel"
    return Path(__file__).resolve().parents[1] / "user_wheel"


def wheel_package(path: Path) -> str:
    """PEP 427：文件名第一段即包名。"""
    return normalize_package(path.name.split("-")[0])


def is_installed(name: str) -> bool:
    from importlib import metadata

    try:
        metadata.distribution(name)
        return True
    except metadata.PackageNotFoundError:
        return False


def ensure_installed(root: Path | None = None,
                     python: str | None = None) -> dict:
    """返回 {"installed": [...], "skipped": [...], "failed": [(name, reason)]}。"""
    base = Path(root) if root is not None else user_wheel_root()
    result = {"installed": [], "skipped": [], "failed": []}
    if not base.is_dir():
        return result

    for wheel in sorted(base.glob("*.whl")):
        name = wheel_package(wheel)
        if is_installed(name):
            result["skipped"].append(name)
            continue
        cmd = [
            python or sys.executable, "-m", "pip", "install",
            "--disable-pip-version-check", "--no-index",
            "--find-links", str(base), str(wheel),
        ]
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8",
                errors="replace", timeout=180,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            result["failed"].append((name, str(exc)))
            continue
        if proc.returncode == 0:
            result["installed"].append(name)
        else:
            tail = "\n".join(
                (proc.stderr or proc.stdout or "").splitlines()[-4:]
            )
            result["failed"].append((name, tail))
    return result


def check_step():
    """环境扫描 S5a：无目录时直接通过。"""
    base = user_wheel_root()
    if not base.is_dir():
        return True, "无 user_wheel 目录（跳过）"
    res = ensure_installed(base)
    detail = (
        f"补装 {len(res['installed'])} / 跳过 {len(res['skipped'])}"
        f" / 失败 {len(res['failed'])}"
    )
    return True, detail
