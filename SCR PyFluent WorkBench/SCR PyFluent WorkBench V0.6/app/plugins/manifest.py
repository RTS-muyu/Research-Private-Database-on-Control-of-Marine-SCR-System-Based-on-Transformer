# -*- coding: utf-8 -*-
"""插件清单解析与校验（设计文档 6.1 / 6.3）。

manifest.json 必填：name / version / entry / display_name / sdk_version。
校验失败一律抛 ManifestError，message 直接用于界面展示。
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import pyfluent_sdk

from app.version import APP_VERSION

REQUIRED_FIELDS = ("name", "version", "entry", "display_name", "sdk_version")

_PKG_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


class ManifestError(Exception):
    """manifest 不合法。"""


def version_tuple(text: str) -> tuple:
    """把 1.2.3 解析成 (1, 2, 3)；非数字段视为不合法。"""
    parts = str(text).strip().split(".")
    if not parts or any(not p.isdigit() for p in parts):
        raise ValueError(text)
    return tuple(int(p) for p in parts)


def _cmp(a: tuple, b: tuple) -> int:
    width = max(len(a), len(b))
    a = a + (0,) * (width - len(a))
    b = b + (0,) * (width - len(b))
    return (a > b) - (a < b)


def parse_requires(value) -> list[str]:
    """requires 支持 ["numpy>=1.0"] 或 {"numpy": ">=1.0"}，统一成展示字符串。"""
    if value is None:
        return []
    if isinstance(value, dict):
        return [f"{k}{v}" if v else str(k) for k, v in value.items()]
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            if isinstance(item, dict):
                out += parse_requires(item)
            elif isinstance(item, str) and item.strip():
                out.append(item.strip())
            else:
                raise ManifestError("requires 只能包含字符串或对象")
        return out
    raise ManifestError("requires 必须是列表或对象")


def require_name(spec: str) -> str:
    m = _PKG_RE.match(spec)
    if not m:
        raise ManifestError(f"无法解析依赖名：{spec}")
    return m.group(1)


def normalize_package(name: str) -> str:
    """PEP 503 归一化：仅比较包名，不比较版本（6.4）。"""
    return re.sub(r"[-_.]+", "-", name).lower()


@dataclass
class Manifest:
    name: str
    version: str
    entry: str
    display_name: str
    sdk_version: str
    author: str = ""
    description: str = ""
    icon: str = ""
    requires: list[str] = field(default_factory=list)
    min_app_version: str = ""
    default_enabled: bool = True
    wheels_source: str = ""
    probe_import: str = ""
    raw: dict = field(default_factory=dict)
    folder: Path | None = None

    @property
    def entry_path(self) -> Path:
        return self.folder / self.entry

    @property
    def optional_component(self) -> bool:
        """选装组件：随包提供 wheel，打开开关时才安装到插件 deps。"""
        return bool(self.wheels_source and self.probe_import)

    @property
    def wheels_source_path(self) -> Path | None:
        """随包 wheel 目录（相对软件根目录，即 plugins 的上一级）。"""
        if not self.wheels_source or self.folder is None:
            return None
        path = Path(self.wheels_source)
        if path.is_absolute():
            return path
        return self.folder.parent.parent / path

    @property
    def icon_path(self) -> Path | None:
        if not self.icon:
            return None
        return self.folder / self.icon

    def required_packages(self) -> list[str]:
        return [require_name(s) for s in self.requires]


def _text(data: dict, key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"缺少必填字段 {key}")
    return value.strip()


def _safe_relpath(folder: Path, value: str, what: str) -> Path:
    target = (folder / value).resolve()
    try:
        target.relative_to(folder.resolve())
    except ValueError:
        raise ManifestError(f"{what} 不能指向插件目录之外") from None
    return target


def load_manifest(folder: Path) -> Manifest:
    path = folder / "manifest.json"
    if not path.is_file():
        raise ManifestError("缺少 manifest.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise ManifestError("manifest.json 不是 UTF-8 编码") from None
    except json.JSONDecodeError as exc:
        raise ManifestError(f"manifest.json 格式错误：{exc.msg}") from None
    if not isinstance(data, dict):
        raise ManifestError("manifest.json 顶层必须是对象")

    for key in REQUIRED_FIELDS:
        _text(data, key)

    name = _text(data, "name")
    sdk_version = _text(data, "sdk_version")
    try:
        need = version_tuple(sdk_version)
    except ValueError:
        raise ManifestError(f"sdk_version 不合法：{sdk_version}") from None
    if _cmp(need, version_tuple(pyfluent_sdk.__version__)) > 0:
        raise ManifestError(
            f"需要 SDK {sdk_version}，当前软件仅提供 "
            f"{pyfluent_sdk.__version__}，请升级软件或联系插件作者"
        )

    min_app = str(data.get("min_app_version") or "").strip()
    if min_app:
        try:
            need_app = version_tuple(min_app)
        except ValueError:
            raise ManifestError(f"min_app_version 不合法：{min_app}") from None
        if _cmp(need_app, version_tuple(APP_VERSION)) > 0:
            raise ManifestError(
                f"需要软件版本 {min_app}，当前为 {APP_VERSION}，请升级软件"
            )

    entry = _text(data, "entry")
    if not entry.lower().endswith(".py"):
        raise ManifestError("entry 必须是 .py 文件")
    entry_path = _safe_relpath(folder, entry, "entry")
    if not entry_path.is_file():
        raise ManifestError(f"入口文件不存在：{entry}")

    default_enabled = data.get("default_enabled", True)
    if not isinstance(default_enabled, bool):
        raise ManifestError("default_enabled 必须是 true 或 false")
    wheels_source = str(data.get("wheels_source") or "").strip()
    probe_import = str(data.get("probe_import") or "").strip()
    if bool(wheels_source) != bool(probe_import):
        raise ManifestError("wheels_source 与 probe_import 必须同时提供")

    icon = str(data.get("icon") or "").strip()
    if icon:
        icon_path = _safe_relpath(folder, icon, "icon")
        if not icon_path.is_file():
            raise ManifestError(f"图标文件不存在：{icon}")

    return Manifest(
        name=name,
        version=_text(data, "version"),
        entry=entry,
        display_name=_text(data, "display_name"),
        sdk_version=sdk_version,
        author=str(data.get("author") or "").strip(),
        description=str(data.get("description") or "").strip(),
        icon=icon,
        requires=parse_requires(data.get("requires")),
        min_app_version=min_app,
        default_enabled=default_enabled,
        wheels_source=wheels_source,
        probe_import=probe_import,
        raw=data,
        folder=folder,
    )
