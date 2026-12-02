# -*- coding: utf-8 -*-
"""顶层窗口防 GC 注册表（根治性修复）。

背景：PySide6 中，无 C++ 父对象的顶层 QWidget 由 Python 侧拥有。
若它只被局部变量持有（如 `w = MainWindow()` 后函数返回），
Python GC 会连带销毁底层 C++ 窗口——表现为"窗口莫名关闭、
整个应用跟着退出"，且不抛任何异常，极难排查。

用法：所有顶层窗口在 __init__ 末尾调用 `keep_alive(self)`。
窗口 destroyed 时自动注销，正常关闭不滞留内存；重复调用幂等。
"""
from PySide6.QtCore import QObject

_ALIVE: dict[int, QObject] = {}


def keep_alive(obj: QObject) -> QObject:
    key = id(obj)
    if key in _ALIVE:
        return obj
    _ALIVE[key] = obj
    obj.destroyed.connect(lambda _=None, k=key: _ALIVE.pop(k, None))
    return obj


def alive_count() -> int:
    return len(_ALIVE)
