# -*- coding: utf-8 -*-
"""阶段三 7.4 工程文件 + 7.7 设置页验证。"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QScrollArea  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from app import logs, project_file, settings_store  # noqa: E402
from app.face_config import FaceConfig  # noqa: E402
from app.session_manager import SessionManager  # noqa: E402
from app.ui import settings_page as settings_module  # noqa: E402
from app.ui.config_dialog import SolveConfigDialog  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.settings_page import ConfirmDialog, ManifestDialog  # noqa: E402
from main import _build_qss  # noqa: E402
from verify.stage10.check import (  # noqa: E402
    EmptySession, FakeSession, info,
)

STAGE = ROOT / "verify" / "stage11"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)
results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def shot(widget, name: str):
    ok = widget.grab().save(str(SHOTS / name))
    check(f"截图 {name}", ok)


def row_count(frame) -> int:
    lay = frame.layout()
    count = 0
    for index in range(lay.count()):
        item = lay.itemAt(index)
        sub = item.layout()
        if not isinstance(sub, QHBoxLayout) or sub.count() < 2:
            continue
        label = sub.itemAt(0).widget()
        if isinstance(label, QLabel) and label.width() == 150:
            count += 1
    return count


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_build_qss())
    tmp = Path(tempfile.mkdtemp(prefix="pfwb_project_"))

    # 隔离设置文件与日志目录
    old_settings = (settings_store.SETTINGS_DIR, settings_store.SETTINGS_FILE)
    settings_store.SETTINGS_DIR = tmp / "settings"
    settings_store.SETTINGS_FILE = settings_store.SETTINGS_DIR / "settings.json"
    old_local = os.environ.get("LOCALAPPDATA")
    os.environ["LOCALAPPDATA"] = str(tmp / "local")

    manager = SessionManager()
    w = MainWindow(manager)
    w.resize(1200, 720)
    w.show()
    QTest.qWait(250)

    # ---- 7.4 菜单入口 ----
    check("工程菜单存在（7.4）",
          w.project_menu is not None and w.menu_bar.isVisible())
    actions = [a.text() for a in w.project_menu.actions() if a.text()]
    check("工程菜单含新建/保存/另存为（7.4）",
          actions == ["新建工程", "保存工程", "另存为…"], str(actions))
    shot(w.project_menu, "project_menu.png")

    # 未加载算例：保存置灰
    manager.attach(EmptySession(), info(), owned=False, target={})
    QTest.qWait(120)
    check("未加载算例时保存置灰（7.4）",
          not w.save_project_action.isEnabled()
          and not w.save_as_action.isEnabled()
          and w.new_project_action.isEnabled())

    # 加载算例：保存可用
    fake = FakeSession()
    manager.attach(fake, info(case_loaded=True, case_path="C:/work/FLU"),
                   owned=False, target={"ip": "127.0.0.1", "port": 54321})
    QTest.qWait(150)
    check("加载算例后保存可用（7.4）",
          w.save_project_action.isEnabled() and w.save_as_action.isEnabled())

    # 准备工程内容
    write_script = tmp / "write.py"
    read_script = tmp / "read.py"
    write_script.write_text(
        "def write_face_values():\n    return {'velocity': 1.0}\n",
        encoding="utf-8",
    )
    read_script.write_text(
        "def read_face_values(velocity=None, pressure=None, temperature=None,\n"
        "                     species=None):\n    pass\n", encoding="utf-8",
    )
    w.face_store.add(FaceConfig(
        face_id="velocity-inlet-5", zone_id=5, type_key="velocity_inlet",
        write_script=str(write_script), read_script=str(read_script),
        write_enabled=True, read_enabled=False,
    ))
    w.solver_page.iter_spin.setValue(321)
    w.solver_page.dt_spin.setValue(0.02)
    w.solver_page.step_spin.setValue(44)
    w.solver_page.init_combo.setCurrentIndex(1)

    project_path = tmp / "demo.pfwb"
    w._write_project(str(project_path))
    check("保存工程文件（7.4）", project_path.is_file())
    data = json.loads(project_path.read_text(encoding="utf-8"))
    check("工程文件记录 Fluent 工程路径（7.4）",
          data.get("fluent_project") == "C:/work/FLU",
          str(data.get("fluent_project")))
    check("工程文件记录面配置（7.4）",
          len(data.get("face_configs") or []) == 1
          and data["face_configs"][0]["face_id"] == "velocity-inlet-5"
          and data["face_configs"][0]["zone_id"] == 5,
          str(data.get("face_configs")))
    check("工程文件只存配置不存参数数值（7.4）",
          set(data["face_configs"][0]) == {
              "face_id", "zone_id", "type_key", "write_script",
              "read_script", "write_enabled", "read_enabled",
          }, str(data["face_configs"][0]))
    check("工程文件记录求解设置（7.4）",
          data.get("solver", {}).get("iter_count") == 321
          and data["solver"].get("time_step_size") == 0.02
          and data["solver"].get("time_step_count") == 44,
          str(data.get("solver")))
    check("保存后窗口标题显示工程名（7.4）",
          "demo" in w.windowTitle(), w.windowTitle())
    check("保存后记住上次工程（7.7.2）",
          settings_store.get("last_project") == str(project_path))

    # ---- 新建工程 ----
    w.new_project()
    QTest.qWait(100)
    check("新建工程清空面配置（7.4）", len(w.face_store.items()) == 0)
    check("新建工程恢复求解默认值（7.4）",
          w.solver_page.iter_spin.value() == 100
          and w.solver_page.step_spin.value() == 10)
    check("新建工程清空工程路径（7.4）",
          w.project_path == "" and "demo" not in w.windowTitle())

    # ---- 加载工程 ----
    w.solver_page.iter_section.set_expanded(False)
    check("加载工程成功（7.4）", w.load_project(str(project_path)))
    QTest.qWait(100)
    check("工程切换重置折叠面板（5.12）",
          w.solver_page.iter_section.is_expanded())
    check("加载后面配置恢复（7.4）",
          len(w.face_store.items()) == 1
          and w.face_store.items()[0].face_id == "velocity-inlet-5"
          and w.face_store.items()[0].zone_id == 5)
    check("加载后求解设置恢复（7.4）",
          w.solver_page.iter_spin.value() == 321
          and w.solver_page.dt_spin.value() == 0.02
          and w.solver_page.step_spin.value() == 44)
    check("加载后工程路径与 FLU 路径恢复（7.4）",
          w.project_path == str(project_path)
          and w.project_fluent_path == "C:/work/FLU")

    # 无效工程文件
    bad = tmp / "bad.pfwb"
    bad.write_text("not json", encoding="utf-8")
    notices = []
    w._notice = lambda title, message: notices.append((title, message))
    check("无效工程文件被拒绝（7.4）",
          not w.load_project(str(bad))
          and notices and "加载工程失败" in notices[-1][0],
          str(notices))

    # ---- 另存为补后缀 ----
    target = tmp / "saved_without_suffix"
    from PySide6.QtWidgets import QFileDialog

    original_dialog = QFileDialog.getSaveFileName
    QFileDialog.getSaveFileName = staticmethod(
        lambda *args, **kwargs: (str(target), "")
    )
    w.save_project_as()
    QFileDialog.getSaveFileName = original_dialog
    QTest.qWait(100)
    check("另存为自动补 .pfwb 后缀（7.4）",
          (tmp / "saved_without_suffix.pfwb").is_file()
          and w.project_path.endswith(".pfwb"),
          w.project_path)

    # 保存工程写到当前路径
    w.solver_page.iter_spin.setValue(654)
    w.save_project()
    saved = json.loads(
        (tmp / "saved_without_suffix.pfwb").read_text(encoding="utf-8")
    )
    check("保存工程写回当前路径（7.4）",
          saved["solver"]["iter_count"] == 654)

    # 求解中禁止新建 / 加载
    manager.set_solving(True)
    QTest.qWait(80)
    notices.clear()
    check("求解中新建置灰（5.9）", not w.new_project_action.isEnabled())
    w.new_project()
    check("求解中新建被拒绝（5.9）",
          notices and notices[-1][0] == "无法新建工程", str(notices))
    notices.clear()
    check("求解中加载被拒绝（5.9）", not w.load_project(str(project_path)))
    manager.set_solving(False)
    QTest.qWait(80)

    # ---- 启动恢复上次工程 ----
    w.new_project()
    settings_store.set_value("last_project", str(project_path))
    check("启动恢复上次工程（7.7.2）",
          w.load_last_project() and w.project_path == str(project_path))

    # ---- 7.7 设置页 ----
    w._switch_page("设置")
    QTest.qWait(150)
    page = w.settings_page
    check("设置页已接入导航", page is not None)
    groups = []
    for index in range(page.groups.count()):
        frame = page.groups.itemAt(index).widget()
        if frame is None:
            continue
        head = frame.layout().itemAt(0).widget()
        if isinstance(head, QLabel):
            groups.append(head.text())
    check("设置页六组齐全（7.7）",
          groups == ["通用", "求解", "环境", "界面", "日志", "关于"],
          str(groups))
    counts = [
        row_count(page.groups.itemAt(i).widget())
        for i in range(6)
    ]
    check("设置项数量 3/4/3/1/2/3（7.7）",
          counts == [3, 4, 3, 1, 2, 3], str(counts))
    shot(w, "settings_general.png")

    # ---- 7.7.9 持久化 ----
    page.close_combo.setCurrentIndex(1)
    page.workdir_edit.setText(str(tmp / "work"))
    page.workdir_edit.editingFinished.emit()
    page.restore_switch.setChecked(False)
    page.restore_switch.toggled.emit(False)
    page.dim_combo.setCurrentIndex(1)
    page.prec_combo.setCurrentIndex(1)
    page.cores_spin.setValue(min(2, page.cores_spin.maximum()))
    page.mirror_edit.setText("https://mirror.example/simple")
    page.mirror_edit.editingFinished.emit()
    page.motion_switch.setChecked(True)
    page.motion_switch.toggled.emit(True)
    page.retention_spin.setValue(5)
    QTest.qWait(80)
    saved_settings = settings_store.load()
    check("设置即时持久化（7.7.9）",
          saved_settings["close_behavior"] == "direct"
          and saved_settings["default_workdir"] == str(tmp / "work")
          and saved_settings["restore_last_project"] is False
          and saved_settings["default_dimension"] == 2
          and saved_settings["default_precision"] == "single"
          and saved_settings["default_processor_count"] == 2
          and saved_settings["mirror_url"] == "https://mirror.example/simple"
          and saved_settings["reduce_motion"] is True
          and saved_settings["log_retention"] == 5,
          str(saved_settings))

    # 7.7.3 预填 4.3
    cfg_dialog = SolveConfigDialog(w, None)
    check("设置预填求解配置（7.7.3）",
          cfg_dialog.dim_combo.currentIndex() == 1
          and cfg_dialog.prec_combo.currentIndex() == 1
          and cfg_dialog.cores_spin.value() == 2
          and cfg_dialog.workdir_edit.text() == str(tmp / "work"),
          f"{cfg_dialog.dim_combo.currentIndex()}/"
          f"{cfg_dialog.prec_combo.currentIndex()}/"
          f"{cfg_dialog.cores_spin.value()}")
    cfg_dialog.close()

    # 7.7.4 镜像用于插件联网安装
    from app.plugins import deps
    captured = {}

    def fake_pip(args, python=None):
        captured["args"] = args
        return ""

    original_pip = deps._run_pip
    deps._run_pip = fake_pip
    deps.install_online(tmp / "plugin", "demo-package")
    deps._run_pip = original_pip
    check("镜像地址用于联网安装（7.7.4）",
          "https://mirror.example/simple" in captured.get("args", []),
          str(captured.get("args")))

    # ---- 7.7.4 环境 ----
    scroll = page.findChild(QScrollArea)
    scroll.verticalScrollBar().setValue(260)
    QTest.qWait(100)
    shot(w, "settings_environment.png")
    check("求解中重建 runtime 置灰（7.7.4）",
          (page.set_solving(True) or not page.rebuild_btn.isEnabled()))
    page.set_solving(False)
    check("非求解可重建 runtime（7.7.4）", page.rebuild_btn.isEnabled())

    notices.clear()
    page._notice = lambda title, message: notices.append((title, message))
    original_confirm = settings_module.ConfirmDialog

    class AutoConfirm:
        Accepted = 1

        def __init__(self, *args, **kwargs):
            self.confirmed = True

        def exec(self):
            return 1

    settings_module.ConfirmDialog = AutoConfirm
    page._rebuild_runtime()
    settings_module.ConfirmDialog = original_confirm
    check("重建 runtime 需二次确认（7.7.4）",
          notices and notices[-1][0] == "无法重建 runtime",
          str(notices))
    check("开发态明确提示无 runtime_bundle（7.7.4）",
          "runtime_bundle" in notices[-1][1])

    # manifest
    old_root = settings_module.ROOT
    settings_module.ROOT = tmp
    (tmp / "runtime").mkdir(parents=True, exist_ok=True)
    manifest = tmp / "runtime" / "env-manifest.json"
    manifest.write_text(
        json.dumps({"ansys-fluent-core": "9.9.9", "python": "3.12"},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    check("PyFluent 版本读自 manifest（7.7.7）",
          page._pyfluent_version() == "9.9.9", page._pyfluent_version())
    mtext = json.dumps(json.loads(manifest.read_text(encoding="utf-8")),
                       ensure_ascii=False, indent=2)
    m_dlg = ManifestDialog("env-manifest.json", str(manifest), mtext, w)
    m_dlg.show()
    QTest.qWait(100)
    shot(m_dlg, "settings_manifest.png")
    m_dlg.close()
    settings_module.ROOT = old_root

    # 关于
    scroll.verticalScrollBar().setValue(
        scroll.verticalScrollBar().maximum()
    )
    QTest.qWait(100)
    check("关于组显示版本与支持范围（7.7.7）",
          page.version_value.text() != ""
          and page.support_value.text().startswith("2024 R2 ~ 2026 R1"))
    shot(w, "settings_about.png")

    # 重建确认弹框截图
    confirm = ConfirmDialog("重建 runtime", "将删除并重建 venv。是否继续？", w)
    confirm.show()
    QTest.qWait(80)
    shot(confirm, "settings_rebuild_confirm.png")
    confirm.close()

    # ---- 日志 ----
    lines = ["# 阶段三 7.4 工程文件 + 7.7 设置页验证", "",
             "| 检查项 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail_text in results:
        lines.append(f"| {name} | {'通过' if ok else '**失败**'} | {detail_text} |")
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}",
              "",
              "说明：7.4 工程操作入口位于主工作区顶部「工程」菜单，左导航四项保持不变。",
              "说明：7.7.4 重建 runtime 在开发态完成二次确认与提示；实际重建随阶段五 runtime_bundle 落地。",
              "", "截图：" + " / ".join(sorted(p.name for p in SHOTS.glob("*.png")))]
    (STAGE / "log.md").write_text("\n".join(lines), encoding="utf-8")

    settings_store.SETTINGS_DIR, settings_store.SETTINGS_FILE = old_settings
    if old_local is None:
        os.environ.pop("LOCALAPPDATA", None)
    else:
        os.environ["LOCALAPPDATA"] = old_local
    shutil.rmtree(tmp, ignore_errors=True)
    w._force_close = True
    w.tray.hide()
    w.close()
    app.quit()
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
