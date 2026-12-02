# -*- coding: utf-8 -*-
"""会话生命周期（设计文档 4.6）。

状态机：
    未创建 → 创建中 → 活跃 ──断连──→ 重连中 ──成功──→ 活跃
                        │                 └──50 次失败──→ 失联
                        └──→ 关闭 / 回收

重连在后台线程执行，保证 4.6.5 要求的「正在重连（n/50）」动效不被阻塞。
关闭语义按 4.6.4 区分归属：本软件新建 → 结束进程；接管 → 先停再断。
"""
import time
from enum import Enum

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from app import fluent_session


class SessionState(str, Enum):
    NONE = "未创建"
    CREATING = "创建中"
    ACTIVE = "活跃"
    RECONNECTING = "重连中"
    LOST = "失联"
    CLOSED = "关闭"


class _ReconnectWorker(QThread):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, target: dict, interval_ms: int, max_attempts: int):
        super().__init__()
        self._target = target
        self._interval = interval_ms
        self._max = max_attempts
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        last_error = "连接失败"
        for attempt in range(1, self._max + 1):
            if self._stop:
                return
            self.progress.emit(attempt, self._max)
            try:
                session = fluent_session.connect(
                    self._target["ip"], self._target["port"],
                    self._target["password"],
                )
                self.succeeded.emit(session)
                return
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
            self.msleep(self._interval)
        if not self._stop:
            self.failed.emit(last_error)


class _LaunchWorker(QThread):
    done = Signal(object, str)

    def __init__(self, cfg: dict, version: dict):
        super().__init__()
        self._cfg = cfg
        self._version = version

    def run(self):
        try:
            session = fluent_session.launch(self._cfg, self._version)
            self.done.emit(session, "")
        except Exception as exc:  # noqa: BLE001
            self.done.emit(None, f"{type(exc).__name__}: {exc}")


class _CloseWorker(QThread):
    finished_close = Signal()

    def __init__(self, session, owned: bool, keep_alive: bool = False,
                 wait_stop_s: float = 3.0):
        super().__init__()
        self._session = session
        self._owned = owned
        self._keep = keep_alive
        self._wait = wait_stop_s

    def run(self):
        session = self._session
        if self._keep:
            # 保留 Fluent：只断开 gRPC，不调用 exit()，进程继续运行
            self.finished_close.emit()
            return
        try:
            if not self._owned:
                # 4.6.4 先停再断：最多等 3 秒，超时不再等待
                try:
                    session.solution.run_calculation.interrupt()
                except Exception:  # noqa: BLE001
                    pass
                deadline = time.time() + self._wait
                while time.time() < deadline:
                    try:
                        if not session.solution.run_calculation.is_active():
                            break
                    except Exception:  # noqa: BLE001
                        break
                    time.sleep(0.2)
        finally:
            try:
                session.exit()      # 接管实例 cleanup_on_exit=False，只断连
            except Exception:       # noqa: BLE001
                pass
            self.finished_close.emit()


