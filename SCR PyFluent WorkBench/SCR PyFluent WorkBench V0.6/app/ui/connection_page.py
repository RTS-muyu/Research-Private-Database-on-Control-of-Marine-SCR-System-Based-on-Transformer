# -*- coding: utf-8 -*-
"""「连接」子界面（设计文档 4.7.4 / 4.6.6）。

仿加速器：居中大圆形电源按钮 + 状态标题 + 副标题 + 信息芯片。
求解中按钮置灰不可操作；失联时展开节点卡片列表供手动重连。
"""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app import settings_store
from app.session_manager import SessionState
from app.ui import theme

BTN = 160


class PowerButton(QWidget):
    """直径 160px 的圆形电源按钮；已连接为品牌蓝 + 呼吸光晕。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(BTN + 28, BTN + 28)
        self.setCursor(Qt.PointingHandCursor)
        self.state = SessionState.NONE
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_state(self, state: SessionState):
        self.state = state
        enabled = state in (SessionState.ACTIVE, SessionState.NONE,
                            SessionState.LOST, SessionState.CLOSED)
        self.setEnabled(enabled)
        self.setCursor(
            Qt.PointingHandCursor if enabled else Qt.ForbiddenCursor
        )
        self.update()

    def _tick(self):
        if settings_store.get("reduce_motion", False):
            return
        self._phase = (self._phase + 0.04) % (2 * math.pi)
        if self.state == SessionState.ACTIVE:
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        connected = self.state == SessionState.ACTIVE
        solving = self.state == SessionState.RECONNECTING

        if connected:
            # 呼吸光晕
            breath = 0.5 + 0.5 * math.sin(self._phase)
            for i in range(3):
                alpha = int(26 - i * 7 + breath * 10)
                r = BTN / 2.0 + 5 + i * 4 + breath * 2
                p.setPen(Qt.NoPen)
                p.setBrush(theme.qcolor(theme.BRAND_HEX, max(alpha, 4)))
                p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

        base = theme.BRAND_DEEP_HEX if connected else theme.DIVIDER
        if not self.isEnabled() or solving:
            base = theme.DIVIDER
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(base))
        r = BTN / 2.0
        p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

        # 电源符号：缺口圆环 + 顶部竖线
        pen = QPen(theme.qcolor(theme.CANVAS))
        pen.setWidthF(7.0)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        gr = 30.0
        p.drawArc(
            QRectF(cx - gr, cy - gr + 4, gr * 2, gr * 2),
            int(120 * 16), int(300 * 16),
        )
        p.drawLine(int(cx), int(cy - gr - 2), int(cx), int(cy - 4))
        p.end()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.clicked.emit()


class _Chip(QLabel):
    def __init__(self, text: str):
        super().__init__(text)
        self.setStyleSheet(
            f"background: {theme.HOVER}; color: {theme.TEXT_DIM};"
            f" border: none; border-radius: {theme.RADIUS_CONTROL}px;"
            f" padding: 6px 12px; font-size: {theme.FONT_NOTE}px;"
        )


class _NodeCard(QFrame):
    """4.6.6 节点卡片：点击即尝试连接。"""

    picked = Signal(dict)

    def __init__(self, name: str, address: str, version: str, online: bool):
        super().__init__()
        self.target = None
        self.setObjectName("nodeCard")
        self.setCursor(Qt.PointingHandCursor if online else Qt.ForbiddenCursor)
        self._online = online
        self.setStyleSheet(
            f"QFrame#nodeCard {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(2)
        t = QLabel(name)
        t.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none;"
        )
        a = QLabel(f"{address} · {version}")
        a.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        left.addWidget(t)
        left.addWidget(a)
        lay.addLayout(left, 1)
        dot = QLabel("在线" if online else "离线")
        color = theme.BRAND_DEEP_HEX if online else theme.TEXT_DIM
        dot.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {color}; border: none;"
        )
        lay.addWidget(dot)

    def mouseReleaseEvent(self, event):
        if self._online and self.target:
            self.picked.emit(self.target)


class ConnectionPage(QWidget):
    """连接子界面。"""

    toggle_requested = Signal()
    reconnect_target = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._state = SessionState.NONE
        self._since = None
        self._info = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(40, 24, 40, 24)
        root.setSpacing(0)
        root.addStretch(1)

        self.power = PowerButton()
        self.power.clicked.connect(self.toggle_requested.emit)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.power)
        row.addStretch(1)
        root.addLayout(row)

        self.title = QLabel("未连接")
        self.title.setAlignment(Qt.AlignCenter)
        self.title.setStyleSheet(
            f"font-size: 28px; font-weight: 500; color: {theme.TEXT_MAIN};"
            " border: none;"
        )
        root.addWidget(self.title)

        self.subtitle = QLabel("点击按钮开启连接")
        self.subtitle.setAlignment(Qt.AlignCenter)
        self.subtitle.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        root.addWidget(self.subtitle)

        self.chips = QHBoxLayout()
        self.chips.setSpacing(8)
        self.chips.addStretch(1)
        root.addLayout(self.chips)

        self.solve_hint = QLabel("")
        self.solve_hint.setAlignment(Qt.AlignCenter)
        self.solve_hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.SEV_WARN};"
            " border: none;"
        )
        root.addWidget(self.solve_hint)

        self.node_box = QVBoxLayout()
        self.node_box.setSpacing(8)
        root.addLayout(self.node_box)
        root.addStretch(1)

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._refresh_chips)

    # ---- 对外 --------------------------------------------------------
    def set_info(self, info: dict):
        self._info = dict(info)

    def set_state(self, state: SessionState, solving: bool = False):
        self._state = state
        self.power.set_state(state)
        if state == SessionState.ACTIVE:
            self.title.setText("已连接")
            self.subtitle.setText("点击按钮断开连接")
            if self._since is None:
                self._since = time.time()
            self._clock.start()
        elif state == SessionState.RECONNECTING:
            self.title.setText("重连中")
            self.subtitle.setText("连接中断，正在尝试恢复")
        elif state == SessionState.LOST:
            self.title.setText("已失联")
            self.subtitle.setText("点击按钮重新选择连接目标")
            self._clock.stop()
        else:
            self.title.setText("未连接")
            self.subtitle.setText("点击按钮开启连接")
            self._since = None
            self._clock.stop()

        self.solve_hint.setText(
            "求解进行中，不可断开" if solving and state == SessionState.ACTIVE
            else ""
        )
        self.power.setEnabled(
            not (solving and state == SessionState.ACTIVE)
        )
        self._refresh_chips()
        self._refresh_nodes()

    def set_nodes(self, nodes: list):
        """4.6.6：失联时展示可连目标；nodes = [{name, address, version, online, target}]"""
        while self.node_box.count():
            item = self.node_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        if self._state != SessionState.LOST:
            return
        for node in nodes:
            card = _NodeCard(
                node["name"], node["address"], node["version"], node["online"]
            )
            card.target = node.get("target")
            card.picked.connect(self.reconnect_target.emit)
            self.node_box.addWidget(card)

    # ---- 内部 --------------------------------------------------------
    def _refresh_nodes(self):
        pass

    def _refresh_chips(self):
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.chips.addStretch(1)
        if self._state != SessionState.ACTIVE:
            self.chips.addStretch(1)
            return
        items = [
            f"版本 {self._info.get('version', '—')}",
            f"地址 {self._info.get('ip', '—')}:{self._info.get('port', '—')}",
            f"PID {self._info.get('pid', '—')}",
        ]
        if self._since:
            secs = int(time.time() - self._since)
            items.append(f"已连接 {secs // 60:02d}:{secs % 60:02d}")
        for text in items:
            self.chips.addWidget(_Chip(text))
        self.chips.addStretch(1)
