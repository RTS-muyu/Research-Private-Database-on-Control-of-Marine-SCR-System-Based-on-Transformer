# -*- coding: utf-8 -*-
"""Torch 运行时（CUDA）选装组件。

随包提供 torch / torchvision / torchaudio wheel，默认不安装；
用户在「第三方插件」页打开开关时，由插件加载器离线安装到本目录 deps，
之后主程序与面脚本进程均可 import torch。
"""


def register(ctx):
    try:
        from importlib import metadata
        version = metadata.version("torch")
    except Exception:  # noqa: BLE001
        version = "未知版本"
    ctx.log(f"Torch 运行时已启用（{version}）")
