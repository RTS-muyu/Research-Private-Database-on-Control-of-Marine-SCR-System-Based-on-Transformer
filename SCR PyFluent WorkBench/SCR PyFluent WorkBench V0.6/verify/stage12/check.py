# -*- coding: utf-8 -*-
"""阶段四补齐验证（设计文档 5.8 / 5.9 / 5.6）。

覆盖：自绘标题栏与三键、8 方位缩放、拖动与最大化还原、
求解中锁定提示（hover 文案）、导航淡入 / 进度流动 / 数值高亮、减弱动效。
"""
import os
import sys
import ctypes
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "windows")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import (  # noqa: E402
    QAbstractAnimation, QEvent, QPoint, QPointF, QRect, Qt,
)
from PySide6.QtGui import (  # noqa: E402
    QColor, QImage, QMouseEvent, QPainter,
)
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolTip  # noqa: E402

import app.ui.main_window as main_window_module  # noqa: E402
from app import settings_store  # noqa: E402
from app.app_id import APP_USER_MODEL_ID, set_app_user_model_id  # noqa: E402
from app.face_config import FaceConfig  # noqa: E402
from app.session_manager import SessionManager  # noqa: E402
from app.ui import theme  # noqa: E402
from app.ui.locks import LOCK_HINT, LockHintFilter  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.solver_page import RunProgressBar  # noqa: E402
from app.ui.tray import _logo_pixmap, _status_icon  # noqa: E402
from main import _build_qss  # noqa: E402
from verify.stage10.check import FakeSession, info  # noqa: E402

STAGE = ROOT / "verify" / "stage12"
SHOTS = STAGE / "screenshots"
SHOTS.mkdir(parents=True, exist_ok=True)

results = []


