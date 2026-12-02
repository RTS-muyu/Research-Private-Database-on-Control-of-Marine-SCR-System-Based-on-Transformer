# -*- coding: utf-8 -*-
"""插件加载器与状态管理（设计文档 6.2 / 6.3 / 6.7 / 7.6.3）。

- 加载失败不中断启动：记录原因，开关强制关闭；
- 重连不重新加载插件；
- 启用 / 禁用即时生效（unregister / register），不卸载模块；
- 刷新列表只更新列表，不重新加载已加载插件。
"""
import hashlib
import importlib.util
import sys
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal

import pyfluent_sdk

from app import logs, settings_store
from app.errors import SEV_FATAL, Failure
from app.plugins import deps, discovery
from app.plugins.context import PluginContext
from app.plugins.manifest import Manifest
from app.session_manager import SessionState

STATE_LOADED = "loaded"            # 正常
STATE_FAILED = "failed"            # 加载失败
STATE_PENDING = "pending_restart"  # 待重启生效
STATE_REMOVED = "removed"          # 已移除
STATE_INSTALLING = "installing"    # 选装组件安装中


@dataclass
class PluginRecord:
    folder: Path
    manifest: Manifest | None = None
    state: str = STATE_PENDING
    error: str = ""
    enabled: bool = False
    module: object = None
    ctx: PluginContext | None = None
    imported: bool = False

    @property
    def name(self) -> str:
        return self.manifest.name if self.manifest else self.folder.name

    @property
    def display_name(self) -> str:
        return self.manifest.display_name if self.manifest else self.folder.name

    @property
    def version(self) -> str:
        return self.manifest.version if self.manifest else "—"

    @property
    def description(self) -> str:
        return self.manifest.description if self.manifest else ""


class _UiInvoker(QObject):
    invoked = Signal(object)


