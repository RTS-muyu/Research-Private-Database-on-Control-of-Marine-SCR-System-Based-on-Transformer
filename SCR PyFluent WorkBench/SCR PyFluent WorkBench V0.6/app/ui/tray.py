# -*- coding: utf-8 -*-
"""托盘（设计文档 5.11）与求解中关闭确认（4.6.3）。"""
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (
    QAction, QColor, QIcon, QPainter, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
)

from app.ui import theme
from app.ui.dialog_base import DraggableDialog, make_card, title_label
from app.ui.keepalive import keep_alive

_LOGO = None


def _logo_pixmap() -> QPixmap:
    global _LOGO
    if _LOGO is None:
        path = Path(__file__).resolve().parents[2] / "assets" / "app-256.png"
        _LOGO = QPixmap(str(path))
    return _LOGO


def _status_icon(color: str) -> QIcon:
    """5.11：品牌图标 + 右下角状态圆点（蓝 / 黄 / 红）。"""
    logo = _logo_pixmap()
    icon = QIcon()
    for size in (16, 20, 24, 32, 48):
        pix = QPixmap(size, size)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        if not logo.isNull():
            p.drawPixmap(
                0, 0,
                logo.scaled(size, size, Qt.KeepAspectRatio,
                            Qt.SmoothTransformation),
            )
        dot = max(5, round(size * 0.34))
        margin = max(1, round(size * 0.03))
        ring = max(1.0, size / 16.0)
        p.setPen(QPen(QColor("#FFFFFF"), ring))
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(size - dot - margin, size - dot - margin,
                             dot, dot))
        p.end()
        icon.addPixmap(pix)
    return icon


class TrayIcon(QSystemTrayIcon):
    """5.11：单击恢复；右键菜单（显示主界面 / 断开连接 / 退出）；图标随状态变色。"""

    show_requested = Signal()
    disconnect_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setIcon(_status_icon(theme.TEXT_DIM))
        self.setToolTip("SCR PyFluent WorkBench")

        menu = QMenu()
        act_show = QAction("显示主界面", menu)
        act_disconnect = QAction("断开连接", menu)
        act_quit = QAction("退出", menu)
        act_show.triggered.connect(self.show_requested.emit)
        act_disconnect.triggered.connect(self.disconnect_requested.emit)
        act_quit.triggered.connect(self.quit_requested.emit)
        menu.addAction(act_show)
        menu.addAction(act_disconnect)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.setContextMenu(menu)

        self.activated.connect(self._on_activated)
        self._bubble_shown = False

    def _on_activated(self, reason):
        # 5.11：单击恢复（Windows 常规习惯）
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_requested.emit()

    def set_state(self, state: str):
        color = {
            "活跃": theme.BRAND_HEX,
            "重连中": theme.SEV_WARN,
            "失联": theme.SEV_FATAL,
        }.get(state, theme.TEXT_DIM)
        self.setIcon(_status_icon(color))

    def show_once_hint(self):
        if self._bubble_shown:
            return
        self._bubble_shown = True
        self.showMessage(
            "SCR PyFluent WorkBench",
            "程序仍在后台运行，单击托盘图标可恢复窗口。",
            QSystemTrayIcon.Information,
            3000,
        )

    def notify(self, title: str, message: str):
        """5.11：求解完成系统通知。"""
        self.showMessage(title, message, QSystemTrayIcon.Information, 5000)


class SolvingCloseDialog(DraggableDialog):
    """4.6.3 求解中关闭确认：最小化到托盘为默认焦点且醒目。"""

    def __init__(self, parent):
        super().__init__(parent)
        self.choice = "cancel"

        card = make_card(520)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(12)

        root.addWidget(title_label("求解正在进行"))
        tip = QLabel(
            "直接关闭将中断当前求解。建议最小化到托盘，求解与状态监控不会中断。"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        root.addWidget(tip)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("link")
        close_btn = QPushButton("直接关闭")
        close_btn.setObjectName("ghost")
        tray_btn = QPushButton("最小化到托盘")
        tray_btn.setObjectName("primary")
        tray_btn.setDefault(True)
        tray_btn.setFocus()
        cancel.clicked.connect(self._cancel)
        close_btn.clicked.connect(self._close)
        tray_btn.clicked.connect(self._tray)
        bottom.addWidget(cancel)
        bottom.addWidget(close_btn)
        bottom.addWidget(tray_btn)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)
        keep_alive(self)

    def _cancel(self):
        self.choice = "cancel"
        self.reject()

    def _close(self):
        self.choice = "close"
        self.accept()

    def _tray(self):
        self.choice = "tray"
        self.accept()
