# -*- coding: utf-8 -*-
"""边界面数据访问（设计文档 7.3.2 / 7.3.3 / 7.3.7）。

面 ID 即 Fluent 边界面名称（PyFluent 的 get_object_names 返回名称字符串，
不是整数 zone ID）；面类型与返回值契约完全来自已加载的 case。
写入前校验键名，键名必须落在该面的返回值契约内。
"""
from app.logs import solver_trace
from app.face_config import contract_keys

import re

# 契约键 → (datamodel 分组, 候选叶子名)
# v251 中这些叶子多数是 Group（含 option/value 子节点），少数类型直接是 Real；
# 按候选顺序取第一个「可读/可写」的叶子。速度入口的 gauge_pressure 在常规
# 情况下处于 inactive，其表压实际是 initial_gauge_pressure（超音速/初始表压）。
_VALUE_PATHS = {
    "velocity": ("momentum", ("velocity_magnitude", "velocity",
                              "velocity_components")),
    "pressure": ("momentum", ("initial_gauge_pressure", "gauge_pressure")),
    "temperature": ("thermal", ("temperature", "total_temperature",
                                "backflow_total_temperature")),
    "mass_flow": ("momentum", ("mass_flow_rate",)),
    "flow_rate": ("momentum", ("flowrate_frac",)),
    "heat_flux": ("thermal", ("heat_flux",)),
}

# 面报告类型，长前缀在前，便于把 area_weighted_avg_pressure 解析成
# 报告 area_weighted_avg + 场变量 pressure。
_SURFACE_REPORTS = (
    "area_weighted_avg", "mass_weighted_avg",
    "facet_avg", "facet_min", "facet_max",
    "vertex_avg", "vertex_min", "vertex_max",
    "mass_flow_rate", "volume_flow_rate",
    "integral", "flow_rate", "sum", "area",
)

# Python 风格的场变量名 → Fluent 报告字段名
_FIELD_ALIASES = {
    "velocity_x": "x-velocity",
    "velocity_y": "y-velocity",
    "velocity_z": "z-velocity",
    "velocity_magnitude": "velocity-magnitude",
    "turbulent_kinetic_energy": "turb-kinetic-energy",
    "turbulent_dissipation_rate": "turb-diss-rate",
    "specific_dissipation_rate": "specific-diss-rate",
    "total_temperature": "total-temperature",
    "total_pressure": "total-pressure",
    "heat_flux": "heat-flux",
    "wall_heat_flux": "heat-flux",
    "reference_temperature_at_y_plus": "reference-temperature-at-y+",
}

_NUMBER_RE = re.compile(
    r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?"
)


