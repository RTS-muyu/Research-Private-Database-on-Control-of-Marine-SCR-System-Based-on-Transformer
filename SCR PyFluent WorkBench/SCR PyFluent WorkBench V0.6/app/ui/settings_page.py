# -*- coding: utf-8 -*-
"""设置页（设计文档 7.7）。

六组：通用 / 求解 / 环境 / 界面 / 日志 / 关于。
全部设置项即时写入 settings.json（7.7.9）。
"""
import importlib.metadata
import json
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from app import logs, scan, settings_store
from app.ui import theme
from app.ui.dialog_base import (
    DraggableDialog, form_row, hint_label, make_card, title_label,
)
from app.ui.locks import set_locked
from app.ui.plugin_widgets import ToggleSwitch
from app.version import APP_VERSION

ROOT = Path(__file__).resolve().parents[2]


def _note(text: str = "", color: str = theme.TEXT_DIM,
          wrap: bool = False) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(wrap)
    lbl.setStyleSheet(
        f"font-size: {theme.FONT_NOTE}px; color: {color};"
        " border: none; background: transparent;"
    )
    return lbl


class ConfirmDialog(DraggableDialog):
    def __init__(self, title: str, message: str, parent=None):
        super().__init__(parent)
        self.confirmed = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(460)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(title_label(title))
        lay.addWidget(hint_label(message, warn=True))
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("继续")
        ok.setObjectName("primary")
        ok.clicked.connect(self._confirm)
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        outer.addWidget(card)
        self.adjustSize()

    def _confirm(self):
        self.confirmed = True
        self.accept()


class ManifestDialog(DraggableDialog):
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


