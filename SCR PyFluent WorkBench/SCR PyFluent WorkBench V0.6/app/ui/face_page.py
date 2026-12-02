# -*- coding: utf-8 -*-
"""面活动配置页（设计文档 7.3 / 5.9 / 5.12 / 5.13）。

每个面配置是一张整宽卡片：面 ID / 类型、参数写入与数据获取两行脚本、
右下角一个总开关。不再单独弹出右侧详情框。
"""
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from app import face_io, face_scripts, fluent_session
from app.face_config import CONTRACT_LABELS, FaceConfig, FaceStore
from app.session_manager import SessionState
from app.ui import theme
from app.ui.dialog_base import (
    DraggableDialog, form_row, hint_label, make_card, title_label,
)
from app.ui.locks import LOCK_HINT, set_locked
from app.ui.plugin_widgets import ToggleSwitch
from app.ui.solver_page import NoticeDialog

SCRIPT_FILTER = "Python 脚本 (*.py)"


def _contract_text(keys: list) -> str:
    return "、".join(CONTRACT_LABELS.get(k, k) for k in keys)


def _note(text: str = "", color: str = theme.TEXT_DIM) -> QLabel:
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_NOTE}px; color: {color};"
        " border: none; background: transparent;"
    )
    return lbl


class _ElidedLabel(QLabel):
    """单行省略文本，完整内容进 tooltip。"""

    def __init__(self, color: str = theme.TEXT_DIM, parent=None):
        super().__init__(parent)
        self._full = ""
        self._color = color
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.setStyleSheet(self._style())

    def _style(self) -> str:
        return (
            f"font-size: {theme.FONT_NOTE}px; color: {self._color};"
            " border: none; background: transparent;"
        )

    def set_color(self, color: str):
        self._color = color
        self.setStyleSheet(self._style())

    def set_full_text(self, text: str):
        self._full = text or ""
        self.setToolTip(self._full)
        self._apply()

    def full_text(self) -> str:
        return self._full

    def minimumSizeHint(self):
        # 允许压缩到 0 宽，避免长契约文本把卡片撑出横向滚动条
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply()

    def _apply(self):
        super().setText(
            self.fontMetrics().elidedText(
                self._full, Qt.ElideRight, max(40, self.width())
            )
        )


class _ScriptFileLabel(_ElidedLabel):
    """脚本文件名：有脚本时显示文件名，点击只读查看（5.9）。"""

    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(theme.TEXT_DIM, parent)
        self._path = ""

    def set_path(self, path: str):
        self._path = path or ""
        self.set_color(
            theme.BRAND_DEEP_HEX if self._path else theme.TEXT_DIM
        )
        self.set_full_text(
            Path(self._path).name if self._path else "未选择脚本"
        )
        self.setToolTip(self._path or "尚未选择脚本")
        self.setCursor(
            Qt.PointingHandCursor if self._path else Qt.ArrowCursor
        )

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._path:
            self.clicked.emit()


class _ScriptRow(QWidget):
    """参数写入 / 数据获取：选择脚本 + 当前文件名 + 契约说明。"""

    def __init__(self, name: str, contract: str, on_pick, on_template,
                 on_reset, on_view, parent=None):
        super().__init__(parent)
        self._path = ""
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        self.pick_btn = QPushButton("选择脚本")
        self.pick_btn.setObjectName("ghost")
        self.pick_btn.setFixedWidth(96)
        self.pick_btn.setCursor(Qt.PointingHandCursor)
        self.pick_btn.clicked.connect(on_pick)

        self.file_label = _ScriptFileLabel()
        self.file_label.setFixedWidth(150)
        self.file_label.clicked.connect(on_view)

        self.name_label = QLabel(name)
        self.name_label.setFixedWidth(64)
        self.name_label.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN};"
            " border: none; background: transparent;"
        )

        self.contract_label = _ElidedLabel(theme.TEXT_DIM)
        self.set_contract(contract)

        self.tpl_btn = QPushButton("模板")
        self.tpl_btn.setObjectName("link")
        self.tpl_btn.setCursor(Qt.PointingHandCursor)
        self.tpl_btn.clicked.connect(on_template)

        self.reset_btn = QPushButton("重置")
        self.reset_btn.setObjectName("link")
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(on_reset)

        lay.addWidget(self.pick_btn)
        lay.addWidget(self.file_label)
        lay.addWidget(self.name_label)
        lay.addWidget(self.contract_label, 1)
        lay.addWidget(self.tpl_btn)
        lay.addWidget(self.reset_btn)

    def set_contract(self, text: str):
        self.contract_label.set_full_text(text)

    def set_path(self, path: str):
        self._path = path or ""
        self.file_label.set_path(path)
        self.pick_btn.setToolTip(
            ("更换脚本\n" + path) if path else "选择 Python 脚本"
        )
        self.reset_btn.setEnabled(bool(self._path))

    def set_locked(self, locked: bool, solving: bool = False):
        hint = LOCK_HINT if solving else ""
        set_locked(self.pick_btn, locked, hint)
        set_locked(self.tpl_btn, locked, hint)
        set_locked(self.reset_btn, locked or not self._path, hint)


