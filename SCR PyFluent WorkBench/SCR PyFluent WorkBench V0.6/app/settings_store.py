# -*- coding: utf-8 -*-
"""设置持久化（设计文档 4.2.4 / 7.7.9）。

存于 %APPDATA%\\SCR PyFluent WorkBench\\settings.json，每用户独立。
"""
import json
import os
from pathlib import Path

APP_NAME = "SCR PyFluent WorkBench"
SETTINGS_DIR = Path(os.environ.get("APPDATA", ".")) / APP_NAME
SETTINGS_FILE = SETTINGS_DIR / "settings.json"

_DEFAULTS = {
    "last_fluent_version": None,   # 上次使用的版本（4.2.4 默认选中）
    "takeover_config": {},         # 上次接管时手动指定的工作目录 / FLU 文件夹
    "close_behavior": "tray",      # 7.7.2 关闭按钮行为
    "default_workdir": "",         # 7.7.2 默认工作目录
    "plugins_enabled": {},         # 6.2 插件启用状态
    "reduce_motion": False,        # 7.7.8 减弱动效（5.6）
    "last_project": "",            # 7.4 上次工程文件
    "restore_last_project": True,  # 7.7.2 启动时恢复上次工程
    "default_dimension": 3,        # 7.7.3 默认维度
    "default_precision": "double", # 7.7.3 默认精度
    "default_processor_count": 1,  # 7.7.3 默认核数
    "mirror_url": "",              # 7.7.4 镜像源地址
    "log_retention": 20,           # 7.7.6 日志保留数量
    "script_call_timeout": 10,     # 7.3.9 脚本单次调用超时（秒）
}


def load() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    merged = dict(_DEFAULTS)
    merged.update(data)
    return merged


def save(data: dict):
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def get(key: str, default=None):
    return load().get(key, default)


def set_value(key: str, value):
    data = load()
    data[key] = value
    save(data)
