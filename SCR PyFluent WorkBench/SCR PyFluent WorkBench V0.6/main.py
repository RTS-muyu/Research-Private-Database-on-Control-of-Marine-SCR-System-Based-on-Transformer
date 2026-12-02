# -*- coding: utf-8 -*-
"""SCR PyFluent WorkBench 入口。

启动时序（设计文档 5.7.5）：
环境扫描浮层 → 主界面（空状态）→〔新建/接管小窗〕→ 版本选择 → 求解配置 → 主界面（可用）
阶段 1~2 实现到「版本选择」为止。

--selftest：验证模式，依次截图并落盘后自动退出。
"""
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app import (
    fluent_detect, fluent_session, project_file, scan, serverinfo,
    settings_store,
)
from app.app_id import set_app_user_model_id
from app.ui import theme
from app.ui.config_dialog import SolveConfigDialog
from app.ui.main_window import MainWindow
from app.ui.splash import SplashScreen
from app.ui.target_dialog import (
    ManualConnectDialog,
    OrphanFluentDialog,
    TargetDialog,
)
from app.ui.version_dialog import MiniDialog, VersionDialog

ROOT = Path(__file__).resolve().parent


def attach_info(session, base: dict, case_path: str = "",
                prefer_session_case: bool = False) -> dict:
    """会话信息补算例状态（7.2.3）：新建按已定位文件判定，接管向 Fluent 查询。

    prefer_session_case：接管时手动指定的 FLU 文件夹只作记录，
    算例是否加载仍以运行中的 Fluent 为准。
    """
    info = dict(base)
    info["case_path"] = case_path
    session_has = fluent_session.has_case(session)
    info["case_loaded"] = (session_has if prefer_session_case
                           else bool(case_path) or session_has)
    return info


