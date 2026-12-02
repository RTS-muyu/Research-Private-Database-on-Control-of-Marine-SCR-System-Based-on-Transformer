# -*- coding: utf-8 -*-
"""插件上下文 ctx（设计文档 6.3 / 6.5）。

register(ctx) 拿到的唯一入口；所有异常由主程序捕获，不拖垮界面。
"""
import threading
import traceback
from pathlib import Path

from app.plugins import deps
from app.plugins.plugin_settings import PluginSettings

EVENTS = (
    "solve_start", "solve_end", "iteration",
    "session_ready", "session_lost", "disconnected",
)


class PluginContext:
    def __init__(self, registry, record):
        self._registry = registry
        self._record = record
        self.plugin_dir: Path = record.folder
        self.settings = PluginSettings(record.folder)
        self._handles = []
        self._subscriptions = []
        self._closed = False

    # ---- 会话 --------------------------------------------------------
    @property
    def name(self) -> str:
        return self._record.name

    @property
    def fluent_version(self) -> str:
        return self._registry.fluent_version

    @property
    def deps_path(self) -> Path:
        return deps.deps_dir(self.plugin_dir)

    def get_session(self):
        """未连接时返回 None（6.3）。"""
        return self._registry.get_session()

    # ---- 日志 --------------------------------------------------------
    def log(self, message, level: str = "info"):
        self._registry.plugin_log(self._record, level, str(message))

    # ---- 界面扩展点（声明式，6.5）------------------------------------
    def _guard(self, fn):
        """包一层异常保护：插件界面回调不得拖垮主程序（6.7）。"""
        if not callable(fn):
            return fn

        def guarded(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self.log(
                    f"界面回调异常：{type(exc).__name__}: {exc}\n"
                    f"{traceback.format_exc()}",
                    "error",
                )

        return guarded

    def _guarded(self, value):
        if callable(value):
            return self._guard(value)
        if isinstance(value, dict):
            return {k: self._guarded(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._guarded(v) for v in value]
        return value

    def _add(self, method: str, *args):
        if self._closed:
            raise RuntimeError("插件上下文已关闭")
        host = self._registry.host
        if host is None:
            raise RuntimeError("界面尚未就绪，无法注册扩展点")
        handle = getattr(host, method)(*args)
        if handle is not None:
            self._handles.append(handle)
        return handle

    def add_panel(self, title: str, spec: dict):
        """主工作区面板；spec 为声明式控件树（见《插件编写文档》）。"""
        return self._add("add_panel", title, self._guarded(spec))

    def add_button(self, text: str, on_click):
        return self._add("add_button", text, self._guard(on_click))

    def add_menu(self, label: str, items: list):
        return self._add("add_menu", label, self._guarded(items))

    def add_status(self, text: str):
        return self._add("add_status", text)

    def add_dialog(self, title: str, spec: dict):
        return self._add("add_dialog", title, self._guarded(spec))

    # ---- 事件 --------------------------------------------------------
    def on(self, event: str, callback):
        if event not in EVENTS:
            raise ValueError(
                f"未知事件 {event}，可用：{', '.join(EVENTS)}"
            )
        if not callable(callback):
            raise TypeError("callback 必须可调用")
        self._subscriptions.append((event, callback))
        self._registry.subscribe(self._record, event, callback)

    # ---- 线程 --------------------------------------------------------
    def run_async(self, fn, *args, **kwargs):
        """后台执行长任务，异常只记日志，不影响界面。"""
        def runner():
            try:
                fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                self.log(
                    f"后台任务异常：{type(exc).__name__}: {exc}\n"
                    f"{traceback.format_exc()}",
                    "error",
                )

        thread = threading.Thread(
            target=runner, name=f"plugin-{self.name}", daemon=True
        )
        thread.start()
        return thread

    def call_ui(self, fn, *args, **kwargs):
        """从后台线程回主线程执行。"""
        self._registry.call_ui(fn, *args, **kwargs)

    # ---- 依赖 --------------------------------------------------------
    def install_package(self, package: str, index_url: str | None = None):
        """C 方案：联网安装到插件 deps 目录（不改主 venv）。"""
        try:
            path = deps.install_online(
                self.plugin_dir, package, index_url=index_url
            )
            deps.ensure_on_path(self.plugin_dir)
            self.log(f"已安装依赖 {package} → {path}")
            return path
        except deps.DependencyError as exc:
            self.log(f"依赖安装失败 {package}：{exc}", "error")
            raise

    # ---- 生命周期 ----------------------------------------------------
    def close(self):
        """禁用 / 卸载：移除界面元素与事件回调，不卸载模块（7.6.4）。"""
        if self._closed:
            return
        self._closed = True
        for handle in reversed(self._handles):
            try:
                handle.remove()
            except Exception:  # noqa: BLE001
                pass
        self._handles.clear()
        self._registry.unsubscribe_all(self._record)
        self._subscriptions.clear()
