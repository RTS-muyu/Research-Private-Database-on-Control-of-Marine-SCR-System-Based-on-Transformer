# -*- coding: utf-8 -*-
"""SCR PyFluent WorkBench 引导器（设计文档 8.2.1 / 8.2.2）。

只做一件事：调用 runtime_bundle\\python-3.11\\pythonw.exe boot.py。
自身不导入 PySide6 / PyFluent，由 PyInstaller onedir 打包（upx=False，见 8.6）。
"""
import ctypes
import subprocess
import sys
from pathlib import Path


def app_dir() -> Path:
    """安装目录：onedir 下为 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def boot_targets(root: Path) -> tuple:
    python = root / "runtime_bundle" / "python-3.11" / "pythonw.exe"
    boot = root / "boot.py"
    return python, boot


def _error(message: str):
    try:
        ctypes.windll.user32.MessageBoxW(
            None, message, "SCR PyFluent WorkBench", 0x10
        )
    except Exception:  # noqa: BLE001
        print(message)


def main() -> int:
    root = app_dir()
    python, boot = boot_targets(root)
    missing = [str(path) for path in (python, boot) if not path.is_file()]
    if missing:
        _error("安装不完整，缺少以下文件：\n" + "\n".join(missing)
               + "\n\n请重新安装软件。")
        return 2
    try:
        subprocess.Popen([str(python), str(boot)], cwd=str(root),
                         close_fds=True)
    except OSError as exc:
        _error(f"无法启动内置解释器：\n{exc}")
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