def _as_float(value):
    """把 surface-integrals 查询结果转成 float；无法解析返回 None。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict):
        for key in ("value", "result", "report_value"):
            if key in value:
                return _as_float(value[key])
        # surface-integrals 返回 {面名: 数值}，取第一个可解析的值
        for item in value.values():
            parsed = _as_float(item)
            if parsed is not None:
                return parsed
        return None
    if isinstance(value, (list, tuple)) and value:
        return _as_float(value[-1])
    if isinstance(value, str):
        numbers = _NUMBER_RE.findall(value)
        if numbers:
            try:
                return float(numbers[-1])
            except ValueError:
                return None
    return None


def _field_name(raw: str) -> str:
    if not raw:
        return ""
    if raw in _FIELD_ALIASES:
        return _FIELD_ALIASES[raw]
    if raw.startswith("species_"):
        return raw[len("species_"):]
    return raw.replace("_", "-")


# 运行时参数：与面参数一样写在脚本函数签名里。
# flow_time 单位秒；稳态或取不到时回退 0。
_RUNTIME_DEFAULTS = {"flow_time": 0.0, "time_step": 0, "iteration": 0}


def _rp_value(session, name: str):
    if session is None:
        return None
    try:
        return session.rp_vars(name)
    except Exception:  # noqa: BLE001
        return None


def _setting_value(session, path: str):
    """按点分路径读取 settings 叶子，失败返回 None。"""
    if session is None:
        return None
    try:
        value = session
        for part in path.split("."):
            value = getattr(value, part)
        return value() if callable(value) else value
    except Exception:  # noqa: BLE001
        return None


def runtime_values(session) -> dict:
    """读取当前物理时间、时间步序号与迭代步数。

    - flow_time：瞬态物理时间（秒），稳态为 0；
    - time_step：当前时间步序号，稳态或取不到为 0；
    - iteration：当前迭代步数，取不到为 0。
    任一变量不可用时回退默认值，不阻断脚本执行。
    """
    flow = _as_float(_rp_value(session, "flow-time"))
    step = _as_float(_rp_value(session, "time-step"))
    solver_time = str(_setting_value(
        session, "settings.setup.general.solver.time"
    ) or "").lower()
    transient = "unsteady" in solver_time or "transient" in solver_time
    if transient:
        # 瞬态下 run-calculation/iter-count 不激活，避免查询它触发控制台报错
        iteration = _as_float(_rp_value(session, "number-of-iterations"))
    else:
        iteration = _as_float(_setting_value(
            session, "settings.solution.run_calculation.iter_count"
        ))
        if iteration is None:
            iteration = _as_float(_rp_value(session, "number-of-iterations"))
    return {
        "flow_time": _RUNTIME_DEFAULTS["flow_time"] if flow is None else flow,
        "time_step": _RUNTIME_DEFAULTS["time_step"] if step is None else int(step),
        "iteration": (
            _RUNTIME_DEFAULTS["iteration"] if iteration is None else int(iteration)
        ),
    }


def surface_value(session, face_id: str, param: str, zone_id: int = 0):
    """按 <报告类型>_<场变量> 计算面报告值；失败返回 None。

    例：mass_flow_rate、area_weighted_avg_pressure、
        mass_weighted_avg_species_o2、sum_heat_flux。
    """
    report = None
    for candidate in _SURFACE_REPORTS:
        if param == candidate or param.startswith(candidate + "_"):
            report = candidate
            break
    if report is None:
        return None
    field = param[len(report):].lstrip("_")
    name = zone_name(session, zone_id) if zone_id else face_id
    try:
        method = getattr(
            session.settings.results.report.surface_integrals,
            "get_" + report,
        )
    except Exception:  # noqa: BLE001
        return None
    try:
        raw = method(
            surface_names=[name],
            cust_vec_func="",
            # 流量/面积类不需要场变量，但 Fluent 仍会校验 report_of，
            # 这里给一个合法占位字段；报告类型本身决定实际计算内容。
            report_of=_field_name(field) if field else "pressure",
            current_domain="mixture",
        )
    except Exception:  # noqa: BLE001
        return None
    return _as_float(raw)


def _boundary_conditions(session):
    return session.settings.setup.boundary_conditions


def _type_groups(session):
    """遍历边界条件下的类型分组；非边界面子节点自动跳过。"""
    bc = _boundary_conditions(session)
    for type_key in getattr(bc, "child_names", []) or []:
        try:
            group = getattr(bc, type_key)
        except Exception:  # noqa: BLE001
            continue
        if hasattr(group, "get_object_names"):
            yield str(type_key), group


def list_faces(session) -> dict:
    """返回 {面 ID: 类型键}，如 {"velocity-inlet-5": "velocity_inlet"}。"""
    faces = {}
    for type_key, group in _type_groups(session):
        try:
            names = group.get_object_names() or []
        except Exception:  # noqa: BLE001
            continue
        for name in names:
            faces[str(name)] = type_key
    return faces


def face_type(session, face_id: str):
    for type_key, group in _type_groups(session):
        try:
            if face_id in (group.get_object_names() or []):
                return type_key
        except Exception:  # noqa: BLE001
            continue
    return None


def _face_node(session, face_id: str, zone_id: int = 0):
    bc = _boundary_conditions(session)
    if not zone_id:
        return bc[face_id]
    name = zone_name(session, zone_id)
    try:
        return bc[name]
    except Exception:  # noqa: BLE001
        # 面被重命名：丢弃缓存，按整数 ID 重新解析当前名称
        _ZONE_NAMES.pop(int(zone_id), None)
        return bc[zone_name(session, zone_id)]


_ZONE_NAMES: dict[int, str] = {}


def face_zones(session) -> dict:
    """返回 {整数 zone ID: {"name": 当前名称, "type_key": 边界类型}}。

    zone ID 来自 fields.solution_variable_info，是重命名后仍稳定的身份；
    仅保留能对应到边界条件设置对象的 zone。
    """
    settings_faces = list_faces(session)
    info = session.fields.solution_variable_info.get_zones_info()
    zones = {}
    for name in info.zone_names:
        type_key = settings_faces.get(str(name))
        if type_key is None:
            continue
        zone = info[name]
        zones[int(zone.zone_id)] = {
            "name": str(name), "type_key": type_key,
        }
    return zones


def zone_name(session, zone_id: int) -> str:
    """按整数 zone ID 解析当前面名称（worker 内缓存，重命名后自动失效）。"""
    zone_id = int(zone_id)
    cached = _ZONE_NAMES.get(zone_id)
    if cached:
        return cached
    zones = face_zones(session)
    if zone_id not in zones:
        raise ValueError(f"Fluent 中不存在边界面 zone ID {zone_id}")
    _ZONE_NAMES[zone_id] = zones[zone_id]["name"]
    return _ZONE_NAMES[zone_id]


def clear_zone_cache():
    """重连到新算例时清空 ID→名称缓存。"""
    _ZONE_NAMES.clear()


def _state(obj):
    if hasattr(obj, "get_state"):
        return obj.get_state()
    return obj


def _leaf_value(obj):
    """Group 型叶子取 value 子节点的状态；Real 型叶子直接取状态。

    注意：PyFluent 的数据模型节点本身可调用（callable 为 True），
    不能用 callable 判断是否为 Group，只能看 value 子节点是否带 get_state。
    先判断 is_active，避免对未激活对象调用 get_state 触发 Fluent 控制台报错。
    """
    try:
        inner = getattr(obj, "value", None)
    except Exception:  # noqa: BLE001
        inner = None
    target = inner if inner is not None and hasattr(inner, "get_state") else obj
    try:
        if hasattr(target, "is_active") and not target.is_active():
            return None
    except Exception:  # noqa: BLE001
        pass
    try:
        return target.get_state()
    except Exception:  # noqa: BLE001
        return None


def _read_attr(node, group: str, attrs: tuple):
    try:
        parent = getattr(node, group) if group else node
    except Exception:  # noqa: BLE001
        return None
    for attr in attrs:
        try:
            obj = getattr(parent, attr)
        except Exception:  # noqa: BLE001
            continue
        value = _leaf_value(obj)
        if value is not None:
            return value
    return None


def _read_species(node):
    try:
        group = node.species.species_mass_fraction
        names = group.get_object_names() or []
    except Exception:  # noqa: BLE001
        return None
    values = {}
    for name in names:
        try:
            values[str(name)] = _leaf_value(group[name].value)
        except Exception:  # noqa: BLE001
            continue
    values = {k: v for k, v in values.items() if v is not None}
    return values or None


def _write_velocity(node, value):
    """速度写入：优先 velocity_magnitude；没有该叶子时接受三分量向量。"""
    try:
        momentum = node.momentum
    except Exception:  # noqa: BLE001
        raise ValueError("该面没有 momentum 分组，不能写入 velocity") from None
    try:
        magnitude = momentum.velocity_magnitude
        inner = getattr(magnitude, "value", None)
        if inner is not None and hasattr(inner, "get_state"):
            if hasattr(magnitude, "option"):
                magnitude.option = "value"
            magnitude.value = value
        else:
            momentum.velocity_magnitude = value
        return
    except Exception:  # noqa: BLE001
        pass
    if isinstance(value, (list, tuple)) and len(value) == 3:
        try:
            momentum.velocity = list(value)
            return
        except Exception:  # noqa: BLE001
            pass
        try:
            components = momentum.velocity_components
            for index, component in enumerate(value):
                components[index].value = component
            return
        except Exception:  # noqa: BLE001
            pass
    raise ValueError(
        "该面没有 velocity_magnitude：velocity 需要 [vx, vy, vz] 三个分量；"
        "只有带 velocity_magnitude 的速度入口才能用标量"
    )


def _write_attr(node, group: str, attrs: tuple, value):
    """按候选叶子写入；Group 型叶子写其 value（先确保常量输入）。"""
    parent = getattr(node, group) if group else node
    errors = []
    for attr in attrs:
        try:
            obj = getattr(parent, attr)
            inner = getattr(obj, "value", None)
            if inner is not None and hasattr(inner, "get_state"):
                # Group 型叶子：先切到常量输入，再写 value 子节点
                try:
                    if hasattr(obj, "option"):
                        obj.option = "value"
                except Exception:  # noqa: BLE001
                    pass
                obj.value = value
            else:
                setattr(parent, attr, value)
            return
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{attr}: {exc}")
    raise ValueError(
        "该面不支持写入该参数：" + "；".join(errors)
    )


def _write_species(node, values):
    if not isinstance(values, dict):
        raise ValueError("species 必须是 {物种名: 质量分数} 字典")
    try:
        group = node.species.species_mass_fraction
    except Exception:  # noqa: BLE001
        raise ValueError("该算例未启用物种，不能写入 species") from None
    names = [str(n) for n in (group.get_object_names() or [])]
    unknown = [str(k) for k in values if str(k) not in names]
    if unknown:
        raise ValueError(
            f"未知物种：{'、'.join(unknown)}；可用物种：{'、'.join(names)}"
        )
    for name, fraction in values.items():
        group[str(name)].value = fraction


def species_names(session, face_id: str, type_key: str,
                  zone_id: int = 0) -> list:
    """该面当前可用的物种名；算例未启用物种时返回空列表。"""
    try:
        node = _face_node(session, face_id, zone_id)
        group = node.species.species_mass_fraction
        return [str(n) for n in (group.get_object_names() or [])]
    except Exception:  # noqa: BLE001
        return []


def face_contract(session, face_id: str, type_key: str,
                  zone_id: int = 0) -> list:
    """返回值契约：类型契约去掉算例未启用的 species。"""
    keys = contract_keys(type_key)
    if "species" in keys and not species_names(
        session, face_id, type_key, zone_id
    ):
        keys.remove("species")
    return keys


def read_face_values(session, face_id: str, type_key: str,
                     zone_id: int = 0, params: list | None = None,
                     keys: list | None = None) -> dict:
    """读取该面的当前值。

    params 非空时，额外计算用户函数签名里声明的面报告参数，
    例如 mass_flow_rate、area_weighted_avg_pressure。
    keys 非空时只读取这些边界契约键，避免为未请求的参数触发
    Fluent 中未激活对象的查询；keys 为 None 时读取全部契约键。
    """
    node = _face_node(session, face_id, zone_id)
    boundary_keys = contract_keys(type_key) if keys is None else list(keys)
    values = {}
    for key in boundary_keys:
        if key not in _VALUE_PATHS and key != "species":
            continue
        if key == "species":
            species = _read_species(node)
            if species is not None:
                values["species"] = species
            continue
        path = _VALUE_PATHS.get(key)
        if path is None:
            continue
        value = _read_attr(node, path[0], path[1])
        if value is not None:
            values[key] = value
    for name in params or []:
        if name in values:
            continue
        value = surface_value(session, face_id, name, zone_id)
        if value is not None:
            values[name] = value
    return values


def write_face_values(session, face_id: str, type_key: str, values: dict,
                      zone_id: int = 0):
    """校验键名后写入 Fluent；返回实际写入的字典。"""
    if not isinstance(values, dict):
        raise ValueError("框1 脚本必须返回字典")
    if not values:
        raise ValueError("框1 脚本返回的字典不能为空")
    allowed = contract_keys(type_key)
    unknown = [str(k) for k in values if k not in allowed]
    if unknown:
        raise ValueError(
            f"返回值包含契约外的键：{'、'.join(unknown)}；"
            f"该面允许：{'、'.join(allowed)}"
        )
    node = _face_node(session, face_id, zone_id)
    for key, value in values.items():
        with solver_trace(f"写入 面={face_id} zone={zone_id} 字段={key} 值={value!r}"):
            if key == "species":
                _write_species(node, value)
                continue
            if key == "velocity":
                _write_velocity(node, value)
                continue
            path = _VALUE_PATHS.get(key)
            if path is None:
                raise ValueError(f"暂不支持写入参数：{key}")
            _write_attr(node, path[0], path[1], value)
    return dict(values)
