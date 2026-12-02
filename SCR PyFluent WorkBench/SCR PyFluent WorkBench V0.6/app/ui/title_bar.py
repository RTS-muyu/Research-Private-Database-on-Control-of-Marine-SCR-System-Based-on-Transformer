# -*- coding: utf-8 -*-
"""自绘标题栏与 8 方位缩放（设计文档 5.8）。

- 标题栏白底、底部 1px 分割线，右上角三键为线条图标
- 最小化 / 最大化与还原（同一按钮切换）/ 关闭；关闭键 hover 红底白叉
- 标题栏空白区可拖动窗口；最大化状态下拖动自动还原
- 窗口四边 + 四角共 8 个缩放手柄，光标随方位变化
"""
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from app.ui import theme

TITLE_H = 36
BTN_W = 46
ICON = 10


class WindowButton(QWidget):
    """标题栏按钮：线条图标 + hover 底色。"""

    clicked = Signal()

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind            # min / max / close
        self._hover = False
        self._maximized = False
        self.setFixedSize(BTN_W, TITLE_H)
        self.setCursor(Qt.ArrowCursor)
        self._update_tip()

    def set_maximized(self, maximized: bool):
        self._maximized = maximized
        self._update_tip()
        self.update()

    def _update_tip(self):
        if self.kind == "min":
            self.setToolTip("最小化")
        elif self.kind == "max":
            self.setToolTip("还原" if self._maximized else "最大化")
        else:
            self.setToolTip("关闭")

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
            event.accept()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._hover:
            bg = theme.SEV_FATAL if self.kind == "close" else theme.SELECTED_BG
            p.fillRect(self.rect(), theme.qcolor(bg))

        color = "#FFFFFF" if (self.kind == "close" and self._hover) else theme.TEXT_MAIN
        pen = QPen(theme.qcolor(color), 1.1)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        half = ICON / 2.0
        if self.kind == "min":
            p.drawLine(QPointF(cx - half, cy), QPointF(cx + half, cy))
        elif self.kind == "max" and not self._maximized:
            p.drawRect(QRectF(cx - half + 0.5, cy - half + 0.5,
                              ICON - 1, ICON - 1))
        elif self.kind == "max":
            # 还原：两个错位方框
            p.drawRect(QRectF(cx - half + 0.5, cy - half + 2.5,
                              ICON - 3, ICON - 3))
            p.drawRect(QRectF(cx - half + 2.5, cy - half + 0.5,
                              ICON - 3, ICON - 3))
        else:
            p.drawLine(QPointF(cx - half, cy - half),
                       QPointF(cx + half, cy + half))
            p.drawLine(QPointF(cx + half, cy - half),
                       QPointF(cx - half, cy + half))
        p.end()


class TitleBar(QWidget):
    """标题栏：标题文字 + 三键；空白区拖动窗口。"""

    minimize_requested = Signal()
    maximize_requested = Signal()
    close_requested = Signal()

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("titleBar")
        self.setFixedHeight(TITLE_H)
        self._drag_offset = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 0, 0)
        lay.setSpacing(0)
        self.title = QLabel(title)
        self.title.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.title.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};"
            " background: transparent; border: none;"
        )
        lay.addWidget(self.title)
        lay.addStretch(1)

        self.min_btn = WindowButton("min", self)
        self.max_btn = WindowButton("max", self)
        self.close_btn = WindowButton("close", self)
        for btn in (self.min_btn, self.max_btn, self.close_btn):
            lay.addWidget(btn)
        self.min_btn.clicked.connect(self.minimize_requested)
        self.max_btn.clicked.connect(self.maximize_requested)
        self.close_btn.clicked.connect(self.close_requested)

    # ---- 对外 --------------------------------------------------------
    def set_title(self, text: str):
        self.title.setText(text)

    def title_text(self) -> str:
        return self.title.text()

    def set_maximized(self, maximized: bool):
        self.max_btn.set_maximized(maximized)

    # ---- 绘制 --------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), theme.qcolor(theme.CANVAS))
        p.setPen(QPen(theme.qcolor(theme.DIVIDER), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        p.end()

    # ---- 拖动 --------------------------------------------------------
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        win = self.window()
        maximized = (win.is_window_maximized()
                     if hasattr(win, "is_window_maximized")
                     else win.isMaximized())
        if maximized:
            # 5.8：最大化状态下拖动自动还原，并保持指针在标题栏上的相对位置
            ratio = event.position().x() / max(1, self.width())
            if hasattr(win, "restore_from_maximized"):
                win.restore_from_maximized()
                normal = win.geometry()
            else:
                normal = win.normalGeometry()
                win.showNormal()
            x = int(event.globalPosition().x() - normal.width() * ratio)
            y = int(event.globalPosition().y() - self.height() / 2)
            win.move(x, y)
        self._drag_offset = (
            event.globalPosition().toPoint() - win.frameGeometry().topLeft()
        )
        event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is None or not (event.buttons() & Qt.LeftButton):
            return
        win = self.window()
        win.move(event.globalPosition().toPoint() - self._drag_offset)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.maximize_requested.emit()
            event.accept()


_CURSORS = {
    "left": Qt.SizeHorCursor,
    "right": Qt.SizeHorCursor,
    "top": Qt.SizeVerCursor,
    "bottom": Qt.SizeVerCursor,
    "top_left": Qt.SizeFDiagCursor,
    "bottom_right": Qt.SizeFDiagCursor,
    "top_right": Qt.SizeBDiagCursor,
    "bottom_left": Qt.SizeBDiagCursor,
}


class ResizeGrip(QWidget):
    """窗口边缘 / 角落的缩放手柄；拖动时按方位调整窗口几何。"""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.name = name
        self.setCursor(_CURSORS[name])
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._start_geo = None
        self._start_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._start_geo = self.window().geometry()
            self._start_pos = event.globalPosition().toPoint()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._start_geo is None:
            return
        delta = event.globalPosition().toPoint() - self._start_pos
        win = self.window()
        geo = QRect(self._start_geo)
        min_w = win.minimumWidth()
        min_h = win.minimumHeight()
        if "left" in self.name:
            geo.setLeft(min(geo.left() + delta.x(),
                            geo.right() - min_w + 1))
        if "right" in self.name:
            geo.setRight(max(geo.right() + delta.x(),
                             geo.left() + min_w - 1))
        if "top" in self.name:
            geo.setTop(min(geo.top() + delta.y(),
                           geo.bottom() - min_h + 1))
        if "bottom" in self.name:
            geo.setBottom(max(geo.bottom() + delta.y(),
                              geo.top() + min_h - 1))
        win.setGeometry(geo)
        event.accept()

    def mouseReleaseEvent(self, event):
        self._start_geo = None
        self._start_pos = None
        event.accept()
