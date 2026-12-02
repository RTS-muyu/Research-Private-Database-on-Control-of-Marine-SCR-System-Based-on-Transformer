# -*- coding: utf-8 -*-
"""阶段二 P2 验证：SDK / ctx / 加载器 / 依赖 / 生命周期（6.3/6.4/6.7）。"""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from app import logs, settings_store  # noqa: E402
from app.plugins import deps  # noqa: E402
from app.plugins.registry import (  # noqa: E402
    STATE_FAILED, STATE_LOADED, STATE_PENDING, STATE_REMOVED, PluginRegistry,
)
from app.session_manager import SessionManager, SessionState  # noqa: E402
import pyfluent_sdk  # noqa: E402

OFFLINE_MAIN = "def register(ctx):\n    ctx.log('offline ok')\n"

GOOD_MAIN = '''
import pyfluent_sdk

state = {"registered": 0, "unregistered": 0, "session_ready": 0,
         "solve_end": 0, "events": [], "ui_flag": False, "version": "",
         "session_ok": False}

def register(ctx):
    state["registered"] += 1
    ctx.log("hello from good")
    ctx.settings.set("greeting", "hi")
    ctx.add_panel("面板", {"type": "column",
                           "children": [{"type": "label", "text": "x"}]})
    ctx.add_button("按钮", lambda: None)
    ctx.add_status("状态")
    ctx.add_menu("工具", [{"text": "动作", "on_click": lambda: None}])
    ctx.add_dialog("对话框", {"type": "label", "text": "d"})

    def on_ready(payload):
        state["events"].append("session_ready")
        state["version"] = ctx.fluent_version
        state["session_ok"] = ctx.get_session() is not None

    ctx.on("session_ready", on_ready)
    ctx.on("solve_end", lambda p: state["events"].append("solve_end"))
    ctx.on("iteration", lambda p: 1 / 0)   # 故意抛错：必须被主程序吞掉

    def bg():
        ctx.call_ui(lambda: state.update(ui_flag=True))

    ctx.run_async(bg)

def unregister():
    state["unregistered"] += 1

def on_session_ready():
    state["session_ready"] += 1

def on_solve_end():
    state["solve_end"] += 1
'''


