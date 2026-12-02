# -*- coding: utf-8 -*-
"""面脚本常驻 worker（设计文档 7.3.7 / 7.3.9 / 7.3.10）。

- 全局一个独立进程，按脚本文件分配独立模块命名空间；
- worker 内用 Solver.from_connection(ip, port, password, cleanup_on_exit=False)
  连一次并复用，pyfluent_sdk.get_session() 返回该对象；
- 单次调用超时 10 秒：杀 worker → 重启 → 由主程序中断求解并报错；
- 脚本异常回传完整 traceback；
- 脚本文件变更时拒绝调用，由主程序提示重启脚本进程。
"""
import hashlib
import importlib.util
import inspect
import multiprocessing
import queue
import sys
import threading
import traceback
from pathlib import Path

from app import face_io, face_scripts
from app.serverinfo import LOCAL_HOSTS

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class FaceError(Exception):
    """脚本进程调用失败基类。"""

    def __init__(self, message: str, detail: str = ""):
        super().__init__(message)
        self.detail = detail


class FaceConnectError(FaceError):
    """worker 无法连接 Fluent。"""


class FaceTimeout(FaceError):
    """单次脚本调用超时。"""


class FaceScriptError(FaceError):
    """脚本抛异常或返回值不合法。"""


class FaceScriptModified(FaceError):
    """脚本文件在 worker 加载后被修改。"""


# ---- worker 进程 ------------------------------------------------------
_CACHE = {}


def _ensure_plugin_deps():
    """把插件 deps 目录追加到 sys.path，供面脚本使用选装组件（如 torch）。

    追加而非插入：主环境已装的同名包优先，插件依赖只做补充。
    """
    try:
        from app.plugins import discovery
        root = discovery.plugins_root()
    except Exception:  # noqa: BLE001
        return
    if not root.is_dir():
        return
    for folder in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        target = folder / "deps"
        if not target.is_dir():
            continue
        text = str(target)
        if text not in sys.path:
            sys.path.append(text)


def _connect(target: dict):
    from ansys.fluent.core import Solver

    ip = str(target.get("ip", ""))
    port = target.get("port")
    password = target.get("password") or ""
    kwargs = {}
    if ip not in _LOOPBACK and ip in LOCAL_HOSTS:
        kwargs.update(allow_remote_host=True, insecure_mode=True)
    try:
        return Solver.from_connection(
            ip=ip, port=int(port), password=password,
            cleanup_on_exit=False, **kwargs,
        )
    except TypeError:
        # 旧版 PyFluent 的 from_connection 没有 cleanup_on_exit 参数
        return Solver.from_connection(
            ip=ip, port=int(port), password=password, **kwargs
        )


