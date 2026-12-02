# -*- coding: utf-8 -*-
"""声明式界面渲染（设计文档 6.5 / 5.x）。

插件只返回控件树描述，由这里统一渲染，保证视觉规范一致。
支持节点：column / row / group / label / note / button / line_edit /
text_edit / spin_box / check_box / combo_box / separator / space / stretch。
"""
from PySide6.QtCore import (
    Property, QEasingCurve, QPropertyAnimation, QRectF, Qt, Signal,
)
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from app import settings_store
from app.ui import theme
from app.ui.dialog_base import DraggableDialog, make_card, title_label

_TOGGLE_W, _TOGGLE_H = 36, 20


class ToggleSwitch(QWidget):
    """启用 / 禁用开关；QSS 画不出正圆，自绘轨道与圆钮。"""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, parent=None):
        super().__init__(parent)
        self.setFixedSize(_TOGGLE_W, _TOGGLE_H)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def _get_knob(self) -> float:
        return self._pos

    def _set_knob(self, value: float):
        self._pos = value
        self.update()

    knob = Property(float, _get_knob, _set_knob)

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, animate: bool = True):
        checked = bool(checked)
        if checked == self._checked:
            return
        self._checked = checked
        target = 1.0 if checked else 0.0
        if animate and not settings_store.get("reduce_motion", False):
            self._anim.stop()
            self._anim.setStartValue(self._pos)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_knob(target)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.isEnabled():
            self.setChecked(not self._checked)
            self.toggled.emit(self._checked)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        radius = _TOGGLE_H / 2.0
        if not self.isEnabled():
            track = theme.DIVIDER
        elif self._checked:
            track = theme.BRAND_DEEP_HEX
        else:
            track = theme.DIVIDER
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(track))
        p.drawRoundedRect(QRectF(0, 0, _TOGGLE_W, _TOGGLE_H), radius, radius)

        d = _TOGGLE_H - 4
        x = 2 + self._pos * (_TOGGLE_W - _TOGGLE_H)
        p.setBrush(theme.qcolor(theme.CANVAS))
        p.drawEllipse(QRectF(x, 2, d, d))
        p.end()


class PluginIcon(QWidget):
    """插件图标；manifest.icon 缺省或损坏时画占位图。"""

    def __init__(self, icon_path=None, letter: str = "P", parent=None):
        super().__init__(parent)
        self.setFixedSize(40, 40)
        self._letter = (letter or "P")[:1].upper()
        self._pixmap = QPixmap(str(icon_path)) if icon_path else QPixmap()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, 10, 10)
        p.setClipPath(path)
        if not self._pixmap.isNull():
            scaled = self._pixmap.scaled(
                self.size(), Qt.KeepAspectRatioByExpanding,
                Qt.SmoothTransformation,
            )
            p.drawPixmap(rect.toRect(), scaled)
        else:
            p.fillRect(rect, theme.qcolor(theme.SELECTED_BG))
            font = QFont(theme.UI_FAMILY)
            font.setPixelSize(16)
            font.setBold(True)
            p.setFont(font)
            p.setPen(theme.qcolor(theme.BRAND_DEEP_HEX))
            p.drawText(rect, Qt.AlignCenter, self._letter)
        p.end()


# ---- 句柄 ------------------------------------------------------------
class PanelHandle:
    def __init__(self, widget: QWidget, getters: dict, setters: dict):
        self.widget = widget
        self._getters = getters
        self._setters = setters

    def value(self, name: str):
        if name not in self._getters:
            raise KeyError(f"面板中不存在控件 {name}")
        return self._getters[name]()

    def set_value(self, name: str, value):
        if name not in self._setters:
            raise KeyError(f"面板中不存在控件 {name}")
        self._setters[name](value)

    set_text = set_value

    def remove(self):
        if self.widget is None:
            return
        self.widget.setParent(None)
        self.widget.deleteLater()
        self.widget = None


class ButtonHandle:
    def __init__(self, button: QPushButton):
        self.button = button

    def set_text(self, text: str):
        self.button.setText(text)

    def remove(self):
        if self.button is None:
            return
        self.button.setParent(None)
        self.button.deleteLater()
        self.button = None