class FaceIdDialog(DraggableDialog):
    """7.3.1 / 7.3.2：面 ID 输入，确认时向 Fluent 校验。"""

    def __init__(self, title: str, initial: str = "", validator=None,
                 parent=None):
        super().__init__(parent)
        self._validator = validator
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(title_label(title))
        hint = _note(
            "面 ID 指 Fluent 边界面的整数 zone ID（如 5）；"
            "按整数保存，面重命名后仍能对上。也可输入面名称。"
        )
        hint.setWordWrap(True)
        lay.addWidget(hint)
        self.edit = QLineEdit(initial)
        self.edit.setPlaceholderText("如 5")
        lay.addLayout(form_row("面 ID", self.edit, 60))
        self.error = hint_label("", warn=True)
        self.error.setVisible(False)
        lay.addWidget(self.error)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("确认")
        ok.setObjectName("primary")
        ok.clicked.connect(self._confirm)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        outer.addWidget(card)
        self.edit.returnPressed.connect(self._confirm)
        self.adjustSize()

    def set_error(self, text: str):
        self.error.setText(text)
        self.error.setVisible(True)

    def face_id(self) -> str:
        return self.edit.text().strip()

    def _confirm(self):
        face_id = self.face_id()
        if not face_id:
            self.set_error("请输入面 ID")
            return
        if self._validator is not None:
            try:
                error = self._validator(face_id)
            except Exception as exc:  # noqa: BLE001
                error = f"校验失败：{exc}"
            if error:
                self.set_error(error)
                return
        self.accept()


class ScriptModifiedDialog(DraggableDialog):
    """7.3.10：脚本变更提示，由用户确认后重启脚本进程。"""

    def __init__(self, names: list, parent=None):
        super().__init__(parent)
        self.restart = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(title_label("脚本已修改"))
        text = "脚本已修改，需重启脚本进程。"
        if names:
            text += "\n" + "、".join(names)
        lay.addWidget(hint_label(text, warn=True))
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("重启脚本进程")
        ok.setObjectName("primary")
        ok.clicked.connect(self._confirm)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        outer.addWidget(card)
        self.adjustSize()

    def _confirm(self):
        self.restart = True
        self.accept()


class ScriptViewDialog(DraggableDialog):
    """5.9：求解中允许只读查看脚本内容。"""

    def __init__(self, title: str, path: str, text: str, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(700)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        lay.addWidget(title_label(title))
        lay.addWidget(_note(path))
        viewer = QPlainTextEdit()
        viewer.setReadOnly(True)
        viewer.setPlainText(text)
        viewer.setFont(QFont(theme.MONO_FAMILIES[0], 10))
        viewer.setFixedHeight(380)
        viewer.setStyleSheet(
            f"font-size: {theme.FONT_MONO}px; color: {theme.TEXT_MAIN};"
            f" background: {theme.HOVER}; border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CONTROL}px; padding: 8px;"
        )
        lay.addWidget(viewer)
        row = QHBoxLayout()
        row.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("ghost")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)
        outer.addWidget(card)
        self.adjustSize()


