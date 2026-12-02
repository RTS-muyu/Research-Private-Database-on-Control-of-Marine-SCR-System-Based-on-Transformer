"""阶段 7：退出软件时是否保留 Fluent（默认按 GUI 显示与否决定）。"""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from app import fluent_session
from app.session_manager import _CloseWorker


class FakeSession:
    def __init__(self):
        self.exited = False
        self.interrupted = False

    def exit(self, *a, **k):
        self.exited = True

    class solution:  # noqa: N801
        class run_calculation:
            @staticmethod
            def interrupt():
                pass

            @staticmethod
            def is_active():
                return False


def check_close(keep: bool, owned: bool):
    s = FakeSession()
    w = _CloseWorker(s, owned, keep_alive=keep)
    w.run()
    return s.exited


def check_launch(show_gui: bool):
    captured = {}

    def fake_launch_fluent(**kwargs):
        captured.update(kwargs)
        return "SESSION"

    fake = types.ModuleType("ansys.fluent.core")
    fake.launch_fluent = fake_launch_fluent
    old = sys.modules.get("ansys.fluent.core")
    sys.modules["ansys.fluent.core"] = fake
    try:
        fluent_session.launch({"show_gui": show_gui, "dimension": 3,
                               "precision": "double", "processor_count": 1},
                              {"vnum": 251, "name": "2025 R1"})
    finally:
        if old is not None:
            sys.modules["ansys.fluent.core"] = old
        else:
            sys.modules.pop("ansys.fluent.core", None)
    return captured.get("cleanup_on_exit"), captured.get("ui_mode")


lines = []
ok = True

gui_cleanup, gui_mode = check_launch(True)
hidden_cleanup, hidden_mode = check_launch(False)

lines.append(f"[1] 显示 GUI   → ui_mode={gui_mode}  cleanup_on_exit={gui_cleanup}")
lines.append(f"[2] 隐藏 GUI   → ui_mode={hidden_mode}  cleanup_on_exit={hidden_cleanup}")
ok &= (gui_cleanup is False) and (hidden_cleanup is True)
ok &= gui_mode == "gui" and hidden_mode == "hidden_gui"

keep_exited = check_close(True, owned=True)
drop_exited = check_close(False, owned=True)
lines.append(f"[3] keep_on_exit=True  关闭会话 → 调用 exit(): {keep_exited}（应为 False）")
lines.append(f"[4] keep_on_exit=False 关闭会话 → 调用 exit(): {drop_exited}（应为 True）")
ok &= (keep_exited is False) and (drop_exited is True)

print("\n".join(lines))
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
