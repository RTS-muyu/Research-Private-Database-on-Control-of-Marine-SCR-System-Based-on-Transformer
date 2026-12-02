# -*- coding: utf-8 -*-
"""阶段六：实机联调（TESTFLUENT 算例）。

用真实 Fluent 2025 R1 跑通：启动加载算例 → SolverAPI 读取 →
面列表 / zone ID / 契约 → 面脚本 worker 读写 → 迭代 → 实例扫描与接管 →
SessionManager 关闭。每步断言并输出，失败不中断后续检查。
"""
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app import face_io, fluent_detect, fluent_session, serverinfo  # noqa: E402
from app.face_config import FaceConfig, FaceStore  # noqa: E402
from app.face_manager import FaceManager  # noqa: E402
from app.face_worker import (  # noqa: E402
    FaceScriptError, FaceWorkerClient,
)
from app.session_manager import SessionManager, SessionState  # noqa: E402
from app.solver_api import SolverAPI  # noqa: E402

CASE_DIR = Path(
    r"C:\Users\14793\Desktop\TESTFLUENT\TEST_files\dp0\FLTG\Fluent"
)
TMP = Path(__file__).resolve().parent / "tmp"
TMP.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def _fluent_pids() -> set:
    import subprocess
    out = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command",
         "Get-Process fluent -ErrorAction SilentlyContinue | "
         "Select-Object -ExpandProperty Id"],
        capture_output=True, text=True, encoding="utf-8", errors="ignore",
    ).stdout
    return {int(x) for x in out.split() if x.strip().isdigit()}


def main() -> int:
    versions = fluent_detect.detect()
    v251 = next((v for v in versions if v["vnum"] == 251), None)
    check("检测到 Fluent 2025 R1（4.2.3）", v251 is not None,
          str([v["name"] for v in versions]))

    cfg = {
        "dimension": 3, "precision": "double", "processor_count": 1,
        # 显示界面 = cleanup_on_exit=False：PyFluent 会保留 serverinfo 文件，
        # 才能验证「扫描运行实例 + 接管」链路（隐藏模式连接后即删文件）。
        "show_gui": True, "case_path": str(CASE_DIR),
    }
    before = _fluent_pids()
    started = time.time()
    session = fluent_session.launch(
        cfg, {"vnum": 251, "name": "2025 R1"}, start_timeout=300
    )
    check("启动 Fluent 并加载 TESTFLUENT 算例（4.3.5）", True,
          f"{time.time() - started:.1f}s")
    try:
        run_checks(session)
    finally:
        try:
            session.exit()
        except Exception:  # noqa: BLE001
            pass
        # 显示界面模式 cleanup_on_exit=False，测试结束后回收本次启动的进程
        import subprocess
        for pid in _fluent_pids() - before:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                capture_output=True,
            )
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} PASS", flush=True)
    return 0 if passed == len(results) else 1