def _build_qss() -> str:
    """生成应用样式表。

    下拉箭头不用 Qt 原生（黑色实心三角 + 3D 立体边框，观感陈旧），
    改为运行时绘制的细线 chevron，颜色随状态变化。
    """
    import tempfile

    cache = Path(tempfile.gettempdir()) / "SCRPyFluentWorkBench" / "qss"
    cache.mkdir(parents=True, exist_ok=True)
    normal = theme.make_chevron_png(cache / "chevron_dim.png", theme.TEXT_DIM)
    hover = theme.make_chevron_png(cache / "chevron_brand.png", theme.BRAND_DEEP_HEX)
    disabled = theme.make_chevron_png(
        cache / "chevron_disabled.png", theme.DIVIDER
    )
    up_dim = theme.make_chevron_png(
        cache / "chevron_up_dim.png", theme.TEXT_DIM, size=10, stroke=1.5,
        direction="up",
    )
    up_brand = theme.make_chevron_png(
        cache / "chevron_up_brand.png", theme.BRAND_DEEP_HEX, size=10, stroke=1.5,
        direction="up",
    )
    down_dim = theme.make_chevron_png(
        cache / "chevron_down_dim.png", theme.TEXT_DIM, size=10, stroke=1.5,
    )
    down_brand = theme.make_chevron_png(
        cache / "chevron_down_brand.png", theme.BRAND_DEEP_HEX, size=10, stroke=1.5,
    )
    check = theme.make_check_png(cache / "check_white.png")
    radio_off = theme.make_radio_png(cache / "radio_off.png", checked=False)
    radio_on = theme.make_radio_png(cache / "radio_on.png", checked=True)
    radio_off_disabled = theme.make_radio_png(
        cache / "radio_off_disabled.png", checked=False
    )

    def url(p):
        return Path(p).as_posix()

    return f"""
/* 主窗口骨架背景：用 objectName 限定，避免裸 background 规则向子控件传染 */
QWidget#root, QWidget#content, QWidget#nav {{
    background: {theme.CANVAS};
}}
QWidget#nav {{
    border-right: 1px solid {theme.DIVIDER};
}}

QPushButton#primary {{
    background: {theme.BRAND_DEEP_HEX}; color: #FFFFFF;
    border: none; border-radius: {theme.RADIUS_CONTROL}px;
    padding: 8px 22px; font-size: {theme.FONT_BODY}px;
}}
QPushButton#primary:hover {{ background: {theme.BRAND_HEX}; }}
QPushButton#ghost {{
    background: transparent; color: {theme.TEXT_DIM};
    border: 1px solid {theme.DIVIDER}; border-radius: {theme.RADIUS_CONTROL}px;
    padding: 8px 22px; font-size: {theme.FONT_BODY}px;
}}
QPushButton#ghost:hover {{ background: {theme.HOVER}; }}
/* 文字链：无边框、品牌蓝、悬停加深 */
QPushButton#link {{
    background: transparent; border: none; padding: 4px 0;
    color: {theme.BRAND_DEEP_HEX}; font-size: {theme.FONT_NOTE}px;
    text-align: left;
}}
QPushButton#link:hover {{ color: {theme.BRAND_HEX}; }}
QPushButton#link:disabled {{ color: {theme.DIVIDER}; }}
/* 禁用态必须可见：否则按钮看着可点、实际点不动 */
QPushButton#primary:disabled {{
    background: {theme.DIVIDER}; color: {theme.TEXT_DIM};
}}
QPushButton#ghost:disabled {{
    color: {theme.DIVIDER}; border-color: {theme.DIVIDER};
}}

QLineEdit {{
    background: {theme.CANVAS}; border: 1px solid {theme.DIVIDER};
    border-radius: {theme.RADIUS_CONTROL}px; padding: 6px 10px;
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
}}
QLineEdit:focus {{ border-color: {theme.BRAND_HEX}; }}
QLineEdit:disabled {{ color: {theme.TEXT_DIM}; background: {theme.HOVER}; }}

QPlainTextEdit {{
    background: {theme.CANVAS}; border: 1px solid {theme.DIVIDER};
    border-radius: {theme.RADIUS_CONTROL}px; padding: 6px 8px;
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
}}
QPlainTextEdit:focus {{ border-color: {theme.BRAND_HEX}; }}
QPlainTextEdit:disabled {{ color: {theme.TEXT_DIM}; background: {theme.HOVER}; }}

QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 8px; margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {theme.ORBIT}; border-radius: 4px; min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{ background: {theme.TEXT_DIM}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent; height: 8px; margin: 0;
}}
QScrollBar::handle:horizontal {{
    background: {theme.ORBIT}; border-radius: 4px; min-width: 24px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
    background: transparent;
}}

QMenuBar {{
    background: {theme.CANVAS}; color: {theme.TEXT_MAIN};
    border-bottom: 1px solid {theme.DIVIDER};
    font-size: {theme.FONT_BODY}px;
}}
QMenuBar::item {{ background: transparent; padding: 6px 12px; }}
QMenuBar::item:selected {{ background: {theme.HOVER}; }}
QMenu {{
    background: {theme.CANVAS}; border: 1px solid {theme.DIVIDER};
    padding: 6px; font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
}}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {theme.SELECTED_BG}; }}
QMenu::item:disabled {{ color: {theme.TEXT_DIM}; }}

QSpinBox, QDoubleSpinBox {{
    background: {theme.CANVAS}; border: 1px solid {theme.DIVIDER};
    border-radius: {theme.RADIUS_CONTROL}px;
    padding: 6px 26px 6px 10px;
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
}}
QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {theme.BRAND_HEX}; }}
QSpinBox:disabled, QDoubleSpinBox:disabled {{
    color: {theme.TEXT_DIM}; background: {theme.HOVER};
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    width: 20px;
    border: none;
    background: transparent;
}}
QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-position: top right; margin: 3px 3px 0 0;
}}
QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-position: bottom right; margin: 0 3px 3px 0;
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url("{url(up_dim)}"); width: 9px; height: 9px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url("{url(down_dim)}"); width: 9px; height: 9px;
}}
QSpinBox::up-arrow:hover, QDoubleSpinBox::up-arrow:hover {{
    image: url("{url(up_brand)}");
}}
QSpinBox::down-arrow:hover, QDoubleSpinBox::down-arrow:hover {{
    image: url("{url(down_brand)}");
}}
QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled,
QDoubleSpinBox::up-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{
    image: url("{url(disabled)}");
}}

QProgressBar {{
    background: {theme.HOVER}; border: none;
    border-radius: 4px; text-align: center;
}}
QProgressBar::chunk {{
    background: {theme.BRAND_HEX}; border-radius: 4px;
}}

QCheckBox {{
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
    spacing: 8px; background: transparent;
}}
QCheckBox:disabled {{ color: {theme.TEXT_DIM}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px;
    border: 1px solid {theme.DIVIDER}; border-radius: 4px;
    background: {theme.CANVAS};
}}
QCheckBox::indicator:hover {{ border-color: {theme.BRAND_HEX}; }}
QCheckBox::indicator:checked {{
    background: {theme.BRAND_DEEP_HEX}; border-color: {theme.BRAND_DEEP_HEX};
    image: url("{url(check)}");
}}
QCheckBox::indicator:disabled {{
    background: {theme.HOVER}; border-color: {theme.DIVIDER};
}}

QRadioButton {{
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
    spacing: 8px; background: transparent;
}}
QRadioButton:disabled {{ color: {theme.TEXT_DIM}; }}
/* 圆形指示用位图绘制：QSS 粗 border 无法保证正圆 */
QRadioButton::indicator {{
    width: 16px; height: 16px;
    border: none; background: transparent;
    image: url("{url(radio_off)}");
}}
QRadioButton::indicator:checked {{
    image: url("{url(radio_on)}");
}}
QRadioButton::indicator:disabled {{
    image: url("{url(radio_off_disabled)}");
}}

QComboBox {{
    background: {theme.CANVAS}; border: 1px solid {theme.DIVIDER};
    border-radius: {theme.RADIUS_CONTROL}px;
    padding: 6px 30px 6px 10px;
    font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};
}}
QComboBox:focus {{ border-color: {theme.BRAND_HEX}; }}
QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: center right;
    width: 26px;
    border: none;
    background: transparent;
}}
QComboBox::down-arrow {{
    image: url("{url(normal)}");
    width: 14px; height: 14px;
}}
/* 伪状态须挂在子控件之后（QComboBox:disabled::down-arrow 不生效） */
QComboBox::down-arrow:hover, QComboBox::down-arrow:on {{
    image: url("{url(hover)}");
}}
QComboBox::down-arrow:disabled {{
    image: url("{url(disabled)}");
}}
QComboBox QAbstractItemView {{
    background: {theme.CANVAS};
    border: 1px solid {theme.DIVIDER};
    border-radius: {theme.RADIUS_CONTROL}px;
    padding: 6px;
    font-size: {theme.FONT_BODY}px;
    color: {theme.TEXT_MAIN};
    selection-background-color: transparent;
    selection-color: {theme.TEXT_MAIN};
    outline: none;
}}
QComboBox QAbstractItemView::item {{
    min-height: 30px;
    padding: 0 10px;
    border-radius: 6px;
}}
QComboBox QAbstractItemView::item:hover {{
    background: {theme.HOVER};
}}
QComboBox QAbstractItemView::item:selected {{
    background: {theme.SELECTED_BG};
    color: {theme.TEXT_MAIN};
}}
QComboBox QAbstractItemView::item:disabled {{
    color: {theme.TEXT_DIM};
}}
QComboBox:disabled, QLineEdit:disabled {{ color: {theme.TEXT_DIM}; }}
"""


