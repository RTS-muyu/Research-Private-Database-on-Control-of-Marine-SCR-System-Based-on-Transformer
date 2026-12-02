# -*- coding: utf-8 -*-
"""Fluent 会话建立（设计文档 4.4.3）。

新建走 `launch_fluent` / `Solver.from_install`，接管走 `Solver.from_connection`。
本阶段（4.4）只实现接管连接；新建启动在 4.6 会话生命周期中接入。
"""
import warnings

from app.serverinfo import LOCAL_HOSTS

# PyFluent 自身只把回环地址当作「本机」；非回环地址会走 allow_remote_host 分支。
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def connect(ip: str, port: int, password: str, timeout_s: int = 180):
    """接管已运行实例（4.4.3）。

    cleanup_on_exit 恒为 False：接管实例不归本软件所有，只能断连、不能杀进程。

    关于 IP：Fluent 写 serverinfo 时可能写本机局域网 IP（如 192.168.x.x），
    并且只监听该地址、不监听回环。此时 PyFluent 会判定为「远程」并要求 TLS 证书。
    本机实例已通过 PID 校验确认为本地，故走 insecure 通道（仅本机、不回环），
    避免为局域网地址配置证书。
    """
    from ansys.fluent.core import Solver

    if ip in _LOOPBACK:
        return Solver.from_connection(
            ip=ip, port=port, password=password, allow_remote_host=False,
        )
    if ip in LOCAL_HOSTS:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return Solver.from_connection(
                ip=ip, port=port, password=password,
                allow_remote_host=True, insecure_mode=True,
            )
    # 真正的远程实例：需要 TLS 证书，本软件暂不支持
    raise RuntimeError(
        f"不支持连接远程实例 {ip}：需要 TLS 证书配置"
    )


CASE_SUFFIXES = (".cas.h5", ".cas", ".msh.h5", ".msh")


def resolve_case_file(folder: str | None) -> str | None:
    """从 Workbench 的 FLU 文件夹定位算例文件（4.3.3）。

    优先 .cas.h5，其次 .cas；找不到返回 None（允许启动空会话）。
    """
    if not folder:
        return None
    from pathlib import Path

    path = Path(folder)
    if path.is_file():
        return str(path)
    if not path.is_dir():
        return None
    for suffix in CASE_SUFFIXES:
        matches = sorted(path.glob(f"*{suffix}"))
        if matches:
            return str(matches[0])
    return None


def _product_version(vnum: int) -> str:
    text = str(vnum)
    return f"{text[:2]}.{text[2]}" if len(text) == 3 else text


def connection_params(session) -> dict | None:
    """从已建立会话提取 ip / port / password（7.3.7 脚本 worker 重连用）。

    新建会话的 manager.info 只有「本机」，worker 必须用真实连接信息
    才能用 Solver.from_connection 建立自己的 gRPC 通道。
    """
    conn = getattr(session, "_fluent_connection", None)
    if conn is None:
        conn = getattr(session, "fluent_connection", None)
    if conn is None:
        return None
    address = str(getattr(conn, "_channel_str", "") or "")
    if ":" not in address:
        return None
    ip, _, port_text = address.rpartition(":")
    try:
        port = int(port_text)
    except ValueError:
        return None
    password = ""
    for key, value in getattr(conn, "_metadata", []) or []:
        if key == "password":
            password = value
            break
    return {"ip": ip, "port": port, "password": password}


def has_case(session) -> bool:
    """判断会话中是否已加载算例（7.2.3 接管已有实例）。

    datamodel 未激活时读取求解设置会抛异常，据此判定空会话。
    """
    from app.solver_api import SolverAPI

    return SolverAPI(session).has_case()


def launch(cfg: dict, version: dict, start_timeout: int = 180):
    """按 4.3 配置启动正式会话（4.3.5 D2a'）。

    显示 Fluent 界面时 cleanup_on_exit=False：软件退出只断连，Fluent 继续运行，
    下次启动可在「接管」中重新接入；隐藏界面时 cleanup_on_exit=True，随软件退出回收。
    """
    from ansys.fluent.core import launch_fluent

    gpu = False
    if cfg.get("gpu"):
        ids = [
            int(x) for x in str(cfg.get("gpu_ids", "")).replace("，", ",")
            .split(",") if x.strip().isdigit()
        ]
        gpu = ids if ids else True

    return launch_fluent(
        product_version=_product_version(version.get("vnum", 251)),
        dimension=cfg.get("dimension", 3),
        precision=cfg.get("precision", "double"),
        processor_count=int(cfg.get("processor_count", 1) or 1),
        gpu=gpu,
        ui_mode="gui" if cfg.get("show_gui") else "hidden_gui",
        cwd=cfg.get("workdir") or None,
        case_file_name=resolve_case_file(cfg.get("case_path")),
        journal_file_names=cfg.get("journal") or None,
        start_timeout=start_timeout,
        cleanup_on_exit=not cfg.get("show_gui"),
    )
