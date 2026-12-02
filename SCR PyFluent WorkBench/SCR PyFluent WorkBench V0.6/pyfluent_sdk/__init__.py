# -*- coding: utf-8 -*-
"""插件 / 用户脚本公共 SDK（设计文档 6.3）。

插件通过 register(ctx) 拿到 ctx；脚本侧可直接 import pyfluent_sdk，
用 get_session() 取当前会话（未连接返回 None），并复用这里的异常类。

本模块不得 import 主程序内部模块，保证插件只依赖稳定契约。
"""
from typing import Any, Callable, Optional

__version__ = "1.0"

# 类型别名：真实对象是 ansys.fluent.core 的 solver session
Session = Any
EventCallback = Callable[[dict], None]


class SDKError(Exception):
    """SDK 相关错误基类。"""


class NotConnectedError(SDKError):
    """需要已连接会话，但当前未连接。"""


class PluginLoadError(SDKError):
    """插件加载失败。"""


class DependencyConflictError(SDKError):
    """插件依赖与内置包冲突（6.4 冲突约束）。"""


_session_provider: Optional[Callable[[], Optional[Session]]] = None


def set_session_provider(provider: Optional[Callable[[], Optional[Session]]]):
    """由主程序注入会话提供者，插件不应调用。"""
    global _session_provider
    _session_provider = provider


def get_session() -> Optional[Session]:
    """当前已连接的 solver 对象；未连接时返回 None（6.3）。"""
    if _session_provider is None:
        return None
    return _session_provider()


def is_connected() -> bool:
    return get_session() is not None
