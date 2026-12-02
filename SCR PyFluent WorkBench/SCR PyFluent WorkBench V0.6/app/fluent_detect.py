# -*- coding: utf-8 -*-
"""Fluent 已安装版本检测（设计文档 4.2.3）。

三渠道互补：AWP_ROOT 环境变量（主）→ 注册表（辅）→ 目录扫描（兜底）。
判定标准：fluent\\ntbin\\win64\\fluent.exe 真实存在才算已安装。
"""
import os
import re
import string
from pathlib import Path

# 版本号映射（4.2.3）
VNUM_TO_NAME = {
    242: "2024 R2",
    251: "2025 R1",
    252: "2025 R2",
    261: "2026 R1",
    271: "2027 R1",
}
# PyFluent 0.43 支持范围（4.2.3）：2024 R2 ~ 2026 R1
SUPPORTED_NAMES = {"2024 R2", "2025 R1", "2025 R2", "2026 R1"}


def fluent_exe_path(root: Path) -> Path:
    return root / "fluent" / "ntbin" / "win64" / "fluent.exe"


def version_name(vnum: int):
    return VNUM_TO_NAME.get(vnum, f"v{vnum}")


def is_supported(vnum: int) -> bool:
    return version_name(vnum) in SUPPORTED_NAMES


def _from_awp_root() -> dict:
    found = {}
    for key, val in os.environ.items():
        m = re.fullmatch(r"AWP_ROOT(\d{3})", key, re.IGNORECASE)
        if not m:
            continue
        root = Path(val)
        if fluent_exe_path(root).is_file():
            found[int(m.group(1))] = root
    return found


def _from_registry() -> dict:
    found = {}
    try:
        import winreg
    except ImportError:
        return found
    for sub in (r"SOFTWARE\ANSYS, Inc.", r"SOFTWARE\WOW6432Node\ANSYS, Inc."):
        try:
            key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub)
        except OSError:
            continue
        i = 0
        while True:
            try:
                name = winreg.EnumKey(key, i)
                i += 1
            except OSError:
                break
            m = re.fullmatch(r"AWP_ROOT(\d{3})", name, re.IGNORECASE)
            if not m:
                continue
            try:
                with winreg.OpenKey(key, name) as nk:
                    val, _ = winreg.QueryValueEx(nk, "")
                root = Path(val)
                if fluent_exe_path(root).is_file():
                    found.setdefault(int(m.group(1)), root)
            except OSError:
                continue
    return found


def _candidate_roots():
    roots = []
    for drive in string.ascii_uppercase:
        d = f"{drive}:\\"
        if not os.path.isdir(d):
            continue
        for rel in ("ANSYS Inc", "SOFTWARE\\ANSYS Inc", "Program Files\\ANSYS Inc"):
            roots.append(Path(d) / rel)
    return roots


def _from_dirscan() -> dict:
    found = {}
    for base in _candidate_roots():
        if not base.is_dir():
            continue
        try:
            for child in base.iterdir():
                m = re.fullmatch(r"v(\d{3})", child.name, re.IGNORECASE)
                if m and child.is_dir() and fluent_exe_path(child).is_file():
                    found.setdefault(int(m.group(1)), child)
        except OSError:
            continue
    return found


def detect() -> list:
    """返回按版本号降序的已安装版本列表。

    每项：{"vnum", "name", "root", "exe", "supported"}
    """
    merged = {}
    for finder in (_from_awp_root, _from_registry, _from_dirscan):
        for vnum, root in finder().items():
            merged.setdefault(vnum, root)
    return [
        {
            "vnum": vnum,
            "name": version_name(vnum),
            "root": root,
            "exe": fluent_exe_path(root),
            "supported": is_supported(vnum),
        }
        for vnum, root in sorted(merged.items(), reverse=True)
    ]


def guess_version_from_path(path: str):
    """4.2.5 版本识别顺序之一：路径正则 \\v2\\d\\d\\。"""
    m = re.search(r"[\\/]v(2\d\d)[\\/]", path, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None


def guess_version_from_build_file(path: str):
    """4.2.5 之二：读取同目录或上级目录的 FLUENT.Build.win64。"""
    p = Path(path)
    for d in (p.parent, *p.parents[:3]):
        f = d / "FLUENT.Build.win64"
        if f.is_file():
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                return None
            m = re.search(r"v(2\d\d)", text)
            if m:
                return int(m.group(1))
    return None
