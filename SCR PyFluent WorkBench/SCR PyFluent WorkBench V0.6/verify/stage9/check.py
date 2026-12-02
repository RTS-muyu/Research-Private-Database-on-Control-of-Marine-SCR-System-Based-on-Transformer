# -*- coding: utf-8 -*-
"""阶段三 7.2 求解器页验证。

覆盖：空状态（5.13）、折叠面板（7.2.4）、迭代/时间步读写、初始化、
运行/暂停/停止、进度条（7.2.6）、残差与质量流量曲线（7.2.2）、
求解中锁定（5.9）、算例信息（7.2.5）、导航结构（7.1）。
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QPixmap  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app.session_manager import SessionManager  # noqa: E402
from app.ui.collapsible import CollapsibleSection  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.solver_page import CaseInfoDialog, RunProgressBar  # noqa: E402
from main import _build_qss  # noqa: E402

STAGE = ROOT / "verify" / "stage9"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def shot(widget, name: str):
    path = SHOTS / name
    ok = widget.grab().save(str(path))
    check(f"截图 {name}", ok)
    return ok


# ---- 假 datamodel ------------------------------------------------------
class Leaf:
    """datamodel 叶子：get_state / 可调用 / 可写。"""

    def __init__(self, value=None):
        self.value = value

    def get_state(self):
        return self.value

    def set_value(self, value):
        self.value = value

    def __call__(self, **kwargs):
        return self.value


class Command:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        return None


class Group:
    """datamodel 分组：属性访问子节点，写属性落到叶子。"""

    def __init__(self, **children):
        self.__dict__["_children"] = children

    def __getattr__(self, name):
        children = self.__dict__.get("_children", {})
        if name in children:
            return children[name]
        raise AttributeError(name)

    def __setattr__(self, name, value):
        children = self.__dict__.get("_children", {})
        child = children.get(name)
        if isinstance(child, Leaf):
            child.set_value(value)
            return
        self.__dict__[name] = value


class Model:
    def __init__(self, enabled: bool):
        self._enabled = enabled

    def enabled(self):
        return self._enabled


class NamedGroup(Group):
    def __init__(self, names):
        super().__init__()
        self.__dict__["_names"] = list(names)

    def get_object_names(self):
        return self._names


class FakeMonitors:
    def __init__(self):
        x = list(range(1, 51))
        self._data = {
            "residual": (
                x,
                {
                    "continuity": [10 ** (-0.1 * i) for i in range(50)],
                    "x-velocity": [10 ** (-0.09 * i) for i in range(50)],
                },
            ),
            "mass-flow-inlet": (
                x,
                {
                    "inlet": [0.5 + 0.001 * i for i in range(50)],
                    "outlet": [-0.5 - 0.001 * i for i in range(50)],
                },
            ),
        }

    def get_monitor_set_names(self):
        return list(self._data)

    def get_monitor_set_data(self, name):
        return self._data[name]


class FakeSession:
    def __init__(self, transient=False, iterations=250, dt=0.005, steps=40):
        self.iterate_cmd = Command()
        # run-calculation 同时承载设置叶子与动作命令（与真实 datamodel 一致）
        self.rc = Group(
            iter_count=Leaf(iterations),
            transient_controls=Group(
                type=Leaf("transient" if transient else "steady"),
                time_step_count=Leaf(steps),
                time_step_size=Leaf(dt),
                max_iter_per_time_step=Leaf(20),
                total_time_step_count=Leaf(steps),
            ),
            iterate=self.iterate_cmd,
            interrupt=Command(),
            is_active=Leaf(False),
        )
        self.solution = Group(
            run_calculation=self.rc,
            initialization=Group(
                hybrid_initialize=Command(),
                standard_initialize=Command(),
            ),
        )
        self.read_cmd = Command()
        self.write_cmd = Command()
        flags = {"energy": True, "viscous": True, "multiphase": False}
        models = Group(**{k: Model(v) for k, v in flags.items()})
        models.__dict__["_children"]["child_names"] = list(flags)
        materials = Group(fluid=NamedGroup(["air"]))
        materials.__dict__["_children"]["child_names"] = ["fluid"]
        bc = Group(
            velocity_inlet=NamedGroup(["inlet"]), wall=NamedGroup(["wall"])
        )
        bc.__dict__["_children"]["child_names"] = ["velocity_inlet", "wall"]
        self.settings = Group(
            solution=self.solution,
            file=Group(read_data=self.read_cmd, write_data=self.write_cmd),
            mesh=Group(check=Leaf("Domain extents: x: [-1, 1], y: [-1, 1]")),
            setup=Group(
                general=Group(solver=Group(
                    time=Leaf("transient" if transient else "steady"),
                )),
                models=models,
                materials=materials,
                boundary_conditions=bc,
            ),
        )
        self.monitors = FakeMonitors()

    def is_active(self):
        return True

    def exit(self):
        pass


class EmptySession:
    """已连接但未加载算例：求解设置不可读。"""

    class _Settings:
        def __getattr__(self, name):
            raise RuntimeError("no case loaded")

    settings = _Settings()

    def is_active(self):
        return True

    def exit(self):
        pass


TARGET = {"ip": "127.0.0.1", "port": 54321, "password": "x"}


def info(**extra):
    base = {"version": "2025 R1", "ip": "127.0.0.1", "port": 54321,
            "password": "x", "pid": 1234}
    base.update(extra)
    return base


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_build_qss())

    manager = SessionManager()
    w = MainWindow(manager)
    w.resize(1200, 720)
    w.show()
    QTest.qWait(250)
    solver = w.solver_page

    # ---- 7.1 导航与默认页 ----
    check(
        "导航结构（7.1）",
        [b._text for b in w._nav_buttons]
        == ["求解器", "面活动配置", "第三方插件", "设置"],
        str([b._text for b in w._nav_buttons]),
    )
    check("默认停在求解器页", w.stack.currentWidget() is w.pages["求解器"])
    check(
        "插件宿主嵌入求解器页（6.5）",
        w.plugin_host.parent() is solver and solver.plugin_slot.count() == 1,
    )

    # ---- 5.13 未连接空状态 ----
    check(
        "未连接空状态（5.13）",
        solver.empty.isVisible()
        and not solver.body.isVisible()
        and solver.empty_title.text() == "未连接 Fluent",
        solver.empty_title.text(),
    )
    check("未连接时不显示进度条", not solver.progress.isVisible())
    check("未连接时隐藏 data 操作", not solver.actions.isVisible())
    shot(w, "solver_empty.png")

    # ---- 5.13 已连接未加载算例 ----
    manager.attach(EmptySession(), info(), owned=False, target=TARGET)
    QTest.qWait(120)
    check(
        "未加载算例空状态（5.13）",
        solver.empty.isVisible()
        and solver.empty_title.text() == "尚未加载算例"
        and "FLU" in solver.empty_hint.text(),
        solver.empty_hint.text(),
    )
    check("空算例判定 has_case=False", solver.api.has_case() is False)
    shot(w, "solver_no_case.png")

    # ---- 7.2.4 稳态算例 ----
    fake = FakeSession()
    manager.attach(fake, info(), owned=False, target=TARGET)
    QTest.qWait(150)
    check(
        "加载算例后渲染主体",
        solver.body.isVisible() and not solver.empty.isVisible()
        and solver.progress.isVisible() and solver.actions.isVisible(),
    )
    sections = solver.findChildren(CollapsibleSection)
    titles = [s.header.findChild(QLabel).text() for s in sections]
    check(
        "折叠面板四组（7.2.4）",
        titles == ["迭代次数 / 时间步", "初始化", "运行控制", "监测"],
        str(titles),
    )
    check(
        "稳态显示迭代次数",
        solver.steady_row.isVisible() and not solver.transient_row.isVisible(),
    )
    check("迭代次数读取自 Fluent", solver.iter_spin.value() == 250,
          str(solver.iter_spin.value()))
    check(
        "残差曲线有数据",
        len(solver.residual_chart._x) == 50
        and len(solver.residual_chart._series) == 2,
        f"{len(solver.residual_chart._x)} 点 / "
        f"{len(solver.residual_chart._series)} 条",
    )
    check("残差用对数纵轴", solver.residual_chart._log is True)
    check("质量流量默认显示", solver.mass_card.isVisible())
    shot(w, "solver_steady.png")

    # ---- 7.2.4 写入迭代次数 ----
    solver.iter_spin.setValue(300)
    solver._apply_iteration_settings()
    check("迭代次数写回 Fluent", fake.rc.iter_count.value == 300,
          str(fake.rc.iter_count.value))

    # ---- 质量流量（默认启用，不再需要勾选） ----
    solver._refresh_charts()
    QTest.qWait(80)
    check(
        "质量流量有数据",
        solver.mass_card.isVisible() and len(solver.mass_chart._x) == 50,
    )
    check("质量流量用线性纵轴", solver.mass_chart._log is False)
    shot(w, "solver_mass.png")

    # ---- 7.2.4 运行控制 ----
    solver.iter_spin.setValue(250)
    solver.run_btn.click()
    QTest.qWait(400)
    check("开始求解调用 iterate", fake.iterate_cmd.calls == [{"iter_count": 250}],
          str(fake.iterate_cmd.calls))
    check("求解结束后解锁", solver.run_btn.isEnabled() and not manager.is_solving())
    check(
        "进度条完成态（7.2.6）",
        solver.progress.right.text() == "已完成 · 250 / 250"
        and solver.progress.bar.value() == 1000,
        solver.progress.right.text(),
    )

    # ---- 5.9 求解中锁定 ----
    manager.set_solving(True)
    QTest.qWait(50)
    check(
        "求解中锁定操作（5.9）",
        not solver.run_btn.isEnabled()
        and not solver.init_btn.isEnabled()
        and not solver.iter_spin.isEnabled()
        and not solver.import_btn.isEnabled()
        and not solver.export_btn.isEnabled(),
    )
    solver.progress.set_status(120, 250, False, "running", "01:20")
    QTest.qWait(100)
    shot(w, "solver_running.png")
    manager.set_solving(False)
    QTest.qWait(50)
    check(
        "求解结束恢复操作",
        solver.run_btn.isEnabled() and solver.iter_spin.isEnabled()
        and solver.init_btn.isEnabled(),
    )

    # ---- 进度条状态文案 ----
    pb = RunProgressBar()
    pb.set_status(0, 100, False, "idle")
    idle_ok = pb.bar.value() == 0 and pb.right.text() == "未运行"
    pb.set_status(50, 100, False)
    mid_ok = pb.bar.value() == 500
    pb.set_status(30, 100, True, "paused")
    paused_ok = pb.right.text() == "已暂停 · 30 / 100"
    pb.set_status(30, 100, False, "stopped")
    stopped_ok = pb.right.text() == "已停止 · 30 / 100"
    pb.set_status(30, 100, True, "running", "02:00")
    eta_ok = "预计剩余 02:00" in pb.right.text()
    check(
        "进度条状态与百分比",
        idle_ok and mid_ok and paused_ok and stopped_ok and eta_ok,
        f"idle={idle_ok} mid={mid_ok} paused={paused_ok} "
        f"stopped={stopped_ok} eta={eta_ok}",
    )

    # ---- 折叠交互 ----
    solver.iter_section.set_expanded(False)
    QTest.qWait(300)
    check(
        "折叠面板可收起",
        not solver.iter_section.is_expanded()
        and not solver.iter_section.body.isVisible(),
    )
    shot(w, "solver_collapsed.png")
    solver.iter_section.set_expanded(True)
    QTest.qWait(300)
    check("折叠面板可展开", solver.iter_section.is_expanded()
          and solver.iter_section.body.isVisible())

    # ---- 7.2.4 瞬态算例 ----
    tfake = FakeSession(transient=True, dt=0.005, steps=40)
    manager.attach(tfake, info(), owned=False, target=TARGET)
    QTest.qWait(150)
    check(
        "瞬态显示时间步与步数",
        solver.transient_row.isVisible() and not solver.steady_row.isVisible(),
    )
    check(
        "时间步长/步数读取自 Fluent",
        abs(solver.dt_spin.value() - 0.005) < 1e-9
        and solver.step_spin.value() == 40,
        f"{solver.dt_spin.value()} / {solver.step_spin.value()}",
    )
    check("瞬态横轴为时间步", solver.residual_chart._x_label == "时间步")
    shot(w, "solver_transient.png")

    # ---- 7.2.5 算例信息 ----
    info_data = solver.api.case_info()
    check(
        "算例信息-模型",
        "energy" in info_data["模型"] and "viscous" in info_data["模型"]
        and "multiphase" not in info_data["模型"],
        info_data["模型"],
    )
    check(
        "算例信息-材料/边界",
        info_data["材料"] == "air" and info_data["边界条件"] == "inlet、wall",
        f"{info_data['材料']} / {info_data['边界条件']}",
    )
    check("算例信息-时间类型", info_data["时间类型"] == "瞬态")
    dlg = CaseInfoDialog(info_data, r"D:\work\case01\FLU\case.cas.h5", w)
    dlg.show()
    QTest.qWait(120)
    shot(dlg, "solver_info.png")
    dlg.close()

    # ---- 曲线绘制（对数刻度） ----
    solver.residual_chart.resize(520, 260)
    pix = QPixmap(520, 260)
    solver.residual_chart.render(pix)
    check("残差曲线可绘制", not pix.isNull() and pix.width() == 520)

    # ---- 日志 ----
    lines = ["# 阶段三 7.2 求解器页验证", "", "| 检查项 | 结果 | 详情 |",
             "| --- | --- | --- |"]
    for name, ok, detail in results:
        lines.append(f"| {name} | {'通过' if ok else '**失败**'} | {detail} |")
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}",
              "", "截图：" + " / ".join(sorted(p.name for p in SHOTS.glob("*.png")))]
    (STAGE / "log.md").write_text("\n".join(lines), encoding="utf-8")

    w._force_close = True
    w.tray.hide()
    w.close()
    app.quit()
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
