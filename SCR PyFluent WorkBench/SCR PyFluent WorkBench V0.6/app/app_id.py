# -*- coding: utf-8 -*-
"""Windows 任务栏身份（设计文档 8.2 / 8.6）。

未设置 AppUserModelID 时，Windows 会把脚本进程归到 python.exe 分组，
任务栏显示 Python 图标而不是应用图标。
"""
import sys

APP_USER_MODEL_ID = "SCR.PyFluent.WorkBench"


def set_app_user_model_id():
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            APP_USER_MODEL_ID
        )
    except Exception:  # noqa: BLE001
        pass
