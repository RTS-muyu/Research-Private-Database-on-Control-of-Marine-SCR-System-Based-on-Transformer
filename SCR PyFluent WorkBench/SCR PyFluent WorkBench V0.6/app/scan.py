# -*- coding: utf-8 -*-
"""环境扫描（设计文档 4.1，开发态适配）。

打包态走 runtime_bundle → runtime\\venv 的 S0~S6 流程；
开发态（无 runtime_bundle 时）直接校验当前解释器环境。
"""
import importlib
import platform
import sys

REQUIRED_PY = (3, 11)
# (显示名, import 名)：grpcio 的包名与 import 名不同
KEY_DEPS = [
    ("numpy", "numpy"),
    ("grpcio", "grpc"),
    ("pandas", "pandas"),
    ("ansys.units", "ansys.units"),
    ("PySide6", "PySide6"),
]
PYFLUENT_VERSION = "0.43.0"


def _check_interp():
    ok = (
        sys.version_info[:2] == REQUIRED_PY
        and platform.architecture()[0] == "64bit"
    )
    return ok, f"{sys.version_info.major}.{sys.version_info.minor} {platform.architecture()[0]}"


def _check_pyfluent():
    try:
        m = importlib.import_module("ansys.fluent.core")
        ver = getattr(m, "__version__", "?")
        return ver == PYFLUENT_VERSION, ver
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__


def _check_dep(name):
    try:
        m = importlib.import_module(name)
        return True, getattr(m, "__version__", "ok")
    except Exception as exc:  # noqa: BLE001
        return False, type(exc).__name__


def steps():
    """按 4.1.4 的 S2/S3 精神产出 (显示名, 校验函数) 序列。

    校验函数返回 (ok, detail)。
    """
    yield "解释器", _check_interp
    yield "PyFluent", _check_pyfluent
    for label, module in KEY_DEPS:
        yield label, (lambda m=module: _check_dep(m))
    # 4.1.4 S5a：user_wheel 缺失依赖补装（不阻断启动）
    from app import user_wheel
    yield "补充 wheel", user_wheel.check_step