class SettingsPage(QWidget):
    def __init__(self, face_manager=None, parent=None):
        super().__init__(parent)
        self.face_manager = face_manager
        self._solving = False
        self._build_ui()
        self._load_values()

    # ---- 构建 --------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 20)
        root.setSpacing(12)
        title = QLabel("设置")
        title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        root.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget()
        self.groups = QVBoxLayout(host)
        self.groups.setContentsMargins(0, 0, 4, 0)
        self.groups.setSpacing(12)
        self._build_general()
        self._build_solver()
        self._build_environment()
        self._build_interface()
        self._build_logs()
        self._build_about()
        self.groups.addStretch(1)
        scroll.setWidget(host)
        root.addWidget(scroll, 1)

    def _group(self, title: str) -> QVBoxLayout:
        frame = QFrame()
        frame.setObjectName("settingsGroup")
        frame.setStyleSheet(
            f"QFrame#settingsGroup {{ background: {theme.CANVAS};"
            f" border: 1px solid {theme.DIVIDER};"
            f" border-radius: {theme.RADIUS_CARD}px; }}"
        )
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(18, 14, 18, 16)
        lay.setSpacing(10)
        head = QLabel(title)
        head.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        lay.addWidget(head)
        self.groups.addWidget(frame)
        return lay

    def _row(self, layout: QVBoxLayout, label: str, field: QWidget,
             hint: str = ""):
        layout.addLayout(form_row(label, field, 150))
        if hint:
            layout.addWidget(_note(hint))

    @staticmethod
    def _compact(widget: QWidget, height: int = 0) -> QWidget:
        """固定尺寸控件左对齐，避免被拉伸到整行。"""
        host = QWidget()
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(widget)
        row.addStretch(1)
        if height:
            host.setFixedHeight(height)
        return host

    def _build_general(self):
        lay = self._group("通用")
        self.close_combo = QComboBox()
        self.close_combo.addItems(["最小化到托盘", "直接关闭"])
        self.close_combo.currentIndexChanged.connect(
            lambda i: settings_store.set_value(
                "close_behavior", "tray" if i == 0 else "direct"
            )
        )
        self._row(lay, "关闭按钮行为", self.close_combo,
                  "默认最小化到托盘")

        workdir_host = QWidget()
        wrow = QHBoxLayout(workdir_host)
        wrow.setContentsMargins(0, 0, 0, 0)
        wrow.setSpacing(8)
        self.workdir_edit = QLineEdit()
        self.workdir_edit.setPlaceholderText("留空使用用户目录")
        self.workdir_edit.editingFinished.connect(
            lambda: settings_store.set_value(
                "default_workdir", self.workdir_edit.text().strip()
            )
        )
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self._pick_workdir)
        self.workdir_browse = browse
        wrow.addWidget(self.workdir_edit, 1)
        wrow.addWidget(browse)
        self._row(lay, "默认工作目录", workdir_host,
                  "启动时使用的默认工作目录，可每次覆盖")

        self.restore_switch = ToggleSwitch(True)
        self.restore_switch.toggled.connect(
            lambda on: settings_store.set_value("restore_last_project", on)
        )
        self._row(lay, "启动时恢复上次工程",
                  self._compact(self.restore_switch, 24),
                  "开启后启动进入主界面即加载上次的工程文件")

    def _build_solver(self):
        lay = self._group("求解")
        self.dim_combo = QComboBox()
        self.dim_combo.addItems(["3D", "2D"])
        self.dim_combo.currentIndexChanged.connect(
            lambda i: settings_store.set_value(
                "default_dimension", 3 if i == 0 else 2
            )
        )
        self._row(lay, "默认维度", self.dim_combo, "默认 3D")

        self.prec_combo = QComboBox()
        self.prec_combo.addItems(["双精度", "单精度"])
        self.prec_combo.currentIndexChanged.connect(
            lambda i: settings_store.set_value(
                "default_precision", "double" if i == 0 else "single"
            )
        )
        self._row(lay, "默认精度", self.prec_combo, "默认双精度")

        self.cores_spin = QSpinBox()
        self.cores_spin.setRange(1, max(1, os.cpu_count() or 1))
        self.cores_spin.valueChanged.connect(
            lambda value: settings_store.set_value(
                "default_processor_count", value
            )
        )
        self._row(lay, "默认核数", self.cores_spin,
                  f"上限为本机逻辑核数（{os.cpu_count() or 1}）")

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(1, 600)
        self.timeout_spin.setSuffix(" 秒")
        self.timeout_spin.valueChanged.connect(self._save_timeout)
        self._row(lay, "脚本单次调用超时", self.timeout_spin,
                  "默认 10 秒；超时会重启脚本进程并中断求解，范围 1~600 秒")

    def _build_environment(self):
        lay = self._group("环境")
        self.rebuild_btn = QPushButton("重建 runtime")
        self.rebuild_btn.setObjectName("ghost")
        self.rebuild_btn.setCursor(Qt.PointingHandCursor)
        self.rebuild_btn.clicked.connect(self._rebuild_runtime)
        self._row(lay, "重建 runtime", self._compact(self.rebuild_btn),
                  "删除并重建 venv、重装依赖；需二次确认，求解中禁止执行")

        self.manifest_btn = QPushButton("查看")
        self.manifest_btn.setObjectName("ghost")
        self.manifest_btn.setCursor(Qt.PointingHandCursor)
        self.manifest_btn.clicked.connect(self._show_manifest)
        self._row(lay, "env-manifest.json", self._compact(self.manifest_btn),
                  "只读展示清单内容，供排查版本问题")

        self.mirror_edit = QLineEdit()
        self.mirror_edit.setPlaceholderText("留空使用 pip 默认源")
        self.mirror_edit.editingFinished.connect(
            lambda: settings_store.set_value(
                "mirror_url", self.mirror_edit.text().strip()
            )
        )
        self._row(lay, "镜像源地址", self.mirror_edit,
                  "仅用于内置 Python 缺失时的联网兜底下载")

    def _build_interface(self):
        lay = self._group("界面")
        self.motion_switch = ToggleSwitch(False)
        self.motion_switch.toggled.connect(
            lambda on: settings_store.set_value("reduce_motion", on)
        )
        self._row(lay, "减弱动效", self._compact(self.motion_switch, 24),
                  "关闭扫描线、进度流动、光点游走等循环动效")

    def _build_logs(self):
        lay = self._group("日志")
        open_btn = QPushButton("打开日志目录")
        open_btn.setObjectName("ghost")
        open_btn.setCursor(Qt.PointingHandCursor)
        open_btn.clicked.connect(lambda: logs.open_log_folder())
        self._row(lay, "打开日志目录", self._compact(open_btn))

        self.retention_spin = QSpinBox()
        self.retention_spin.setRange(1, 999)
        self.retention_spin.valueChanged.connect(self._save_retention)
        self._row(lay, "日志保留数量", self.retention_spin,
                  "默认 20 个文件，超出按时间删除最旧")

    def _build_about(self):
        lay = self._group("关于")
        self.version_value = _note(f"V{APP_VERSION}", theme.TEXT_MAIN)
        self._row(lay, "软件版本", self.version_value)
        self.pyfluent_value = _note("", theme.TEXT_MAIN)
        self._row(lay, "PyFluent 版本", self.pyfluent_value)
        self.support_value = _note(
            "2024 R2 ~ 2026 R1", theme.TEXT_MAIN
        )
        self._row(lay, "Fluent 支持范围", self.support_value)

    # ---- 载入 / 保存 -------------------------------------------------
    def _load_values(self):
        settings = settings_store.load()
        widgets = [
            self.close_combo, self.restore_switch, self.dim_combo,
            self.prec_combo, self.cores_spin, self.timeout_spin,
            self.motion_switch, self.retention_spin,
        ]
        for widget in widgets:
            widget.blockSignals(True)
        self.close_combo.setCurrentIndex(
            0 if settings.get("close_behavior") == "tray" else 1
        )
        self.workdir_edit.setText(settings.get("default_workdir", ""))
        self.restore_switch.setChecked(
            bool(settings.get("restore_last_project", True)), animate=False
        )
        self.dim_combo.setCurrentIndex(
            0 if int(settings.get("default_dimension", 3) or 3) == 3 else 1
        )
        self.prec_combo.setCurrentIndex(
            0 if settings.get("default_precision") == "double" else 1
        )
        self.cores_spin.setValue(
            int(settings.get("default_processor_count", 1) or 1)
        )
        self.timeout_spin.setValue(
            int(settings.get("script_call_timeout", 10) or 10)
        )
        self.mirror_edit.setText(settings.get("mirror_url", ""))
        self.motion_switch.setChecked(
            bool(settings.get("reduce_motion", False)), animate=False
        )
        self.retention_spin.setValue(
            int(settings.get("log_retention", 20) or 20)
        )
        for widget in widgets:
            widget.blockSignals(False)
        self.pyfluent_value.setText(self._pyfluent_version())

    def _save_retention(self, value: int):
        settings_store.set_value("log_retention", value)
        logs.prune(value)

    def _save_timeout(self, value: int):
        settings_store.set_value("script_call_timeout", int(value))
        if self.face_manager is not None:
            self.face_manager.set_call_timeout(float(value))

    def _pick_workdir(self):
        path = QFileDialog.getExistingDirectory(
            self, "选择默认工作目录", self.workdir_edit.text() or str(Path.home())
        )
        if not path:
            return
        self.workdir_edit.setText(path)
        settings_store.set_value("default_workdir", path)

    # ---- 环境 --------------------------------------------------------
    def _manifest_path(self) -> Path | None:
        for path in (ROOT / "runtime" / "env-manifest.json",
                     ROOT / "env-manifest.json"):
            if path.is_file():
                return path
        return None

    def _manifest(self) -> dict:
        path = self._manifest_path()
        if path is None:
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _pyfluent_version(self) -> str:
        manifest = self._manifest()
        for key in ("ansys-fluent-core", "ansys_fluent_core",
                    "pyfluent", "pyfluent_version"):
            value = manifest.get(key)
            if value:
                return str(value)
        for group in ("dependencies", "packages", "deps"):
            values = manifest.get(group)
            if isinstance(values, dict):
                for key, value in values.items():
                    if "fluent" in str(key).lower() or "pyfluent" in str(key).lower():
                        return str(value)
        try:
            return importlib.metadata.version("ansys-fluent-core")
        except importlib.metadata.PackageNotFoundError:
            return scan.PYFLUENT_VERSION

    def _show_manifest(self):
        path = self._manifest_path()
        if path is None:
            self._notice(
                "未找到 env-manifest.json",
                "当前为开发态或环境尚未初始化；打包后该文件位于 runtime\\env-manifest.json",
            )
            return
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            self._notice("读取失败", str(exc))
            return
        try:
            text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
        except ValueError:
            pass
        ManifestDialog("env-manifest.json", str(path), text,
                       self.window()).exec()

    def _rebuild_runtime(self):
        if self._solving:
            return
        first = ConfirmDialog(
            "重建 runtime",
            "将删除并重建 runtime\\venv 并重装全部依赖，过程可能需要较长时间。是否继续？",
            self.window(),
        )
        if first.exec() != ConfirmDialog.Accepted or not first.confirmed:
            return
        second = ConfirmDialog(
            "再次确认",
            "重建期间软件将无法使用 Python 环境。请确认已保存工程并停止求解。",
            self.window(),
        )
        if second.exec() != ConfirmDialog.Accepted or not second.confirmed:
            return
        if not (ROOT / "runtime_bundle").is_dir():
            self._notice(
                "无法重建 runtime",
                "当前为开发态（无 runtime_bundle），重建 runtime 仅在打包版可用",
            )
            return
        from app import env_boot
        try:
            flag = env_boot.request_rebuild(ROOT)
        except OSError as exc:
            self._notice("无法安排重建", str(exc))
            return
        self._notice(
            "已安排重建 runtime",
            "runtime\\venv 正被当前进程使用，无法就地删除。\n"
            "已记录重建请求，请重启软件；boot.py 会在下次启动时执行 S4~S6。\n"
            f"请求文件：{flag}",
        )

    # ---- 求解锁定 ----------------------------------------------------
    def bind_manager(self, manager):
        self.set_solving(manager.is_solving() if manager else False)

    def set_solving(self, solving: bool):
        # 5.9 / 7.7.4：重建 runtime、默认工作目录求解中禁止修改
        self._solving = solving
        set_locked(self.rebuild_btn, solving)
        set_locked(self.workdir_edit, solving)
        set_locked(self.workdir_browse, solving)

    def _notice(self, title: str, message: str):
        from app.ui.solver_page import NoticeDialog

        NoticeDialog(title, message, self.window()).exec()