class SessionManager(QObject):
    """单会话管理器（4.7.6 多会话预留：外部按列表持有即可）。"""

    state_changed = Signal(str)
    reconnect_progress = Signal(int, int)
    reconnect_failed = Signal(str)
    progress_changed = Signal(int, int, bool)   # current, total, is_transient
    solving_changed = Signal(bool)              # 6.3 插件事件：求解开始 / 结束
    closed = Signal()

    def __init__(self, interval_ms: int = 200, max_attempts: int = 50):
        super().__init__()
        self.interval_ms = interval_ms
        self.max_attempts = max(max_attempts, 50)   # 4.6.5：不得少于 50 次
        self.session = None
        self.info: dict = {}          # 版本 / 地址 / 端口 / PID
        self.owned = False            # True = 本软件新建
        self.keep_on_exit = False     # True = 退出软件时保留 Fluent（显示 GUI 时默认）
        self.state = SessionState.NONE
        self._target: dict = {}
        self._reconnect_worker = None
        self._close_worker = None
        self._heartbeat = QTimer(self)
        self._heartbeat.setInterval(3000)
        self._heartbeat.timeout.connect(self._check_alive)
        self._progress = (0, 0, False)

    # ---- 状态 --------------------------------------------------------
    def _set_state(self, state: SessionState):
        self.state = state
        self.state_changed.emit(state.value)

    def attach(self, session, info: dict, owned: bool, target: dict | None = None,
               keep_on_exit: bool = False):
        """会话已建立：进入活跃态并启动心跳。"""
        self.session = session
        self.info = dict(info)
        self.owned = owned
        self.keep_on_exit = keep_on_exit
        self._target = target or {
            "ip": info.get("ip"), "port": info.get("port"),
            "password": info.get("password"),
        }
        self._set_state(SessionState.ACTIVE)
        self._heartbeat.start()

    # ---- 心跳与重连（4.6.5）-------------------------------------------
    def _check_alive(self):
        if self.state != SessionState.ACTIVE or self.session is None:
            return
        # 求解中 Fluent 忙于迭代，心跳查询会阻塞界面线程数秒；
        # 此时求解任务自身会捕获断连，无需心跳探测。
        if self.is_solving():
            return
        try:
            alive = self.session.is_active()
        except Exception:  # noqa: BLE001
            alive = False
        if not alive:
            self.begin_reconnect()

    def begin_reconnect(self):
        if self.state == SessionState.RECONNECTING:
            return
        if not self._target.get("ip"):
            self._set_state(SessionState.LOST)
            return
        self._heartbeat.stop()
        self._set_state(SessionState.RECONNECTING)
        self._reconnect_worker = _ReconnectWorker(
            self._target, self.interval_ms, self.max_attempts
        )
        self._reconnect_worker.progress.connect(self.reconnect_progress.emit)
        self._reconnect_worker.succeeded.connect(self._on_reconnect_ok)
        self._reconnect_worker.failed.connect(self._on_reconnect_failed)
        self._reconnect_worker.start()

    def _on_reconnect_ok(self, session):
        self.session = session
        self._set_state(SessionState.ACTIVE)
        self._heartbeat.start()

    def _on_reconnect_failed(self, error: str):
        # 4.6.5：转失联态，显示手动重连入口，不退出软件
        self._set_state(SessionState.LOST)
        self.reconnect_failed.emit(error)

    def manual_reconnect(self):
        if self.state in (SessionState.LOST, SessionState.CLOSED):
            self.begin_reconnect()

    # ---- 求解进度（4.7.5）---------------------------------------------
    def set_progress(self, current: int, total: int, is_transient: bool = False):
        self._progress = (current, total, is_transient)
        self.progress_changed.emit(current, total, is_transient)

    def progress_text(self) -> str:
        current, total, _ = self._progress
        if not total:
            return "- / -"
        return f"{current} / {total}"

    # ---- 关闭（4.6.4）--------------------------------------------------
    def close_session(self, on_done=None):
        """完整关闭：按归属决定杀进程还是只断连。"""
        if self.session is None:
            self._set_state(SessionState.CLOSED)
            if on_done:
                on_done()
            return
        self._heartbeat.stop()
        if self._reconnect_worker is not None and self._reconnect_worker.isRunning():
            self._reconnect_worker.stop()
        self._close_worker = _CloseWorker(self.session, self.owned, self.keep_on_exit)
        if on_done:
            self._close_worker.finished_close.connect(on_done)
        self._close_worker.finished_close.connect(self._on_closed)
        self._close_worker.start()

    def _on_closed(self):
        self.session = None
        self._set_state(SessionState.CLOSED)
        self.closed.emit()

    def is_solving(self) -> bool:
        return getattr(self, "_solving", False)

    def set_solving(self, solving: bool):
        if getattr(self, "_solving", False) == solving:
            return
        self._solving = solving
        self.solving_changed.emit(solving)