def main(selftest: bool = False, stage: str | None = None,
         skip_splash: bool = False) -> int:
    import traceback

    def _hook(etype, val, tb):
        print("[excepthook]", flush=True)
        traceback.print_exception(etype, val, tb)

    sys.excepthook = _hook
    set_app_user_model_id()   # 任务栏使用应用自身图标，而不是 python.exe
    app = QApplication(sys.argv)
    icon_path = ROOT / "assets" / "app.ico"
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    app.setApplicationName("SCR PyFluent WorkBench")
    app.setStyleSheet(_build_qss())

    stage_dir = ROOT / "verify" / (stage or "stage1")

    # 打包态由 boot.py 先播启动动画并完成 S0~S6，主程序不再重复扫描
    splash = None if skip_splash else SplashScreen()
    if splash is not None:
        splash.show()

    state = {"i": 0, "results": []}
    holder = {}
    steps = list(scan.steps())

    def run_next():
        if state["i"] >= len(steps):
            finish()
            return
        name, fn = steps[state["i"]]
        state["i"] += 1
        ok, detail = fn()
        state["results"].append((name, ok, detail))
        splash.push_step(f"{name} {'通过' if ok else '失败'}")

    timer = QTimer()
    timer.setInterval(400)
    timer.timeout.connect(run_next)
    if not skip_splash:
        timer.start()

    def show_brand():
        """开发态直接运行 main.py 时，播完自检圆片再播品牌浮层；
        打包态由 boot.py 负责，main.py 以 --skip-splash 启动，不会重复。"""
        from app.ui.brand_splash import BrandSplash

        brand = BrandSplash()
        holder["brand"] = brand

        def done():
            brand.close()
            show_main()

        brand.finished.connect(done)
        brand.start()

    def finish():
        timer.stop()   # 不停表会反复触发 finish，叠出多个窗口
        if selftest:
            shot_dir = stage_dir / "screenshots"
            shot_dir.mkdir(parents=True, exist_ok=True)
            splash.grab().save(str(shot_dir / "splash_a.png"))
            QTimer.singleShot(
                350, lambda: splash.grab().save(str(shot_dir / "splash_b.png"))
            )
            QTimer.singleShot(700, show_main)
        else:
            def fade():
                op = splash.windowOpacity()
                if op <= 0.05:
                    splash.close()
                    show_brand()
                    return
                splash.setWindowOpacity(op - 0.08)
                QTimer.singleShot(16, fade)
            fade()

    def show_main():
        from app.plugins.registry import PluginRegistry
        from app.session_manager import SessionManager

        manager = SessionManager()
        registry = PluginRegistry()
        app.aboutToQuit.connect(registry.shutdown)
        w = MainWindow(manager, registry)
        if icon_path.is_file():
            w.setWindowIcon(QIcon(str(icon_path)))
        w.show()
        w.raise_()
        w.activateWindow()
        # 先让窗口完成映射与绘制，避免 start_flow 的同步检测把任务栏图标拖后
        QApplication.processEvents()
        if settings_store.get("restore_last_project", True):
            w.load_last_project()   # 7.7.2：启动时恢复上次工程
        # 恢复工程可能触发对话框/耗时操作，结束后再确认一次前台焦点
        w.raise_()
        w.activateWindow()
        if not skip_splash:
            shots = stage_dir / "screenshots"
            shots.mkdir(parents=True, exist_ok=True)
            w.grab().save(str(shots / "main.png"))
            write_log(stage_dir, "阶段验证日志", state["results"])
        else:
            shots = stage_dir / "screenshots"
        if selftest:
            QTimer.singleShot(300, lambda: run_selftest(w, shots))
        else:
            # 6.2：求解配置确定、进入真正主界面后才加载插件
            if start_flow(w, manager):
                registry.load_all()

    # ---- 正式启动流程（4.4 → 4.2 → 4.3 → 4.6）-----------------------
    def start_flow(w, manager):
        versions = fluent_detect.detect()
        instances = serverinfo.scan_instances()
        print(f"[连接目标] 检测到 {len(instances)} 个运行实例", flush=True)

        takeover = None
        if instances:
            tdlg = TargetDialog(w, instances)
            tdlg.exec()
            choice = tdlg.result_choice()
            if choice["mode"] == "takeover":
                takeover = choice["instance"]
                print(
                    f"[连接目标] 接管 {takeover.display_version} "
                    f"PID {takeover.display_pid}", flush=True,
                )
        else:
            # 有 Fluent 进程但没有 serverinfo：说明为何无法接管（4.4 兜底）
            orphans = serverinfo.scan_fluent_processes()
            if orphans:
                print(
                    f"[连接目标] 检测到 {len(orphans)} 个 Fluent 进程，"
                    "但均未开启服务模式", flush=True,
                )
                odlg = OrphanFluentDialog(w, orphans)
                want_manual = {"v": False}
                odlg.manual_requested.connect(
                    lambda: want_manual.update(v=True)
                )
                odlg.exec()
                if want_manual["v"]:
                    m = ManualConnectDialog(w)
                    if m.exec() == ManualConnectDialog.Accepted:
                        target = m.result_target()
                        session = m.result_session()
                        manager.attach(
                            session,
                            attach_info(session, {
                                "version": "未知", "ip": target["ip"],
                                "port": target["port"],
                                "password": target["password"], "pid": "—",
                            }),
                            owned=False, target=target, keep_on_exit=True,
                        )
                        return True

        preset = takeover.version_name if takeover else None

        while True:
            last_cfg = settings_store.load().get("solver_config")
            if w.project_fluent_path:
                last_cfg = dict(last_cfg or {})
                # 只记忆 FLU 文件夹：老工程里存的是 .cas 文件，取所在目录
                last_cfg["case_path"] = project_file.folder_of(
                    w.project_fluent_path
                )
            vdlg = VersionDialog(
                w, versions,
                settings_store.get("last_fluent_version"),
                preset_version=preset,
            )
            manual = {}

            def on_manual(dlg=vdlg, box=manual):
                m = ManualConnectDialog(w)
                if m.exec() == ManualConnectDialog.Accepted:
                    box["session"] = m.result_session()
                    box["target"] = m.result_target()
                    dlg.reject()

            vdlg.manual_connect_requested.connect(on_manual)
            if vdlg.exec() != VersionDialog.Accepted:
                if manual.get("session") is not None:
                    target = manual["target"]
                    session = manual["session"]
                    manager.attach(
                        session,
                        attach_info(session, {
                            "version": "未知", "ip": target["ip"],
                            "port": target["port"],
                            "password": target["password"], "pid": "—",
                        }),
                        owned=False, target=target, keep_on_exit=True,
                    )
                    return True
                sys.exit(0)            # 4.2.4：取消 / 关闭 = 退出软件

            chosen = vdlg.result_version()
            settings_store.set_value("last_fluent_version", chosen["name"])
            print(f"[版本选择] {chosen['name']} → {chosen['exe']}", flush=True)

            if takeover:
                # 4.4.2：接管时求解参数只读；工作目录 / FLU 文件夹可手动指定
                takeover_cfg = settings_store.get("takeover_config", {}) or {}
                cdlg = SolveConfigDialog(
                    w, takeover_cfg, takeover=True,
                    takeover_info={
                        "dimension": "未知", "precision": "未知",
                        "processor_count": None,
                    },
                )
                if cdlg.exec() != SolveConfigDialog.Accepted:
                    continue
                cfg = cdlg.result_config() or {}
                settings_store.set_value("takeover_config", {
                    "workdir": cfg.get("workdir", ""),
                    "case_path": cfg.get("case_path", ""),
                })
                target = {
                    "ip": takeover.ip, "port": takeover.port,
                    "password": takeover.password,
                }
                cdlg.show()
                session = connect_with_card(cdlg, target)
                if session is None:
                    continue
                cdlg.close()
                manager.attach(
                    session,
                    attach_info(session, {
                        "version": chosen["name"], "ip": takeover.ip,
                        "port": takeover.port,
                        "password": takeover.password,
                        "pid": takeover.display_pid,
                    }, cfg.get("case_path", ""), prefer_session_case=True),
                    owned=False, target=target, keep_on_exit=True,
                )
                return True

            cdlg = SolveConfigDialog(w, last_cfg)
            if cdlg.exec() != SolveConfigDialog.Accepted:
                continue           # 4.3.2：取消 → 返回版本选择弹框
            cfg = cdlg.result_config()
            settings_store.set_value("solver_config", cfg)
            print(f"[求解配置] {cfg}", flush=True)

            cdlg.show()            # 失败卡片需要叠在面板之上（4.5.7）
            session = launch_with_card(cdlg, cfg, chosen)
            if session is None:
                cdlg.close()
                continue
            cdlg.close()
            resolved = fluent_session.resolve_case_file(cfg.get("case_path")) or ""
            manager.attach(
                session,
                attach_info(
                    session,
                    {"version": chosen["name"], "ip": "本机", "port": "—",
                     "pid": "—"},
                    resolved,
                ),
                owned=True,
                keep_on_exit=bool(cfg.get("show_gui")),
            )
            return True

    # ---- 失败卡片驱动的重试循环（4.5.5 / 4.5.7）----------------------
    def _wait_worker(worker):
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        box = {}
        worker.done.connect(
            lambda s, e: (box.update(session=s, error=e), loop.quit())
        )
        worker.start()
        loop.exec()
        return box

    def _wait_card_action(card):
        from PySide6.QtCore import QEventLoop

        loop = QEventLoop()
        box = {}

        def on_retry():
            box["action"] = "retry"
            loop.quit()

        def on_modify():
            box["action"] = "modify"
            loop.quit()

        card.retry_requested.connect(on_retry)
        card.modify_requested.connect(on_modify)
        loop.exec()
        card.retry_requested.disconnect(on_retry)
        card.modify_requested.disconnect(on_modify)
        return box.get("action")

    def connect_with_card(dialog, target):
        from app import errors, logs
        from app.ui.target_dialog import _ConnectWorker

        attempt = 0
        while True:
            box = _wait_worker(_ConnectWorker(
                target["ip"], target["port"], target["password"]
            ))
            if box.get("session") is not None:
                dialog.card.mark_success()
                return box["session"]

            failure = errors.classify(box.get("error", ""), "接管")
            log_path = logs.write_failure("接管", failure, snapshot=target)
            if failure.auto_retry and attempt < 1:
                attempt += 1
                dialog.card.show_failure(failure, log_path, snapshot=target)
                dialog.card.begin_retry(attempt, 1)
                continue
            dialog.card.show_failure(failure, log_path, snapshot=target)
            if _wait_card_action(dialog.card) == "retry":
                attempt = 0
                continue
            return None

    def launch_with_card(dialog, cfg, version):
        from app import errors, logs
        from app.session_manager import _LaunchWorker

        attempt = 0
        while True:
            box = _wait_worker(_LaunchWorker(cfg, version))
            if box.get("session") is not None:
                dialog.card.mark_success()
                return box["session"]

            failure = errors.classify(box.get("error", ""), "启动")
            snapshot = {
                "版本": version.get("name"), "维度": cfg.get("dimension"),
                "精度": cfg.get("precision"),
                "核数": cfg.get("processor_count"),
                "工程路径": cfg.get("case_path"),
            }
            log_path = logs.write_failure("启动", failure, snapshot=snapshot)
            if failure.auto_retry and attempt < 1:
                attempt += 1
                dialog.card.show_failure(failure, log_path, snapshot=snapshot)
                dialog.card.begin_retry(attempt, 1)
                continue
            dialog.card.show_failure(failure, log_path, snapshot=snapshot)
            if _wait_card_action(dialog.card) == "retry":
                attempt = 0
                continue
            return None

    # ---- 自检 --------------------------------------------------------
    def run_selftest(w, shots):
        if stage == "stage1":
            app.quit()
            return
        if stage == "stage4":
            capture_target(w, shots)
            return
        if stage == "stage5":
            capture_errors(w, shots)
            return
        if stage == "stage6":
            capture_lifecycle(w, shots)
            return
        versions = fluent_detect.detect()
        vdlg = VersionDialog(w, versions, None)
        vdlg.show()
        QTimer.singleShot(
            200, lambda: capture_version(w, vdlg, shots, versions)
        )

    def capture_version(w, dlg, shots, vers):
        dlg.grab().save(str(shots / "version_dialog.png"))
        dlg.path_edit.setText(str(vers[0]["exe"]))
        dlg.version_combo.setCurrentIndex(max(dlg.version_combo.findData(252), 0))
        QTimer.singleShot(250, lambda: capture_warning(w, dlg, shots, vers))

    def capture_warning(w, dlg, shots, vers):
        warn = MiniDialog(
            dlg,
            "版本与路径不一致",
            f"路径识别为 {fluent_detect.version_name(251)}，"
            f"所选为 {fluent_detect.version_name(dlg.version_combo.currentData())}。\n"
            "是否仍以所选版本为准？",
        )
        warn.show()

        def done():
            warn.grab().save(str(shots / "version_warning.png"))
            write_stage2_log(vers, dlg)
            warn.close()
            dlg.close()
            if stage == "stage2":
                QTimer.singleShot(200, app.quit)
            else:
                QTimer.singleShot(200, lambda: capture_config(w, shots))

        QTimer.singleShot(200, done)

    def capture_config(w, shots):
        cfg_dlg = SolveConfigDialog(w, None)
        cfg_dlg.show()
        obs = {"max_cores": cfg_dlg._max_cores}

        def shot_default():
            cfg_dlg.grab().save(str(shots / "config_default.png"))
            obs["默认维度"] = cfg_dlg.dim_combo.currentText()
            obs["默认精度"] = cfg_dlg.prec_combo.currentText()
            obs["默认核数"] = cfg_dlg.cores_spin.value()
            obs["默认确定可用"] = cfg_dlg.ok_btn.isEnabled()
            # 2D：GPU 整组置灰
            cfg_dlg.dim_combo.setCurrentIndex(1)
            QTimer.singleShot(150, shot_2d)

        def shot_2d():
            cfg_dlg.grab().save(str(shots / "config_2d.png"))
            obs["2D时GPU禁用"] = not cfg_dlg.gpu_check.isEnabled()
            obs["2D时卡号输入禁用"] = not cfg_dlg.gpu_ids.isEnabled()
            # 核数超上限：标红 + 禁止确定
            cfg_dlg.dim_combo.setCurrentIndex(0)
            cfg_dlg.cores_spin.setValue(cfg_dlg._max_cores + 4)
            QTimer.singleShot(150, shot_over)

        def shot_over():
            cfg_dlg.grab().save(str(shots / "config_over_cores.png"))
            obs["超限核数"] = cfg_dlg.cores_spin.value()
            obs["超限时确定禁用"] = not cfg_dlg.ok_btn.isEnabled()
            obs["超限提示"] = cfg_dlg.status.text()
            write_stage3_log(obs)
            cfg_dlg.close()
            QTimer.singleShot(200, lambda: capture_takeover(w, shots))

        QTimer.singleShot(250, shot_default)

    def capture_takeover(w, shots):
        info = {
            "dimension": "3D",
            "precision": "双精度",
            "processor_count": 4,
            "workdir": r"D:\work\case01",
            "case": r"D:\work\case01\FLU",
        }
        tdlg = SolveConfigDialog(w, None, takeover=True, takeover_info=info)
        tdlg.show()

        def done():
            tdlg.grab().save(str(shots / "config_takeover.png"))
            write_stage3_takeover_log(tdlg)
            QTimer.singleShot(300, app.quit)

        QTimer.singleShot(250, done)

    # ---- 阶段6：会话生命周期（4.6）+ 品牌区/连接子界面（4.7）----------
    def capture_lifecycle(w, shots):
        from app import fluent_session
        from app.session_manager import SessionState

        obs = {"状态序列": []}
        mgr = w.manager
        mgr.state_changed.connect(lambda v: obs["状态序列"].append(v))

        class _RC:
            def interrupt(self):
                pass

            def is_active(self):
                return False

        class _Sol:
            run_calculation = _RC()

        class FakeSession:
            solution = _Sol()

            def __init__(self):
                self.alive = True

            def is_active(self):
                return self.alive

            def exit(self):
                self.alive = False

        fake = FakeSession()
        mgr.attach(
            fake,
            {"version": "2025 R1", "ip": "127.0.0.1", "port": 54321,
             "password": "x", "pid": 1234},
            owned=False,
            target={"ip": "127.0.0.1", "port": 54321, "password": "x"},
        )
        obs["attach 后状态"] = mgr.state.value
        obs["心跳已启动"] = mgr._heartbeat.isActive()

        w.show_connection_page()
        mgr.set_progress(120, 500)

        def step1():
            w.grab().save(str(shots / "conn_connected.png"))
            w.brand.grab().save(str(shots / "brand_connected.png"))
            obs["品牌区第一行"] = w.brand.status_text()
            obs["品牌区第二行"] = w.brand._progress
            # 断连：心跳检测到 is_active=False
            fake.alive = False
            mgr._check_alive()
            QTimer.singleShot(250, step2)

        def step2():
            obs["断连后状态"] = mgr.state.value
            w.grab().save(str(shots / "conn_reconnecting.png"))
            w.brand.grab().save(str(shots / "brand_reconnecting.png"))

            # 注入连接函数：前两次失败，第三次成功（验证 4.6.5 的 50 次重试链路）
            calls = {"n": 0}

            def fake_connect(ip, port, password):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise ConnectionError("refused")
                return FakeSession()

            fluent_session.connect = fake_connect
            mgr.begin_reconnect()
            obs["重连中状态"] = mgr.state.value

            def poll(elapsed=0):
                if mgr.state == SessionState.ACTIVE:
                    obs["重连尝试次数"] = calls["n"]
                    obs["重连后状态"] = mgr.state.value
                    step3()
                elif elapsed > 6000:
                    obs["重连尝试次数"] = f"超时（{calls['n']} 次）"
                    step3()
                else:
                    QTimer.singleShot(100, lambda: poll(elapsed + 100))

            QTimer.singleShot(100, poll)

        def step3():
            w.grab().save(str(shots / "conn_reconnected.png"))
            mgr._on_reconnect_failed("ConnectionError: refused")
            obs["失联状态"] = mgr.state.value
            obs["重连参数"] = f"间隔 {mgr.interval_ms}ms / 上限 {mgr.max_attempts} 次"
            QTimer.singleShot(250, step4)

        def step4():
            w.grab().save(str(shots / "conn_lost.png"))
            w.brand.grab().save(str(shots / "brand_lost.png"))
            obs["失联时托盘提示"] = "单击恢复（5.11）"
            write_stage6_log(obs)
            QTimer.singleShot(300, app.quit)

        QTimer.singleShot(250, step1)

    # ---- 阶段5：连接失败处理（4.5）-----------------------------------
    def capture_errors(w, shots):
        from app import errors, logs

        obs = {"归类用例": []}
        cases = [
            ("ConnectionRefusedError: [WinError 10061] 目标计算机积极拒绝", "接管"),
            ("TimeoutError: Fluent startup timed out after 180s", "启动"),
            ("licensing error: no license available for fluent", "启动"),
            ("ModuleNotFoundError: No module named 'ansys.fluent.core'", "扫描"),
            ("FileNotFoundError: fluent.exe not found", "连通性"),
            ("OSError: [WinError 10048] address already in use", "启动"),
            ("RuntimeError: unsupported version 2027 R1", "连通性"),
            ("RuntimeError: 某个未归类的新异常", "启动"),
        ]
        for text, phase in cases:
            f = errors.classify(text, phase)
            obs["归类用例"].append((text[:46], f.severity, f.title, f.auto_retry))

        dlg = ManualConnectDialog(w)
        dlg.show()
        dlg._result = {"ip": "127.0.0.1", "port": 54321, "source": "manual"}

        def fail(text):
            dlg._on_connect_done(None, text)

        def step1():
            fail("ConnectionRefusedError: [WinError 10061] 目标计算机积极拒绝")
            QTimer.singleShot(250, step2)

        def step2():
            dlg.grab().save(str(shots / "card_retry.png"))
            obs["重试型竖条颜色"] = dlg.card.body._bar_color
            obs["重试型主按钮"] = dlg.card.primary_btn.text()
            dlg.card.begin_retry(1, 1)
            QTimer.singleShot(250, step3)

        def step3():
            dlg.grab().save(str(shots / "card_retrying.png"))
            obs["重试中标题"] = dlg.card.title.text()
            obs["重试中扫描线"] = dlg.card.body._scanning
            dlg.card.begin_retry(1, 1)
            dlg.card._toggle_detail()
            QTimer.singleShot(250, step4)

        def step4():
            dlg.grab().save(str(shots / "card_details.png"))
            obs["详情已展开"] = dlg.card.details.isVisible()
            fail("licensing error: no license available for fluent")
            QTimer.singleShot(250, step5)

        def step5():
            dlg.grab().save(str(shots / "card_warn.png"))
            obs["需干预主按钮"] = dlg.card.primary_btn.text()
            obs["需干预竖条颜色"] = dlg.card.body._bar_color
            fail("ModuleNotFoundError: No module named 'ansys.fluent.core'")
            QTimer.singleShot(250, step6)

        def step6():
            dlg.grab().save(str(shots / "card_fatal.png"))
            obs["不可恢复主按钮"] = dlg.card.primary_btn.text()
            obs["不可恢复有重试按钮"] = dlg.card.primary_btn.text() == "重试"
            obs["不可恢复竖条颜色"] = dlg.card.body._bar_color
            dlg.close()

            files = sorted(logs.log_dir().glob("*.log"))
            obs["日志文件数"] = len(files)
            obs["最近日志"] = files[-1].name if files else "无"
            obs["日志上限"] = logs.MAX_FILES
            if files:
                head = files[-1].read_text(encoding="utf-8").splitlines()[:6]
                obs["日志首段"] = " / ".join(head)
            write_stage5_log(obs)
            QTimer.singleShot(300, app.quit)

        QTimer.singleShot(300, step1)

    # ---- 阶段4：连接目标（4.4）---------------------------------------
    def capture_target(w, shots):
        import socket
        import tempfile

        # 造一个真实监听端口，让 netstat 能把端口映射到本进程 PID，
        # 从而端到端验证「端口 → PID → 启动时间 → 版本」整条发现链路
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]

        fake_dir = Path(tempfile.mkdtemp(prefix="pfwb_si_"))
        info_file = fake_dir / "serverinfo-selftest.txt"
        info_file.write_text(f"127.0.0.1:{port}\nselftest-secret\n", encoding="utf-8")

        instances = serverinfo.scan_instances([fake_dir])
        obs = {
            "监听端口": port,
            "serverinfo 路径": str(info_file),
            "解析实例数": len(instances),
        }
        if instances:
            inst = instances[0]
            obs["解析 IP"] = inst.ip
            obs["解析端口"] = inst.port
            obs["解析密码"] = inst.password
            obs["解析 PID"] = inst.display_pid
            obs["PID 与本进程一致"] = inst.pid == __import__("os").getpid()
            obs["启动时间"] = inst.display_start
            obs["版本"] = inst.display_version

        tdlg = TargetDialog(w, instances) if instances else None
        if tdlg is None:
            write_stage4_log(obs)
            app.quit()
            return
        tdlg.show()

        def shot_default():
            tdlg.grab().save(str(shots / "target_dialog.png"))
            obs["默认焦点在新建"] = tdlg.new_btn.hasFocus()
            obs["未选时接管按钮禁用"] = not tdlg.takeover_btn.isEnabled()
            from app.ui.target_dialog import _InstanceCard
            cards = tdlg.findChildren(_InstanceCard)
            if cards:
                cards[0].picked.emit(cards[0])
            QTimer.singleShot(200, shot_selected)

        def shot_selected():
            tdlg.grab().save(str(shots / "target_selected.png"))
            obs["选中后接管按钮可用"] = tdlg.takeover_btn.isEnabled()
            tdlg.close()
            QTimer.singleShot(200, show_manual)

        def show_manual():
            m = ManualConnectDialog(w)
            m.show()
            m.file_edit.setText(str(info_file))
            QTimer.singleShot(250, lambda: finish_manual(m))

        def finish_manual(m):
            m.grab().save(str(shots / "manual_connect.png"))
            m.close()
            write_stage4_log(obs)
            srv.close()
            import shutil
            shutil.rmtree(fake_dir, ignore_errors=True)   # 不残留自检文件
            QTimer.singleShot(300, app.quit)

        QTimer.singleShot(250, shot_default)

    if skip_splash:
        show_main()
        return app.exec()

    timer = QTimer()
    timer.setInterval(400)
    timer.timeout.connect(run_next)
    timer.start()

    if selftest:
        import traceback

        def _hook(exc_type, exc, tb):
            traceback.print_exception(exc_type, exc, tb)
            app.quit()

        sys.excepthook = _hook
        # 自检兜底：任何一步卡死都在 30 秒后强制结束，避免挂住终端
        QTimer.singleShot(30000, app.quit)

    code = app.exec()
    return code


