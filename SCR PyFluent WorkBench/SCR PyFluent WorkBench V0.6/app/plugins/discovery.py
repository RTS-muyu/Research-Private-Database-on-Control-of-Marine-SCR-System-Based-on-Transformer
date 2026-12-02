# -*- coding: utf-8 -*-
"""插件发现（设计文档 6.1 / 6.2）。

只扫描 plugins 下一层子文件夹；含合法 manifest.json 才算插件。
目录名字母序；name 重复时全部拒绝加载并提示。
"""
import sys
from dataclasses import dataclass
from pathlib import Path

from app.plugins.manifest import Manifest, ManifestError, load_manifest


@dataclass
class Discovered:
    folder: Path
    manifest: Manifest | None = None
    error: str = ""

    @property
    def ok(self) -> bool:
        return self.manifest is not None and not self.error


def plugins_root() -> Path:
    """<软件安装目录>\\plugins；开发态取项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "plugins"
    return Path(__file__).resolve().parents[2] / "plugins"


def scan(root: Path | None = None) -> list[Discovered]:
    base = Path(root) if root is not None else plugins_root()
    if not base.is_dir():
        return []

    found: list[Discovered] = []
    for folder in sorted(base.iterdir(), key=lambda p: p.name.casefold()):
        if not folder.is_dir():
            continue
        if not (folder / "manifest.json").is_file():
            continue        # 无 manifest 的子文件夹不算插件
        try:
            found.append(Discovered(folder, load_manifest(folder)))
        except ManifestError as exc:
            found.append(Discovered(folder, None, str(exc)))
        except Exception as exc:  # noqa: BLE001  扫描失败不得中断启动
            found.append(Discovered(
                folder, None, f"读取 manifest 失败：{type(exc).__name__}: {exc}"
            ))

    # 同名冲突：双方都拒绝（6.1）
    by_name: dict[str, list[Discovered]] = {}
    for item in found:
        if item.ok:
            by_name.setdefault(item.manifest.name, []).append(item)
    for name, group in by_name.items():
        if len(group) > 1:
            dirs = "、".join(sorted(p.folder.name for p in group))
            for item in group:
                item.error = f"插件名 {name} 重复（{dirs}），已拒绝加载"
    return found
