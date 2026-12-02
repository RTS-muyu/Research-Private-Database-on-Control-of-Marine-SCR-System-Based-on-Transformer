# -*- coding: utf-8 -*-
"""SCR PyFluent WorkBench 引导脚本（设计文档 8.2.1 / 8.2.4 / 4.1.4 / 5.7.1）。

运行在内置解释器 runtime_bundle\\python-3.11\\pythonw.exe 上：
显示启动动画 → 执行 S0~S6 → 拉起 runtime\\venv\\Scripts\\pythonw.exe main.py。
开发态（无 runtime_bundle）跳过环境扫描，直接用当前解释器启动 main.py。

参数：
  --check-only   不开界面，仅执行环境扫描并输出结果（验证用）
  --no-launch    完成扫描后不启动主程序
  --selftest     渲染启动动画并落盘截图后退出
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from app.app_id import set_app_user_model_id  # noqa: E402


def is_dev(root: Path) -> bool:
    return not (root / "runtime_bundle").is_dir()


def _log(step: str, text: str):
    print(f"[{step}] {text}", flush=True)


def run_check_only() -> int:
    if is_dev(ROOT):
        print("[S0] 开发态：跳过环境扫描", flush=True)
        return 0
    from app import env_boot

    try:
        result = env_boot.ensure_environment(ROOT, progress=_log)
    except env_boot.BootError as exc:
        print(f"[失败] {exc}", flush=True)
        return 1
    print(json.dumps({
        "venv_python": str(result["venv_python"]),
        "rebuilt": result["rebuilt"],
        "manifest": result["manifest"],
    }, ensure_ascii=False, indent=2), flush=True)
    return 0


def launch_main(result: dict | None):
    """8.2.4 第 5 步：主程序跑在 runtime\\venv 中（pythonw，无控制台窗口）。"""
    if is_dev(ROOT) or result is None:
        python = Path(sys.executable)
    else:
        python = Path(result["venv_python"]).with_name("pythonw.exe")
        if not python.is_file():
            python = Path(result["venv_python"])
    main_py = ROOT / "main.py"
    if not main_py.is_file():
        raise RuntimeError(f"缺少主程序：{main_py}")
    subprocess.Popen(
        [str(python), str(main_py), "--skip-splash"],
        cwd=str(ROOT),
        close_fds=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--check-only" in args:
        return run_check_only()

    from PySide6.QtCore import QThread, QTimer, Signal
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import (
        QApplication, QFileDialog, QMessageBox,
    )

    from app.ui.splash import SplashScreen

    set_app_user_model_id()
    app = QApplication(sys.argv)
    icon_path = ROOT / "assets" / "app.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    splash = SplashScreen()
    splash.show()

    # ---- 自检：仅渲染启动动画 ----
    if "--selftest" in args:
        shots = ROOT / "verify" / "stage13" / "screenshots"
        shots.mkdir(parents=True, exist_ok=True)
        for text in ("S0 检查运行时目录", "S1 读取环境清单", "S2 校验 venv"):
            splash.push_step(text)
        QTimer.singleShot(
            400, lambda: splash.grab().save(str(shots / "boot_a.png"))
        )
        QTimer.singleShot(900, lambda: splash.grab().save(str(shots / "boot_b.png")))
        QTimer.singleShot(1300, app.quit)
        return app.exec()

    if is_dev(ROOT):
        splash.push_step("开发态：跳过环境扫描")
        QTimer.singleShot(300, lambda: _finish(app, splash, None, args))
        return app.exec()

    class _ScanWorker(QThread):
        step = Signal(str)
        ratio = Signal(float)
        done = Signal(object)
        failed = Signal(str)

        def __init__(self, override=None):
            super().__init__()
            self._override = override

        def run(self):
            from app import env_boot

            try:
                result = env_boot.ensure_environment(
                    ROOT,
                    progress=lambda step, text: self.step.emit(f"{step} {text}"),
                    base_override=self._override,
                    wheel_progress=self.ratio.emit,
                )
            except Exception as exc:  # noqa: BLE001
                self.failed.emit(f"{type(exc).__name__}: {exc}")
                return
            self.done.emit(result)

    state = {"worker": None}

    def start_scan(override=None):
        worker = _ScanWorker(override)
        state["worker"] = worker
        worker.step.connect(splash.push_step)
        worker.ratio.connect(splash.push_progress)
        worker.done.connect(lambda result: _finish(app, splash, result, args))
        worker.failed.connect(on_failed)
        worker.start()

    def on_failed(error: str):
        splash.hide()
        box = QMessageBox(QMessageBox.Critical, "环境初始化失败",
                          "无法准备运行环境，软件不能启动。", None)
        box.setInformativeText("可手动指定一个 Python 3.11（64 位）解释器后重试。")
        box.setDetailedText(error)
        manual = box.addButton("手动指定解释器…", QMessageBox.ActionRole)
        box.addButton("退出", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is not manual:
            app.exit(1)
            return
        path, _ = QFileDialog.getOpenFileName(
            None, "选择 python.exe", "", "Python 解释器 (python.exe)"
        )
        if not path:
            app.exit(1)
            return
        splash.show()
        start_scan(path)

    start_scan()
    return app.exec()


def _finish(app, splash, result, args):
    """扫描完成：圆片淡出 → 品牌浮层 → 拉起主程序（5.7.1 结束态）。"""
    from PySide6.QtCore import QTimer

    if "--no-launch" in args:
        splash.close()
        app.quit()
        return

    holder = {}

    def launch():
        brand = holder.pop("brand", None)
        if brand is not None:
            brand.close()
        try:
            launch_main(result)
        except Exception as exc:  # noqa: BLE001
            print(f"[启动主程序失败] {exc}", flush=True)
            app.exit(2)
            return
        app.quit()

    def show_brand():
        from app.ui.brand_splash import BrandSplash

        brand = BrandSplash()
        holder["brand"] = brand
        brand.finished.connect(launch)
        brand.start()

    def fade():
        opacity = splash.windowOpacity()
        if opacity <= 0.05:
            splash.close()
            show_brand()
            return
        splash.setWindowOpacity(opacity - 0.08)
        QTimer.singleShot(16, fade)

    fade()


if __name__ == "__main__":
    sys.exit(main())