def make(base: Path, dirname: str, name: str, main: str = GOOD_MAIN,
         requires=None, wheels: bool = False):
    folder = base / dirname
    folder.mkdir(parents=True)
    data = {
        "name": name, "version": "1.0.0", "entry": "main.py",
        "display_name": name.upper(), "sdk_version": "1.0",
    }
    if requires is not None:
        data["requires"] = requires
    (folder / "manifest.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )
    (folder / "main.py").write_text(main, encoding="utf-8")
    if wheels:
        (folder / "wheels").mkdir()
        (folder / "wheels" / "demo-1.0-py3-none-any.whl").write_bytes(b"")
    return folder


class Handle:
    def __init__(self):
        self.removed = False

    def remove(self):
        self.removed = True


class FakeHost:
    def __init__(self):
        self.calls = []
        self.handles = []

    def _new(self, kind, *args):
        self.calls.append((kind,) + args)
        handle = Handle()
        self.handles.append(handle)
        return handle

    def add_panel(self, title, spec):
        return self._new("panel", title)

    def add_button(self, text, on_click):
        return self._new("button", text)

    def add_status(self, text):
        return self._new("status", text)

    def add_menu(self, label, items):
        return self._new("menu", label)

    def add_dialog(self, title, spec):
        return self._new("dialog", title)


class FakeSession:
    def __init__(self):
        self.alive = True

    def is_active(self):
        return self.alive

    def exit(self):
        self.alive = False


lines = []
ok = True


def check(label, cond, detail=""):
    global ok
    ok &= bool(cond)
    lines.append(f"[{'PASS' if cond else 'FAIL'}] {label} {detail}")


tmp = Path(tempfile.mkdtemp(prefix="pfwb_p2_"))
plugins = tmp / "plugins"
plugins.mkdir()
settings_store.SETTINGS_DIR = tmp / "cfg"
settings_store.SETTINGS_FILE = settings_store.SETTINGS_DIR / "settings.json"
settings_store.save({"plugins_enabled": {"disabled": False}})
logs.log_dir = lambda: tmp / "logs"

make(plugins, "a_good", "good")
make(plugins, "b_disabled", "disabled")
make(plugins, "c_conflict", "conflict", requires=["numpy>=1.20"])
make(plugins, "d_raise", "raiser",
     main="def register(ctx):\n    raise RuntimeError('boom')\n")
make(plugins, "e_noregister", "noreg",
     main="VALUE = 1\n")
make(plugins, "f_offline", "offline", main=OFFLINE_MAIN, wheels=True)

install_calls = []


def fake_install(folder, python=None):
    folder = Path(folder)
    if not (folder / "wheels").is_dir():
        return False            # 与真实实现一致：无 wheels 视为未安装
    install_calls.append(folder.name)
    return True


deps.install_offline = fake_install

app = QCoreApplication.instance() or QCoreApplication([])
host = FakeHost()
registry = PluginRegistry(root=plugins, host=host, builtin={"numpy"})
registry.load_all()

by_name = {rec.name: rec for rec in registry.records}
check("扫描到 6 个插件", len(registry.records) == 6,
      f"{[r.name for r in registry.records]}")
check("a_good 正常加载", by_name["good"].state == STATE_LOADED
      and by_name["good"].enabled and by_name["good"].imported)
check("b_disabled 按设置保持关闭", by_name["disabled"].state == STATE_LOADED
      and not by_name["disabled"].enabled
      and not by_name["disabled"].imported)
check("依赖冲突被拒", by_name["conflict"].state == STATE_FAILED
      and "依赖与内置包冲突" in by_name["conflict"].error,
      by_name["conflict"].error)
check("register 异常被捕获", by_name["raiser"].state == STATE_FAILED
      and "register(ctx) 异常" in by_name["raiser"].error,
      by_name["raiser"].error)
check("缺少 register 被拒", by_name["noreg"].state == STATE_FAILED
      and "register(ctx) 函数" in by_name["noreg"].error,
      by_name["noreg"].error)
check("自带 wheels 触发离线安装", install_calls == ["f_offline"],
      f"{install_calls}")
check("失败项开关强制关闭", all(not r.enabled for r in registry.records
                          if r.state == STATE_FAILED))
check("扩展点全部注册", [c[0] for c in host.calls]
      == ["panel", "button", "status", "menu", "dialog"], f"{host.calls}")

good_mod = by_name["good"].module
check("ctx.settings 持久化到插件目录",
      json.loads((plugins / "a_good" / "settings.json").read_text(
          encoding="utf-8"))["greeting"] == "hi")
check("未连接时 get_session 返回 None",
      by_name["good"].ctx.get_session() is None
      and pyfluent_sdk.get_session() is None)

# ---- 会话事件 -------------------------------------------------------
manager = SessionManager()
registry.bind_manager(manager)
fake = FakeSession()
manager.attach(fake, {"version": "2025 R1", "ip": "127.0.0.1",
                      "port": 1234, "password": "x", "pid": 1}, owned=True)
check("session_ready 事件与钩子",
      "session_ready" in good_mod.state["events"]
      and good_mod.state["session_ready"] == 1
      and good_mod.state["version"] == "2025 R1"
      and good_mod.state["session_ok"])
check("pyfluent_sdk.get_session 已可用",
      pyfluent_sdk.get_session() is fake)
manager.set_solving(True)
manager.set_solving(False)
check("solve_end 事件与钩子",
      "solve_end" in good_mod.state["events"]
      and good_mod.state["solve_end"] == 1)
manager.set_progress(3, 10)
check("事件回调异常不抛出", True)

manager._set_state(SessionState.LOST)
check("失联后 get_session 返回 None",
      pyfluent_sdk.get_session() is None)
manager._set_state(SessionState.ACTIVE)

# ---- call_ui --------------------------------------------------------
deadline = time.time() + 3
while not good_mod.state["ui_flag"] and time.time() < deadline:
    app.processEvents()
    time.sleep(0.02)
check("ctx.call_ui 回到主线程", good_mod.state["ui_flag"])

# ---- 禁用 / 启用 ----------------------------------------------------
good = by_name["good"]
check("禁用调用 unregister", registry.disable(good)
      and good_mod.state["unregistered"] == 1)
check("禁用后移除全部界面元素", all(h.removed for h in host.handles[:5]))
check("禁用后事件回调被清空",
      registry._subscriptions.get("session_ready") == []
      and registry._subscriptions.get("solve_end") == [])
check("禁用状态已持久化",
      settings_store.load()["plugins_enabled"].get("good") is False)
check("禁用后模块不卸载", good.module is not None
      and good.imported and good.state == STATE_LOADED)

before = len(host.calls)
ready_before = good_mod.state["session_ready"]
check("重新启用成功", registry.enable(good) and good.enabled)
check("重新启用重新 register",
      good_mod.state["registered"] == 2
      and len(host.calls) == before + 5)
check("重新启用后立即收到 session_ready",
      good_mod.state["session_ready"] == ready_before + 1)
check("启用状态已持久化",
      settings_store.load()["plugins_enabled"].get("good") is True)
check("失败项无法启用", registry.enable(by_name["conflict"]) is False)

# ---- 刷新列表 -------------------------------------------------------
make(plugins, "g_new", "newcomer")
shutil.rmtree(plugins / "b_disabled")
registry.refresh()
refreshed = {rec.name: rec for rec in registry.records}
check("新插件标记待重启", refreshed["newcomer"].state == STATE_PENDING
      and refreshed["newcomer"].enabled)
check("已移除插件标记重启后移除",
      refreshed["disabled"].state == STATE_REMOVED
      and not refreshed["disabled"].enabled)
check("已加载插件未被重新加载",
      refreshed["good"].module is good.module
      and good_mod.state["registered"] == 2)
check("待重启插件不可启用",
      registry.enable(refreshed["newcomer"]) is False)
check("刷新后仍按目录名字母序",
      [r.folder.name for r in registry.records]
      == sorted([r.folder.name for r in registry.records], key=str.casefold))

# ---- 日志 -----------------------------------------------------------
plugin_log = (tmp / "logs" / "plugins.log").read_text(encoding="utf-8")
failure_logs = list((tmp / "logs").glob("*.log"))
check("插件日志汇入统一文件",
      "hello from good" in plugin_log and "已加载 v1.0.0" in plugin_log)
check("事件回调异常写入日志", "事件 iteration 回调异常" in plugin_log)
check("加载失败写入 4.5.8 日志", len(failure_logs) >= 3,
      f"{len(failure_logs)} 个日志文件")

registry.shutdown()
manager._heartbeat.stop()
shutil.rmtree(tmp, ignore_errors=True)

print("\n".join(lines))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
