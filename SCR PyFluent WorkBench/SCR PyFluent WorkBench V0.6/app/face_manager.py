# -*- coding: utf-8 -*-
"""面脚本执行管理（设计文档 7.3.7 / 7.3.8 / 7.3.9 / 7.3.10）。

主程序不直接执行用户脚本：所有脚本调用都经常驻 worker。
求解循环每完成一次迭代 / 时间步调用 run_cycle()：
先按读取脚本优先级从高到低执行框2，再按写入脚本优先级从高到低执行框1。
"""
from pathlib import Path
import time

from PySide6.QtCore import QObject

from app import face_io, fluent_session
from app.face_config import FaceStore, contract_keys
from app.face_worker import (
    FaceConnectError, FaceError, FaceScriptModified, FaceWorkerClient,
)
from app.session_manager import SessionState


def _stamp(config) -> tuple:
    entries = []
    for path in (config.write_script, config.read_script):
        if not path:
            entries.append(("", 0, 0))
            continue
        try:
            stat = Path(path).stat()
            entries.append((str(path), stat.st_mtime_ns, stat.st_size))
        except OSError:
            entries.append((str(path), -1, -1))
    return tuple(entries)


class FaceManager(QObject):
    """面配置执行器：worker 生命周期 + 每次迭代的脚本调用。"""

    def __init__(self, store: FaceStore, manager=None,
                 call_timeout: float = 10.0, parent=None):
        super().__init__(parent)
        self.store = store
        self.manager = manager
        self.client = FaceWorkerClient(call_timeout=call_timeout)
        self._stamps = {}
        if manager is not None:
            manager.state_changed.connect(self._on_state_changed)

    def bind_manager(self, manager):
        if self.manager is manager:
            return
        self.manager = manager
        manager.state_changed.connect(self._on_state_changed)

    # ---- 状态 --------------------------------------------------------
    def has_enabled(self) -> bool:
        return any(config.enabled() for config in self.store.items())

    def _enabled(self) -> list:
        return [config for config in self.store.items() if config.enabled()]

    def _target(self) -> dict:
        if self.manager is None:
            raise FaceConnectError("尚未连接 Fluent")
        session = getattr(self.manager, "session", None)
        if session is not None:
            try:
                active = session.is_active()
            except Exception:  # noqa: BLE001
                active = False
            if not active:
                raise FaceConnectError(
                    "Fluent 连接已断开，请重新连接后再启用面脚本"
                )
            params = fluent_session.connection_params(session)
            if params and params.get("port"):
                return params
        info = self.manager.info or {}
        ip = str(info.get("ip") or "")
        port = info.get("port")
        if ip and ip != "本机" and port not in (None, "", "—"):
            try:
                return {
                    "ip": ip, "port": int(port),
                    "password": info.get("password") or "",
                }
            except (TypeError, ValueError):
                pass
        raise FaceConnectError("无法获取 Fluent 连接信息，脚本进程无法启动")

    def _start_with_retry(self):
        """启动 worker；对 gRPC 连接被重置做短暂重试。"""
        last = None
        for attempt in range(3):
            try:
                self.client.start(self._target())
                self.snapshot_all()
                return
            except FaceConnectError as exc:
                last = exc
                retryable = any(
                    token in str(exc) for token in (
                        "Stream removed", "10054",
                        "Connection reset", "连接被重置",
                    )
                )
                if not retryable or attempt == 2:
                    break
                time.sleep(0.5 * (attempt + 1))
        detail = getattr(last, "detail", "")
        raise FaceConnectError(
            f"{last}；请确认 Fluent 仍在运行，并在主界面重新连接后再试",
            detail,
        ) from None

    # ---- 脚本变更（7.3.10）-------------------------------------------
    def snapshot_all(self):
        self._stamps = {
            config.key: _stamp(config) for config in self.store.items()
        }

    def snapshot_missing(self):
        for config in self.store.items():
            self._stamps.setdefault(config.key, _stamp(config))

    def modified_scripts(self) -> list:
        """已启用且脚本文件在 worker 加载后发生变化的配置。"""
        changed = []
        for config in self._enabled():
            known = self._stamps.get(config.key)
            if known is not None and known != _stamp(config):
                changed.append(config)
        return changed

    def forget(self, key):
        self._stamps.pop(key, None)

    def acknowledge(self, config):
        """脚本绑定变化后刷新快照：换脚本 / 清空脚本不算文件被修改。"""
        if self.client.is_running():
            self._stamps[config.key] = _stamp(config)

    # ---- worker 生命周期 ---------------------------------------------
    def ensure_started(self):
        if self.client.is_running():
            self.snapshot_missing()
            return
        self._start_with_retry()

    def restart_worker(self):
        if self.client.is_running():
            self.client.restart()
        else:
            self._start_with_retry()
        self.snapshot_all()

    def reconnect(self):
        if self.manager is None:
            return
        self.client.reconnect(self._target())
        self.snapshot_all()

    def shutdown(self):
        self.client.stop()
        self._stamps.clear()

    def set_call_timeout(self, value: float):
        """更新脚本单次调用超时（秒），立即作用于运行中的 worker。"""
        self.client.call_timeout = float(value)

    def _on_state_changed(self, value: str):
        state = SessionState(value)
        if state == SessionState.ACTIVE:
            if self.client.is_running():
                try:
                    self.reconnect()
                except FaceError:
                    pass
        elif state == SessionState.CLOSED:
            self.shutdown()

    # ---- 每次迭代 / 时间步（7.3.8）-----------------------------------
    def run_cycle(self) -> list:
        configs = self._enabled()
        if not configs:
            return []
        if self.modified_scripts():
            raise FaceScriptModified("脚本已修改，需重启脚本进程")
        self.ensure_started()
        session = getattr(self.manager, "session", None)
        runtime = face_io.runtime_values(session)
        jobs = []
        for config in configs:
            payload = {
                "face_id": config.face_id,
                "zone_id": config.zone_id,
                "type_key": config.type_key,
                "contract": contract_keys(config.type_key),
                "runtime": runtime,
            }
            if config.read_enabled:
                jobs.append((
                    config, "read", dict(payload, script=config.read_script)
                ))
            if config.write_enabled:
                jobs.append((
                    config, "write", dict(payload, script=config.write_script)
                ))
        # priority() 每轮每个脚本只调用一次；缺省 0，数值越大越先执行。
        priorities = {}
        for _, _, payload in jobs:
            path = payload["script"]
            if path not in priorities:
                priorities[path] = self.client.call(
                    "priority", {"script": path}
                )
        reads = [job for job in jobs if job[1] == "read"]
        writes = [job for job in jobs if job[1] == "write"]
        reads.sort(key=lambda job: -priorities[job[2]["script"]])
        writes.sort(key=lambda job: -priorities[job[2]["script"]])
        results = []
        for config, op, payload in reads + writes:
            try:
                result = self.client.call(op, payload)
            except FaceScriptModified:
                raise FaceScriptModified(
                    "脚本已修改，需重启脚本进程"
                ) from None
            results.append({
                "face_id": config.face_id,
                "op": op,
                "priority": priorities[payload["script"]],
                "result": result,
            })
        return results
