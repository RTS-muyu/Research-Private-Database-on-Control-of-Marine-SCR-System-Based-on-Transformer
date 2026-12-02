# -*- coding: utf-8 -*-
"""阶段二 P3/P4 验证：声明式扩展点、第三方插件页、主窗口接入（6.5 / 7.6）。"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app import logs, settings_store  # noqa: E402
from app.plugins.registry import (  # noqa: E402
    STATE_FAILED, STATE_LOADED, STATE_PENDING, STATE_REMOVED, PluginRegistry,
)
from app.session_manager import SessionManager  # noqa: E402
from app.ui.plugin_page import PluginItem, PluginPage  # noqa: E402
from main import _build_qss  # noqa: E402

LOADER_MAIN = '''
state = {"registered": 0, "unregistered": 0, "ready": 0}
handle = None
dialog = None

def register(ctx):
    global handle, dialog
    state["registered"] += 1
    ctx.log("loader registered")
    handle = ctx.add_panel("网格检查", {
        "type": "column", "children": [
            {"type": "note", "text": "示例面板：声明式控件树"},
            {"type": "row", "children": [
                {"type": "label", "text": "面 ID", "width": 56},
                {"type": "line_edit", "name": "face_id", "value": "12"},
            ]},
            {"type": "row", "children": [
                {"type": "label", "text": "检查项", "width": 56},
                {"type": "combo_box", "name": "mode",
                 "items": ["质量", "尺寸", "连通性"]},
            ]},
            {"type": "row", "children": [
                {"type": "check_box", "name": "fix",
                 "text": "发现问题时自动修复"},
                {"type": "stretch"},
            ]},
            {"type": "row", "children": [
                {"type": "button", "text": "开始检查", "style": "primary",
                 "on_click": lambda: ctx.log("check clicked")},
                {"type": "stretch"},
            ]},
        ],
    })
    ctx.add_button("网格检查", lambda: None)
    ctx.add_status("插件：网格检查已就绪")
    ctx.add_menu("插件工具", [
        {"text": "网格检查", "on_click": lambda: None},
        {"text": "关于网格检查", "on_click": lambda: None},
    ])
    dialog = ctx.add_dialog("网格检查结果", {
        "type": "column", "children": [
            {"type": "label", "text": "全部 12 个面通过检查"},
            {"type": "note", "text": "该对话框由插件声明、主程序渲染"},
        ],
    })

def unregister():
    state["unregistered"] += 1

def on_session_ready():
    state["ready"] += 1
'''

SIMPLE_MAIN = '''
state = {"registered": 0}
def register(ctx):
    state["registered"] += 1
'''


def make(base: Path, dirname: str, name: str, main: str = SIMPLE_MAIN,
         requires=None):
    folder = base / dirname
    folder.mkdir(parents=True)
    data = {
        "name": name, "version": "1.0.0", "entry": "main.py",
        "display_name": name, "sdk_version": "1.0",
        "author": "示例作者", "description": "用于阶段二验证的示例插件，描述较长时会单行截断显示。",
    }
    if requires is not None:
        data["requires"] = requires
    (folder / "manifest.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "main.py").write_text(main, encoding="utf-8")
    return folder


class FakeSession:
    def is_active(self):
        return True


lines = []
ok = True


def check(label, cond, detail=""):
    global ok
    ok &= bool(cond)
    lines.append(f"[{'PASS' if cond else 'FAIL'}] {label} {detail}")


tmp = Path(tempfile.mkdtemp(prefix="pfwb_stage8_"))
plugins = tmp / "plugins"
plugins.mkdir()
shots = ROOT / "verify" / "stage8" / "screenshots"
shots.mkdir(parents=True, exist_ok=True)

settings_store.SETTINGS_DIR = tmp / "cfg"
settings_store.SETTINGS_FILE = settings_store.SETTINGS_DIR / "settings.json"
settings_store.save({"plugins_enabled": {"未启用插件": False}})
logs.log_dir = lambda: tmp / "logs"

make(plugins, "a_loader", "网格检查", main=LOADER_MAIN)
make(plugins, "b_disabled", "未启用插件")
make(plugins, "c_failed", "故障插件",
     main="def register(ctx):\n    raise RuntimeError('模拟加载失败')\n")
make(plugins, "e_removed", "将被移除")

app = QApplication.instance() or QApplication([])
app.setStyleSheet(_build_qss())

manager = SessionManager()
registry = PluginRegistry(root=plugins, builtin=set())
from app.ui.main_window import MainWindow  # noqa: E402

w = MainWindow(manager, registry)
w.resize(1200, 720)
w.show()
app.processEvents()

manager.attach(FakeSession(), {"version": "2025 R1", "ip": "127.0.0.1",
                               "port": 1234, "password": "x", "pid": 1},
               owned=True)
registry.load_all()
app.processEvents()

# 刷新：新增待重启、移除一个已加载插件
make(plugins, "d_pending", "新插件")
shutil.rmtree(plugins / "e_removed")
registry.refresh()
app.processEvents()

records = {rec.name: rec for rec in registry.records}
check("主窗口使用真实插件页", isinstance(w.pages["第三方插件"], PluginPage)
      and w.pages["第三方插件"] is w.plugin_page)
check("四个导航项保持不变", [b._text for b in w._nav_buttons]
      == ["求解器", "面活动配置", "第三方插件", "设置"])
check("插件加载成功", records["网格检查"].state == STATE_LOADED
      and records["网格检查"].enabled)
check("禁用状态按设置恢复", records["未启用插件"].state == STATE_LOADED
      and not records["未启用插件"].enabled)
check("加载失败状态", records["故障插件"].state == STATE_FAILED
      and "模拟加载失败" in records["故障插件"].error)
check("待重启状态", records["新插件"].state == STATE_PENDING)
check("已移除状态", records["将被移除"].state == STATE_REMOVED)

loader = records["网格检查"].module
check("面板已渲染到主工作区", w.plugin_host.panels_layout.count() == 1)
check("面板控件可读写",
      loader.handle.value("face_id") == "12"
      and loader.handle.value("mode") == "质量")
loader.handle.set_value("face_id", "99")
check("面板 set_value 生效", loader.handle.value("face_id") == "99")


def row_widgets(layout):
    return [
        layout.itemAt(i).widget() for i in range(layout.count())
        if layout.itemAt(i).widget() is not None
    ]


check("按钮 / 状态区已注册",
      len(row_widgets(w.plugin_host.button_row)) == 1
      and len(row_widgets(w.plugin_host.status_row)) == 1)
check("菜单项已注册且菜单栏出现",
      w.menu_bar.isVisible() and "插件工具" in w._plugin_menus
      and len(w._plugin_menus["插件工具"].actions()) == 2)
check("on_session_ready 已触发", loader.state["ready"] == 1)

dialog = loader.dialog.open()
app.processEvents()
check("独立对话框可打开", dialog.isVisible())
dialog.grab().save(str(shots / "plugin_dialog.png"))
dialog.close()

# ---- 插件页四种状态 -------------------------------------------------
w._switch_page("第三方插件")
app.processEvents()

items = {}
for i in range(w.plugin_page.list_layout.count()):
    widget = w.plugin_page.list_layout.itemAt(i).widget()
    if isinstance(widget, PluginItem):
        items[widget.record.name] = widget
check("列表项数量与记录一致", len(items) == len(registry.records),
      f"{sorted(items)}")
check("正常项开关可操作", items["网格检查"].switch.isEnabled()
      and items["网格检查"].switch.isChecked())
check("禁用项开关关闭但可操作", not items["未启用插件"].switch.isChecked()
      and items["未启用插件"].switch.isEnabled())
check("失败项开关强制关闭且不可点",
      not items["故障插件"].switch.isEnabled()
      and not items["故障插件"].switch.isChecked())
check("待重启项可预设", items["新插件"].switch.isEnabled()
      and items["新插件"].switch.isChecked())
check("已移除项不可操作", not items["将被移除"].switch.isEnabled())

QTest.mouseClick(items["网格检查"], Qt.LeftButton,
                 pos=items["网格检查"].rect().center())
app.processEvents()
check("点击列表项展开详情", items["网格检查"].details.isVisible())
w.grab().save(str(shots / "plugin_page_details.png"))

# 收起详情后截图，避免遮挡其余状态
QTest.mouseClick(items["网格检查"], Qt.LeftButton,
                 pos=items["网格检查"].rect().center())
app.processEvents()
w.grab().save(str(shots / "plugin_page.png"))

# ---- 求解中锁定（5.9）----------------------------------------------
manager.set_solving(True)
app.processEvents()
check("求解中锁定刷新与开关",
      not w.plugin_page.refresh_btn.isEnabled()
      and not items["网格检查"].switch.isEnabled()
      and not items["新插件"].switch.isEnabled())
check("求解中仍可打开插件目录", w.plugin_page.open_btn.isEnabled())
manager.set_solving(False)
app.processEvents()
check("求解结束后恢复", w.plugin_page.refresh_btn.isEnabled())

# ---- 主工作区截图 ---------------------------------------------------
w._switch_page("求解器")
app.processEvents()
w.grab().save(str(shots / "main_solver_plugins.png"))

# ---- 空状态 --------------------------------------------------------
empty_root = tmp / "empty_plugins"
empty_root.mkdir()
empty_registry = PluginRegistry(root=empty_root)
empty_page = PluginPage(empty_registry)
empty_page.setObjectName("content")   # 复用主界面白底
empty_page.resize(880, 620)
empty_page.show()
app.processEvents()
check("空状态显示说明与按钮",
      empty_page.empty.isVisible() and not empty_page.scroll.isVisible())
empty_page.grab().save(str(shots / "plugin_empty.png"))
empty_page.close()

# ---- 待重启项预设（7.6.3）------------------------------------------
pending = records["新插件"]
check("待重启项可预设关闭", registry.set_enabled(pending, False)
      and not pending.enabled)
check("预设状态已持久化",
      settings_store.load()["plugins_enabled"].get("新插件") is False)
registry.set_enabled(pending, True)

# ---- 示例插件（6.10）------------------------------------------------
example_root = tmp / "example_plugins"
shutil.copytree(ROOT / "examples" / "hello_plugin",
                example_root / "hello_plugin")
example_registry = PluginRegistry(
    root=example_root, host=w.plugin_host, builtin=set()
)
example_registry.load_all()
check("示例插件可直接加载",
      len(example_registry.records) == 1
      and example_registry.records[0].state == STATE_LOADED,
      example_registry.records[0].error if example_registry.records else "无记录")
example_registry.shutdown()

# ---- 退出清理 -------------------------------------------------------
registry.shutdown()
check("退出时调用 unregister", loader.state["unregistered"] == 1)
check("退出后插件菜单已清理",
      "插件工具" not in w._plugin_menus
      and w.project_menu is not None)   # 7.4 工程菜单始终保留
manager._heartbeat.stop()

shutil.rmtree(tmp, ignore_errors=True)

log = [
    "# 阶段8 验证日志（阶段二：插件开发与接入环境 6.1~6.10）",
    "",
    "| 检查项 | 结果 |",
    "| --- | --- |",
]
for line in lines:
    passed = line.startswith("[PASS]")
    text = line[7:] if passed else line[7:]
    log.append(f"| {text} | {'通过' if passed else '**失败**'} |")
log += [
    "",
    "截图：main_solver_plugins.png / plugin_page.png / "
    "plugin_page_details.png / plugin_dialog.png / plugin_empty.png",
    "",
    f"结论：{'全部通过' if ok else '存在失败项'}",
]
(ROOT / "verify" / "stage8" / "log.md").write_text(
    "\n".join(log) + "\n", encoding="utf-8"
)

print("\n".join(lines))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