class FaceCard(QFrame):
    """单个面配置卡片：两行脚本 + 右下角总开关。"""

    def __init__(self, config: FaceConfig, page, parent=None):
        super().__init__(parent)
        self.config = config
        self.page = page
        self._locked = False
        self._solving = False
        self.setObjectName("faceCard")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setStyleSheet(
            f"QFrame#faceCard {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.name = QLabel(config.face_id)
        self.name.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        self.badge = QLabel(config.type_label)
        self.badge.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.BRAND_DEEP_HEX};"
            f" background: {theme.SELECTED_BG}; border: none;"
            f" border-radius: 6px; padding: 2px 8px;"
        )
        self.id_label = QLabel("")
        self.id_label.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            f" background: {theme.HOVER}; border: none;"
            f" border-radius: 6px; padding: 2px 8px;"
        )
        head.addWidget(self.name)
        head.addWidget(self.id_label)
        head.addWidget(self.badge)
        head.addStretch(1)
        self.rename_btn = QPushButton("修改面 ID")
        self.rename_btn.setObjectName("link")
        self.rename_btn.setCursor(Qt.PointingHandCursor)
        self.rename_btn.clicked.connect(
            lambda: self.page.rename_face(self.config)
        )
        self.delete_btn = QPushButton("删除")
        self.delete_btn.setCursor(Qt.PointingHandCursor)
        self.delete_btn.setStyleSheet(
            f"QPushButton {{ color: {theme.SEV_FATAL}; border: none;"
            f" background: transparent; padding: 4px 0;"
            f" font-size: {theme.FONT_NOTE}px; }}"
            f"QPushButton:hover {{ color: {theme.SEV_FATAL}; }}"
            f"QPushButton:disabled {{ color: {theme.DIVIDER}; }}"
        )
        self.delete_btn.clicked.connect(
            lambda: self.page.delete_face(self.config)
        )
        head.addWidget(self.rename_btn)
        head.addWidget(self.delete_btn)
        root.addLayout(head)

        keys = page.contract_for(config)
        self.write_row = _ScriptRow(
            "参数写入", "返回值契约：" + _contract_text(keys),
            lambda: self.page.pick_script(self.config, "write"),
            lambda: self.page.copy_template(self.config, "write"),
            lambda: self.page.reset_script(self.config, "write"),
            lambda: self.page.view_script(self.config, "write"),
        )
        signature = "def read_face_values(" + ", ".join(keys) + ")"
        self.read_row = _ScriptRow(
            "数据获取", "函数参数契约：" + signature,
            lambda: self.page.pick_script(self.config, "read"),
            lambda: self.page.copy_template(self.config, "read"),
            lambda: self.page.reset_script(self.config, "read"),
            lambda: self.page.view_script(self.config, "read"),
        )
        root.addWidget(self.write_row)
        root.addWidget(self.read_row)

        self.modified_row = QWidget()
        mrow = QHBoxLayout(self.modified_row)
        mrow.setContentsMargins(0, 0, 0, 0)
        mrow.setSpacing(8)
        mrow.addWidget(hint_label("脚本已修改，需重启脚本进程", warn=True))
        self.restart_btn = QPushButton("重启脚本进程")
        self.restart_btn.setObjectName("link")
        self.restart_btn.setCursor(Qt.PointingHandCursor)
        self.restart_btn.clicked.connect(self.page.restart_scripts)
        mrow.addWidget(self.restart_btn)
        mrow.addStretch(1)
        self.modified_row.setVisible(False)
        root.addWidget(self.modified_row)

        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addStretch(1)
        foot.addWidget(_note("开关"))
        self.switch = ToggleSwitch(config.enabled())
        self.switch.toggled.connect(
            lambda on: self.page.toggle_face(self.config, on)
        )
        foot.addWidget(self.switch)
        root.addLayout(foot)

        self.refresh(config)

    def refresh(self, config: FaceConfig):
        self.config = config
        self.name.setText(config.face_id)
        self.badge.setText(config.type_label)
        self.id_label.setText(f"ID {config.zone_id}" if config.zone_id else "")
        self.id_label.setVisible(bool(config.zone_id))
        keys = self.page.contract_for(config)
        self.write_row.set_contract("返回值契约：" + _contract_text(keys))
        self.read_row.set_contract(
            "函数参数契约：def read_face_values(" + ", ".join(keys) + ")"
        )
        self.write_row.set_path(config.write_script)
        self.read_row.set_path(config.read_script)
        self.switch.setChecked(config.enabled(), animate=False)
        self.set_modified(self.page._is_modified(config))
        self.set_locked(self._locked, self._solving)

    def set_locked(self, locked: bool, solving: bool = False):
        self._locked = locked
        self._solving = solving
        hint = LOCK_HINT if solving else ""
        set_locked(self.rename_btn, locked, hint)
        set_locked(self.delete_btn, locked, hint)
        self.write_row.set_locked(locked, solving)
        self.read_row.set_locked(locked, solving)
        set_locked(self.switch, locked, hint)

    def set_modified(self, modified: bool):
        self.modified_row.setVisible(modified)


