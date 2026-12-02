# -*- coding: utf-8 -*-
"""第三方插件页（设计文档 7.6）。

顶部操作区 + 插件列表；四种状态：正常 / 加载失败 / 待重启生效 / 已移除。
点击列表项展开 manifest 详情与日志入口。
"""
import subprocess

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from app import logs
from app.plugins.registry import (
    STATE_FAILED, STATE_INSTALLING, STATE_PENDING, STATE_REMOVED,
)
from app.ui import theme
from app.ui.locks import set_locked
from app.ui.plugin_widgets import PluginIcon, ToggleSwitch


class ElidedLabel(QLabel):
    """单行截断：按当前宽度显示省略号，完整文本进 tooltip。"""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.set_full_text(text)

    def set_full_text(self, text: str):
        self._full = text
        self.setToolTip(text)
        self._apply()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply()

    def _apply(self):
        if self.width() <= 0:
            super().setText(self._full)
            return
        super().setText(
            self.fontMetrics().elidedText(self._full, Qt.ElideRight, self.width())
        )


def _note(text: str, color: str, wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(wrap)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_NOTE}px; color: {color};"
        " border: none; background: transparent;"
    )
    return lbl


class PluginItem(QFrame):
    """单个插件列表项；点击展开 / 收起详情。"""

    def __init__(self, record, registry, page):
        super().__init__()
        self.record = record
        self._registry = registry
        self._page = page
        self.setObjectName("pluginItem")
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame#pluginItem {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
            f"QFrame#pluginItem:hover {{ border-color: {theme.BRAND_HEX}; }}"
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 16, 0)
        top.setSpacing(14)

        bar = QWidget()
        bar.setFixedWidth(3)
        bar.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        bar.setStyleSheet(
            "background: " + (theme.SEV_FATAL if record.state == STATE_FAILED
                              else "transparent") + "; border: none;"
        )
        top.addWidget(bar)

        icon = PluginIcon(
            record.manifest.icon_path if record.manifest else None,
            record.display_name,
        )
        top.addWidget(icon)

        info = QVBoxLayout()
        info.setContentsMargins(0, 14, 0, 14)
        info.setSpacing(4)
        name_row = QHBoxLayout()
        name_row.setSpacing(8)
        name = QLabel(record.display_name)
        name.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        name_row.addWidget(name)
        version = _note(f"v{record.version}", theme.TEXT_DIM)
        name_row.addWidget(version)
        name_row.addStretch(1)
        info.addLayout(name_row)

        if record.description:
            desc = ElidedLabel(record.description)
            desc.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
                " border: none; background: transparent;"
            )
            info.addWidget(desc)

        if record.state == STATE_FAILED:
            reason = _note(f"加载失败：{record.error}", theme.SEV_FATAL, wrap=True)
            info.addWidget(reason)
        elif record.state == STATE_INSTALLING:
            info.addWidget(_note("正在安装组件，请勿关闭软件…", theme.TEXT_DIM))
            bar = QProgressBar()
            bar.setRange(0, 0)
            bar.setFixedHeight(3)
            bar.setTextVisible(False)
            bar.setStyleSheet(
                f"QProgressBar {{ background: {theme.DIVIDER};"
                " border: none; border-radius: 1px; }"
                f"QProgressBar::chunk {{ background: {theme.BRAND_HEX}; }}"
            )
            info.addWidget(bar)
        elif record.state == STATE_PENDING:
            info.addWidget(_note("重启后加载", theme.TEXT_DIM))
        elif record.state == STATE_REMOVED:
            info.addWidget(_note("重启后移除", theme.TEXT_DIM))
        top.addLayout(info, 1)

        side = QVBoxLayout()
        side.setSpacing(4)
        side.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.switch = ToggleSwitch(record.enabled)
        retryable = bool(record.manifest and record.manifest.wheels_source)
        self.switch.setEnabled(
            record.state not in (STATE_REMOVED, STATE_INSTALLING)
            and (record.state != STATE_FAILED or retryable)
        )
        self.switch.toggled.connect(self._on_toggle)
        side.addWidget(self.switch, 0, Qt.AlignRight)
        if record.state == STATE_FAILED:
            side.addWidget(_note(
                "可重新打开开关重试" if retryable else "不可启用",
                theme.SEV_FATAL,
            ))
        top.addLayout(side)
        outer.addLayout(top)

        self._outer = outer
        self.details = None

    def _build_details(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(18, 0, 18, 16)
        lay.setSpacing(6)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.DIVIDER}; border: none;")
        lay.addWidget(line)

        m = self.record.manifest
        rows = [
            ("名称", m.name if m else self.record.folder.name),
            ("版本", m.version if m else "—"),
            ("作者", (m.author or "—") if m else "—"),
            ("SDK 版本", m.sdk_version if m else "—"),
            ("依赖声明", ("、".join(m.requires) if m and m.requires else "无")),
            ("目录", str(self.record.folder)),
        ]
        for key, value in rows:
            row = QHBoxLayout()
            row.setSpacing(12)
            label = _note(key, theme.TEXT_DIM)
            label.setFixedWidth(72)
            row.addWidget(label)
            content = QLabel(value)
            content.setWordWrap(True)
            content.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_MAIN};"
                " border: none; background: transparent;"
            )
            row.addWidget(content, 1)
            lay.addLayout(row)

        log_row = QHBoxLayout()
        log_row.addStretch(1)
        log_btn = QPushButton("查看插件日志")
        log_btn.setObjectName("link")
        log_btn.setCursor(Qt.PointingHandCursor)
        log_btn.clicked.connect(
            lambda: logs.open_log_folder(logs.plugin_log_path())
        )
        log_row.addWidget(log_btn)
        lay.addLayout(log_row)
        return box

    def _on_toggle(self, checked: bool):
        self._registry.set_enabled(self.record, checked)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            # 详情首次展开时才构建，避免列表刷新时重建全部明细控件
            if self.details is None:
                self.details = self._build_details()
                self.details.setVisible(False)
                self._outer.addWidget(self.details)
            self.details.setVisible(not self.details.isVisible())
            self.updateGeometry()

    def set_solving(self, solving: bool):
        if self.record.state in (STATE_FAILED, STATE_REMOVED, STATE_INSTALLING):
            return
        set_locked(self.switch, solving)


