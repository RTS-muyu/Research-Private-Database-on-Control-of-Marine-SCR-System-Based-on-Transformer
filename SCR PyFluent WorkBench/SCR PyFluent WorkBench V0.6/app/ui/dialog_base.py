# -*- coding: utf-8 -*-
"""弹框基础设施：无边框拖动 + 通用卡片与表单行（设计文档 5.3 / 5.7.3 / 5.10）。

被版本选择弹框（4.2.4）、求解配置弹框（4.3）、警告小窗共用。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QWidget,
)

from app.ui import theme

# 视为"可交互"的控件：按住这些控件不触发窗口拖动
_INTERACTIVE = (
    QAbstractButton,
    QLineEdit,
    QComboBox,
    QAbstractSpinBox,
    QAbstractScrollArea,
)


class DraggableDialog(QDialog):
    """无边框模态弹框基类：按住空白区域或标题文字可拖动窗口。

    FramelessWindowHint 去掉了系统标题栏，拖动需自行实现；
    落在按钮 / 输入框 / 下拉框上时不拖动，交给控件自身处理。
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._drag_offset = None
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)

    def _hits_interactive(self, pos) -> bool:
        w = self.childAt(pos)
        while w is not None and w is not self:
            if isinstance(w, _INTERACTIVE):
                return True
            w = w.parentWidget()
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self._hits_interactive(
            event.position().toPoint()
        ):
            self._drag_offset = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def make_card(width=None) -> QFrame:
    """白底圆角卡片（12px）+ 阴影，弹框通用容器。

    QLabel 是 QFrame 子类，因此卡片自身必须用 objectName 限定选择器，
    否则白色背景会传染给所有子控件。
    """
    frame = QFrame()
    frame.setObjectName("card")
    frame.setStyleSheet(
        f"QFrame#card {{ background: {theme.CANVAS};"
        f" border-radius: {theme.RADIUS_CARD}px;"
        f" border: 1px solid {theme.DIVIDER}; }}"
    )
    if width:
        frame.setFixedWidth(width)
    effect = QGraphicsDropShadowEffect()
    effect.setBlurRadius(24)
    effect.setOffset(0, 8)
    effect.setColor(theme.qcolor("#1B2430", 30))
    frame.setGraphicsEffect(effect)
    return frame


def section_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM}; border: none;"
    )
    return lbl


def title_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
        f" color: {theme.TEXT_MAIN}; border: none;"
    )
    return lbl


def form_row(label: str, field: QWidget, label_width: int = 96) -> QHBoxLayout:
    """表单行：左标签定宽、右控件自适应。"""
    row = QHBoxLayout()
    row.setSpacing(12)
    lbl = QLabel(label)
    lbl.setFixedWidth(label_width)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN}; border: none;"
    )
    row.addWidget(lbl)
    row.addWidget(field, 1)
    return row


def hint_label(text: str = "", warn: bool = False) -> QLabel:
    """行内提示：默认次文字色，warn=True 时用「需用户干预」色。"""
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    color = theme.SEV_WARN if warn else theme.TEXT_DIM
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_NOTE}px; color: {color}; border: none;"
    )
    return lbl
