# -*- coding: utf-8 -*-
"""阶段三 7.3-B 面脚本执行验证。

覆盖：常驻 worker（7.3.7）、按脚本文件独立模块命名空间、
框2 读取 → 框1 写入时序（7.3.8）、脚本异常 traceback（7.3.9）、
10 秒超时杀进程并重启（7.3.9）、脚本修改检测与重启（7.3.10）、
断连重连重建会话、关闭软件终止 worker。
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
FAKE = Path(__file__).resolve().parent / "fake_ansys"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(FAKE))

from PySide6.QtCore import QCoreApplication  # noqa: E402

from app.face_config import FaceConfig, FaceStore  # noqa: E402
from app.face_manager import FaceManager  # noqa: E402
from app.face_worker import (  # noqa: E402
    FaceScriptError, FaceScriptModified, FaceTimeout,
)
from app.session_manager import SessionManager  # noqa: E402

STAGE = ROOT / "verify" / "stage10"
results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def write_script(path: Path, velocity: float):
    path.write_text(
        "# -*- coding: utf-8 -*-\n"
        "def write_face_values():\n"
        f"    return {{\"velocity\": {velocity}}}\n",
        encoding="utf-8",
    )


def read_script(path: Path, out_path: Path):
    path.write_text(
        "# -*- coding: utf-8 -*-\n"
        "import json\n\n"
        "def read_face_values(velocity=None, pressure=None, temperature=None,\n"
        "                     species=None):\n"
        f"    with open({str(out_path)!r}, 'w', encoding='utf-8') as f:\n"
        "        json.dump({'velocity': velocity, 'pressure': pressure,\n"
        "                   'temperature': temperature, 'species': species}, f)\n",
        encoding="utf-8",
    )


class DummySession:
    def is_active(self):
        return True

    def exit(self):
        pass

    def rp_vars(self, name=None, val=None):
        return {
            "flow-time": 0.0123, "time-step": 7,
            "number-of-iterations": 42,
        }.get(name, 0)


TARGET = {"ip": "127.0.0.1", "port": 54321, "password": "x"}


def info():
    return {"version": "2025 R1", "ip": "127.0.0.1", "port": 54321,
            "password": "x", "pid": 1234, "case_loaded": True}


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main() -> int:
    app = QCoreApplication(sys.argv)
    tmp = Path(tempfile.mkdtemp(prefix="pfwb_worker_"))

    write_a = tmp / "write_a.py"
    write_b = tmp / "write_b.py"
    read_a = tmp / "read_a.py"
    read_b = tmp / "read_b.py"
    out_a = tmp / "read_a.json"
    out_b = tmp / "read_b.json"
    write_script(write_a, 4.2)
    write_script(write_b, 9.9)
    read_script(read_a, out_a)
    read_script(read_b, out_b)

    store = FaceStore()
    store.add(FaceConfig(
        face_id="velocity-inlet-5", zone_id=5, type_key="velocity_inlet",
        write_script=str(write_a), read_script=str(read_a),
        write_enabled=True, read_enabled=True,
    ))
    store.add(FaceConfig(
        face_id="velocity-inlet-6", zone_id=6, type_key="velocity_inlet",
        write_script=str(write_b), read_script=str(read_b),
        write_enabled=True, read_enabled=True,
    ))

    manager = SessionManager()
    manager.attach(DummySession(), info(), owned=False, target=TARGET)
    face_manager = FaceManager(store, manager, call_timeout=2.0)

    # ---- 7.3.7 常驻 worker ----
    face_manager.ensure_started()
    check("首次启用启动 worker", face_manager.client.is_running())
    pid = face_manager.client._proc.pid

    # ---- 7.3.8 读 → 写时序 + 独立模块命名空间 ----
    results_cycle = face_manager.run_cycle()
    ops = [(r["face_id"], r["op"]) for r in results_cycle]
    check(
        "先读取阶段后写入阶段（7.3.8）",
        ops == [
            ("velocity-inlet-5", "read"), ("velocity-inlet-6", "read"),
            ("velocity-inlet-5", "write"), ("velocity-inlet-6", "write"),
        ],
        str(ops),
    )
    written = {
        r["face_id"]: r["result"]["written"] for r in results_cycle
        if r["op"] == "write"
    }
    check("框1 返回字典写入 Fluent（7.3.7）",
          written.get("velocity-inlet-5", {}).get("velocity") == 4.2
          and written.get("velocity-inlet-6", {}).get("velocity") == 9.9,
          str(written))
    check("worker 常驻复用同一进程",
          face_manager.client._proc.pid == pid)
    first_a = read_json(out_a)
    first_b = read_json(out_b)
    check("框2 由 SDK 在 worker 内读取（7.3.7）",
          first_a.get("velocity") == 2.0 and first_b.get("velocity") == 1.0,
          f"{first_a.get('velocity')} / {first_b.get('velocity')}")

    face_manager.run_cycle()
    second_a = read_json(out_a)
    second_b = read_json(out_b)
    check("写入结果进入下一迭代读取（7.3.8）",
          second_a.get("velocity") == 4.2 and second_b.get("velocity") == 9.9,
          f"{second_a.get('velocity')} / {second_b.get('velocity')}")

    # ---- 7.3.7 脚本目录加入 sys.path ----
    (tmp / "helper.py").write_text("VELOCITY = 6.6\n", encoding="utf-8")
    write_a.write_text(
        "from helper import VELOCITY\n\n"
        "def write_face_values():\n"
        "    return {'velocity': VELOCITY}\n", encoding="utf-8"
    )
    face_manager.restart_worker()
    cycle = face_manager.run_cycle()
    helper_written = [
        r["result"]["written"] for r in cycle
        if r["op"] == "write" and r["face_id"] == "velocity-inlet-5"
    ]
    check("脚本目录加入 sys.path（7.3.7）",
          helper_written and helper_written[0].get("velocity") == 6.6,
          str(helper_written))

    # ---- 7.3.7 禁止 launch_fluent ----
    write_a.write_text(
        "def write_face_values():\n"
        "    launch_fluent()\n", encoding="utf-8"
    )
    face_manager.restart_worker()
    try:
        face_manager.run_cycle()
        launch_rejected = False
        launch_error = ""
    except FaceScriptError as exc:
        launch_rejected = True
        launch_error = str(exc)
    check("worker 拒绝 launch_fluent（7.3.7）",
          launch_rejected and "launch_fluent" in launch_error, launch_error)

    # ---- 7.3.9 脚本异常回传 traceback ----
    write_a.write_text(
        "def write_face_values():\n"
        "    raise ValueError('boom')\n", encoding="utf-8"
    )
    face_manager.restart_worker()
    try:
        face_manager.run_cycle()
        raised = False
        error = None
    except FaceScriptError as exc:
        raised = True
        error = exc
    check("脚本异常中断并回传 traceback（7.3.9）",
          raised and "boom" in str(error)
          and "Traceback" in getattr(error, "detail", ""),
          str(error))

    # ---- 7.3.9 超时杀进程并重启 ----
    write_a.write_text(
        "import time\n\n"
        "def write_face_values():\n"
        "    time.sleep(5)\n"
        "    return {'velocity': 1.0}\n", encoding="utf-8"
    )
    face_manager.restart_worker()
    face_manager.client.call_timeout = 1.0
    try:
        face_manager.run_cycle()
        timeout_raised = False
        timeout_error = ""
    except FaceTimeout as exc:
        timeout_raised = True
        timeout_error = str(exc)
    check("超时杀 worker 并重启（7.3.9）",
          timeout_raised and "超时" in timeout_error
          and face_manager.client.is_running(), timeout_error)
    face_manager.client.call_timeout = 10.0

    # ---- 7.3.10 脚本修改检测 ----
    write_script(write_a, 4.5)
    face_manager.restart_worker()
    face_manager.run_cycle()
    with open(write_a, "a", encoding="utf-8") as f:
        f.write("# changed\n")
    modified = [c.face_id for c in face_manager.modified_scripts()]
    check("检测到脚本修改（7.3.10）", modified == ["velocity-inlet-5"],
          str(modified))
    try:
        face_manager.run_cycle()
        modified_raised = False
        modified_error = ""
    except FaceScriptModified as exc:
        modified_raised = True
        modified_error = str(exc)
    check("脚本修改后拒绝继续执行（7.3.10）",
          modified_raised and "脚本已修改" in modified_error,
          modified_error)
    face_manager.restart_worker()
    face_manager.run_cycle()
    face_manager.run_cycle()
    check("重启脚本进程后恢复执行（7.3.10）",
          read_json(out_a).get("velocity") == 4.5,
          str(read_json(out_a)))

    # ---- 断连重连 ----
    face_manager.reconnect()
    face_manager.run_cycle()
    check("重连后 worker 重建会话（7.3.7）",
          read_json(out_a).get("velocity") == 2.0
          and read_json(out_b).get("velocity") == 1.0,
          f"{read_json(out_a).get('velocity')} / "
          f"{read_json(out_b).get('velocity')}")

    # ---- 7.3.10 换脚本不需要重启进程 ----
    write_c = tmp / "write_c.py"
    write_c.write_text(
        "def write_face_values():\n"
        "    return {'velocity': 7.7}\n", encoding="utf-8"
    )
    cfg = store.items()[0]
    cfg.write_script = str(write_c)
    changed = [c.face_id for c in face_manager.modified_scripts()]
    face_manager.acknowledge(cfg)
    after_ack = [c.face_id for c in face_manager.modified_scripts()]
    face_manager.run_cycle()
    face_manager.run_cycle()
    check("换脚本不需要重启进程（7.3.10）",
          changed == ["velocity-inlet-5"] and after_ack == []
          and read_json(out_a).get("velocity") == 7.7,
          f"{changed} / {after_ack} / {read_json(out_a)}")

    # ---- V0.4 优先级 + 运行时参数 ----
    log = tmp / "priority.log"
    prio_a = tmp / "prio_a.py"
    prio_b = tmp / "prio_b.py"

    def prio_script(path: Path, label: str, value: int):
        path.write_text(
            "def priority():\n"
            f"    return {value}\n\n"
            "def read_face_values(flow_time=None, iteration=None,\n"
            "                     time_step=None):\n"
            f"    with open({str(log)!r}, 'a', encoding='utf-8') as f:\n"
            f"        f.write({label!r} + ':' + "
            "repr((flow_time, iteration, time_step)) + '\\n')\n",
            encoding="utf-8",
        )

    prio_script(prio_a, "a", 1)
    prio_script(prio_b, "b", 5)
    cfg_a, cfg_b = store.items()[0], store.items()[1]
    cfg_a.read_script = str(prio_a)
    cfg_b.read_script = str(prio_b)
    face_manager.acknowledge(cfg_a)
    face_manager.acknowledge(cfg_b)
    face_manager.restart_worker()
    face_manager.run_cycle()
    entries = log.read_text(encoding="utf-8").splitlines()
    order = [line.split(":", 1)[0] for line in entries]
    check("读取脚本按优先级从高到低执行（7.3.8）",
          order[:2] == ["b", "a"], str(order))
    check("运行时参数注入读写脚本（7.3.8）",
          bool(entries) and entries[0].startswith("b:(0.0123, 42, 7)"),
          str(entries[:2]))

    # ---- 关闭软件终止 worker ----
    face_manager.shutdown()
    check("关闭时终止 worker（7.3.7）",
          not face_manager.client.is_running())

    # ---- 日志 ----
    lines = ["# 阶段三 7.3-B 面脚本执行验证", "",
             "| 检查项 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail_text in results:
        lines.append(f"| {name} | {'通过' if ok else '**失败**'} | {detail_text} |")
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}"]
    (STAGE / "log_worker.md").write_text("\n".join(lines), encoding="utf-8")

    shutil.rmtree(tmp, ignore_errors=True)
    app.quit()
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