class PluginRegistry(QObject):
    changed = Signal()

    def __init__(self, root: Path | None = None, host=None,
                 builtin: set[str] | None = None):
        super().__init__()
        self.root = Path(root) if root is not None else discovery.plugins_root()
        self.host = host
        self._builtin = builtin
        self._records: list[PluginRecord] = []
        self._subscriptions: dict[str, list[tuple[PluginRecord, object]]] = {}
        self._manager = None
        self._loaded_once = False
        self._shutting_down = False
        self._gui_thread = QThread.currentThread()
        self._invoker = _UiInvoker()
        self._invoker.invoked.connect(self._run_ui)
        pyfluent_sdk.set_session_provider(self.get_session)
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

    # ---- 只读 --------------------------------------------------------
    @property
    def records(self) -> list[PluginRecord]:
        return list(self._records)

    def attach_host(self, host):
        self.host = host

    @property
    def fluent_version(self) -> str:
        if self._manager is None or self._manager.state != SessionState.ACTIVE:
            return ""
        return self._manager.info.get("version", "")

    def get_session(self):
        """未连接时返回 None（6.3）。"""
        if self._manager is None:
            return None
        if self._manager.state != SessionState.ACTIVE:
            return None
        return self._manager.session

    # ---- 加载与发现 --------------------------------------------------
    def load_all(self):
        """启动时加载：在求解配置确定、进入主界面后调用一次。"""
        if self._loaded_once:
            return
        self._loaded_once = True
        try:
            self.root.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass

        for item in discovery.scan(self.root):
            rec = PluginRecord(folder=item.folder, manifest=item.manifest)
            self._records.append(rec)
            if not item.ok:
                self._fail(rec, item.error)
                continue
            rec.enabled = self._enabled_setting(rec)
            rec.state = STATE_LOADED
            if rec.enabled:
                if self._needs_install(rec):
                    self._start_install(rec)
                else:
                    self._load(rec)
        self._save_enabled()
        self.changed.emit()

    def refresh(self):
        """7.6.1：重新扫描，只更新列表；新插件标记待重启。"""
        found = {item.folder: item for item in discovery.scan(self.root)}
        existing = {rec.folder: rec for rec in self._records}
        records: list[PluginRecord] = []

        for rec in self._records:
            item = found.get(rec.folder)
            if item is None:
                if rec.state in (STATE_PENDING, STATE_FAILED):
                    continue        # 未加载过且目录已消失，直接不显示
                rec.state = STATE_REMOVED
                rec.enabled = False
            records.append(rec)

        for folder, item in found.items():
            if folder in existing:
                continue
            rec = PluginRecord(folder=folder, manifest=item.manifest)
            if not item.ok:
                self._fail(rec, item.error)
            else:
                rec.state = STATE_PENDING
                rec.enabled = self._enabled_setting(rec)
            records.append(rec)

        records.sort(key=lambda r: r.folder.name.casefold())
        self._records = records
        self.changed.emit()

    # ---- 启用 / 禁用（7.6.4）-----------------------------------------
    def enable(self, rec: PluginRecord) -> bool:
        if rec.state in (STATE_PENDING, STATE_REMOVED, STATE_INSTALLING):
            return False
        if rec.state == STATE_FAILED:
            # 选装组件安装失败后允许重新打开开关重试
            if not self._retryable(rec):
                return False
            rec.error = ""
            rec.state = STATE_PENDING
        if rec.enabled and rec.state == STATE_LOADED:
            return True
        if self._needs_install(rec):
            self._start_install(rec)
            return True
        if not rec.imported:
            self._load(rec)
        else:
            if not self._register_again(rec):
                return False
            if self.get_session() is not None:
                self._call_hook(rec, "on_session_ready")
        rec.enabled = rec.state == STATE_LOADED
        self._save_enabled()
        self.changed.emit()
        return rec.enabled

    def disable(self, rec: PluginRecord) -> bool:
        if rec.state != STATE_LOADED or not rec.enabled:
            return False
        self._call_hook(rec, "unregister")
        if rec.ctx is not None:
            rec.ctx.close()
            rec.ctx = None
        rec.enabled = False
        self._save_enabled()
        self.changed.emit()
        return True

    def set_enabled(self, rec: PluginRecord, enabled: bool) -> bool:
        # 7.6.3：待重启项只预设状态，重启后按此加载
        if rec.state == STATE_PENDING:
            rec.enabled = bool(enabled)
            self._save_enabled()
            self.changed.emit()
            return True
        return self.enable(rec) if enabled else self.disable(rec)

    # ---- 会话绑定与事件 ----------------------------------------------
    def bind_manager(self, manager):
        self._manager = manager
        manager.state_changed.connect(self._on_state_changed)
        manager.progress_changed.connect(self._on_progress)
        signal = getattr(manager, "solving_changed", None)
        if signal is not None:
            signal.connect(self._on_solving_changed)

    def subscribe(self, record: PluginRecord, event: str, callback):
        self._subscriptions.setdefault(event, []).append((record, callback))

    def unsubscribe_all(self, record: PluginRecord):
        for event, items in self._subscriptions.items():
            items[:] = [(r, cb) for r, cb in items if r is not record]

    def dispatch(self, event: str, payload: dict | None = None):
        data = payload or {}
        for record, callback in list(self._subscriptions.get(event, [])):
            try:
                callback(data)
            except Exception as exc:  # noqa: BLE001
                self.plugin_log(
                    record, "error",
                    f"事件 {event} 回调异常：{type(exc).__name__}: {exc}",
                )

    def _on_state_changed(self, value: str):
        state = SessionState(value)
        if state == SessionState.ACTIVE:
            self.dispatch("session_ready")
            for rec in self._records:
                if rec.state == STATE_LOADED and rec.enabled:
                    self._call_hook(rec, "on_session_ready")
        elif state == SessionState.LOST:
            self.dispatch("session_lost")
        elif state == SessionState.CLOSED:
            self.dispatch("disconnected")

    def _on_progress(self, current: int, total: int, is_transient: bool):
        self.dispatch("iteration", {
            "current": current, "total": total, "transient": is_transient,
        })

    def _on_solving_changed(self, solving: bool):
        if solving:
            self.dispatch("solve_start")
        else:
            self.dispatch("solve_end")
            for rec in self._records:
                if rec.state == STATE_LOADED and rec.enabled:
                    self._call_hook(rec, "on_solve_end")

    # ---- 日志与线程 --------------------------------------------------
    def plugin_log(self, record: PluginRecord, level: str, message: str):
        logs.append_plugin_log(record.name, level, message)

    def call_ui(self, fn, *args, **kwargs):
        def job():
            try:
                fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                logs.append_plugin_log(
                    "ui", "error",
                    f"call_ui 异常：{type(exc).__name__}: {exc}",
                )

        if QThread.currentThread() is self._gui_thread:
            job()
        else:
            try:
                self._invoker.invoked.emit(job)
            except RuntimeError:
                pass        # 软件退出中，界面已不可用

    def _run_ui(self, job):
        job()

    def shutdown(self):
        """退出软件：逐个 unregister 并移除界面元素。"""
        self._shutting_down = True
        for rec in self._records:
            if rec.state == STATE_LOADED and rec.enabled:
                self._call_hook(rec, "unregister")
                if rec.ctx is not None:
                    rec.ctx.close()
                    rec.ctx = None

    # ---- 内部 --------------------------------------------------------
    def _load(self, rec: PluginRecord) -> bool:
        manifest = rec.manifest
        if manifest is None:
            self._fail(rec, "manifest 无效")
            return False

        hit = deps.conflicts(manifest.requires, self._builtin)
        if hit:
            self._fail(
                rec,
                "依赖与内置包冲突：" + "、".join(hit)
                + "（6.4 不允许插件声明内置包）",
            )
            return False

        try:
            deps.install_offline(rec.folder)
        except deps.DependencyError as exc:
            self._fail(rec, str(exc), exc)
            return False
        deps.ensure_on_path(rec.folder)

        if (manifest.optional_component
                and not self._probe_available(manifest.probe_import)):
            self._fail(
                rec,
                f"选装组件未安装（缺少模块 {manifest.probe_import}），"
                "请重新打开开关安装",
            )
            return False

        if rec.module is None:
            try:
                folder_text = str(rec.folder)
                if folder_text not in sys.path:
                    sys.path.insert(0, folder_text)
                module_name = "pyfluent_plugin_" + hashlib.md5(
                    manifest.name.encode("utf-8")
                ).hexdigest()[:10]
                spec = importlib.util.spec_from_file_location(
                    module_name, manifest.entry_path
                )
                if spec is None or spec.loader is None:
                    raise ImportError(f"无法加载入口文件 {manifest.entry}")
                module = importlib.util.module_from_spec(spec)
                sys.modules[module_name] = module
                spec.loader.exec_module(module)
                rec.module = module
                rec.imported = True
            except BaseException as exc:  # noqa: BLE001
                self._fail(rec, f"导入失败：{type(exc).__name__}: {exc}", exc)
                return False

        if not self._register_again(rec):
            return False
        rec.state = STATE_LOADED
        rec.error = ""
        if self.get_session() is not None:
            self._call_hook(rec, "on_session_ready")
        self.plugin_log(rec, "info", f"已加载 v{manifest.version}")
        return True

    def _register_again(self, rec: PluginRecord) -> bool:
        register = getattr(rec.module, "register", None)
        if not callable(register):
            self._fail(rec, "入口文件未提供 register(ctx) 函数")
            return False
        rec.ctx = PluginContext(self, rec)
        try:
            register(rec.ctx)
        except BaseException as exc:  # noqa: BLE001
            rec.ctx.close()
            rec.ctx = None
            self._fail(rec, f"register(ctx) 异常：{type(exc).__name__}: {exc}", exc)
            return False
        return True

    def _call_hook(self, rec: PluginRecord, name: str):
        hook = getattr(rec.module, name, None)
        if not callable(hook):
            return
        try:
            hook()
        except BaseException as exc:  # noqa: BLE001
            self.plugin_log(
                rec, "error",
                f"{name}() 异常：{type(exc).__name__}: {exc}",
            )

    def _fail(self, rec: PluginRecord, message: str,
              exc: BaseException | None = None):
        rec.state = STATE_FAILED
        rec.error = message
        rec.enabled = False
        if rec.ctx is not None:
            rec.ctx.close()
            rec.ctx = None

        detail = message if exc is None else f"{type(exc).__name__}: {exc}"
        tb = message if exc is None else "".join(
            traceback.format_exception(type(exc), exc, exc.__traceback__)
        )
        self.plugin_log(rec, "error", message)
        failure = Failure(
            SEV_FATAL, "插件加载失败", "请联系插件作者，或查看插件日志详情",
            False, "插件", detail, tb,
        )
        logs.write_failure(
            "插件", failure,
            snapshot={"插件": rec.name, "目录": str(rec.folder)},
        )

    def _enabled_setting(self, rec: PluginRecord) -> bool:
        mapping = settings_store.get("plugins_enabled", {}) or {}
        default = rec.manifest.default_enabled if rec.manifest else True
        return bool(mapping.get(rec.name, default))

    # ---- 选装组件 ----------------------------------------------------
    def _retryable(self, rec: PluginRecord) -> bool:
        return bool(rec.manifest and rec.manifest.optional_component)

    def _needs_install(self, rec: PluginRecord) -> bool:
        """随包提供了组件 wheel，且当前环境（含插件 deps）里探测不到。"""
        manifest = rec.manifest
        if manifest is None or not manifest.optional_component:
            return False
        deps.ensure_on_path(rec.folder)
        if self._probe_available(manifest.probe_import):
            return False
        source = manifest.wheels_source_path
        return (source is not None and source.is_dir()
                and any(source.glob("*.whl")))

    @staticmethod
    def _probe_available(module: str) -> bool:
        try:
            return importlib.util.find_spec(module) is not None
        except (ImportError, ValueError):
            return False

    def _start_install(self, rec: PluginRecord):
        """后台 pip 安装选装组件，完成后回主线程加载插件。"""
        manifest = rec.manifest
        rec.state = STATE_INSTALLING
        rec.enabled = True
        rec.error = ""
        self._save_enabled()
        self.plugin_log(rec, "info", f"开始安装选装组件：{manifest.wheels_source}")
        self.changed.emit()

        folder = rec.folder
        source = manifest.wheels_source_path

        def job():
            try:
                ok = deps.install_from(folder, source)
                message = "" if ok else "随包目录中没有可安装的 wheel"
            except BaseException as exc:  # noqa: BLE001
                ok = False
                message = f"{type(exc).__name__}: {exc}"
            self.call_ui(self._install_finished, rec, ok, message)

        threading.Thread(
            target=job, name=f"plugin-install-{manifest.name}", daemon=True
        ).start()

    def _install_finished(self, rec: PluginRecord, ok: bool, message: str):
        if self._shutting_down:
            return
        if not ok:
            self._fail(rec, f"选装组件安装失败：{message}")
            self._save_enabled()
            self.changed.emit()
            return
        self.plugin_log(rec, "info", "选装组件安装完成")
        if not rec.imported:
            self._load(rec)
        else:
            rec.state = STATE_LOADED
        rec.enabled = rec.state == STATE_LOADED
        self._save_enabled()
        self.changed.emit()

    def _save_enabled(self):
        if self._shutting_down:
            return
        mapping = {}
        for rec in self._records:
            if rec.manifest is not None and rec.state in (
                    STATE_LOADED, STATE_PENDING, STATE_INSTALLING):
                mapping[rec.name] = bool(rec.enabled)
        settings_store.set_value("plugins_enabled", mapping)