class FacePage(QWidget):
    """7.3 面活动配置页。"""

    def __init__(self, store: FaceStore | None = None, parent=None):
        super().__init__(parent)
        self.store = store or FaceStore(self)
        self.manager = None
        self.face_manager = None
        self._solving = False
        self._cards = []
        self._prompted = {}
        self._modified_prompt_open = False
        self._contract_cache = {}
        self._needs_refresh = True
        self._last_sync = 0.0
        self._build_ui()
        self.store.changed.connect(self._rebuild)
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self._check_modified)
        self._timer.start()
        self._rebuild()
        self._refresh_availability()

    # ---- 构建 --------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("面活动配置")
        title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        head.addWidget(title)
        head.addStretch(1)
        self.add_btn = QPushButton("+")
        self.add_btn.setObjectName("ghost")
        self.add_btn.setFixedSize(34, 32)
        self.add_btn.setCursor(Qt.PointingHandCursor)
        self.add_btn.setStyleSheet(
            f"QPushButton {{ font-size: 18px; color: {theme.TEXT_MAIN};"
            f" border: 1px solid {theme.DIVIDER}; padding: 0;"
            f" border-radius: {theme.RADIUS_CONTROL}px;"
            f" background: {theme.CANVAS}; }}"
            f"QPushButton:hover {{ background: {theme.HOVER}; }}"
            f"QPushButton:disabled {{ color: {theme.DIVIDER};"
            f" background: {theme.CANVAS}; }}"
        )
        self.add_btn.clicked.connect(self.add_face)
        head.addWidget(self.add_btn)
        root.addLayout(head)

        self.list_scroll = QScrollArea()
        self.list_scroll.setWidgetResizable(True)
        self.list_scroll.setFrameShape(QFrame.NoFrame)
        self.cards_host = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_host)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(12)
        self.list_scroll.setWidget(self.cards_host)
        root.addWidget(self.list_scroll, 1)

        self.empty = QWidget()
        elay = QVBoxLayout(self.empty)
        elay.setContentsMargins(0, 0, 0, 0)
        elay.setSpacing(12)
        elay.addStretch(1)
        empty_title = QLabel("尚未配置任何面")
        empty_title.setAlignment(Qt.AlignCenter)
        empty_title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; color: {theme.TEXT_MAIN};"
            " border: none; background: transparent;"
        )
        elay.addWidget(empty_title)
        self.guide_btn = QPushButton("+")
        self.guide_btn.setObjectName("primary")
        self.guide_btn.setFixedSize(48, 40)
        self.guide_btn.setStyleSheet(
            f"QPushButton {{ font-size: 18px; padding: 0; }}"
        )
        self.guide_btn.setCursor(Qt.PointingHandCursor)
        self.guide_btn.clicked.connect(self.add_face)
        grow = QHBoxLayout()
        grow.addStretch(1)
        grow.addWidget(self.guide_btn)
        grow.addStretch(1)
        elay.addLayout(grow)
        self.empty_hint = QLabel("")
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        elay.addWidget(self.empty_hint)
        elay.addStretch(1)
        root.addWidget(self.empty, 1)

    # ---- 绑定 --------------------------------------------------------
    def bind_manager(self, manager, face_manager=None):
        if self.manager is not manager:
            manager.state_changed.connect(lambda _: self._on_state_changed())
        self.manager = manager
        self.face_manager = face_manager
        self._on_state_changed()

    def _on_state_changed(self):
        self._contract_cache.clear()
        self._needs_refresh = True
        self._refresh_availability()
        self._sync_names()
        self._refresh_cards()
        self._check_modified()
        self._needs_refresh = False
        self._last_sync = time.monotonic()

    def contract_for(self, config: FaceConfig) -> list:
        """该面的实际契约：算例未启用物种时去掉 species（7.3.3）。"""
        cache_key = (
            config.key, config.face_id, config.type_key, config.zone_id,
        )
        cached = self._contract_cache.get(cache_key)
        if cached is not None:
            return list(cached)
        keys = list(config.contract)
        if ("species" in keys and self._case_loaded()
                and self.manager is not None
                and self.manager.session is not None):
            try:
                keys = face_io.face_contract(
                    self.manager.session, config.face_id,
                    config.type_key, config.zone_id,
                )
            except Exception:  # noqa: BLE001
                keys = list(config.contract)
        self._contract_cache[cache_key] = list(keys)
        return keys

    def set_solving(self, solving: bool):
        # 5.9：求解中锁定新增 / 删除 / 修改 / 脚本更换 / 启用开关
        self._solving = solving
        self._refresh_availability()

    # ---- 可用性 ------------------------------------------------------
    def _case_loaded(self) -> bool:
        if self.manager is None or self.manager.state != SessionState.ACTIVE:
            return False
        loaded = self.manager.info.get("case_loaded")
        if loaded is None and self.manager.session is not None:
            try:
                loaded = fluent_session.has_case(self.manager.session)
            except Exception:  # noqa: BLE001
                loaded = False
        return bool(loaded)

    def _refresh_availability(self):
        enabled = self._case_loaded() and not self._solving
        hint = LOCK_HINT if self._solving else ""
        set_locked(self.add_btn, not enabled, hint)
        set_locked(self.guide_btn, not enabled, hint)
        if self.manager is None or self.manager.state != SessionState.ACTIVE:
            self.empty_hint.setText("连接 Fluent 后才能配置面")
        elif not self._case_loaded():
            self.empty_hint.setText("加载算例后才能配置面")
        else:
            self.empty_hint.setText("")
        locked = self._solving or not self._case_loaded()
        for card in self._cards:
            card.set_locked(locked, self._solving)

    # ---- 卡片 --------------------------------------------------------
    def _rebuild(self):
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._cards = []
        for config in self.store.items():
            card = FaceCard(config, self)
            self._cards.append(card)
            self.cards_layout.addWidget(card)
        self.cards_layout.addStretch(1)

        has_items = bool(self._cards)
        self.list_scroll.setVisible(has_items)
        self.empty.setVisible(not has_items)
        self._refresh_availability()

    def _refresh_cards(self):
        for card in self._cards:
            fresh = self.store.get(card.config.key)
            if fresh is not None:
                card.refresh(fresh)

    # ---- 新建 / 修改 / 删除 ------------------------------------------
    def _face_zones(self) -> dict:
        if self.manager is None or self.manager.session is None:
            raise RuntimeError("尚未连接 Fluent")
        try:
            return face_io.face_zones(self.manager.session)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"读取 Fluent 边界列表失败：{exc}") from exc

    def _resolve_face(self, text: str):
        """把用户输入（整数 zone ID 或面名称）解析成 (zone_id, 名称, 类型)。"""
        text = (text or "").strip()
        if not text:
            raise ValueError("请输入面 ID")
        zones = self._face_zones()
        try:
            zone_id = int(text)
        except ValueError:
            zone_id = None
        if zone_id is not None:
            info = zones.get(zone_id)
            if info is None:
                raise ValueError(f"Fluent 中不存在边界面 zone ID {zone_id}")
            return zone_id, info["name"], info["type_key"]
        for zone_id, info in zones.items():
            if info["name"] == text:
                return zone_id, info["name"], info["type_key"]
        raise ValueError(f"Fluent 中不存在边界面 {text}")

    def add_face(self):
        if not self._case_loaded() or self._solving:
            return
        cache = {}

        def validator(text: str):
            try:
                zone_id, name, type_key = self._resolve_face(text)
            except (ValueError, RuntimeError) as exc:
                return str(exc)
            if self.store.get(zone_id) is not None:
                return f"zone ID {zone_id} 已有配置"
            cache["face"] = (zone_id, name, type_key)
            return None

        dlg = FaceIdDialog("新建面配置", "", validator, self)
        if dlg.exec() != FaceIdDialog.Accepted:
            return
        try:
            face = cache.get("face") or self._resolve_face(dlg.face_id())
        except (ValueError, RuntimeError) as exc:
            self._notice("无法新建面配置", str(exc))
            return
        zone_id, name, type_key = face
        self.store.add(
            FaceConfig(face_id=name, type_key=type_key, zone_id=zone_id)
        )

    def rename_face(self, config: FaceConfig):
        if not self._case_loaded() or self._solving:
            return
        cache = {}

        def validator(text: str):
            try:
                zone_id, name, type_key = self._resolve_face(text)
            except (ValueError, RuntimeError) as exc:
                return str(exc)
            if zone_id == config.zone_id:
                return "面 ID 未变化"
            if self.store.get(zone_id) is not None:
                return f"zone ID {zone_id} 已有配置"
            cache["face"] = (zone_id, name, type_key)
            return None

        dlg = FaceIdDialog(
            "修改面 ID", str(config.zone_id or config.face_id), validator, self
        )
        if dlg.exec() != FaceIdDialog.Accepted:
            return
        try:
            face = cache.get("face") or self._resolve_face(dlg.face_id())
        except (ValueError, RuntimeError) as exc:
            self._notice("无法修改面 ID", str(exc))
            return
        zone_id, name, type_key = face
        updated = FaceConfig(
            face_id=name,
            type_key=type_key,
            zone_id=zone_id,
            write_script=config.write_script,
            read_script=config.read_script,
            write_enabled=config.write_enabled,
            read_enabled=config.read_enabled,
        )
        self.store.update(updated, old_key=config.key)

    def delete_face(self, config: FaceConfig):
        if self._solving:
            return
        if self.face_manager is not None:
            self.face_manager.forget(config.key)
        self.store.remove(config.key)

    def _sync_names(self):
        """按 zone ID 同步当前面名称；旧配置（无 zone_id）按名称回填。"""
        items = self.store.items()
        if not items or not self._case_loaded() or self.manager.session is None:
            return
        try:
            zones = face_io.face_zones(self.manager.session)
        except Exception:  # noqa: BLE001
            return
        changed = False
        for config in items:
            info = zones.get(config.zone_id) if config.zone_id else None
            if info is None and not config.zone_id:
                for zone_id, candidate in zones.items():
                    if candidate["name"] == config.face_id:
                        info = candidate
                        config.zone_id = zone_id
                        changed = True
                        break
            if info is None:
                continue
            if config.face_id != info["name"]:
                config.face_id = info["name"]
                changed = True
            if config.type_key != info["type_key"]:
                config.type_key = info["type_key"]
                changed = True
        if changed:
            self._rebuild()

    # ---- 脚本 --------------------------------------------------------
    def pick_script(self, config: FaceConfig, kind: str):
        if self._solving or not self._case_loaded():
            return
        current = getattr(config, f"{kind}_script", "")
        start = str(Path(current).parent) if current else str(
            face_scripts.TEMPLATE_DIR
        )
        path, _ = QFileDialog.getOpenFileName(
            self, "选择脚本", start, SCRIPT_FILTER
        )
        if not path:
            return
        try:
            face_scripts.validate_script(path)
        except face_scripts.ScriptError as exc:
            self._notice("脚本不可用", str(exc))
            return
        active = config.enabled()
        setattr(config, f"{kind}_script", path)
        if active:
            setattr(config, f"{kind}_enabled", True)
        self.store.update(config)
        self._acknowledge(config)

    def copy_template(self, config: FaceConfig, kind: str):
        if self._solving or not self._case_loaded():
            return
        source = (
            face_scripts.WRITE_TEMPLATE if kind == "write"
            else face_scripts.READ_TEMPLATE
        )
        path, _ = QFileDialog.getSaveFileName(
            self, "复制脚本模板",
            str(Path.home() / source.name), SCRIPT_FILTER,
        )
        if not path:
            return
        try:
            face_scripts.copy_template(kind, path)
            face_scripts.validate_script(path)
        except (OSError, face_scripts.ScriptError) as exc:
            self._notice("复制模板失败", str(exc))
            return
        active = config.enabled()
        setattr(config, f"{kind}_script", path)
        if active:
            setattr(config, f"{kind}_enabled", True)
        self.store.update(config)
        self._acknowledge(config)

    def reset_script(self, config: FaceConfig, kind: str):
        """清除脚本绑定并停用该行；两行都为空时总开关随之关闭。"""
        if self._solving or not self._case_loaded():
            return
        setattr(config, f"{kind}_script", "")
        setattr(config, f"{kind}_enabled", False)
        self.store.update(config)
        self._acknowledge(config)

    def _acknowledge(self, config: FaceConfig):
        """换脚本 / 清空脚本后刷新快照，避免误提示重启进程（7.3.10）。"""
        if self.face_manager is None:
            return
        acknowledge = getattr(self.face_manager, "acknowledge", None)
        if acknowledge is not None:
            acknowledge(config)

    def view_script(self, config: FaceConfig, kind: str):
        """5.9：只读查看脚本内容（求解中也允许）。"""
        path = getattr(config, f"{kind}_script", "")
        if not path:
            self._notice("无法查看", "尚未选择脚本")
            return
        try:
            text = Path(path).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            self._notice("无法查看", str(exc))
            return
        title = "参数写入脚本" if kind == "write" else "数据获取脚本"
        ScriptViewDialog(title, path, text, self.window()).exec()

    def toggle_face(self, config: FaceConfig, enabled: bool):
        """每个面一个总开关：同时启用/停用已绑定脚本的两行。"""
        if self._solving or not self._case_loaded():
            self._refresh_cards()
            return
        if enabled:
            bound = [
                (kind, getattr(config, f"{kind}_script"))
                for kind in ("write", "read")
                if getattr(config, f"{kind}_script")
            ]
            if not bound:
                self._refresh_cards()
                self._notice("无法启用", "请先为该面选择 Python 脚本")
                return
            for _kind, path in bound:
                try:
                    face_scripts.validate_script(path)
                except face_scripts.ScriptError as exc:
                    self._refresh_cards()
                    self._notice("脚本不可用", str(exc))
                    return
            if self.face_manager is not None:
                try:
                    self.face_manager.ensure_started()
                except Exception as exc:  # noqa: BLE001
                    self._refresh_cards()
                    self._notice("脚本进程启动失败", str(exc))
                    return
            config.write_enabled = bool(config.write_script)
            config.read_enabled = bool(config.read_script)
        else:
            config.write_enabled = False
            config.read_enabled = False
        self.store.update(config)

    # ---- 脚本变更 ----------------------------------------------------
    def _modified(self) -> list:
        if self.face_manager is None:
            return []
        try:
            return self.face_manager.modified_scripts()
        except Exception:  # noqa: BLE001
            return []

    def _is_modified(self, config: FaceConfig) -> bool:
        return config in self._modified()

    def prompt_modified_scripts(self):
        """7.3.10：供求解器页在脚本变更中断求解后弹出重启提示。"""
        self._check_modified()

    def _check_modified(self):
        if self._solving or self._modified_prompt_open:
            return
        modified = self._modified()
        fresh = [
            cfg for cfg in modified
            if self._prompted.get(str(cfg.key)) != self._script_stamp(cfg)
        ]
        if not fresh:
            return
        self._modified_prompt_open = True
        try:
            dlg = ScriptModifiedDialog(
                [Path(p).name for cfg in fresh
                 for p in (cfg.write_script, cfg.read_script) if p],
                self.window(),
            )
            dlg.exec()
            if dlg.restart:
                self.restart_scripts()
            else:
                for cfg in fresh:
                    self._prompted[str(cfg.key)] = self._script_stamp(cfg)
        finally:
            self._modified_prompt_open = False

    def _script_stamp(self, config: FaceConfig):
        stamps = []
        for path in (config.write_script, config.read_script):
            try:
                stamps.append(Path(path).stat().st_mtime if path else 0)
            except OSError:
                stamps.append(0)
        return tuple(stamps)

    def restart_scripts(self):
        if self.face_manager is None or self._solving:
            return
        try:
            self.face_manager.restart_worker()
        except Exception as exc:  # noqa: BLE001
            self._notice("重启脚本进程失败", str(exc))
            return
        self._prompted.clear()
        self._rebuild()

    def showEvent(self, event):
        super().showEvent(event)
        # 7.3.2：每次切页都同步面名称/契约会产生多次 Fluent RPC，造成卡顿；
        # 会话状态变化时强制刷新，其余情况 10 秒内只刷新一次。
        now = time.monotonic()
        if not self._needs_refresh and now - self._last_sync < 10.0:
            return
        self._needs_refresh = False
        self._last_sync = now
        self._refresh_availability()
        self._sync_names()
        self._refresh_cards()
        self._check_modified()

    def _notice(self, title: str, message: str):
        NoticeDialog(title, message, self).exec()