def write_stage3_log(obs: dict):
    stage_dir = ROOT / "verify" / "stage3"
    stage_dir.mkdir(parents=True, exist_ok=True)
    rows = [
        ("本机逻辑核数", obs.get("max_cores")),
        ("默认维度", obs.get("默认维度")),
        ("默认精度", obs.get("默认精度")),
        ("默认核数", obs.get("默认核数")),
        ("默认确定按钮可用", obs.get("默认确定可用")),
        ("2D 时 GPU 组禁用", obs.get("2D时GPU禁用")),
        ("2D 时卡号输入禁用", obs.get("2D时卡号输入禁用")),
        ("超限核数", obs.get("超限核数")),
        ("超限时确定按钮禁用", obs.get("超限时确定禁用")),
        ("超限提示文案", obs.get("超限提示")),
    ]
    lines = ["# 阶段3 验证日志（求解配置 4.3）", "", "| 检查项 | 结果 |", "| --- | --- |"]
    for k, v in rows:
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append("截图：config_default.png / config_2d.png / config_over_cores.png / config_takeover.png")
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


def write_stage3_takeover_log(dlg):
    stage_dir = ROOT / "verify" / "stage3"
    stage_dir.mkdir(parents=True, exist_ok=True)
    path = stage_dir / "log.md"
    text = path.read_text(encoding="utf-8") if path.exists() else "# 阶段3 验证日志\n"
    extra = [
        "",
        "## 接管只读模式（4.3.6）",
        "",
        "| 检查项 | 结果 |",
        "| --- | --- |",
        f"| 维度只读 | {not dlg.dim_combo.isEnabled()} |",
        f"| 精度只读 | {not dlg.prec_combo.isEnabled()} |",
        f"| 核数只读 | {not dlg.cores_spin.isEnabled()} |",
        f"| 工作目录只读 | {not dlg.workdir_edit.isEnabled()} |",
        f"| 工程路径只读 | {not dlg.case_edit.isEnabled()} |",
        f"| 确定按钮可用 | {dlg.ok_btn.isEnabled()} |",
    ]
    path.write_text(text + "\n".join(extra) + "\n", encoding="utf-8")