def run_checks(session):
    api = SolverAPI(session)
    check("has_case 判定已加载算例（7.2.3）", api.has_case())
    check("iter_count 可读（7.2）", api.iter_count is not None,
          str(api.iter_count))
    check("is_transient 稳态判定（7.2）", api.is_transient is False,
          str(api.is_transient))

    info = api.case_info()
    check("case_info 五项齐全（7.2.5）",
          all(k in info for k in ("网格", "模型", "材料", "边界条件", "时间类型")),
          str(info))

    # ---- 面列表 / zone ID ----
    faces = face_io.list_faces(session)
    check("边界面列表非空（7.3.2）", len(faces) > 0,
          f"{len(faces)} 个，示例 {list(faces.items())[:4]}")
    try:
        zones = face_io.face_zones(session)
        check("zone ID 映射非空（7.3.2）", len(zones) > 0,
              f"{len(zones)} 个，示例 {list(zones.items())[:3]}")
    except Exception as exc:  # noqa: BLE001
        zones = {}
        check("zone ID 映射非空（7.3.2）", False,
              f"{type(exc).__name__}: {exc}")

    inlet = next((n for n, t in faces.items() if t == "velocity_inlet"), None)
    check("算例含速度入口（7.3.3）", inlet is not None, str(inlet))
    zone_id = next(
        (zid for zid, z in zones.items() if z["name"] == inlet), 0
    ) if inlet else 0

    if inlet:
        keys = face_io.face_contract(session, inlet, "velocity_inlet", zone_id)
        check("未启用物种时契约去掉 species（7.3.5）",
              "species" not in keys, str(keys))
        check("未启用物种时 species_names 为空（7.3.5）",
              face_io.species_names(session, inlet, "velocity_inlet", zone_id) == [])
        values = face_io.read_face_values(
            session, inlet, "velocity_inlet", zone_id
        )
        check("读取速度入口当前值（7.3.3）",
              isinstance(values.get("velocity"), (int, float)),
              f"velocity={values.get('velocity')!r} "
              f"pressure={values.get('pressure')!r} "
              f"temperature={values.get('temperature')!r}")

    # ---- 连接参数 / 实例扫描 ----
    params = fluent_session.connection_params(session)
    check("connection_params 提取连接信息（7.3.7）",
          bool(params and params.get("port")), str(params))
    if params:
        try:
            found = serverinfo.scan_instances()
            match = [i for i in found if i.port == params["port"]]
            check("serverinfo 扫描到本实例（4.4.3）", bool(match),
                  f"{len(found)} 个实例，匹配 {len(match)}")
            if match:
                check("实例识别为本机 2025 R1（4.4.3）",
                      match[0].is_local and match[0].version_name == "2025 R1",
                      f"{match[0].display_version} pid={match[0].display_pid}")
        except Exception as exc:  # noqa: BLE001
            check("serverinfo 扫描到本实例（4.4.3）", False,
                  f"{type(exc).__name__}: {exc}")

        # ---- 接管连接（4.4.3）----
        try:
            second = fluent_session.connect(
                params["ip"], params["port"], params["password"]
            )
            check("接管运行中实例（4.4.3）", bool(second.is_active()),
                  f"{params['ip']}:{params['port']}")
            second.exit()
        except Exception as exc:  # noqa: BLE001
            check("接管运行中实例（4.4.3）", False,
                  f"{type(exc).__name__}: {exc}")

    # ---- 面脚本 worker（7.3.7）----
    if inlet and params:
        worker_checks(session, inlet, zone_id, params, values)

    # ---- 迭代与监测（7.2）----
    try:
        names = session.monitors.get_monitor_set_names()
        check("监测集可枚举（7.2.4）", isinstance(names, list),
              str(names)[:160])
        before = api.iter_count or 0
        api.run(3)
        deadline = time.time() + 120
        while api.is_iterating() and time.time() < deadline:
            time.sleep(1)
        after = api.iter_count or 0
        check("迭代 3 次后 iter_count 递增（7.2）", after >= before + 3,
              f"{before} -> {after}")
        residual = api.residual_data()
        check("残差监测有数据（7.2.4）",
              bool(residual[0]) and bool(residual[1]),
              f"{len(residual[0])} 点 / {len(residual[1])} 条曲线")
        if inlet:
            # 面报告需要初始化后的流场；放在迭代之后验证
            mass = face_io.surface_value(
                session, inlet, "mass_flow_rate", zone_id
            )
            check("面报告 mass_flow_rate 可读（7.2.4）", mass is not None,
                  str(mass))
    except Exception as exc:  # noqa: BLE001
        check("迭代 3 次后 iter_count 递增（7.2）", False,
              f"{type(exc).__name__}: {exc}")
        traceback.print_exc()

    # ---- FaceManager 单次循环（7.3.8）----
    if inlet and params:
        from PySide6.QtCore import QObject, Signal

        class _ManagerStub(QObject):
            state_changed = Signal(object)

            def __init__(self, info):
                super().__init__()
                self.info = info

        manager_stub = _ManagerStub(params)
        store = FaceStore()
        read_script = TMP / "read_face.py"
        write_script = TMP / "write_face.py"
        original = values.get("velocity") if inlet else 1.0
        read_script.write_text(
            "def on_read(**kwargs):\n"
            "    return None\n", encoding="utf-8"
        )
        write_script.write_text(
            "def on_write():\n"
            f"    return {{'velocity': {float(original)}}}\n", encoding="utf-8"
        )
        store.add(FaceConfig(
            face_id=inlet, zone_id=zone_id, type_key="velocity_inlet",
            read_script=str(read_script), write_script=str(write_script),
            read_enabled=True, write_enabled=True,
        ))
        fm = FaceManager(store, manager=manager_stub)
        try:
            out = fm.run_cycle()
            check("FaceManager 单次循环读写（7.3.8）", len(out) == 2, str(out)[:200])
            back = face_io.read_face_values(session, inlet, "velocity_inlet", zone_id)
            check("写回后读值一致（7.3.8）",
                  abs(float(back.get("velocity", 0)) - float(original)) < 1e-6,
                  f"{original} -> {back.get('velocity')}")
        except Exception as exc:  # noqa: BLE001
            check("FaceManager 单次循环读写（7.3.8）", False,
                  f"{type(exc).__name__}: {exc}")
        finally:
            fm.shutdown()

    # ---- SessionManager 生命周期（4.6）----
    from PySide6.QtCore import QCoreApplication
    app = QCoreApplication.instance() or QCoreApplication([])
    mgr = SessionManager()
    mgr.attach(session, {"ip": params["ip"] if params else "", "port":
                         params["port"] if params else 0}, owned=True,
               keep_on_exit=True)
    check("会话进入活跃态（4.6）", mgr.state == SessionState.ACTIVE, mgr.state.value)
    mgr.set_progress(1, 3, False)
    check("进度上报（4.7.5）", mgr.progress_text() == "1 / 3", mgr.progress_text())
    mgr.close_session()
    deadline = time.time() + 30
    while mgr.state != SessionState.CLOSED and time.time() < deadline:
        app.processEvents()
        time.sleep(0.1)
    check("关闭会话后进入关闭态（4.6.4）", mgr.state == SessionState.CLOSED,
          mgr.state.value)
    check("显示界面模式保留 Fluent 进程（4.6.4）", bool(_fluent_pids()),
          f"{len(_fluent_pids())} 个进程")