def _load_script(script_path: str):
    """按文件加载主函数与可选 priority()；文件变更时拒绝继续使用旧模块。"""
    file = Path(script_path)
    if not file.is_file():
        raise FaceScriptError(f"脚本文件不存在：{file}")
    stat = file.stat()
    key = str(file.resolve())
    cached = _CACHE.get(key)
    if cached is not None:
        if (cached["mtime"], cached["size"]) != (stat.st_mtime_ns, stat.st_size):
            raise FaceScriptModified(str(file))
        return cached["func"], cached["priority"]

    try:
        name = face_scripts.validate_script(str(file))
    except face_scripts.ScriptError as exc:
        raise FaceScriptError(str(exc)) from None

    folder = str(file.parent)
    if folder not in sys.path:
        sys.path.insert(0, folder)
    module_name = "pfwb_face_" + hashlib.md5(key.encode("utf-8")).hexdigest()[:12]
    spec = importlib.util.spec_from_file_location(module_name, str(file))
    if spec is None or spec.loader is None:
        raise FaceScriptError(f"无法加载脚本：{file}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:  # noqa: BLE001
        raise FaceScriptError(
            f"脚本加载失败：{file}", traceback.format_exc()
        ) from None
    func = getattr(module, name, None)
    if not inspect.isfunction(func):
        raise FaceScriptError(f"脚本中找不到顶层函数 {name}()")
    priority = getattr(module, "priority", None)
    if priority is not None and not inspect.isfunction(priority):
        raise FaceScriptError("priority 必须是顶层函数")
    _CACHE[key] = {
        "mtime": stat.st_mtime_ns,
        "size": stat.st_size,
        "func": func,
        "priority": priority,
    }
    return func, priority


def _load_function(script_path: str):
    return _load_script(script_path)[0]


_RUNTIME_KEYS = ("flow_time", "time_step", "iteration")


def _runtime(payload: dict) -> dict:
    values = {"flow_time": 0.0, "time_step": 0, "iteration": 0}
    values.update(payload.get("runtime") or {})
    return values


def _parameters(func):
    """返回 (显式参数名列表, 是否声明了 **kwargs)。"""
    try:
        parameters = inspect.signature(func).parameters
    except (TypeError, ValueError):
        return [], False
    requested = [
        name for name, parameter in parameters.items()
        if parameter.kind in (parameter.POSITIONAL_OR_KEYWORD,
                              parameter.KEYWORD_ONLY)
    ]
    var_kwargs = any(
        parameter.kind == parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )
    return requested, var_kwargs


def _call_read(session, payload: dict):
    face_id = payload["face_id"]
    # 面可能在 Fluent 里被改过类型，以当前实际类型为准，避免用旧契约读错叶子。
    type_key = face_io.face_type(session, face_id) or payload["type_key"]
    func = _load_function(payload["script"])
    requested, var_kwargs = _parameters(func)
    runtime = _runtime(payload)
    pass_all_runtime = not requested and var_kwargs
    face_requested = (
        list(payload.get("contract", [])) if pass_all_runtime else
        [name for name in requested if name not in _RUNTIME_KEYS]
    )
    values = face_io.read_face_values(
        session, face_id, type_key, payload.get("zone_id", 0),
        params=face_requested,
        keys=None if pass_all_runtime else face_requested,
    )
    kwargs = {
        key: values[key] for key in face_requested if key in values
    }
    if pass_all_runtime:
        kwargs.update(runtime)
    else:
        kwargs.update({
            key: runtime[key] for key in requested if key in runtime
        })
    try:
        func(**kwargs)
    except Exception as exc:  # noqa: BLE001
        raise FaceScriptError(
            f"{type(exc).__name__}: {exc}", traceback.format_exc()
        ) from None
    return {"values": values}


def _call_write(session, payload: dict):
    func = _load_function(payload["script"])
    requested, var_kwargs = _parameters(func)
    runtime = _runtime(payload)
    pass_all_runtime = not requested and var_kwargs
    kwargs = {}
    if pass_all_runtime:
        kwargs.update(runtime)
    else:
        kwargs.update({
            key: runtime[key] for key in requested if key in runtime
        })
    face_requested = [
        name for name in requested if name not in _RUNTIME_KEYS
    ]
    if face_requested:
        type_key = (
            face_io.face_type(session, payload["face_id"])
            or payload["type_key"]
        )
        values = face_io.read_face_values(
            session, payload["face_id"], type_key, payload.get("zone_id", 0),
            params=face_requested, keys=face_requested,
        )
        kwargs.update({
            key: values[key] for key in face_requested if key in values
        })
    try:
        result = func(**kwargs)
    except Exception as exc:  # noqa: BLE001
        raise FaceScriptError(
            f"{type(exc).__name__}: {exc}", traceback.format_exc()
        ) from None
    if not isinstance(result, dict):
        raise FaceScriptError("框1 脚本必须返回字典")
    type_key = face_io.face_type(session, payload["face_id"]) or payload["type_key"]
    try:
        written = face_io.write_face_values(
            session, payload["face_id"], type_key, result,
            payload.get("zone_id", 0),
        )
    except ValueError as exc:
        # 键名 / 取值不合法属于脚本返回值问题，按脚本错误上报
        raise FaceScriptError(str(exc)) from None
    return {"written": written}


def _call_priority(payload: dict):
    """读取脚本的 priority()；未定义返回 0。"""
    _, priority = _load_script(payload["script"])
    if priority is None:
        return 0.0
    try:
        value = priority()
    except Exception as exc:  # noqa: BLE001
        raise FaceScriptError(
            f"priority() 出错：{type(exc).__name__}: {exc}",
            traceback.format_exc(),
        ) from None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FaceScriptError("priority() 必须返回数字")
    return float(value)


def _error_response(req_id, exc: Exception) -> dict:
    if isinstance(exc, FaceScriptModified):
        kind = "script_modified"
    elif isinstance(exc, FaceScriptError):
        kind = "script"
    elif isinstance(exc, FaceConnectError):
        kind = "connect"
    else:
        kind = "error"
    return {
        "id": req_id,
        "ok": False,
        "error_type": kind,
        "error": f"{type(exc).__name__}: {exc}",
        "traceback": getattr(exc, "detail", "") or traceback.format_exc(),
    }


def worker_main(req_q, resp_q, target: dict):
    """worker 入口：连接一次，循环处理请求。"""
    _ensure_plugin_deps()
    holder = {"session": None}
    try:
        holder["session"] = _connect(target)
        import pyfluent_sdk

        pyfluent_sdk.set_session_provider(lambda: holder["session"])
    except Exception as exc:  # noqa: BLE001
        resp_q.put({
            "op": "ready", "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        })
        return
    resp_q.put({"op": "ready", "ok": True})

    while True:
        req = req_q.get()
        op = req.get("op")
        req_id = req.get("id")
        if op == "shutdown":
            try:
                holder["session"].exit()
            except Exception:  # noqa: BLE001
                pass
            return
        try:
            if op == "reconnect":
                try:
                    holder["session"].exit()
                except Exception:  # noqa: BLE001
                    pass
                holder["session"] = _connect(req.get("target") or target)
                face_io.clear_zone_cache()
                resp_q.put({"id": req_id, "ok": True, "result": True})
            elif op == "read":
                resp_q.put({
                    "id": req_id, "ok": True,
                    "result": _call_read(holder["session"], req),
                })
            elif op == "write":
                resp_q.put({
                    "id": req_id, "ok": True,
                    "result": _call_write(holder["session"], req),
                })
            elif op == "priority":
                resp_q.put({
                    "id": req_id, "ok": True,
                    "result": _call_priority(req),
                })
            else:
                raise FaceError(f"未知请求：{op}")
        except Exception as exc:  # noqa: BLE001
            resp_q.put(_error_response(req_id, exc))


# ---- 主程序侧客户端 ---------------------------------------------------
class FaceWorkerClient:
    """常驻 worker 的启动 / 调用 / 超时重启 / 关闭。"""

    def __init__(self, call_timeout: float = 10.0, start_timeout: float = 30.0):
        self.call_timeout = call_timeout
        self.start_timeout = start_timeout
        self._ctx = multiprocessing.get_context("spawn")
        self._proc = None
        self._req_q = None
        self._resp_q = None
        self._target = {}
        self._seq = 0
        self._lock = threading.RLock()

    def is_running(self) -> bool:
        return self._proc is not None and self._proc.is_alive()

    def start(self, target: dict):
        with self._lock:
            self._start(target)

    def _start(self, target: dict):
        if self.is_running():
            return
        self._target = dict(target)
        self._req_q = self._ctx.Queue()
        self._resp_q = self._ctx.Queue()
        self._proc = self._ctx.Process(
            target=worker_main,
            args=(self._req_q, self._resp_q, self._target),
            daemon=True,
        )
        self._proc.start()
        try:
            ready = self._resp_q.get(timeout=self.start_timeout)
        except queue.Empty:
            self._kill()
            raise FaceConnectError("脚本进程启动超时") from None
        if not ready.get("ok"):
            detail = ready.get("traceback", "")
            self._kill()
            raise FaceConnectError(ready.get("error", "脚本进程连接失败"), detail)

    def _kill(self):
        proc = self._proc
        self._proc = None
        if proc is not None:
            try:
                proc.terminate()
                proc.join(2.0)
            except Exception:  # noqa: BLE001
                pass
        for q in (self._req_q, self._resp_q):
            if q is not None:
                try:
                    q.close()
                except Exception:  # noqa: BLE001
                    pass
        self._req_q = None
        self._resp_q = None

    def call(self, op: str, payload: dict | None = None):
        with self._lock:
            if not self.is_running():
                raise FaceError("脚本进程未启动")
            self._seq += 1
            req_id = self._seq
            request = {"id": req_id, "op": op}
            request.update(payload or {})
            self._req_q.put(request)
            try:
                response = self._resp_q.get(timeout=self.call_timeout)
            except queue.Empty:
                self._recover_timeout()
                raise FaceTimeout(
                    f"脚本调用超时（{self.call_timeout:g} 秒），已重启脚本进程"
                ) from None
            if response.get("id") != req_id:
                raise FaceError("脚本进程响应错位")
            if response.get("ok"):
                return response.get("result")
            kind = response.get("error_type")
            message = response.get("error", "脚本调用失败")
            detail = response.get("traceback", "")
            if kind == "script_modified":
                raise FaceScriptModified(message)
            if kind == "script":
                raise FaceScriptError(message, detail)
            if kind == "connect":
                raise FaceConnectError(message, detail)
            raise FaceError(message, detail)

    def _recover_timeout(self):
        target = self._target
        self._kill()
        try:
            self._start(target)
        except FaceError:
            pass

    def restart(self):
        with self._lock:
            target = self._target
            self._kill()
            if target:
                self._start(target)

    def reconnect(self, target: dict):
        with self._lock:
            if not self.is_running():
                self._start(target)
                return
            self._target = dict(target)
            saved = self.call_timeout
            self.call_timeout = self.start_timeout
            try:
                self.call("reconnect", {"target": target})
            finally:
                self.call_timeout = saved

    def stop(self):
        with self._lock:
            if self.is_running():
                try:
                    self._req_q.put({"op": "shutdown"})
                    self._proc.join(2.0)
                except Exception:  # noqa: BLE001
                    pass
            self._kill()