def check(name: str, ok: bool, detail: str = ""):
    results.append((name, bool(ok), str(detail)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name} {detail}", flush=True)


def shot(widget, name: str):
    ok = widget.grab().save(str(SHOTS / name))
    check(f"截图 {name}", ok)


def mouse(kind, local: QPoint, global_pt: QPoint, buttons=Qt.LeftButton):
    return QMouseEvent(
        kind, QPointF(local), QPointF(global_pt),
        Qt.LeftButton if kind == QEvent.MouseButtonPress else Qt.NoButton,
        buttons, Qt.NoModifier,
    )


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(_build_qss())

    manager = SessionManager()
    w = MainWindow(manager)
    w.move(200, 120)
    w.resize(1200, 720)
    w.show()
    QTest.qWait(250)

    # ---- 5.8 无系统边框 + 最小尺寸 ----
    check("窗口使用自绘标题栏（5.8）",
          bool(w.windowFlags() & Qt.FramelessWindowHint),
          str(w.windowFlags()))
    check("最小尺寸 1080x640（5.8）",
          (w.minimumWidth(), w.minimumHeight()) == (1080, 640),
          f"{w.minimumWidth()}x{w.minimumHeight()}")
    tb = w.title_bar
    check("标题栏高度 36px 且白底（5.8）",
          tb.height() == 36
          and tb.grab().toImage().pixelColor(4, 4).name().upper()
          == theme.CANVAS.upper(),
          tb.grab().toImage().pixelColor(4, 4).name())
    check("标题栏文字跟随窗口标题（5.8）",
          tb.title_text() == w.windowTitle(), tb.title_text())
    check("标题栏含最小化 / 最大化 / 关闭三键（5.8）",
          [b.kind for b in (tb.min_btn, tb.max_btn, tb.close_btn)]
          == ["min", "max", "close"])
    check("三键默认提示文案（5.8）",
          (tb.min_btn.toolTip(), tb.max_btn.toolTip(),
           tb.close_btn.toolTip()) == ("最小化", "最大化", "关闭"),
          f"{tb.min_btn.toolTip()}/{tb.max_btn.toolTip()}/{tb.close_btn.toolTip()}")
    shot(w, "title_normal.png")

    # hover 底色：最小化浅蓝、关闭红底白叉
    tb.min_btn.enterEvent(None)
    QTest.qWait(30)
    min_img = tb.min_btn.grab().toImage()
    check("最小化 hover 浅蓝底（5.8）",
          min_img.pixelColor(4, 4).name().upper() == theme.SELECTED_BG.upper(),
          min_img.pixelColor(4, 4).name())
    tb.min_btn.leaveEvent(None)

    tb.close_btn.enterEvent(None)
    QTest.qWait(30)
    close_img = tb.close_btn.grab().toImage()
    check("关闭 hover 红底（5.8）",
          close_img.pixelColor(4, 4).name().upper() == theme.SEV_FATAL.upper(),
          close_img.pixelColor(4, 4).name())
    check("关闭 hover 白色叉（5.8）",
          close_img.pixelColor(tb.close_btn.width() // 2,
                               tb.close_btn.height() // 2).lightness() > 200,
          close_img.pixelColor(tb.close_btn.width() // 2,
                               tb.close_btn.height() // 2).name())
    shot(tb.close_btn, "title_close_hover.png")
    tb.close_btn.leaveEvent(None)

    # ---- 8 方位缩放 ----
    expected_cursor = {
        "left": Qt.SizeHorCursor, "right": Qt.SizeHorCursor,
        "top": Qt.SizeVerCursor, "bottom": Qt.SizeVerCursor,
        "top_left": Qt.SizeFDiagCursor,
        "bottom_right": Qt.SizeFDiagCursor,
        "top_right": Qt.SizeBDiagCursor,
        "bottom_left": Qt.SizeBDiagCursor,
    }
    check("8 个缩放手柄齐全（5.8）", len(w._grips) == 8, str(sorted(w._grips)))
    check("缩放手柄光标随方位变化（5.8）",
          all(w._grips[name].cursor().shape() == shape
              for name, shape in expected_cursor.items()),
          str({n: w._grips[n].cursor().shape() for n in sorted(w._grips)}))
    check("四角手柄位于窗口四角（5.8）",
          w._grips["top_left"].geometry() == QRect(0, 0, 12, 12)
          and w._grips["bottom_right"].geometry()
          == QRect(w.width() - 12, w.height() - 12, 12, 12),
          str(w._grips["bottom_right"].geometry()))

    grip = w._grips["bottom_right"]
    origin = grip.mapToGlobal(QPoint(5, 5))
    grip.mousePressEvent(mouse(QEvent.MouseButtonPress, QPoint(5, 5), origin))
    grip.mouseMoveEvent(mouse(QEvent.MouseMove, QPoint(5, 5),
                              origin + QPoint(60, 40)))
    grip.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, QPoint(5, 5),
                                 origin + QPoint(60, 40)))
    QTest.qWait(60)
    check("右下角拖拽改变窗口尺寸（5.8）",
          (w.width(), w.height()) == (1260, 760),
          f"{w.width()}x{w.height()}")

    grip = w._grips["left"]
    origin = grip.mapToGlobal(QPoint(3, 200))
    grip.mousePressEvent(mouse(QEvent.MouseButtonPress, QPoint(3, 200), origin))
    grip.mouseMoveEvent(mouse(QEvent.MouseMove, QPoint(3, 200),
                              origin + QPoint(500, 0)))
    grip.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, QPoint(3, 200),
                                 origin + QPoint(500, 0)))
    QTest.qWait(60)
    check("缩放不突破最小宽度 1080（5.8）", w.width() == 1080, str(w.width()))
    w.setGeometry(200, 120, 1200, 720)
    QTest.qWait(80)

    # ---- 标题栏拖动 ----
    before = w.pos()
    local = QPoint(300, 18)
    start = tb.mapToGlobal(local)
    tb.mousePressEvent(mouse(QEvent.MouseButtonPress, local, start))
    tb.mouseMoveEvent(mouse(QEvent.MouseMove, local, start + QPoint(40, 30)))
    tb.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, local,
                               start + QPoint(40, 30)))
    QTest.qWait(60)
    check("标题栏空白区可拖动窗口（5.8）",
          w.pos() == before + QPoint(40, 30),
          f"{before} -> {w.pos()}")

    # ---- 最大化 / 还原 ----
    tb.maximize_requested.emit()
    QTest.qWait(250)
    check("最大化按钮切换到还原图标（5.8）",
          w.is_window_maximized() and tb.max_btn._maximized
          and tb.max_btn.toolTip() == "还原")
    check("最大化时隐藏缩放手柄（5.8）",
          all(not g.isVisible() for g in w._grips.values()))
    shot(w, "title_maximized.png")

    start = tb.mapToGlobal(local)
    tb.mousePressEvent(mouse(QEvent.MouseButtonPress, local, start))
    QTest.qWait(80)
    check("最大化状态下拖动自动还原（5.8）", not w.is_window_maximized())
    tb.mouseReleaseEvent(mouse(QEvent.MouseButtonRelease, local, start))
    QTest.qWait(120)
    check("拖动还原后缩放手柄恢复（5.8）",
          all(g.isVisible() for g in w._grips.values()))
    w.setGeometry(200, 120, 1200, 720)
    QTest.qWait(80)

    # ---- 5.9 锁定提示 ----
    manager.attach(FakeSession(), info(case_loaded=True), owned=False,
                   target={"ip": "127.0.0.1", "port": 54321, "password": "x"})
    QTest.qWait(150)
    w._switch_page("面活动配置")
    QTest.qWait(120)
    page = w.face_page
    page.store.add(FaceConfig(
        face_id="velocity-inlet-5", zone_id=5, type_key="velocity_inlet",
    ))
    QTest.qWait(120)
    card = page._cards[0]

    manager.set_solving(True)
    QTest.qWait(120)
    check("锁定控件登记 hover 提示（5.9）",
          LockHintFilter.hint_for(card.switch) == LOCK_HINT,
          LockHintFilter.hint_for(card.switch))
    check("求解器锁定项也登记提示（5.9）",
          LockHintFilter.hint_for(w.solver_page.iter_spin) == LOCK_HINT)
    check("插件页刷新按钮登记提示（5.9）",
          LockHintFilter.hint_for(w.plugin_page.refresh_btn) == LOCK_HINT
          if w.plugin_page is not None else True)
    check("设置页默认工作目录登记提示（5.9）",
          LockHintFilter.hint_for(w.settings_page.workdir_edit) == LOCK_HINT)

    center = card.switch.mapToGlobal(card.switch.rect().center())
    w._lock_hint._timer.stop()          # 关闭轮询，避免真实光标位置覆盖断言
    w._lock_hint._update_at(center)
    QTest.qWait(50)
    check("hover 已锁定控件显示提示文案（5.9）",
          QToolTip.text() == LOCK_HINT, QToolTip.text())
    w._lock_hint._hide()
    QTest.qWait(80)
    check("离开后提示状态清除（5.9）", w._lock_hint._shown == "",
          repr(w._lock_hint._shown))
    w._lock_hint._timer.start()
    shot(w, "face_locked_hint.png")

    manager.set_solving(False)
    QTest.qWait(120)
    check("求解结束清除锁定提示（5.9）",
          LockHintFilter.hint_for(card.switch) == ""
          and LockHintFilter.hint_for(w.solver_page.iter_spin) == "")

    # ---- 任务栏 / 托盘图标 ----
    set_app_user_model_id()
    current = ctypes.c_wchar_p()
    ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(
        ctypes.byref(current)
    )
    check("任务栏使用独立 AppUserModelID（8.2）",
          current.value == APP_USER_MODEL_ID, str(current.value))

    tray_icon = _status_icon(theme.BRAND_HEX)
    tray_sizes = sorted((s.width(), s.height())
                        for s in tray_icon.availableSizes())
    check("托盘图标含多尺寸（5.11）",
          tray_sizes == [(16, 16), (20, 20), (24, 24), (32, 32), (48, 48)],
          str(tray_sizes))
    tray_img = tray_icon.pixmap(32, 32).toImage()
    logo_img = _logo_pixmap().scaled(
        32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation
    ).toImage()
    logo_pixels = [
        (x, y) for y in range(32) for x in range(32)
        if logo_img.pixelColor(x, y).alpha() > 200
    ]
    kept = sum(
        1 for x, y in logo_pixels if tray_img.pixelColor(x, y).alpha() > 0
    )
    check("托盘图标叠加品牌图（5.11）",
          bool(logo_pixels) and kept / len(logo_pixels) > 0.95,
          f"{kept}/{len(logo_pixels)}")
    states_ok = all(
        _status_icon(color).pixmap(32, 32).toImage()
        .pixelColor(26, 26).name().upper() == color.upper()
        for color in (theme.BRAND_HEX, theme.SEV_WARN, theme.SEV_FATAL)
    )
    check("托盘图标保留状态色（5.11）", states_ok)

    notices = []
    original_notify = w.tray.notify
    w.tray.notify = lambda title, message: notices.append((title, message))
    w.solver_page.solve_finished.emit(120, False)
    w.solver_page.solve_finished.emit(30, True)
    check("求解完成系统通知（5.11）",
          notices == [("求解完成", "共 120 次迭代"),
                      ("求解完成", "共 30 个时间步")], str(notices))
    emitted = []
    w.solver_page.solve_finished.connect(lambda c, t: emitted.append((c, t)))
    w.solver_page._run_total = 50
    w.solver_page._run_transient = False
    w.solver_page._finish_run("done")
    check("求解完成时触发通知信号（5.11）",
          emitted == [(50, False)], str(emitted))
    w.tray.notify = original_notify

    preview = QImage(4 * 64 * 3, 2 * 64, QImage.Format_ARGB32)
    preview.fill(QColor(theme.CANVAS))
    painter = QPainter(preview)
    for row, bg in enumerate((theme.CANVAS, "#1B2430")):
        painter.fillRect(0, row * 64, preview.width(), 64, QColor(bg))
        for state_index, color in enumerate(
            (theme.BRAND_HEX, theme.SEV_WARN, theme.SEV_FATAL)
        ):
            icon = _status_icon(color)
            for size_index, size in enumerate((16, 24, 32, 48)):
                pix = icon.pixmap(size, size)
                x = (state_index * 4 + size_index) * 64 + (64 - size) // 2
                painter.drawPixmap(x, row * 64 + (64 - size) // 2, pix)
    painter.end()
    preview_path = SHOTS / "tray_states.png"
    check("托盘三态预览截图（5.11）",
          preview.save(str(preview_path)), preview_path.name)

    # ---- 5.6 动效 ----
    nav = w._nav_buttons[2]
    nav.set_selected(True)
    QTest.qWait(50)
    mid = nav.fade
    QTest.qWait(150)
    check("导航选中态 120ms 淡入（5.6）",
          0.0 < mid < 1.0 and abs(nav.fade - 1.0) < 1e-3,
          f"mid={mid:.2f} end={nav.fade:.2f}")

    bar = w.solver_page.progress
    bar.set_status(30, 100, False)
    QTest.qWait(60)
    check("求解中进度窄带流动（5.6）",
          isinstance(bar, RunProgressBar) and bar.bar._running
          and bar.bar._timer.isActive(),
          f"running={bar.bar._running} timer={bar.bar._timer.isActive()}")
    check("数值刷新高亮动画 120ms（5.6）",
          bar._flash.duration() == 120
          and bar._flash.state() != QAbstractAnimation.State.Stopped,
          f"duration={bar._flash.duration()} state={bar._flash.state()}")
    shot(w.solver_page, "solver_progress.png")
    bar.set_status(100, 100, False, state="done")
    QTest.qWait(200)
    check("求解结束后进度流动停止（5.6）",
          not bar.bar._running and not bar.bar._timer.isActive())
    check("数值高亮淡出后回到次文字色（5.6）",
          theme.TEXT_DIM.lower() in bar.right.styleSheet().lower(),
          bar.right.styleSheet())

    # 减弱动效：导航立即切换、进度带静止
    original_get = settings_store.get
    settings_store.get = lambda key, default=None: (
        True if key == "reduce_motion" else original_get(key, default)
    )
    main_window_module.settings_store.get = settings_store.get
    try:
        nav2 = w._nav_buttons[1]
        nav2.set_selected(True)
        check("减弱动效时导航立即选中（5.6）",
              abs(nav2.fade - 1.0) < 1e-3, str(nav2.fade))
        bar.set_status(40, 100, False)
        QTest.qWait(60)
        check("减弱动效时进度窄带静止（5.6）",
              bar.bar._running and not bar.bar._timer.isActive())
        bar._set_value_text("41 / 100")
        check("减弱动效时数值不高亮（5.6）",
              bar._flash.state() == QAbstractAnimation.State.Stopped)
    finally:
        settings_store.get = original_get
        main_window_module.settings_store.get = original_get

    # ---- 日志 ----
    lines = ["# 阶段四补齐验证（5.8 窗口规范 / 5.9 操作锁 / 5.6 动效）", "",
             "| 检查项 | 结果 | 详情 |", "| --- | --- | --- |"]
    for name, ok, detail_text in results:
        lines.append(
            f"| {name} | {'通过' if ok else '**失败**'} | "
            f"{str(detail_text).replace(chr(10), ' ')} |"
        )
    failed = [r for r in results if not r[1]]
    lines += ["", f"结论：{'全部通过' if not failed else f'失败 {len(failed)} 项'}",
              "",
              "说明：按钮 / 输入框的 120ms 底色过渡受 Qt QSS 限制（无 transition），"
              "保持即时切换；其余 5.6 动效均已实现并遵循减弱动效设置。",
              "", "截图：" + " / ".join(sorted(p.name for p in SHOTS.glob("*.png")))]
    (STAGE / "log.md").write_text("\n".join(lines), encoding="utf-8")

    w._force_close = True
    w.tray.hide()
    w.close()
    app.quit()
    print(f"\n{len(results) - len(failed)}/{len(results)} PASS", flush=True)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
