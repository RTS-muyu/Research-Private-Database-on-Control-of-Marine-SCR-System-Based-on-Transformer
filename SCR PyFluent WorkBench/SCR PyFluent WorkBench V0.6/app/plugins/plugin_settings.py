# -*- coding: utf-8 -*-
"""插件私有配置（设计文档 6.3 ctx.settings）。

持久化在插件目录内 settings.json，与主程序设置分离。
"""
import json
import threading
from pathlib import Path


class PluginSettings:
    def __init__(self, folder: Path):
        self._folder = Path(folder)
        self._file = self._folder / "settings.json"
        self._lock = threading.RLock()
        self._data = self._read()

    def _read(self) -> dict:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _write(self):
        try:
            self._file.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def all(self) -> dict:
        with self._lock:
            return dict(self._data)

    def get(self, key: str, default=None):
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: str, value):
        with self._lock:
            self._data[key] = value
            self._write()

    def update(self, values: dict):
        with self._lock:
            self._data.update(values)
            self._write()

    def delete(self, key: str):
        with self._lock:
            self._data.pop(key, None)
            self._write()
