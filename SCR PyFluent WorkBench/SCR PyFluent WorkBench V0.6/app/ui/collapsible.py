# -*- coding: utf-8 -*-
"""可折叠面板（设计文档 5.6 / 7.2.2）。"""
from PySide6.QtCore import (
    QEasingCurve, QPropertyAnimation, QRectF, Qt,
)
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from app import settings_store
from app.ui import theme


class _Chevron(QWidget):
    def __init__(self, expanded: bool = True, parent=None):
        super().__init__(parent)
        self.setFixedSize(12, 12)
        self._expanded = expanded

    def set_expanded(self, expanded: bool):
        self._expanded = expanded
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(theme.qcolor(theme.TEXT_DIM), 1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        if self._expanded:
            p.drawLine(2, 4, 6, 8)
            p.drawLine(6, 8, 10, 4)
        else:
            p.drawLine(4, 2, 8, 6)
            p.drawLine(8, 6, 4, 10)
        p.end()


class CollapsibleSection(QWidget):
    """标题行 + 可折叠内容；展开 / 收起 150ms。"""

    def __init__(self, title: str, expanded: bool = True, parent=None):
        super().__init__(parent)
        self._expanded = expanded
        self._anim = QPropertyAnimation(self, b"maximumHeight", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.finished.connect(self._on_anim_done)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.header = QWidget()
        self.header.setObjectName("sectionHeader")
        self.header.setCursor(Qt.PointingHandCursor)
        self.header.setStyleSheet(
            "QWidget#sectionHeader { background: transparent;"
            " border-radius: 8px; }"
            f"QWidget#sectionHeader:hover {{ background: {theme.HOVER}; }}"
        )
        head = QHBoxLayout(self.header)
        head.setContentsMargins(8, 10, 8, 10)
        head.setSpacing(8)
        self.chevron = _Chevron(expanded)
        head.addWidget(self.chevron)
        label = QLabel(title)
        label.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        head.addWidget(label)
        head.addStretch(1)
        self.header.mouseReleaseEvent = self._on_header_click
        root.addWidget(self.header)

        self.body = QWidget()
        self.body.setVisible(expanded)
        self.content_layout = QVBoxLayout(self.body)
        self.content_layout.setContentsMargins(8, 0, 8, 12)
        self.content_layout.setSpacing(10)
        root.addWidget(self.body)

        if expanded:
            self.setMaximumHeight(16777215)
        else:
            self.setMaximumHeight(self.header.sizeHint().height())

    def _on_header_click(self, event):
        if event.button() == Qt.LeftButton:
            self.set_expanded(not self._expanded)

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool):
        if expanded == self._expanded:
            return
        self._expanded = expanded
        self.chevron.set_expanded(expanded)
        self._anim.stop()
        if settings_store.get("reduce_motion", False):
            self.body.setVisible(expanded)
            self.setMaximumHeight(16777215 if expanded else
                                  self.header.sizeHint().height())
            return
        if expanded:
            self.body.setVisible(True)
            self.body.setMaximumHeight(16777215)
            target = self.header.sizeHint().height() + self.body.sizeHint().height()
            self.setMaximumHeight(self.header.sizeHint().height())
            self._anim.setStartValue(self.header.sizeHint().height())
            self._anim.setEndValue(target)
        else:
            start = self.height()
            self._anim.setStartValue(start)
            self._anim.setEndValue(self.header.sizeHint().height())
        self._anim.start()

    def _on_anim_done(self):
        if self._expanded:
            self.setMaximumHeight(16777215)
            self.body.setMaximumHeight(16777215)
        else:
            self.body.setVisible(False)

    def add_widget(self, widget: QWidget):
        self.content_layout.addWidget(widget)

    def add_layout(self, layout):
        self.content_layout.addLayout(layout)
