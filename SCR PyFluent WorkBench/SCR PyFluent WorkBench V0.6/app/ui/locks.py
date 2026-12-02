# -*- coding: utf-8 -*-
"""求解中的操作锁（设计文档 5.9）。

锁定表现 = 控件置灰 + hover 提示「求解进行中，不可修改」。
Qt 的禁用控件不接收鼠标事件，QToolTip 不会自动弹出，
因此由 LockHintFilter 轮询光标位置、向上查找锁定标记并手动显示提示。
"""
from PySide6.QtCore import QEvent, QObject, QTimer
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QToolTip, QWidget

LOCK_HINT = "求解进行中，不可修改"
LOCK_PROP = "lock_hint"


def set_locked(widget: QWidget, locked: bool, hint: str = LOCK_HINT):
    """置灰控件；locked 且 hint 非空时登记锁定提示。"""
    widget.setEnabled(not locked)
    widget.setProperty(LOCK_PROP, hint if (locked and hint) else "")


class LockHintFilter(QObject):
    """按光标位置为已锁定控件显示 5.9 的 hover 提示。

    QApplication.widgetAt 在部分会话下拿不到窗口，故从主窗口逐层 childAt 下探。
    """

    POLL_MS = 150

    def __init__(self, window: QWidget):
        super().__init__(window)
        self._window = window
        self._shown = ""
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self.poll)
        self._timer.start()

    # ---- 对外 --------------------------------------------------------
    def poll(self):
        if (QApplication.activeModalWidget() is not None
                or QApplication.activePopupWidget() is not None):
            self._hide()
            return
        self._update_at(QCursor.pos(), self._window)

    @staticmethod
    def hint_for(widget: QWidget | None) -> str:
        while widget is not None:
            hint = widget.property(LOCK_PROP)
            if hint and not widget.isEnabled():
                return str(hint)
            widget = widget.parentWidget()
        return ""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.WindowDeactivate:
            self._hide()
        return False

    # ---- 内部 --------------------------------------------------------
    @staticmethod
    def _deepest_at(global_pos, root: QWidget) -> QWidget | None:
        widget = root
        while widget is not None:
            child = widget.childAt(widget.mapFromGlobal(global_pos))
            if child is None or child is widget:
                break
            widget = child
        return widget

    def _update_at(self, global_pos, receiver: QWidget | None = None):
        root = receiver or self._window
        if not root.rect().contains(root.mapFromGlobal(global_pos)):
            self._hide()
            return
        widget = self._deepest_at(global_pos, root)
        hint = self.hint_for(widget) if widget is not None else ""
        if not hint:
            self._hide()
            return
        if hint == self._shown and QToolTip.isVisible():
            return
        self._shown = hint
        QToolTip.showText(global_pos, hint)

    def _hide(self):
        if self._shown:
            self._shown = ""
            QToolTip.hideText()
