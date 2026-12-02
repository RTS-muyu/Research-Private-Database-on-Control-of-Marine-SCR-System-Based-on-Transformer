# -*- coding: utf-8 -*-
"""内联错误卡片（设计文档 4.5.2 / 4.5.3 / 4.5.5）。

形态：470px 宽、白底、圆角 12px、1px 边框、左侧 3px 严重性竖条；
不加遮罩，下方配置面板保持可见可编辑；默认视图只有结论与建议，
异常类名、参数快照收进「展开详情」。
"""
from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import errors, settings_store
from app.ui import theme

CARD_W = 470
BAR_W = 3
SCAN_H = 26


class _CardBody(QFrame):
    """卡片本体：负责背景、边框与左侧竖条 / 扫描线的绘制。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("errCard")
        self.setStyleSheet(
            f"QFrame#errCard {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )
        self._bar_color = errors.SEVERITY_COLORS[errors.SEV_RETRY]
        self._scanning = False
        self._scan_elapsed = QElapsedTimer()
        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(16)
        self._scan_timer.timeout.connect(self.update)

    def set_bar_color(self, color: str):
        self._bar_color = color
        self.update()

    def set_scanning(self, on: bool):
        self._scanning = on
        if on:
            self._scan_elapsed.start()
            if not settings_store.get("reduce_motion", False):
                self._scan_timer.start()
        else:
            self._scan_timer.stop()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        clip = QPainterPath()
        clip.addRoundedRect(
            QRectF(0, 0, self.width(), self.height()),
            theme.RADIUS_CARD, theme.RADIUS_CARD,
        )
        p.setClipPath(clip)

        if self._scanning:
            # 4.5.5：竖条替换为 1px 蓝色扫描线；减弱动效时静止
            p.setPen(QPen(theme.qcolor(theme.BRAND_HEX), 1))
            h = self.height()
            if settings_store.get("reduce_motion", False):
                y = h * 0.5
            else:
                period = 1600.0
                phase = (self._scan_elapsed.elapsed() % period) / period
                y = (h - SCAN_H) * (0.5 - 0.5 * math.cos(2 * math.pi * phase))
            p.drawLine(0, int(y), 0, int(y + SCAN_H))
        else:
            # 4.5.3：颜色只用于 3px 竖条，不做大色块
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qcolor(self._bar_color))
            p.drawRect(QRectF(0, 0, BAR_W, self.height()))
        p.end()


class ErrorCard(QWidget):
    """叠在父窗口之上的内联错误卡片。"""

    retry_requested = Signal()
    modify_requested = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedWidth(CARD_W)
        self.setAttribute(Qt.WA_StyledBackground, False)

        self.body = _CardBody(self)
        shadow = QGraphicsDropShadowEffect(self.body)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 8)
        shadow.setColor(theme.qcolor("#1B2430", 31))
        self.body.setGraphicsEffect(shadow)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.body)

        inner = QVBoxLayout(self.body)
        inner.setContentsMargins(24, 18, 18, 16)
        inner.setSpacing(8)

        self.title = QLabel("")
        self.title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none;"
        )
        self.subtitle = QLabel("")
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        inner.addWidget(self.title)
        inner.addWidget(self.subtitle)

        self.detail_toggle = QPushButton("展开详情")
        self.detail_toggle.setObjectName("link")
        self.detail_toggle.setCursor(Qt.PointingHandCursor)
        self.detail_toggle.clicked.connect(self._toggle_detail)
        inner.addWidget(self.detail_toggle, 0, Qt.AlignLeft)

        self.details = QLabel("")
        self.details.setWordWrap(True)
        self.details.setVisible(False)
        self.details.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            f" background: {theme.HOVER}; border: none;"
            f" border-radius: {theme.RADIUS_CONTROL}px; padding: 8px;"
        )
        inner.addWidget(self.details)

        self.meta = QLabel("")
        self.meta.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        inner.addWidget(self.meta)

        self.btn_row = QHBoxLayout()
        self.btn_row.setSpacing(8)
        self.btn_row.addStretch(1)
        self.primary_btn = QPushButton("重试")
        self.primary_btn.setObjectName("primary")
        self.copy_btn = QPushButton("复制错误详情")
        self.copy_btn.setObjectName("ghost")
        self.retry_btn = QPushButton("重试")
        self.retry_btn.setObjectName("ghost")
        self.retry_btn.setVisible(False)     # 仅「需用户干预」时作为次按钮出现
        self.log_btn = QPushButton("打开日志")
        self.log_btn.setObjectName("link")
        self.log_btn.setCursor(Qt.PointingHandCursor)
        self.btn_row.addWidget(self.log_btn)
        self.btn_row.addWidget(self.copy_btn)
        self.btn_row.addWidget(self.retry_btn)
        self.btn_row.addWidget(self.primary_btn)
        inner.addLayout(self.btn_row)

        self.primary_btn.clicked.connect(self._on_primary)
        self.retry_btn.clicked.connect(self.retry_requested.emit)
        self.copy_btn.clicked.connect(self._copy_details)
        self.log_btn.clicked.connect(self._open_log)

        self._failure = None
        self._snapshot = {}
        self._log_path = None
        self._retry_count = 0
        self._retry_limit = 0
        self._opacity = QGraphicsOpacityEffect(self)
        self._fade = None

    # ---- 对外接口 ----------------------------------------------------
    def show_failure(self, failure, log_path=None, snapshot=None):
        self._failure = failure
        self._log_path = log_path
        self._snapshot = snapshot or {}
        # 重置上一次重试留下的状态，否则按钮会停在禁用态、计数会串场
        self._retry_count = 0
        self._retry_limit = 0
        self.primary_btn.setEnabled(True)
        self.copy_btn.setEnabled(True)
        self.retry_btn.setEnabled(True)
        self.body.set_bar_color(failure.color)
        self.body.set_scanning(False)
        self.title.setText(failure.title)
        self.subtitle.setText(failure.suggestion)
        self.details.setText(self._build_details())
        self.details.setVisible(False)
        self.detail_toggle.setText("展开详情")
        self._configure_buttons(failure)
        self._update_meta()
        self.setGraphicsEffect(None)
        self.adjustSize()
        self._reposition()
        self.show()
        self.raise_()

    def begin_retry(self, attempt: int, limit: int):
        """4.5.5：卡片不消失，标题改为「正在重试…（第 n 次）」。"""
        self._retry_count = attempt
        self._retry_limit = limit
        self.title.setText(f"正在重试…（第 {attempt} 次）")
        self.body.set_scanning(True)
        for w in (self.primary_btn, self.copy_btn, self.retry_btn):
            w.setEnabled(False)
        self._update_meta()

    def mark_success(self):
        """4.5.5：卡片 200ms 淡出。"""
        if settings_store.get("reduce_motion", False):
            self.hide_card()
            return
        self._opacity = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._opacity)
        anim = QPropertyAnimation(self._opacity, b"opacity", self)
        anim.setDuration(200)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.finished.connect(self.hide_card)
        self._fade = anim
        anim.start()

    def hide_card(self):
        self.body.set_scanning(False)
        self.setGraphicsEffect(None)
        self.hide()

    # ---- 内部 --------------------------------------------------------
    def _configure_buttons(self, failure):
        if failure.severity == errors.SEV_FATAL:
            # 4.5.3：不可恢复不给重试
            self.primary_btn.setText("打开日志")
            self.primary_btn.clicked.disconnect()
            self.primary_btn.clicked.connect(self._open_log)
            self.log_btn.setVisible(False)
            self.retry_btn.setVisible(False)
        elif failure.severity == errors.SEV_WARN:
            # 需用户干预：主「返回修改」+ 次「重试」
            self.primary_btn.setText("返回修改")
            self.primary_btn.clicked.disconnect()
            self.primary_btn.clicked.connect(self._on_primary)
            self.log_btn.setVisible(True)
            self.retry_btn.setVisible(True)
        else:
            self.primary_btn.setText("重试")
            self.primary_btn.clicked.disconnect()
            self.primary_btn.clicked.connect(self._on_primary)
            self.log_btn.setVisible(True)
            self.retry_btn.setVisible(False)

    def _update_meta(self):
        parts = []
        if self._retry_limit:
            parts.append(f"已自动重试 {self._retry_count}/{self._retry_limit}")
        if self._failure is not None:
            parts.append(
                "该类失败会自动重试" if self._failure.auto_retry
                else "该类失败不会自动重试"
            )
        parts.append("日志已写入" if self._log_path else "日志写入失败")
        self.meta.setText(" · ".join(parts))

    def _build_details(self) -> str:
        if self._failure is None:
            return ""
        snap = "，".join(f"{k}={v}" for k, v in self._snapshot.items()) or "无"
        return f"异常：{self._failure.detail}\n参数：{snap}"

    def _toggle_detail(self):
        visible = not self.details.isVisible()
        self.details.setVisible(visible)
        self.detail_toggle.setText("收起详情" if visible else "展开详情")
        self.adjustSize()
        self._reposition()

    def _on_primary(self):
        if self._failure is None:
            return
        if self._failure.severity == errors.SEV_WARN:
            self.hide_card()
            self.modify_requested.emit()
        else:
            self.retry_requested.emit()

    def _copy_details(self):
        from PySide6.QtWidgets import QApplication

        if self._failure is None:
            return
        QApplication.clipboard().setText(self._failure.summary_for_copy())

    def _open_log(self):
        from app import logs

        logs.open_log_folder(self._log_path)

    def _reposition(self):
        parent = self.parentWidget()
        if parent is None:
            return
        x = max(0, (parent.width() - self.width()) // 2)
        y = max(0, int(parent.height() * 0.22))
        self.move(x, y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._reposition()