class StatusHandle:
    def __init__(self, label: QLabel):
        self.label = label

    def set_text(self, text: str):
        self.label.setText(text)
        self.label.setVisible(bool(text))

    def remove(self):
        if self.label is None:
            return
        self.label.setParent(None)
        self.label.deleteLater()
        self.label = None


class MenuHandle:
    def __init__(self, menu, actions: list, on_empty=None):
        self.menu = menu
        self.actions = actions
        self._on_empty = on_empty

    def remove(self):
        if self.menu is None:
            self.actions = []
            return
        for action in self.actions:
            try:
                self.menu.removeAction(action)
            except RuntimeError:
                pass
        self.actions = []
        if self._on_empty is not None:
            try:
                self._on_empty()
            except RuntimeError:
                pass


class PluginDialog(DraggableDialog):
    """插件独立对话框（6.5 扩展点之一）。"""

    def __init__(self, title: str, spec: dict, parent=None):
        super().__init__(parent)
        self.setModal(False)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(520)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(16)
        head = QHBoxLayout()
        head.addWidget(title_label(title), 1)
        close = QPushButton("关闭")
        close.setObjectName("ghost")
        close.clicked.connect(self.close)
        head.addWidget(close)
        lay.addLayout(head)
        content, _, _ = render_spec(spec)
        lay.addWidget(content)
        outer.addWidget(card)
        self.adjustSize()


class DialogHandle:
    def __init__(self, title: str, spec: dict, parent=None):
        self._title = title
        self._spec = spec
        self._parent = parent
        self.dialog = None

    def open(self):
        if self.dialog is None:
            self.dialog = PluginDialog(self._title, self._spec, self._parent)
        self.dialog.show()
        self.dialog.raise_()
        return self.dialog

    def remove(self):
        if self.dialog is not None:
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None


# ---- 渲染 ------------------------------------------------------------
def _children(node: dict) -> list:
    children = node.get("children", [])
    if not isinstance(children, list):
        raise ValueError("children 必须是列表")
    return children


def _text(node: dict) -> str:
    return str(node.get("text", ""))


def _apply_common(widget: QWidget, node: dict):
    width = node.get("width")
    if isinstance(width, int) and width > 0:
        widget.setFixedWidth(width)
    if node.get("visible") is False:
        widget.setVisible(False)


def _register(node: dict, getters: dict, setters: dict, getter, setter):
    name = node.get("name")
    if name:
        getters[str(name)] = getter
        setters[str(name)] = setter


