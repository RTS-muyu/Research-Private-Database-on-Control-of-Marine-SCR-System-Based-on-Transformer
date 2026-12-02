# -*- coding: utf-8 -*-
"""阶段三 7.3-A 面活动配置验证（UI / 模型 / 脚本校验）。

覆盖：空状态（5.13）、未连接 / 未加载算例时 + 置灰（7.3.1）、
面 ID 校验（7.3.2）、卡片显示类型与返回值契约（7.3.3）、
整宽卡片布局（7.3.4）、函数契约展示（7.3.5）、脚本识别规则（7.3.6）、
新建 / 修改 / 删除、每面一个总开关、求解中锁定（5.9）、切页状态保持（5.12）。
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from app import face_io, face_scripts  # noqa: E402
from app.face_config import FaceConfig  # noqa: E402
from app.face_worker import FaceScriptError, FaceScriptModified  # noqa: E402
from app.session_manager import SessionManager  # noqa: E402
from app.ui.face_page import (  # noqa: E402
    FaceIdDialog, FacePage, ScriptModifiedDialog, ScriptViewDialog,
)
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.plugin_widgets import ToggleSwitch  # noqa: E402
from main import _build_qss  # noqa: E402

STAGE = ROOT / "verify" / "stage10"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def shot(widget, name: str):
    ok = widget.grab().save(str(SHOTS / name))
    check(f"截图 {name}", ok)


# ---- 假 datamodel ------------------------------------------------------
class Leaf:
    def __init__(self, value):
        self.value = value

    def get_state(self):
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
            child.value = value
            return
        self.__dict__[name] = value


class Named:
    def __init__(self, mapping):
        self._mapping = mapping

    def get_object_names(self):
        return list(self._mapping)

    def __getitem__(self, name):
        return self._mapping[name]


def _inlet_node(velocity=5.0, pressure=0.0, temperature=300.0,
                species=None, with_species=True):
    children = {
        "momentum": Group(
            velocity_magnitude=Leaf(velocity),
            gauge_pressure=Leaf(pressure),
        ),
        "thermal": Group(temperature=Leaf(temperature)),
    }
    if with_species:
        species = species or {"o2": 0.23, "n2": 0.77}
        children["species"] = Group(
            species_mass_fraction=Named(
                {k: Group(value=Leaf(v)) for k, v in species.items()}
            )
        )
    return Group(**children)


class BoundaryConditions:
    def __init__(self, nodes):
        self._nodes = nodes
        self.child_names = ["velocity_inlet", "wall", "geometry"]

    def __getattr__(self, name):
        if name == "velocity_inlet":
            return Named({
                k: v for k, v in self._nodes.items() if k.startswith("velocity")
            })
        if name == "wall":
            return Named({
                k: v for k, v in self._nodes.items() if k.startswith("wall")
            })
        raise AttributeError(name)

    def __getitem__(self, name):
        return self._nodes[name]


class Command:
    def __init__(self):
        self.calls = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)


class FakeZone:
    def __init__(self, zone_id, name):
        self.zone_id = zone_id
        self.name = name


class FakeZonesInfo:
    def __init__(self, names):
        self._names = names   # {zone_id: 当前名称}

    @property
    def zone_names(self):
        return list(self._names.values())

    def __getitem__(self, name):
        for zone_id, zone_name in self._names.items():
            if zone_name == name:
                return FakeZone(zone_id, zone_name)
        raise KeyError(name)


class FakeSession:
    def __init__(self, with_species=True):
        self.zone_names = {5: "velocity-inlet-5", 3: "wall-3"}
        self.bc = BoundaryConditions({
            "velocity-inlet-5": _inlet_node(with_species=with_species),
            "wall-3": Group(
                thermal=Group(temperature=Leaf(350.0), heat_flux=Leaf(0.0)),
            ),
        })
        self.iterate_cmd = Command()
        self.interrupt_cmd = Command()
        self.solution = Group(
            run_calculation=Group(
                iterate=self.iterate_cmd,
                interrupt=self.interrupt_cmd,
                is_active=Leaf(False),
            ),
        )
        self.fields = Group(
            solution_variable_info=Group(
                get_zones_info=lambda: FakeZonesInfo(self.zone_names)
            )
        )
        self.settings = Group(
            setup=Group(boundary_conditions=self.bc),
            solution=self.solution,
        )

    def is_active(self):
        return True

    def exit(self):
        pass


class EmptySession:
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


class FakeFaceManager:
    """替身：只验证求解器逐迭代调用时序，不启动真实 worker。"""

    def __init__(self):
        self.enabled = True
        self.cycles = 0
        self.fail_at = 0
        self.modified_at = 0
        self.modified = False
        self.started = 0
        self.acknowledged = 0

    def has_enabled(self):
        return self.enabled

    def ensure_started(self):
        self.started += 1

    def acknowledge(self, config):
        self.acknowledged += 1

    def run_cycle(self):
        self.cycles += 1
        if self.modified and self.cycles >= self.modified_at:
            raise FaceScriptModified("脚本已修改，需重启脚本进程")
        if self.fail_at and self.cycles >= self.fail_at:
            raise FaceScriptError("ValueError: boom", "Traceback (most recent call last)")
        return []

    def modified_scripts(self):
        return []

    def forget(self, face_id):
        pass

    def restart_worker(self):
        self.started += 1


def _auto_dialog(face_id: str):
    """把面 ID 弹框的 exec 替换为自动填写并确认。"""
    original = FaceIdDialog.exec

    def fake_exec(self):
        self.edit.setText(face_id)
        self._confirm()
        if self.result() != QDialog.Accepted:
            self.reject()
        return self.result()

    FaceIdDialog.exec = fake_exec
    return original


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_build_qss())
    tmp = Path(tempfile.mkdtemp(prefix="pfwb_face_"))

    manager = SessionManager()
    w = MainWindow(manager)
    w.resize(1200, 720)
    w.show()
    QTest.qWait(250)
    page = w.face_page
    ui_face_manager = FakeFaceManager()
    page.bind_manager(manager, ui_face_manager)
    notices = []
    page._notice = lambda title, message: notices.append((title, message))

    # ---- 7.1 / 页面结构 ----
    check("面活动配置页已接入导航", isinstance(page, FacePage))
    w._switch_page("面活动配置")
    QTest.qWait(100)
    check("默认空状态（5.13）",
          page.empty.isVisible() and not page.list_scroll.isVisible()
          and page.empty_hint.text() != "")
    check("未连接时 + 置灰（7.3.1）", not page.add_btn.isEnabled())
    shot(w, "face_empty.png")

    # ---- 已连接未加载算例 ----
    manager.attach(EmptySession(), info(), owned=False, target=TARGET)
    QTest.qWait(120)
    check("未加载算例时 + 置灰（7.3.1）",
          not page.add_btn.isEnabled()
          and page.empty_hint.text() == "加载算例后才能配置面",
          page.empty_hint.text())
    shot(w, "face_no_case.png")

    # ---- 已连接且加载算例 ----
    fake = FakeSession()
    manager.attach(fake, info(case_loaded=True), owned=False, target=TARGET)
    QTest.qWait(150)
    check("加载算例后 + 可用（7.3.1）",
          page.add_btn.isEnabled() and page.guide_btn.isEnabled())

    # 取消新建回退到新建前状态（7.3.1）
    original = FaceIdDialog.exec
    FaceIdDialog.exec = lambda self: self.reject() or self.result()
    page.add_face()
    FaceIdDialog.exec = original
    check("取消新建不创建配置（7.3.1）", len(page.store.items()) == 0)

    # ---- 7.3.2 面 ID（整数 zone ID）校验 ----
    def validate(text):
        try:
            zone_id, _name, _type = page._resolve_face(text)
        except (ValueError, RuntimeError) as exc:
            return str(exc)
        if page.store.get(zone_id) is not None:
            return f"zone ID {zone_id} 已有配置"
        return None

    dlg = FaceIdDialog("新建面配置", "", validate, w)
    dlg.show()
    dlg.edit.setText("99")
    dlg._confirm()
    check("不存在的面 ID 留在弹框（7.3.2）",
          dlg.result() != QDialog.Accepted and dlg.error.isVisible(),
          dlg.error.text())
    shot(dlg, "face_dialog_error.png")
    dlg.edit.setText("5")
    dlg._confirm()
    check("存在的面 ID 可确认（7.3.2）", dlg.result() == QDialog.Accepted)
    dlg.close()

    # ---- 7.3.1 新建 ----
    original = _auto_dialog("5")
    page.add_face()
    FaceIdDialog.exec = original
    QTest.qWait(120)
    items = page.store.items()
    check("新建面配置（7.3.1）", len(items) == 1
          and items[0].face_id == "velocity-inlet-5"
          and items[0].zone_id == 5,
          str([(i.zone_id, i.face_id) for i in items]))
    cfg = items[0]
    check("按整数 zone ID 稳定寻址", page.store.get(5) is cfg)
    check("卡片显示整数 zone ID", page._cards[0].id_label.text() == "ID 5")
    check("全角数字也能识别为 zone ID（7.3.2）",
          page._resolve_face("５")[0] == 5)
    check("面类型来自 Fluent（7.3.3）", cfg.type_key == "velocity_inlet",
          cfg.type_key)
    check("返回值契约来自 Fluent（7.3.3）",
          cfg.contract_text == "入口速度、表压、温度、各物种质量分数",
          cfg.contract_text)
    check("列表项显示类型与契约（7.3.3）",
          page._cards[0].config.type_label == "速度入口"
          and page._cards[0].config.contract_text == cfg.contract_text)
    check("新建后生成整宽卡片",
          len(page._cards) == 1
          and page._cards[0].width()
          >= page.list_scroll.viewport().width() - 4,
          f"{page._cards[0].width()} / {page.list_scroll.viewport().width()}")

    original = _auto_dialog("5")
    page.add_face()
    FaceIdDialog.exec = original
    check("重复面配置被拒绝（7.3.2）", len(page.store.items()) == 1)

    # ---- 7.3.4 布局与 7.3.5 契约展示 ----
    card = page._cards[0]
    check("每面一张卡片，无独立详情框（7.3.4）",
          len(page._cards) == 1 and not hasattr(page, "_detail"))
    check("卡片显示面 ID 与类型（7.3.3）",
          card.name.text() == "velocity-inlet-5"
          and card.badge.text() == "速度入口")
    check("卡片含参数写入 / 数据获取两行（7.3.4）",
          card.write_row.name_label.text() == "参数写入"
          and card.read_row.name_label.text() == "数据获取")
    check("参数写入行显示返回值契约（7.3.3 / 7.3.5）",
          "返回值契约：" in card.write_row.contract_label.full_text()
          and "入口速度" in card.write_row.contract_label.full_text(),
          card.write_row.contract_label.full_text())
    check("数据获取行显示函数参数契约（7.3.5）",
          "def read_face_values(velocity, pressure, temperature, species)"
          in card.read_row.contract_label.full_text(),
          card.read_row.contract_label.full_text())
    check("每面一个总开关（7.3.5）",
          isinstance(card.switch, ToggleSwitch)
          and not hasattr(card.write_row, "switch")
          and not hasattr(card.read_row, "switch"))
    shot(w, "face_cards.png")

    # ---- face_io 读写与键名校验（7.3.7）----
    values = face_io.read_face_values(fake, "旧名称", "velocity_inlet", 5)
    check("读取该面全部数据",
          values.get("velocity") == 5.0 and values.get("pressure") == 0.0
          and values.get("temperature") == 300.0
          and values.get("species") == {"o2": 0.23, "n2": 0.77},
          str(values))
    face_io.write_face_values(fake, "旧名称", "velocity_inlet",
                              {"velocity": 7.5, "temperature": 320.0}, 5)
    after = face_io.read_face_values(fake, "旧名称", "velocity_inlet", 5)
    check("框1 参数写入 Fluent",
          after.get("velocity") == 7.5 and after.get("temperature") == 320.0,
          str(after))
    try:
        face_io.write_face_values(fake, "旧名称", "velocity_inlet",
                                  {"unknown": 1}, 5)
        rejected = False
        error = ""
    except ValueError as exc:
        rejected = True
        error = str(exc)
    check("契约外键名被拒绝（7.3.7）", rejected and "unknown" in error, error)
    try:
        face_io.write_face_values(fake, "旧名称", "velocity_inlet",
                                  {"species": {"co2": 0.1}}, 5)
        rejected = False
        error = ""
    except ValueError as exc:
        rejected = True
        error = str(exc)
    check("未知物种被拒绝", rejected and "co2" in error, error)

    # ---- 面重命名后仍按整数 zone ID 对上 ----
    fake.zone_names[5] = "velocity-inlet-main"
    fake.bc._nodes["velocity-inlet-main"] = fake.bc._nodes.pop("velocity-inlet-5")
    page._sync_names()
    QTest.qWait(80)
    check("重命名后按 zone ID 同步名称（7.3.2）",
          page.store.get(5).face_id == "velocity-inlet-main"
          and page._cards[0].name.text() == "velocity-inlet-main",
          page.store.get(5).face_id)
    renamed = face_io.read_face_values(fake, "旧名称", "velocity_inlet", 5)
    check("按 zone ID 读写不依赖面名称（7.3.2）",
          renamed.get("velocity") == 7.5, str(renamed))
    fake.zone_names[5] = "velocity-inlet-5"
    fake.bc._nodes["velocity-inlet-5"] = fake.bc._nodes.pop("velocity-inlet-main")
    page._sync_names()
    QTest.qWait(80)

    # ---- 算例未启用物种：契约与读写 ----
    no_species = FakeSession(with_species=False)
    manager.attach(no_species, info(case_loaded=True), owned=False, target=TARGET)
    QTest.qWait(150)
    page._sync_names()
    QTest.qWait(80)
    keys = page.contract_for(cfg)
    check("未启用物种时契约不含 species（7.3.3）",
          "species" not in keys, str(keys))
    check("未启用物种时卡片不显示物种契约（7.3.3）",
          "物种" not in page._cards[0].write_row.contract_label.full_text()
          and "species" not in page._cards[0].read_row.contract_label.full_text())
    read_ns = face_io.read_face_values(no_species, "", "velocity_inlet", 5)
    check("未启用物种时读取不含 species",
          "species" not in read_ns and read_ns.get("velocity") == 5.0,
          str(read_ns))
    try:
        face_io.write_face_values(no_species, "", "velocity_inlet",
                                  {"species": {"o2": 0.2}}, 5)
        rejected = False
        error = ""
    except ValueError as exc:
        rejected = True
        error = str(exc)
    check("未启用物种时写入 species 给出明确错误",
          rejected and "未启用物种" in error, error)
    manager.attach(fake, info(case_loaded=True), owned=False, target=TARGET)
    QTest.qWait(150)
    page._sync_names()
    QTest.qWait(80)
    check("恢复物种后契约包含 species",
          "species" in page.contract_for(cfg))

    # ---- 7.3.6 脚本识别规则 ----
    write_script = tmp / "my_write.py"
    read_script = tmp / "my_read.py"
    shutil.copyfile(face_scripts.WRITE_TEMPLATE, write_script)
    shutil.copyfile(face_scripts.READ_TEMPLATE, read_script)
    check("模板可识别（7.3.6）",
          face_scripts.validate_script(write_script) == "write_face_values"
          and face_scripts.validate_script(read_script) == "read_face_values")
    bad_multi = tmp / "bad_multi.py"
    bad_multi.write_text(
        "def a():\n    pass\n\ndef b():\n    pass\n", encoding="utf-8"
    )
    try:
        face_scripts.validate_script(bad_multi)
        multi_rejected = False
        multi_error = ""
    except face_scripts.ScriptError as exc:
        multi_rejected = True
        multi_error = str(exc)
    check("多个主函数报错（7.3.6）",
          multi_rejected and "一个顶层主函数" in multi_error, multi_error)
    bad_launch = tmp / "bad_launch.py"
    bad_launch.write_text(
        "def run():\n    launch_fluent()\n", encoding="utf-8"
    )
    try:
        face_scripts.validate_script(bad_launch)
        launch_rejected = False
        launch_error = ""
    except face_scripts.ScriptError as exc:
        launch_rejected = True
        launch_error = str(exc)
    check("禁止 launch_fluent（7.3.7）",
          launch_rejected and "launch_fluent" in launch_error, launch_error)

    # ---- 脚本选择 / 总开关 ----
    page.toggle_face(cfg, True)
    check("未选脚本时不能启用",
          not cfg.write_enabled and not cfg.read_enabled
          and any(t == "无法启用" for t, _ in notices), str(notices))
    cfg.write_script = str(write_script)
    cfg.read_script = str(read_script)
    page.store.update(cfg)
    QTest.qWait(80)
    page.toggle_face(cfg, True)
    QTest.qWait(80)
    check("总开关同时启用两行（7.3.5）",
          cfg.write_enabled and cfg.read_enabled)
    check("脚本路径保留（5.12）",
          page.store.get("velocity-inlet-5").write_script == str(write_script))
    shot(w, "face_scripts.png")
    page.toggle_face(cfg, False)
    QTest.qWait(80)
    check("总开关关闭同时停用两行（7.3.5）",
          not cfg.write_enabled and not cfg.read_enabled)
    page.toggle_face(cfg, True)
    QTest.qWait(80)

    # ---- 重置脚本（置空使用）----
    card = page._cards[0]
    check("每行提供重置入口（7.3.6）",
          card.write_row.reset_btn.text() == "重置"
          and card.read_row.reset_btn.text() == "重置")
    check("有脚本时重置可用",
          card.write_row.reset_btn.isEnabled()
          and card.read_row.reset_btn.isEnabled())
    before_ack = ui_face_manager.acknowledged
    page.reset_script(cfg, "write")
    QTest.qWait(80)
    check("重置脚本置空并停用该行",
          cfg.write_script == "" and not cfg.write_enabled
          and cfg.read_enabled, str(cfg.to_dict()))
    check("重置后通知脚本管理器刷新快照",
          ui_face_manager.acknowledged == before_ack + 1,
          f"{before_ack} -> {ui_face_manager.acknowledged}")
    card = page._cards[0]
    check("未选脚本时重置置灰",
          not card.write_row.reset_btn.isEnabled()
          and card.read_row.reset_btn.isEnabled())
    page.reset_script(cfg, "read")
    QTest.qWait(80)
    check("两行都重置后总开关关闭",
          not cfg.enabled() and not page._cards[0].switch.isChecked())
    # 恢复脚本用于后续求解验证
    cfg.write_script = str(write_script)
    cfg.read_script = str(read_script)
    page.store.update(cfg)
    QTest.qWait(60)
    page.toggle_face(cfg, True)
    QTest.qWait(60)

    view_dlg = ScriptViewDialog(
        "框1 脚本", str(write_script),
        write_script.read_text(encoding="utf-8"), w,
    )
    view_dlg.show()
    QTest.qWait(100)
    viewer = view_dlg.findChild(QPlainTextEdit)
    check("只读查看脚本内容（5.9）",
          viewer is not None and viewer.isReadOnly()
          and "write_face_values" in viewer.toPlainText())
    shot(view_dlg, "face_script_view.png")
    view_dlg.close()

    # ---- 5.9 求解中锁定 ----
    card = page._cards[0]
    manager.set_solving(True)
    QTest.qWait(80)
    check("求解中锁定新增（5.9）", not page.add_btn.isEnabled())
    check("求解中锁定删除 / 改 ID / 脚本 / 开关（5.9）",
          not card.rename_btn.isEnabled()
          and not card.delete_btn.isEnabled()
          and not card.write_row.pick_btn.isEnabled()
          and not card.write_row.tpl_btn.isEnabled()
          and not card.write_row.reset_btn.isEnabled()
          and not card.switch.isEnabled()
          and card.write_row.file_label.isEnabled())
    shot(w, "face_locked.png")
    manager.set_solving(False)
    QTest.qWait(80)
    check("求解结束恢复操作（5.9）",
          page.add_btn.isEnabled() and card.rename_btn.isEnabled()
          and card.switch.isEnabled()
          and card.write_row.reset_btn.isEnabled())

    # ---- 7.3.2 修改面 ID（改为壁面，契约随之更新）----
    original = _auto_dialog("3")
    page.add_face()
    FaceIdDialog.exec = original
    QTest.qWait(100)
    wall = page.store.get(3)
    check("新建第二个面", wall is not None and wall.type_key == "wall"
          and wall.face_id == "wall-3")
    original = _auto_dialog("5")
    page.rename_face(wall)
    FaceIdDialog.exec = original
    QTest.qWait(100)
    check("修改面 ID 被重复校验拦截（7.3.2）",
          page.store.get(3) is not None
          and page.store.get(5) is not None)
    original = _auto_dialog("3")
    page.rename_face(page.store.get(3))
    FaceIdDialog.exec = original
    QTest.qWait(50)

    # ---- 删除 ----
    page.delete_face(page.store.get(3))
    QTest.qWait(100)
    check("删除面配置", page.store.get(3) is None
          and len(page.store.items()) == 1)

    # ---- 5.12 切页保持 ----
    w._switch_page("求解器")
    QTest.qWait(80)
    w._switch_page("面活动配置")
    QTest.qWait(100)
    check("切页后配置保持（5.12）",
          len(page.store.items()) == 1
          and len(page._cards) == 1
          and page._cards[0].config.face_id == "velocity-inlet-5")
    check("切页后脚本路径保持（5.12）",
          page._cards[0].config.write_script == str(write_script))

    # ---- 模板复制 ----
    copied = tmp / "copied.py"
    face_scripts.copy_template("write", copied)
    check("模板可复制（7.3.6）", copied.is_file()
          and face_scripts.validate_script(copied) == "write_face_values")

    # ---- 7.3.8 求解器逐迭代调用脚本 ----
    solver = w.solver_page
    fake_fm = FakeFaceManager()
    solver.bind_face_manager(fake_fm)
    warnings = []
    solver._warn = lambda title, message: warnings.append((title, message))
    solver.iter_spin.setValue(5)
    solver.run_btn.click()
    QTest.qWait(600)
    check("启用面配置后逐迭代运行（7.3.8）",
          fake.iterate_cmd.calls == [{"iter_count": 1}] * 5
          and fake_fm.cycles == 5,
          f"{fake.iterate_cmd.calls} / cycles={fake_fm.cycles}")
    check("逐迭代运行后完成并解锁",
          solver.progress.right.text() == "已完成 · 5 / 5"
          and not manager.is_solving() and solver.run_btn.isEnabled(),
          solver.progress.right.text())
    shot(w, "solver_face_run.png")

    # 脚本异常：中断求解并报错
    fake.iterate_cmd.calls.clear()
    fake_fm.cycles = 0
    fake_fm.fail_at = 3
    warnings.clear()
    solver.run_btn.click()
    QTest.qWait(600)
    check("脚本异常中断求解（7.3.9）",
          fake_fm.cycles == 3 and len(fake.iterate_cmd.calls) == 3
          and not manager.is_solving(),
          f"cycles={fake_fm.cycles} / calls={len(fake.iterate_cmd.calls)}")
    check("脚本异常弹出错误",
          any(t == "脚本调用失败" and "boom" in m for t, m in warnings),
          str(warnings))

    # 脚本修改：中断求解并弹出重启提示
    fake_fm.cycles = 0
    fake_fm.fail_at = 0
    fake_fm.modified = True
    fake_fm.modified_at = 1
    modified_calls = []
    solver.on_scripts_modified = lambda: modified_calls.append(1)
    warnings.clear()
    solver.run_btn.click()
    QTest.qWait(500)
    check("脚本修改中断求解并提示（7.3.10）",
          len(modified_calls) == 1 and not manager.is_solving(),
          f"prompt={len(modified_calls)} / warnings={warnings}")
    solver.on_scripts_modified = page.prompt_modified_scripts
    solver.bind_face_manager(w.face_manager)
    solver._warn = lambda title, message: warnings.append((title, message))

    # ---- 7.3.9 默认超时 ----
    check("默认单次调用超时 10 秒（7.3.9）",
          abs(w.face_manager.client.call_timeout - 10.0) < 1e-6,
          str(w.face_manager.client.call_timeout))
    w.face_manager.set_call_timeout(25.5)
    check("单次调用超时可调整（7.3.9）",
          abs(w.face_manager.client.call_timeout - 25.5) < 1e-6,
          str(w.face_manager.client.call_timeout))
    w.face_manager.set_call_timeout(10.0)

    # ---- 7.3.10 用户确认后重启 worker ----
    modified_cfg = page.store.get("velocity-inlet-5")
    ui_face_manager.modified_scripts = lambda: [modified_cfg]
    before = ui_face_manager.started
    original = ScriptModifiedDialog.exec

    def auto_restart(self):
        self.restart = True
        self.accept()
        return self.result()

    ScriptModifiedDialog.exec = auto_restart
    page.prompt_modified_scripts()
    ScriptModifiedDialog.exec = original
    check("脚本修改提示确认后重启（7.3.10）",
          ui_face_manager.started == before + 1,
          f"{before} -> {ui_face_manager.started}")

    dlg = ScriptModifiedDialog(["my_write.py"], w)
    dlg.show()
    QTest.qWait(80)
    shot(dlg, "face_modified.png")
    dlg.close()

    # ---- 日志 ----
    lines = ["# 阶段三 7.3-A 面活动配置验证", "",
             "| 检查项 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail_text in results:
        lines.append(f"| {name} | {'通过' if ok else '**失败**'} | {detail_text} |")
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}",
              "", "截图：" + " / ".join(sorted(p.name for p in SHOTS.glob("*.png")))]
    (STAGE / "log.md").write_text("\n".join(lines), encoding="utf-8")

    shutil.rmtree(tmp, ignore_errors=True)
    w._force_close = True
    w.tray.hide()
    w.close()
    app.quit()
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
