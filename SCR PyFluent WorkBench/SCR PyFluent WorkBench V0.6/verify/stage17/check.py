# -*- coding: utf-8 -*-
"""V0.6 修复验证。

覆盖：
1. 工程目录记忆（.cas 文件规范成 FLU 文件夹）
2. 瞬态进度只显示物理时间步，不混入残差迭代号
3. 求解 / 脚本执行期间界面线程不被 Fluent 查询阻塞
4. 无边框窗口最大化不覆盖任务栏
5. 瞬态每步最大迭代次数的读写
"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from app import project_file  # noqa: E402
from app.session_manager import SessionManager  # noqa: E402
from app.ui.config_dialog import SolveConfigDialog  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from main import _build_qss  # noqa: E402

STAGE = ROOT / "verify" / "stage17"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


# ---- 假 datamodel ------------------------------------------------------
class Leaf:
    def __init__(self, value=None):
        self.value = value

    def get_state(self):
        return self.value

    def set_value(self, value):
        self.value = value

    def __call__(self, **kwargs):
        return self.value


class Group:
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


class NamedGroup(Group):
    def __init__(self, names):
        super().__init__()
        self.__dict__["_names"] = list(names)

    def get_object_names(self):
        return self._names


class SlowMonitors:
    """残差查询耗时 0.4 s：模拟 Fluent 忙时的阻塞查询。"""

    def __init__(self, delay=0.4):
        self.delay = delay
        self.calls = 0

    def get_monitor_set_names(self):
        return ["residual"]

    def get_monitor_set_data(self, name):
        self.calls += 1
        time.sleep(self.delay)
        x = list(range(1, 101))
        return x, {"continuity": [10 ** (-0.01 * i) for i in x]}


class DualTimeCommand:
    """模拟 dual_time_iterate：每步耗时 0.4 s，并推进 time-step。"""

    def __init__(self, session):
        self.session = session
        self.calls = []

    def __call__(self, count, max_iter):
        self.calls.append((count, max_iter))
        for _ in range(int(count)):
            time.sleep(0.4)
            self.session.step += 1


class FakeSession:
    def __init__(self, transient=True):
        self.step = 0
        self.monitors = SlowMonitors()
        self.rc = Group(
            iter_count=Leaf(100),
            transient_controls=Group(
                type=Leaf("transient"),
                time_step_count=Leaf(3),
                time_step_size=Leaf(0.1),
                max_iter_per_time_step=Leaf(20),
            ),
        )
        self.dual_time = DualTimeCommand(self)
        self.tui = Group(solve=Group(dual_time_iterate=self.dual_time))
        self.settings = Group(
            setup=Group(
                general=Group(solver=Group(time=Leaf(
                    "unsteady-2nd-order" if transient else "steady"
                ))),
                boundary_conditions=NamedGroup([]),
            ),
            solution=Group(
                run_calculation=self.rc,
                initialization=Group(hybrid_initialize=lambda: None),
            ),
        )

    def rp_vars(self, name):
        if name == "time-step":
            return self.step
        if name == "flow-time":
            return round(0.1 * self.step, 6)
        raise RuntimeError(name)

    def is_active(self):
        return True

    def exit(self):
        pass


TARGET = {"ip": "127.0.0.1", "port": 54321, "password": "x"}


def info(**extra):
    base = {"version": "2025 R1", "ip": "127.0.0.1", "port": 54321,
            "password": "x", "pid": 1234, "case_loaded": True}
    base.update(extra)
    return base


def shot(widget, name: str):
    ok = widget.grab().save(str(SHOTS / name))
    check(f"截图 {name}", ok)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_build_qss())
    tmp = Path(tempfile.mkdtemp(prefix="pfwb_v06_"))

    manager = SessionManager()
    w = MainWindow(manager)
    w.resize(1200, 720)
    w.show()
    QTest.qWait(250)

    # ---- 1. 工程目录记忆 ----
    flu = tmp / "dp0" / "FLTG" / "Fluent"
    flu.mkdir(parents=True)
    case = flu / "FLTG-0.cas.h5"
    case.write_text("x", encoding="utf-8")
    check("工程路径规范化：.cas 文件 → 所在文件夹",
          project_file.folder_of(str(case)) == str(flu),
          project_file.folder_of(str(case)))
    check("工程路径规范化：文件夹原样保留",
          project_file.folder_of(str(flu)) == str(flu))

    dlg = SolveConfigDialog(w, {"case_path": str(case)})
    check("配置界面回填 FLU 文件夹而不是 .cas",
          dlg.case_edit.text() == str(flu)
          and dlg._validate() and dlg.ok_btn.isEnabled(),
          dlg.case_edit.text())
    dlg.close()

    fake = FakeSession(transient=True)
    manager.attach(fake, info(case_path=str(case)), owned=False, target=TARGET)
    QTest.qWait(150)
    project_path = tmp / "case01.pfwb"
    w._write_project(str(project_path))
    saved = project_file.read(str(project_path))
    check("保存工程记录 FLU 文件夹",
          saved["fluent_project"] == str(flu), saved["fluent_project"])
    w.project_fluent_path = ""
    check("重新加载工程恢复合法路径",
          w.load_project(str(project_path))
          and w.project_fluent_path == str(flu),
          w.project_fluent_path)
    check("工程求解设置含每步最大迭代",
          saved["solver"].get("max_iter_per_time_step") == 20,
          str(saved["solver"].get("max_iter_per_time_step")))

    # ---- 2 / 3. 瞬态进度与界面响应 ----
    solver = w.solver_page
    w._switch_page("求解器")
    QTest.qWait(120)
    solver.api = None
    solver.refresh()
    check("瞬态面板显示每步最大迭代",
          solver.transient_row.isVisible()
          and solver.max_iter_spin.isVisible()
          and solver.max_iter_spin.value() == 20,
          str(solver.max_iter_spin.value()))

    label = next(label for label in solver.transient_row.findChildren(QLabel)
                 if label.text() == "每步最大迭代")
    check("每步最大迭代标签完整显示", label.width() >= label.sizeHint().width())

    solver.max_iter_spin.setValue(25)
    solver._apply_iteration_settings()
    check("每步最大迭代写回 Fluent",
          fake.rc.transient_controls.max_iter_per_time_step() == 25,
          str(fake.rc.transient_controls.max_iter_per_time_step()))

    solver._run_total = 3
    solver._run_transient = True
    solver._step_base = 0
    check("瞬态进度换算不使用迭代号",
          solver._progress_value(97) == 3
          and solver._progress_value(2) == 2,
          f"{solver._progress_value(97)} / {solver._progress_value(2)}")

    ticks = {"n": 0}
    timer = QTimer()
    timer.setInterval(50)
    timer.timeout.connect(lambda: ticks.update(n=ticks["n"] + 1))

    solver.step_spin.setValue(3)
    ticks["n"] = 0
    timer.start()
    started = time.time()
    solver.run_btn.click()
    QTest.qWait(1800)
    elapsed = time.time() - started
    timer.stop()
    check("求解期间界面线程保持响应（无阻塞查询）",
          ticks["n"] >= 10,
          f"ticks={ticks['n']} / {elapsed:.2f}s")
    check("瞬态推进使用每步最大迭代",
          fake.dual_time.calls == [(3, 25)], str(fake.dual_time.calls))
    check("瞬态进度按物理时间步结束",
          solver.progress.right.text() == "已完成 · 3 / 3",
          solver.progress.right.text())
    shot(w, "solver_transient_v06.png")

    # 运行中的进度文案只出现时间步
    texts = []
    solver._running = True
    solver._run_total = 3
    solver._run_transient = True
    solver._step_base = 0
    for raw in (0, 1, 2, 3):
        solver._on_poll_tick(raw, ([40], {"continuity": [0.1]}), ([], {}))
        texts.append(solver.progress.right.text())
    check("残差迭代号独立显示、不会覆盖物理时间步",
          solver.progress.iteration.isVisible()
          and solver.progress.iteration.text() == "残差迭代号：40"
          and solver.progress.bar.value() == 1000)
    solver._running = False
    check("运行中进度文案为“第 n / m 步”",
          all(t.startswith("第 ") for t in texts)
          and not any("40" in t for t in texts),
          " | ".join(texts))

    # ---- 4. 最大化不覆盖任务栏 ----
    w._toggle_maximized()
    QTest.qWait(120)
    screen = w.screen() or app.primaryScreen()
    avail = screen.availableGeometry()
    geo = w.geometry()
    check("最大化使用屏幕可用区域",
          w._maximized_manual and geo == avail,
          f"{geo} vs {avail}")
    check("最大化不覆盖任务栏",
          geo.bottom() <= avail.bottom() and geo.top() >= avail.top(),
          f"bottom={geo.bottom()} avail={avail.bottom()}")
    shot(w, "window_maximized_taskbar.png")
    w._toggle_maximized()
    QTest.qWait(120)
    check("恢复后不再处于最大化",
          not w._maximized_manual and w.geometry().bottom() <= avail.bottom())

    # ---- 5. 工程设置往返 ----
    solver.apply_project_settings({"max_iter_per_time_step": 30})
    check("工程设置恢复每步最大迭代",
          solver.max_iter_spin.value() == 30,
          str(solver.max_iter_spin.value()))
    check("project_settings 导出每步最大迭代",
          solver.project_settings().get("max_iter_per_time_step") == 30)

    total = len(results)
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{total} PASS", flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