def _label(text: str, size: int, color: str, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(wrap)
    lbl.setStyleSheet(
        f"font-size: {size}px; color: {color}; border: none;"
        " background: transparent;"
    )
    return lbl


def _build(node, getters: dict, setters: dict) -> QWidget:
    if not isinstance(node, dict):
        raise ValueError("控件描述必须是对象")
    kind = node.get("type")
    if not isinstance(kind, str):
        raise ValueError("控件描述缺少 type")

    if kind == "column":
        widget = QWidget()
        lay = QVBoxLayout(widget)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(int(node.get("spacing", 10)))
        for child in _children(node):
            if isinstance(child, dict) and child.get("type") == "stretch":
                lay.addStretch(1)
                continue
            lay.addWidget(_build(child, getters, setters))
        _apply_common(widget, node)
        return widget

    if kind == "row":
        widget = QWidget()
        lay = QHBoxLayout(widget)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(int(node.get("spacing", 10)))
        stretch_types = {"line_edit", "text_edit", "combo_box", "spin_box"}
        for child in _children(node):
            if isinstance(child, dict) and child.get("type") == "stretch":
                lay.addStretch(1)
                continue
            built = _build(child, getters, setters)
            stretch = 1 if (
                isinstance(child, dict) and child.get("type") in stretch_types
            ) else 0
            lay.addWidget(built, stretch)
        _apply_common(widget, node)
        return widget

    if kind == "group":
        frame = QFrame()
        frame.setObjectName("pluginGroup")
        frame.setStyleSheet(
            f"QFrame#pluginGroup {{ background: {theme.HOVER};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 14)
        lay.setSpacing(10)
        if _text(node):
            lay.addWidget(_label(_text(node), theme.FONT_BODY, theme.TEXT_MAIN))
        for child in _children(node):
            lay.addWidget(_build(child, getters, setters))
        _apply_common(frame, node)
        return frame

    if kind in ("label", "note"):
        widget = _label(
            _text(node),
            theme.FONT_BODY if kind == "label" else theme.FONT_NOTE,
            theme.TEXT_MAIN if kind == "label" else theme.TEXT_DIM,
            bool(node.get("wrap", False)),
        )
        _register(node, getters, setters,
                  widget.text, lambda v, w=widget: w.setText(str(v)))
        _apply_common(widget, node)
        return widget

    if kind == "button":
        button = QPushButton(_text(node))
        button.setObjectName("primary" if node.get("style") == "primary" else "ghost")
        button.setCursor(Qt.PointingHandCursor)
        callback = node.get("on_click")
        if callable(callback):
            button.clicked.connect(lambda: callback())
        _register(node, getters, setters,
                  button.text, lambda v, w=button: w.setText(str(v)))
        _apply_common(button, node)
        return button

    if kind == "line_edit":
        edit = QLineEdit(str(node.get("value", "")))
        edit.setPlaceholderText(str(node.get("placeholder", "")))
        callback = node.get("on_change")
        if callable(callback):
            edit.textEdited.connect(lambda text: callback(text))
        _register(node, getters, setters,
                  edit.text, lambda v, w=edit: w.setText(str(v)))
        _apply_common(edit, node)
        return edit

    if kind == "text_edit":
        edit = QPlainTextEdit(str(node.get("value", "")))
        edit.setPlaceholderText(str(node.get("placeholder", "")))
        rows = int(node.get("rows", 4))
        edit.setFixedHeight(rows * 22 + 12)
        callback = node.get("on_change")
        if callable(callback):
            edit.textChanged.connect(
                lambda: callback(edit.toPlainText())
            )
        _register(node, getters, setters,
                  edit.toPlainText, lambda v, w=edit: w.setPlainText(str(v)))
        _apply_common(edit, node)
        return edit

    if kind == "spin_box":
        spin = QSpinBox()
        spin.setRange(int(node.get("min", 0)), int(node.get("max", 999999)))
        spin.setSingleStep(int(node.get("step", 1)))
        spin.setValue(int(node.get("value", 0)))
        callback = node.get("on_change")
        if callable(callback):
            spin.valueChanged.connect(lambda value: callback(value))
        _register(node, getters, setters,
                  spin.value, lambda v, w=spin: w.setValue(int(v)))
        _apply_common(spin, node)
        return spin

    if kind == "check_box":
        check = QCheckBox(_text(node))
        check.setChecked(bool(node.get("value", False)))
        callback = node.get("on_change")
        if callable(callback):
            check.toggled.connect(lambda checked: callback(checked))
        _register(node, getters, setters,
                  check.isChecked, lambda v, w=check: w.setChecked(bool(v)))
        _apply_common(check, node)
        return check

    if kind == "combo_box":
        combo = QComboBox()
        combo.addItems([str(i) for i in node.get("items", [])])
        value = node.get("value", 0)
        if isinstance(value, int):
            combo.setCurrentIndex(value)
        else:
            combo.setCurrentText(str(value))
        callback = node.get("on_change")
        if callable(callback):
            combo.currentTextChanged.connect(lambda text: callback(text))
        _register(node, getters, setters,
                  combo.currentText, lambda v, w=combo: w.setCurrentText(str(v)))
        _apply_common(combo, node)
        return combo

    if kind == "separator":
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.DIVIDER}; border: none;")
        return line

    if kind == "space":
        spacer = QWidget()
        spacer.setFixedHeight(int(node.get("height", 8)))
        spacer.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        return spacer

    if kind == "stretch":
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        return spacer

    raise ValueError(f"不支持的控件类型：{kind}")


def render_spec(spec: dict):
    """返回 (根控件, getters, setters)。"""
    if not isinstance(spec, dict):
        raise ValueError("面板描述必须是对象")
    getters: dict = {}
    setters: dict = {}
    widget = _build(spec, getters, setters)
    return widget, getters, setters