class PluginPage(QWidget):
    """7.6 第三方插件页。"""

    def __init__(self, registry, parent=None):
        super().__init__(parent)
        self.registry = registry
        self._solving = False

        root = QVBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 24)
        root.setSpacing(16)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("第三方插件")
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_TITLE)
        font.setWeight(QFont.Medium)
        title.setFont(font)
        title.setStyleSheet(
            f"color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        head.addWidget(title)
        head.addStretch(1)
        self.refresh_btn = QPushButton("刷新列表")
        self.refresh_btn.setObjectName("ghost")
        self.refresh_btn.setCursor(Qt.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.registry.refresh)
        self.open_btn = QPushButton("打开插件目录")
        self.open_btn.setObjectName("ghost")
        self.open_btn.setCursor(Qt.PointingHandCursor)
        self.open_btn.clicked.connect(self.open_plugins_dir)
        head.addWidget(self.refresh_btn)
        head.addWidget(self.open_btn)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(10)
        self.scroll.setWidget(self.list_host)
        root.addWidget(self.scroll, 1)

        self.empty = self._build_empty()
        root.addWidget(self.empty, 1)

        registry.changed.connect(self.reload)
        self.reload()

    def _build_empty(self) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addStretch(1)
        title = QLabel("暂无第三方插件")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; color: {theme.TEXT_MAIN};"
            " border: none; background: transparent;"
        )
        lay.addWidget(title)
        btn = QPushButton("打开插件目录")
        btn.setObjectName("primary")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(self.open_plugins_dir)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)
        hint = QLabel("将插件文件夹放入该目录后，点击刷新")
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        lay.addWidget(hint)
        lay.addStretch(1)
        return box

    # ---- 列表 --------------------------------------------------------
    def reload(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # 先摘出界面再延迟销毁，避免旧控件在下一帧继续绘制
                widget.setParent(None)
                widget.deleteLater()

        records = self.registry.records
        self.empty.setVisible(not records)
        self.scroll.setVisible(bool(records))
        for record in records:
            widget = PluginItem(record, self.registry, self)
            widget.set_solving(self._solving)
            self.list_layout.addWidget(widget)
        self.list_layout.addStretch(1)

    def set_solving(self, solving: bool):
        """5.9：求解中锁定启用开关与刷新列表。"""
        self._solving = solving
        set_locked(self.refresh_btn, solving)
        for i in range(self.list_layout.count()):
            widget = self.list_layout.itemAt(i).widget()
            if isinstance(widget, PluginItem):
                widget.set_solving(solving)

    def open_plugins_dir(self):
        path = self.registry.root
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass
        subprocess.run(["explorer", str(path)], check=False)
