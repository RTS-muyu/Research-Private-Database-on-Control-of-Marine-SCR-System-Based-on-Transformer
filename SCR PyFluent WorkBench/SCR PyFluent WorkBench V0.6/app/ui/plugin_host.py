# -*- coding: utf-8 -*-
"""插件界面扩展宿主（设计文档 6.5）。

主工作区面板 / 按钮 / 状态区 / 独立对话框由这里承载；
菜单项转交主窗口的菜单栏，左侧导航项不开放。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from app.ui import theme
from app.ui.plugin_widgets import (
    ButtonHandle, DialogHandle, MenuHandle, PanelHandle, StatusHandle,
    render_spec,
)


class PluginHost(QWidget):
    def __init__(self, window=None, parent=None):
        super().__init__(parent)
        self._window = window

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        self.button_row = QHBoxLayout()
        self.button_row.setSpacing(8)
        self.button_row.addStretch(1)
        root.addLayout(self.button_row)

        self.status_row = QHBoxLayout()
        self.status_row.setSpacing(16)
        self.status_row.addStretch(1)
        root.addLayout(self.status_row)

        self.panels_layout = QVBoxLayout()
        self.panels_layout.setSpacing(12)
        root.addLayout(self.panels_layout)
        root.addStretch(1)

    # ---- 6.5 扩展点 --------------------------------------------------
    def add_panel(self, title: str, spec: dict) -> PanelHandle:
        card = QFrame()
        card.setObjectName("pluginPanel")
        card.setStyleSheet(
            f"QFrame#pluginPanel {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 18)
        lay.setSpacing(12)

        head = QLabel(title)
        head.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none;"
            " background: transparent;"
        )
        lay.addWidget(head)

        content, getters, setters = render_spec(spec)
        lay.addWidget(content)
        self.panels_layout.addWidget(card)
        return PanelHandle(card, getters, setters)

    def add_button(self, text: str, on_click) -> ButtonHandle:
        if not callable(on_click):
            raise TypeError("add_button 需要可调用的 on_click")
        button = QPushButton(text)
        button.setObjectName("ghost")
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda: on_click())
        self.button_row.addWidget(button)
        return ButtonHandle(button)

    def add_status(self, text: str) -> StatusHandle:
        label = QLabel(text)
        label.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        label.setVisible(bool(text))
        self.status_row.addWidget(label)
        return StatusHandle(label)

    def add_menu(self, label: str, items: list) -> MenuHandle:
        if self._window is None or not hasattr(self._window, "add_plugin_menu"):
            return MenuHandle(None, [])
        return self._window.add_plugin_menu(label, items)

    def add_dialog(self, title: str, spec: dict) -> DialogHandle:
        return DialogHandle(title, spec, self._window or self)
