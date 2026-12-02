# -*- coding: utf-8 -*-
"""失败日志（设计文档 4.5.8）。

路径：%LOCALAPPDATA%\\<软件名>\\logs\\YYYYMMDD-HHMMSS.log
写入时机：任何失败即写，不依赖用户点击；最多保留 20 个文件。
"""
import os
import subprocess
import traceback
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from app import settings_store
from app.settings_store import APP_NAME

MAX_FILES = 20


def log_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home()))
    return base / APP_NAME / "logs"


@contextmanager
def solver_trace(operation):
    path = log_dir() / 'solver-trace.log'

    def record(status):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('a', encoding='utf-8') as stream:
                stream.write(f'{datetime.now().isoformat(timespec="milliseconds")} pid={os.getpid()} {operation} {status}\n')
        except OSError:
            pass

    record('开始')
    try:
        yield
    except Exception as exc:
        record('失败\n' + traceback.format_exc() + (getattr(exc, 'detail', '') or ''))
        raise
    else:
        record('正常返回')


def plugin_log_path() -> Path:
    """插件日志汇入统一文件（6.3 / 7.6.6）。"""
    return log_dir() / "plugins.log"


def append_plugin_log(name: str, level: str, message: str) -> Path:
    """追加一行插件日志；写入失败不得影响插件与界面。"""
    path = plugin_log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fp:
            fp.write(
                f"{datetime.now():%Y-%m-%d %H:%M:%S} [{level}] "
                f"{name}: {message}\n"
            )
    except OSError:
        pass
    return path


def write_failure(phase: str, failure, snapshot: dict | None = None) -> Path:
    """写入一次失败日志，返回文件路径。"""
    directory = log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = directory / f"{now:%Y%m%d-%H%M%S}.log"
    # 同一秒内多次失败时追加序号，避免互相覆盖丢日志
    seq = 2
    while path.exists():
        path = directory / f"{now:%Y%m%d-%H%M%S}-{seq}.log"
        seq += 1

    lines = [
        f"时间：{now:%Y-%m-%d %H:%M:%S}",
        f"阶段：{phase}",
        f"结论：{failure.title}",
        f"建议：{failure.suggestion}",
        f"严重性：{failure.severity}",
        "",
        "## 配置快照",
    ]
    for key, value in (snapshot or {}).items():
        lines.append(f"{key}: {value}")
    lines += [
        "",
        "## 原始异常",
        failure.detail,
        "",
        "## Traceback",
        failure.traceback_text,
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    try:
        keep = int(settings_store.get("log_retention", MAX_FILES) or MAX_FILES)
    except (TypeError, ValueError):
        keep = MAX_FILES
    prune(max(1, keep))
    return path


def prune(keep: int = MAX_FILES):
    """超出保留数量时按时间删除最旧文件。"""
    directory = log_dir()
    if not directory.is_dir():
        return
    files = sorted(
        directory.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    for old in files[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def open_log_folder(path: Path | None = None):
    """用资源管理器打开日志目录，并选中本次日志文件。"""
    directory = log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    if path is not None and path.exists():
        subprocess.run(["explorer", "/select,", str(path)], check=False)
    else:
        subprocess.run(["explorer", str(directory)], check=False)
