# -*- coding: utf-8 -*-
"""软件自定义工程文件（设计文档 7.4）。

JSON 文件，不复制 case 本体；只记录 Fluent 工程路径、面配置与求解设置。
参数数值不落盘，以 Fluent 工程为准。
"""
import json
import os
from pathlib import Path

FORMAT = "pfwb-project"
VERSION = 1
SUFFIX = ".pfwb"
FILE_FILTER = "PyFluent WorkBench 工程 (*.pfwb)"


class ProjectError(Exception):
    """工程文件读写或格式错误。"""


def folder_of(path: str) -> str:
    """把记忆路径规范成 FLU 文件夹。

    历史工程 / 会话信息里可能保存的是定位到的 .cas 文件；
    配置界面要求填写文件夹，这里统一取文件所在目录。
    """
    text = str(path or "").strip()
    if not text:
        return ""
    target = Path(text)
    if target.is_file():
        return str(target.parent)
    return text


def default_solver_settings() -> dict:
    return {
        "iter_count": 100,
        "time_step_size": 0.01,
        "time_step_count": 10,
        "init_method": 0,
        "residual_monitor": True,
        "mass_flow_monitor": False,
    }


def build(fluent_project: str, face_configs: list,
          solver_settings: dict) -> dict:
    return {
        "format": FORMAT,
        "version": VERSION,
        "fluent_project": str(fluent_project or ""),
        "face_configs": list(face_configs or []),
        "solver": dict(solver_settings or {}),
    }


def ensure_suffix(path: str) -> str:
    path = str(path).strip()
    if not path:
        return path
    if Path(path).suffix.lower() != SUFFIX:
        path += SUFFIX
    return path


def write(path: str, data: dict):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    try:
        temp.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp, target)
    except OSError as exc:
        raise ProjectError(f"工程文件写入失败：{exc}") from None
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass


def read(path: str) -> dict:
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ProjectError(f"工程文件读取失败：{exc}") from None
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise ProjectError(f"工程文件不是有效 JSON：{exc}") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectError("不是本软件的工程文件")
    configs = data.get("face_configs")
    if configs is not None and not isinstance(configs, list):
        raise ProjectError("工程文件的面配置格式不正确")
    solver = data.get("solver")
    if solver is not None and not isinstance(solver, dict):
        raise ProjectError("工程文件的求解设置格式不正确")
    return data