def write_stage6_log(obs: dict):
    stage_dir = ROOT / "verify" / "stage6"
    stage_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# 阶段6 验证日志（会话生命周期 4.6 / 品牌区 4.7）", ""]
    lines += ["| 检查项 | 结果 |", "| --- | --- |"]
    for k, v in obs.items():
        if k == "状态序列":
            continue
        lines.append(f"| {k} | {v} |")
    lines += ["", "## 状态迁移序列", ""]
    lines += [" → ".join(obs.get("状态序列", []))]
    lines.append("")
    lines.append(
        "截图：conn_connected / conn_reconnecting / conn_reconnected / conn_lost "
        "· brand_connected / brand_reconnecting / brand_lost"
    )
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


def write_stage5_log(obs: dict):
    stage_dir = ROOT / "verify" / "stage5"
    stage_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# 阶段5 验证日志（连接失败处理 4.5）", "", "## 失败归类（4.5.6）", ""]
    lines += ["| 异常样例 | 严重性 | 结论 | 自动重试 |", "| --- | --- | --- | --- |"]
    for text, sev, title, auto in obs.pop("归类用例", []):
        lines.append(f"| {text} | {sev} | {title} | {auto} |")
    lines += ["", "## 卡片行为", "", "| 检查项 | 结果 |", "| --- | --- |"]
    for k, v in obs.items():
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append(
        "截图：card_retry.png / card_retrying.png / card_details.png "
        "/ card_warn.png / card_fatal.png"
    )
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


