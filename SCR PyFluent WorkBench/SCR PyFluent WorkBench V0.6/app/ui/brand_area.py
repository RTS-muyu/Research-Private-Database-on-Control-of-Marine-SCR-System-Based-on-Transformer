# -*- coding: utf-8 -*-
"""左上角品牌区（设计文档 4.7.1 / 4.7.2 / 4.7.3 / 4.7.5 / 4.7.6）。

- 仅点击品牌区进入「连接」子界面；左侧导航不设连接项
- 第一行：版本号 + 连接状态；第二行：求解进度，空闲 `- / -`
- 锁链图标优先加载 assets/ 下的资源（4.7.7），缺失时用代码绘制占位
- 按列表结构实现，当前单条，多会话时竖向堆叠（4.7.6）
"""
import math
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QMovie, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from app import settings_store
from app.session_manager import SessionState
from app.ui import theme

ASSET_DIR = Path(__file__).resolve().parents[2] / "assets"
ICON = 40
LOOP_MS = 1600


class ChainBadge(QWidget):
    """锁链图标：白底圆角方块 + 柔和阴影，内含锁链与游走光点。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(ICON, ICON)
        self.state = SessionState.NONE
        self._t = 0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._tick)
        self._movie = None

    def set_state(self, state: SessionState):
        self.state = state
        self._load_asset(state)
        reduced = settings_store.get("reduce_motion", False)
        if state == SessionState.ACTIVE and not reduced and self._movie is None:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self):
        self._t = (self._t + 40) % LOOP_MS
        self.update()

    def _load_asset(self, state: SessionState):
        """4.7.7：资源优先。存在 APNG/PNG 就用资源，否则回退代码绘制。"""
        if self._movie is not None:
            self._movie.stop()
            self._movie = None
        key = {
            SessionState.ACTIVE: "chain_connected",
            SessionState.RECONNECTING: "chain_connecting",
            SessionState.LOST: "chain_broken",
            SessionState.CLOSED: "chain_broken",
            SessionState.NONE: "chain_offline",
        }.get(state, "chain_offline")
        for suffix in (".apng", ".png"):
            path = ASSET_DIR / f"{key}{suffix}"
            if not path.exists():
                continue
            if suffix == ".apng":
                movie = QMovie(str(path))
                if movie.isValid():
                    movie.start()
                    self._movie = movie
                    return
            pix = QPixmap(str(path))
            if not pix.isNull():
                self._static = pix
                return
        self._static = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        # 白底圆角方块 + 柔和阴影
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor("#1B2430", 18))
        p.drawRoundedRect(QRectF(2, 4, ICON - 4, ICON - 4), 10, 10)
        p.setBrush(theme.qcolor(theme.CANVAS))
        p.setPen(QPen(theme.qcolor(theme.DIVIDER), 1))
        p.drawRoundedRect(QRectF(1, 1, ICON - 2, ICON - 3), 10, 10)

        if self._movie is not None:
            pix = self._movie.currentPixmap()
            p.drawPixmap(4, 4, pix.scaled(ICON - 8, ICON - 8, Qt.KeepAspectRatio,
                                          Qt.SmoothTransformation))
            p.end()
            return
        static = getattr(self, "_static", None)
        if static is not None:
            p.drawPixmap(4, 4, static.scaled(ICON - 8, ICON - 8,
                                             Qt.KeepAspectRatio,
                                             Qt.SmoothTransformation))
            p.end()
            return

        self._paint_chain(p)
        p.end()

    def _paint_chain(self, p: QPainter):
        """占位绘制：两枚链环，连通时相接、断裂时分开。"""
        connected = self.state in (
            SessionState.ACTIVE, SessionState.RECONNECTING
        )
        if self.state in (SessionState.LOST, SessionState.CLOSED):
            color = theme.SEV_FATAL
        elif connected:
            color = theme.BRAND_DEEP_HEX
        else:
            color = theme.DIVIDER

        if self.state == SessionState.RECONNECTING:
            color = theme.qcolor(color, 110)

        pen = QPen(theme.qcolor(color) if isinstance(color, str) else color)
        pen.setWidthF(2.0)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)

        cy = ICON / 2.0
        gap = 0 if connected else 2.5
        left_x = ICON / 2.0 - 6 - gap
        right_x = ICON / 2.0 + 6 + gap
        r = 5.0
        p.drawEllipse(QRectF(left_x - r, cy - r, r * 2, r * 2))
        p.drawEllipse(QRectF(right_x - r, cy - r, r * 2, r * 2))

        if connected and self._timer.isActive():
            # 光点沿两环之间往返游走
            phase = (self._t % LOOP_MS) / LOOP_MS
            offset = math.sin(2 * math.pi * phase) * 7.0
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qcolor(theme.BRAND_HEX))
            p.drawEllipse(
                QRectF(ICON / 2.0 + offset - 1.8, cy - 1.8, 3.6, 3.6)
            )


class BrandArea(QWidget):
    """品牌区：图标 + 版本/状态 + 求解进度；点击进入连接子界面。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(84)
        self.setCursor(Qt.PointingHandCursor)
        self._version = "—"
        self._state = SessionState.NONE
        self._reconnect = (0, 0)
        self._progress = "- / -"

        self.badge = ChainBadge(self)
        self.badge.move(16, 22)

    # ---- 数据 --------------------------------------------------------
    def set_version(self, version: str):
        self._version = version or "—"
        self.update()

    def set_state(self, state: SessionState):
        self._state = state
        self.badge.set_state(state)
        self.update()

    def set_reconnect_progress(self, attempt: int, total: int):
        self._reconnect = (attempt, total)
        self.update()

    def set_progress_text(self, text: str):
        self._progress = text
        self.update()

    def status_text(self) -> str:
        if self._state == SessionState.ACTIVE:
            return f"{self._version} 已连接"
        if self._state == SessionState.RECONNECTING:
            attempt, total = self._reconnect
            return f"正在重连（{attempt}/{total}）"
        if self._state == SessionState.LOST:
            return f"{self._version} 已失联"
        if self._state == SessionState.CREATING:
            return f"{self._version} 连接中"
        return f"{self._version} 未连接"

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_BODY)
        p.setFont(font)
        p.setPen(theme.qcolor(theme.TEXT_MAIN))
        p.drawText(
            QRect(68, 22, self.width() - 76, 20),
            Qt.AlignVCenter | Qt.AlignLeft,
            self.status_text(),
        )

        font.setPixelSize(theme.FONT_NOTE)
        p.setFont(font)
        p.setPen(theme.qcolor(theme.TEXT_DIM))
        p.drawText(
            QRect(68, 44, self.width() - 76, 20),
            Qt.AlignVCenter | Qt.AlignLeft,
            self._progress,
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
