# -*- coding: utf-8 -*-
"""求解器 datamodel 安全访问层（设计文档 7.2）。

所有读写都做异常兜底：datamodel 未激活（未加载算例）时返回 None，
界面据此显示空状态，而不是把异常抛到主线程。
"""
from __future__ import annotations

from app.logs import solver_trace


class SolverAPI:
    def __init__(self, session):
        self.session = session
        self._mass_x: list[int] = []
        self._mass_series: dict[str, list[float]] = {}
        self._mass_faces: set[str] = set()

    # ---- 基础访问 ----------------------------------------------------
    def _resolve(self, path: str):
        obj = self.session
        for part in path.split("."):
            obj = getattr(obj, part)
        return obj

    def _value(self, path: str, default=None):
        try:
            obj = self._resolve(path)
            if hasattr(obj, "get_state"):
                return obj.get_state()
            if callable(obj):
                return obj()
            return obj
        except Exception:  # noqa: BLE001
            return default

    def _set(self, path: str, value):
        parent_path, _, leaf = path.rpartition(".")
        parent = self._resolve(parent_path)
        setattr(parent, leaf, value)

    def _call(self, path: str, **kwargs):
        return self._resolve(path)(**kwargs)

    # ---- 状态 --------------------------------------------------------
    def has_case(self) -> bool:
        # 用 setup 的求解类型判断：瞬态下 iter-count 不激活，不能作为判据
        return bool(self.solver_time)

    @property
    def is_transient(self) -> bool:
        # setup.general.solver.time 始终激活；transient-controls 在稳态下不激活
        text = self.solver_time.lower()
        if not text:
            text = str(self._value(
                "settings.solution.run_calculation.transient_controls.type", ""
            )).lower()
        return "transient" in text or "unsteady" in text

    @property
    def solver_time(self) -> str:
        """当前时间推进类型（settings.setup.general.solver.time）。"""
        return str(self._value("settings.setup.general.solver.time", "") or "")

    def set_transient(self, transient: bool):
        """切换稳态 / 瞬态；瞬态优先二阶隐式，旧版本回退到 transient。"""
        values = ("unsteady-2nd-order", "transient") if transient else ("steady",)
        last = None
        for value in values:
            try:
                self._set("settings.setup.general.solver.time", value)
                return
            except Exception as exc:  # noqa: BLE001
                last = exc
        if last is not None:
            raise last

    @property
    def iter_count(self):
        return self._value("settings.solution.run_calculation.iter_count")

    def set_iter_count(self, value: int):
        self._set("settings.solution.run_calculation.iter_count", int(value))

    @property
    def time_step_size(self):
        return self._value(
            "settings.solution.run_calculation.transient_controls.time_step_size"
        )

    def set_time_step_size(self, value: float):
        self._set(
            "settings.solution.run_calculation.transient_controls.time_step_size",
            float(value),
        )

    @property
    def max_iter_per_time_step(self):
        """瞬态下每个时间步的最大内迭代次数。"""
        return self._value(
            "settings.solution.run_calculation.transient_controls."
            "max_iter_per_time_step"
        )

    def set_max_iter_per_time_step(self, value: int):
        self._set(
            "settings.solution.run_calculation.transient_controls."
            "max_iter_per_time_step", int(value)
        )

    @property
    def time_step_count(self):
        # 优先用 GUI「时间步数」对应的 time_step_count；
        # total_time_step_count 只在部分时间推进设置下激活。
        value = self._value(
            "settings.solution.run_calculation.transient_controls.time_step_count"
        )
        if value is None:
            value = self._value(
                "settings.solution.run_calculation."
                "transient_controls.total_time_step_count"
            )
        return value

    def set_time_step_count(self, value: int):
        path = ("settings.solution.run_calculation."
                "transient_controls.time_step_count")
        try:
            self._set(path, int(value))
        except Exception as exc:  # noqa: BLE001
            if "not active" not in str(exc).lower():
                raise
            self._set(
                "settings.solution.run_calculation."
                "transient_controls.total_time_step_count",
                int(value),
            )

    # ---- 操作 --------------------------------------------------------
    def initialize(self, method: str):
        name = "hybrid_initialize" if method == "hybrid" else "standard_initialize"
        return self._call(f"settings.solution.initialization.{name}")

    def run(self, count: int):
        """推进 count 个求解单位。

        稳态：count 次迭代；
        瞬态：count 个时间步（每个时间步包含其内部迭代），
        使用 dual_time_iterate，避免把内迭代当成时间步。
        """
        if self.is_transient:
            return self._run_time_steps(count)
        return self._call("settings.solution.run_calculation.iterate",
                          iter_count=int(count))

    def _run_time_steps(self, count: int):
        """瞬态：按 TUI 命令推进 count 个时间步。

        不使用 datamodel 的 8 参数 dual_time_iterate：
        total_time_step_count / total_time / incremental_time 是本次推进的
        终止边界，每步重写会与 Fluent 内部推进状态冲突（现场表现为第 3 步
        Value is not in range (2 #f)），还会把算例的总时间改坏。
        /solve/dual-time-iterate 只接收步数与每步内迭代上限，其余沿用算例设置。
        """
        max_iter = int(self._value(
            "settings.solution.run_calculation.transient_controls."
            "max_iter_per_time_step", 20
        ) or 20)
        count = max(1, int(count))
        with solver_trace(f"瞬态推进 count={count} max_iter={max_iter}"):
            return self.session.tui.solve.dual_time_iterate(count, max_iter)

    def interrupt(self):
        # v251 的 interrupt 只有一个允许值：end of iteration
        return self._call("settings.solution.run_calculation.interrupt",
                          interrupt_at="end of iteration")

    def is_iterating(self) -> bool:
        return bool(self._value(
            "settings.solution.run_calculation.iterating", False
        ))

    def read_data(self, path: str):
        return self._call("settings.file.read_data", file_name=str(path))

    def write_data(self, path: str):
        return self._call("settings.file.write_data", file_name=str(path))

    # ---- 监测 --------------------------------------------------------
    def current_time_step(self) -> int:
        """Fluent 当前的物理时间步序号；读不到返回 0。

        rp_vars 的 time-step 是物理步序号，不随内迭代变化，
        进度显示只能用它，不能用残差曲线的迭代号。
        """
        try:
            step = int(float(self.session.rp_vars("time-step")))
        except Exception:  # noqa: BLE001
            return 0
        return step if step >= 0 else 0

    def current_iteration(self) -> int:
        """稳态当前迭代号：取残差监测集最后一个横坐标。"""
        x, _ = self.residual_data()
        if x:
            try:
                return int(x[-1])
            except (TypeError, ValueError):
                return 0
        return 0

    def _monitor_set(self, keyword: str):
        try:
            names = self.session.monitors.get_monitor_set_names()
        except Exception:  # noqa: BLE001
            return None
        for name in names:
            if keyword in str(name).lower():
                return name
        return None

    def monitor_data(self, keyword: str):
        """返回 (x, {series: y})；没有对应监测集时返回空。"""
        name = self._monitor_set(keyword)
        if name is None:
            return [], {}
        try:
            x, series = self.session.monitors.get_monitor_set_data(name)
            return list(x), {k: list(v) for k, v in series.items()}
        except Exception:  # noqa: BLE001
            return [], {}

    def residual_data(self):
        return self.monitor_data("resid")

    def reset_mass_history(self):
        self._mass_x = []
        self._mass_series = {}
        self._mass_faces = set()

    def mass_flow_data(self, faces=None, iteration=None):
        """按面配置返回质量流量曲线。

        faces 为空时回退到 Fluent 内置的 mass 监测集；
        否则对每个面调用 surface-integrals 的 mass_flow_rate，
        不依赖用户在 Fluent 里手工创建报告定义。
        """
        faces = faces or []
        if not faces:
            return self.monitor_data("mass")

        from app import face_io

        current = {}
        for item in faces:
            if isinstance(item, dict):
                face_id = str(item.get("face_id", ""))
                zone_id = int(item.get("zone_id", 0) or 0)
            else:
                face_id, zone_id = str(item), 0
            try:
                name = (face_io.zone_name(self.session, zone_id)
                        if zone_id else face_id)
            except Exception:  # noqa: BLE001
                name = face_id
            value = face_io.surface_value(
                self.session, face_id, "mass_flow_rate", zone_id
            )
            if value is not None:
                current[name] = value
        if not current:
            return self.monitor_data("mass")

        keys = set(current)
        if keys != self._mass_faces:
            self._mass_x = []
            self._mass_series = {}
            self._mass_faces = keys

        if iteration is None:
            if self._mass_x:
                return (list(self._mass_x),
                        {k: list(v) for k, v in self._mass_series.items()})
            return [0], {name: [value] for name, value in current.items()}

        if self._mass_x and self._mass_x[-1] == iteration:
            for series in self._mass_series.values():
                if series:
                    series.pop()
        else:
            self._mass_x.append(iteration)
        for name, value in current.items():
            self._mass_series.setdefault(name, []).append(value)
        for name in list(self._mass_series):
            if name not in current:
                self._mass_series.pop(name)
        return (list(self._mass_x),
                {k: list(v) for k, v in self._mass_series.items()})

    # ---- 算例信息（7.2.5）-------------------------------------------
    def case_info(self) -> dict:
        info = {}
        try:
            text = self._resolve("settings.mesh.check")()
            info["网格"] = (text.strip() if isinstance(text, str) and text.strip()
                          else "网格已加载；详细统计请在 Fluent 控制台执行 mesh/check")
        except Exception:  # noqa: BLE001
            info["网格"] = "网格已加载；详细统计请在 Fluent 控制台执行 mesh/check"

        try:
            models = self._resolve("settings.setup.models")
            enabled = []
            for name in getattr(models, "child_names", []):
                try:
                    child = getattr(models, name)
                    flag = (child.enabled() if hasattr(child, "enabled") else True)
                except Exception:  # noqa: BLE001
                    flag = False
                if flag:
                    enabled.append(name)
            info["模型"] = "、".join(enabled) if enabled else "—"
        except Exception:  # noqa: BLE001
            info["模型"] = "—"

        try:
            # materials 是分组容器（fluid / solid / mixture …），
            # 逐个分组取对象名，跳过 database 分组。
            materials = self._resolve("settings.setup.materials")
            names = []
            for group_name in getattr(materials, "child_names", []) or []:
                if group_name == "database":
                    continue
                try:
                    group = getattr(materials, group_name)
                    for name in group.get_object_names() or []:
                        if name not in names:
                            names.append(name)
                except Exception:  # noqa: BLE001
                    continue
            info["材料"] = "、".join(names) if names else "—"
        except Exception:  # noqa: BLE001
            info["材料"] = "—"

        try:
            # boundary_conditions 同样按类型分组（velocity_inlet / wall …），
            # 逐个分组收集面名称。
            bc = self._resolve("settings.setup.boundary_conditions")
            names = []
            for group_name in getattr(bc, "child_names", []) or []:
                try:
                    group = getattr(bc, group_name)
                    if not hasattr(group, "get_object_names"):
                        continue
                    for name in group.get_object_names() or []:
                        if name not in names:
                            names.append(name)
                except Exception:  # noqa: BLE001
                    continue
            info["边界条件"] = "、".join(names) if names else "—"
        except Exception:  # noqa: BLE001
            info["边界条件"] = "—"

        info["时间类型"] = "瞬态" if self.is_transient else "稳态"
        return info