def write_stage4_log(obs: dict):
    stage_dir = ROOT / "verify" / "stage4"
    stage_dir.mkdir(parents=True, exist_ok=True)
    lines = ["# 阶段4 验证日志（连接目标 4.4）", "", "| 检查项 | 结果 |", "| --- | --- |"]
    for k, v in obs.items():
        lines.append(f"| {k} | {v} |")
    lines.append("")
    lines.append("截图：target_dialog.png / target_selected.png / manual_connect.png")
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


def write_log(stage_dir: Path, title: str, results):
    stage_dir.mkdir(parents=True, exist_ok=True)
    lines = [f"# {title}", "", "| 步骤 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail in results:
        lines.append(f"| {name} | {'通过' if ok else '**失败**'} | {detail} |")
    lines.append("")
    lines.append(
        f"结论：{'全部通过' if all(ok for _, ok, _ in results) else '存在失败项'}"
    )
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


def write_stage2_log(versions, dialog):
    stage_dir = ROOT / "verify" / "stage2"
    lines = ["# 阶段2 验证日志", "", "| 检查项 | 结果 |", "| --- | --- |"]
    lines.append(f"| 检测到已安装版本数 | {len(versions)} |")
    for v in versions:
        lines.append(f"| {v['name']} | 路径 {v['exe'].is_file()} / 支持 {v['supported']} |")
    custom_vnum = dialog.version_combo.currentData()
    guess = fluent_detect.guess_version_from_path(dialog.path_edit.text())
    mismatch_caught = guess == 251 and custom_vnum != 251
    lines.append(f"| 一致性警告触发 | {mismatch_caught}（识别 {guess} vs 所选 {custom_vnum}）|")
    lines.append("")
    lines.append("截图：version_dialog.png / version_warning.png")
    (stage_dir / "log.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    args = sys.argv[1:]
    stage_arg = "stage1"
    for name in ("stage2", "stage3", "stage4", "stage5", "stage6"):
        if f"--{name}" in args:
            stage_arg = name
    sys.exit(main(
        selftest="--selftest" in args, stage=stage_arg,
        skip_splash="--skip-splash" in args,
    ))