def worker_checks(session, inlet, zone_id, params, values):
    original = float(values.get("velocity") or 0.0)
    read_script = TMP / "worker_read.py"
    write_script = TMP / "worker_write.py"
    read_script.write_text(
        "def on_read(**kwargs):\n"
        "    with open(r'%s', 'a', encoding='utf-8') as f:\n"
        "        f.write('called\\n')\n" % (TMP / "read_called.txt"),
        encoding="utf-8",
    )
    write_script.write_text(
        "def on_write():\n"
        f"    return {{'velocity': {original}}}\n", encoding="utf-8"
    )
    marker = TMP / "read_called.txt"
    if marker.is_file():
        marker.unlink()

    client = FaceWorkerClient(call_timeout=30.0)
    try:
        client.start(params)
        check("脚本进程连接 Fluent（7.3.7）", client.is_running())
        payload = {
            "face_id": inlet, "zone_id": zone_id, "type_key": "velocity_inlet",
            "contract": face_io.face_contract(
                session, inlet, "velocity_inlet", zone_id
            ),
        }
        out = client.call("read", dict(payload, script=str(read_script)))
        check("框2 读取脚本被调用（7.3.7）",
              marker.is_file() and "velocity" in out.get("values", {}),
              str(out.get("values"))[:160])
        out = client.call("write", dict(payload, script=str(write_script)))
        check("框1 写入脚本返回并写回（7.3.7）",
              out.get("written", {}).get("velocity") == original,
              str(out.get("written")))

        # 7.3.10：脚本修改后拒绝调用
        read_script.write_text(
            read_script.read_text(encoding="utf-8") + "\n# touched\n",
            encoding="utf-8",
        )
        try:
            client.call("read", dict(payload, script=str(read_script)))
            check("脚本修改后拒绝调用（7.3.10）", False, "未报错")
        except Exception as exc:  # noqa: BLE001
            check("脚本修改后拒绝调用（7.3.10）",
                  "修改" in str(exc) or "modified" in type(exc).__name__.lower(),
                  f"{type(exc).__name__}: {exc}")

        # 契约外键名必须拒绝（7.3.5）
        bad = TMP / "bad_write.py"
        bad.write_text(
            "def on_write():\n    return {'bogus': 1}\n", encoding="utf-8"
        )
        try:
            client.call("write", dict(payload, script=str(bad)))
            check("契约外键名被拒绝（7.3.5）", False, "未报错")
        except Exception as exc:  # noqa: BLE001
            check("契约外键名被拒绝（7.3.5）",
                  isinstance(exc, FaceScriptError) and "契约" in str(exc),
                  f"{type(exc).__name__}: {exc}")
    except Exception as exc:  # noqa: BLE001
        check("脚本进程连接 Fluent（7.3.7）", False,
              f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        client.stop()


if __name__ == "__main__":
    sys.exit(main())
