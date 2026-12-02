# -*- coding: utf-8 -*-
"""阶段六补充：外部目录 / 只读目录下的用户脚本，与迭代交替调用。

真实 Fluent（单实例，隐藏界面）+ TESTFLUENT 算例：
- 面 A 的脚本放在安装目录之外（%TEMP% 下独立目录）；
- 面 B 的脚本放在 ACL 只读目录（仅 RX 权限）；
- 循环 3 次：迭代 1 次 → FaceManager.run_cycle()（读取 + 写入）；
- 断言脚本确实被执行、写入值可读回、迭代次数递增。
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QObject, Signal  # noqa: E402

from app import face_io, fluent_session  # noqa: E402
from app.face_config import FaceConfig, FaceStore  # noqa: E402
from app.face_manager import FaceManager  # noqa: E402
from app.solver_api import SolverAPI  # noqa: E402

CASE_DIR = Path(
    r"C:\Users\14793\Desktop\TESTFLUENT\TEST_files\dp0\FLTG\Fluent"
)
WORK = Path(tempfile.gettempdir()) / "pfwb_stage16"
EXT = WORK / "outside_install"
RO = WORK / "readonly_dir"
MARKER = WORK / "calls.log"

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def write_scripts(folder: Path, tag: str, velocity: float):
    folder.mkdir(parents=True, exist_ok=True)
    read_py = folder / "face_read.py"
    write_py = folder / "face_write.py"
    read_py.write_text(
        "# -*- coding: utf-8 -*-\n"
        "from pathlib import Path\n"
        f"MARK = Path(r'{MARKER}')\n"
        "def on_read(**kwargs):\n"
        f"    with MARK.open('a', encoding='utf-8') as f:\n"
        f"        f.write('{tag}:read:' + __file__ + '|' + "
        "repr(sorted(kwargs)) + '\\n')\n",
        encoding="utf-8",
    )
    write_py.write_text(
        "# -*- coding: utf-8 -*-\n"
        "from pathlib import Path\n"
        f"MARK = Path(r'{MARKER}')\n"
        "def on_write():\n"
        f"    with MARK.open('a', encoding='utf-8') as f:\n"
        f"        f.write('{tag}:write\\n')\n"
        f"    return {{'velocity': {float(velocity)}}}\n",
        encoding="utf-8",
    )
    return read_py, write_py


def set_readonly(folder: Path) -> bool:
    """用 icacls 去掉继承权限，只保留当前用户 RX（文件夹 + 脚本文件）。"""
    user = os.environ.get("USERNAME", "")
    subprocess.run(
        ["icacls", str(folder), "/inheritance:r",
         "/grant:r", f"{user}:(OI)(CI)RX", "/T"],
        capture_output=True, text=True,
    )
    # icacls 对子文件的 (OI)(CI) 授权不生效，需逐文件显式授权
    for script in folder.glob("*.py"):
        subprocess.run(
            ["icacls", str(script), "/grant:r", f"{user}:RX"],
            capture_output=True, text=True,
        )
    try:
        probe = folder / "_write_probe.txt"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return False
    except OSError:
        pass
    try:
        (folder / "face_read.py").read_text(encoding="utf-8")
        return True
    except OSError:
        return False


def restore_writable(folder: Path):
    if not folder.exists():
        return
    user = os.environ.get("USERNAME", "")
    subprocess.run(
        ["icacls", str(folder), "/reset", "/T", "/C", "/Q"],
        capture_output=True, text=True,
    )
    subprocess.run(
        ["icacls", str(folder), "/grant:r", f"{user}:(OI)(CI)F", "/T", "/C", "/Q"],
        capture_output=True, text=True,
    )


class _ManagerStub(QObject):
    state_changed = Signal(object)

    def __init__(self, info):
        super().__init__()
        self.info = info


def main() -> int:
    if WORK.exists():
        restore_writable(WORK)
        shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    if MARKER.exists():
        MARKER.unlink()

    session = fluent_session.launch(
        {"dimension": 3, "precision": "double", "processor_count": 1,
         "show_gui": False, "case_path": str(CASE_DIR)},
        {"vnum": 251, "name": "2025 R1"}, start_timeout=300,
    )
    try:
        api = SolverAPI(session)
        faces = face_io.list_faces(session)
        zones = face_io.face_zones(session)
        inlets = [n for n, t in faces.items() if t == "velocity_inlet"]
        check("算例至少含两个速度入口", len(inlets) >= 2, str(inlets))
        if len(inlets) < 2:
            return 1
        ext_face, ro_face = inlets[0], inlets[1]
        ext_zone = next((z for z, v in zones.items() if v["name"] == ext_face), 0)
        ro_zone = next((z for z, v in zones.items() if v["name"] == ro_face), 0)
        ext_values = face_io.read_face_values(
            session, ext_face, "velocity_inlet", ext_zone
        )
        ro_values = face_io.read_face_values(
            session, ro_face, "velocity_inlet", ro_zone
        )
        ext_velocity = float(ext_values.get("velocity") or 0.0)
        ro_velocity = float(ro_values.get("velocity") or 0.0)
        check("读取两个入口速度", ext_velocity > 0 and ro_velocity > 0,
              f"{ext_face}={ext_velocity} {ro_face}={ro_velocity}")

        ext_read, ext_write = write_scripts(EXT, "ext", ext_velocity)
        ro_read, ro_write = write_scripts(RO, "ro", ro_velocity)
        check("脚本位于安装目录之外",
              not str(EXT).lower().startswith(str(ROOT).lower()), str(EXT))
        ro_ok = set_readonly(RO)
        check("脚本目录为只读（ACL 仅 RX）", ro_ok, str(RO))

        params = fluent_session.connection_params(session)
        check("取得连接参数", bool(params and params.get("port")), str(params))
        manager = _ManagerStub(params)
        store = FaceStore()
        ok_ext = store.add(FaceConfig(
            face_id=ext_face, zone_id=ext_zone, type_key="velocity_inlet",
            read_script=str(ext_read), write_script=str(ext_write),
            read_enabled=True, write_enabled=True,
        ))
        ok_ro = store.add(FaceConfig(
            face_id=ro_face, zone_id=ro_zone, type_key="velocity_inlet",
            read_script=str(ro_read), write_script=str(ro_write),
            read_enabled=True, write_enabled=True,
        ))
        check("两个面配置均登记成功", ok_ext and ok_ro, f"{ok_ext}/{ok_ro}")

        fm = FaceManager(store, manager=manager)
        try:
            # iter_count 是「每次运行迭代数」设置，不是累计进度；
            # 用残差曲线的点数衡量实际推进。
            before = len(api.residual_data()[0])
            for i in range(3):
                api.run(1)
                time.sleep(0.3)
                out = fm.run_cycle()
                check(f"第 {i + 1} 轮：迭代 + 脚本调用", len(out) == 4,
                      str([(r["face_id"], r["op"]) for r in out]))
            after = len(api.residual_data()[0])
            check("迭代按轮推进", after >= before + 3, f"{before} -> {after}")

            lines = MARKER.read_text(encoding="utf-8").splitlines() \
                if MARKER.is_file() else []
            ext_reads = sum(1 for x in lines if x.startswith("ext:read"))
            ext_writes = sum(1 for x in lines if x.startswith("ext:write"))
            ro_reads = sum(1 for x in lines if x.startswith("ro:read"))
            ro_writes = sum(1 for x in lines if x.startswith("ro:write"))
            check("外部目录脚本被调用 3 次",
                  (ext_reads, ext_writes) == (3, 3),
                  f"read={ext_reads} write={ext_writes}")
            check("只读目录脚本被调用 3 次",
                  (ro_reads, ro_writes) == (3, 3),
                  f"read={ro_reads} write={ro_writes}")
            check("脚本收到契约参数",
                  bool(lines) and "velocity" in lines[0],
                  lines[0] if lines else "")
            ext_lines = [x for x in lines if x.startswith("ext:read:")]
            ro_lines = [x for x in lines if x.startswith("ro:read:")]
            check("外部目录脚本 __file__ 正确",
                  bool(ext_lines) and "outside_install" in ext_lines[0],
                  ext_lines[0] if ext_lines else "")
            check("只读目录脚本 __file__ 正确",
                  bool(ro_lines) and "readonly_dir" in ro_lines[0],
                  ro_lines[0] if ro_lines else "")

            for face, zone, expect in ((ext_face, ext_zone, ext_velocity),
                                       (ro_face, ro_zone, ro_velocity)):
                back = face_io.read_face_values(
                    session, face, "velocity_inlet", zone
                )
                check(f"{face} 写入值可读回且未改变工况",
                      abs(float(back.get("velocity") or 0) - expect) < 1e-6,
                      f"{expect} -> {back.get('velocity')}")
        finally:
            fm.shutdown()

        # 停止按钮：v251 只接受 interrupt_at="end of iteration"
        error = {}

        def _long_run():
            try:
                api.run(20)
            except Exception as exc:  # noqa: BLE001
                error["text"] = f"{type(exc).__name__}: {exc}"

        th = threading.Thread(target=_long_run, daemon=True)
        th.start()
        time.sleep(4)
        t0 = time.time()
        try:
            api.interrupt()
            check("interrupt 调用成功", True, f"{time.time() - t0:.2f}s")
        except Exception as exc:  # noqa: BLE001
            check("interrupt 调用成功", False,
                  f"{type(exc).__name__}: {exc}")
        th.join(120)
        check("interrupt 在迭代结束后停止", not th.is_alive(),
              f"alive={th.is_alive()} {error.get('text', '')}")
    except Exception as exc:  # noqa: BLE001
        check("外部脚本联调", False, f"{type(exc).__name__}: {exc}")
        traceback.print_exc()
    finally:
        try:
            session.exit()
        except Exception:  # noqa: BLE001
            pass
        restore_writable(WORK)

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} PASS", flush=True)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
