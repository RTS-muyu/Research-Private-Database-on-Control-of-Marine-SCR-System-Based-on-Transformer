# -*- coding: utf-8 -*-
"""求解配置界面（设计文档 4.3 / 5.7.4）。

- 圆角方框 + 轻微阴影，居中叠在主界面之上，不加全屏遮罩（5.7.4）
- 仿 Fluent 启动器，但只保留 PyFluent 能真正生效的项（4.3.2）
- 默认 3D + 双精度 + 1 核；核数超上限实时标红并禁止确定（4.3.4）
- 2D 时 GPU 整组置灰（4.3.3）
- 接管已有工程时维度 / 精度 / 核数只读，读不到显示「未知」；
  工作目录与 FLU 文件夹可手动指定（4.3.6）
- 取消 / 关闭 → 返回版本选择弹框（4.3.2）
"""
import os
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from app import project_file, settings_store
from app.ui import theme
from app.ui.dialog_base import (
    DraggableDialog,
    form_row,
    hint_label,
    make_card,
    section_label,
    title_label,
)
from app.ui.error_card import ErrorCard
from app.ui.keepalive import keep_alive

DIMENSIONS = [("3D", 3), ("2D", 2)]
PRECISIONS = [("双精度", "double"), ("单精度", "single")]

UNKNOWN = "未知"


def _has_non_ascii(text: str) -> bool:
    return any(ord(ch) > 127 for ch in text)


class SolveConfigDialog(DraggableDialog):
    """4.3 求解配置界面。"""

    accepted_config = Signal(dict)

    def __init__(
        self,
        parent,
        last_config: dict | None = None,
        takeover: bool = False,
        takeover_info: dict | None = None,
    ):
        super().__init__(parent)
        self._takeover = takeover
        self._info = takeover_info or {}
        self._result = None
        self._max_cores = os.cpu_count() or 1
        cfg = dict(last_config or {})

        card = make_card(620)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(14)

        root.addWidget(title_label("求解配置"))
        root.addWidget(section_label(
            "接管已有工程，以下参数由运行中的实例决定" if takeover
            else "按所选配置启动正式会话"
        ))

        # ---- 维度 / 精度（4.3.3）----
        self.dim_combo = QComboBox()
        for text, value in DIMENSIONS:
            self.dim_combo.addItem(text, value)
        self.prec_combo = QComboBox()
        for text, value in PRECISIONS:
            self.prec_combo.addItem(text, value)

        pair = QHBoxLayout()
        pair.setSpacing(12)
        pair.addLayout(form_row("维度", self.dim_combo, 72))
        pair.addLayout(form_row("精度", self.prec_combo, 72))
        root.addLayout(pair)

        # ---- 并行核数 ----
        self.cores_spin = QSpinBox()
        self.cores_spin.setRange(1, 512)   # 上限放宽，超限由校验判定并标红
        self.cores_spin.setValue(1)
        self.cores_hint = hint_label(f"本机逻辑核数 {self._max_cores}")
        cores_row = form_row("并行核数", self.cores_spin)
        root.addLayout(cores_row)
        root.addWidget(self.cores_hint)

        # ---- GPU ----
        self.gpu_check = QCheckBox("启用 GPU")
        self.gpu_ids = QLineEdit()
        self.gpu_ids.setPlaceholderText("卡号，如 0,1（留空自动）")
        gpu_row = QHBoxLayout()
        gpu_row.setSpacing(12)
        gpu_lbl = QLabel("GPU")
        gpu_lbl.setFixedWidth(96)
        gpu_lbl.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN}; border: none;"
        )
        gpu_row.addWidget(gpu_lbl)
        gpu_row.addWidget(self.gpu_check)
        gpu_row.addWidget(self.gpu_ids, 1)
        root.addLayout(gpu_row)

        # ---- 工作目录 ----
        self.workdir_edit = QLineEdit()
        self.workdir_edit.setPlaceholderText("求解工作目录")
        root.addLayout(self._browse_row(
            "工作目录", self.workdir_edit, self._pick_dir, "workdir_btn"
        ))

        # ---- 工程路径（FLU 文件夹，4.3.3 / 7.2.3）----
        self.case_edit = QLineEdit()
        self.case_edit.setPlaceholderText("Workbench 中的 FLU 文件夹")
        root.addLayout(self._browse_row(
            "工程路径", self.case_edit, self._pick_case, "case_btn"
        ))
        self.case_hint = hint_label("非接管状态必填")
        root.addWidget(self.case_hint)

        # ---- Journal ----
        self.journal_edit = QLineEdit()
        self.journal_edit.setPlaceholderText("可选，多个用 ; 分隔")
        root.addLayout(self._browse_row(
            "Journal", self.journal_edit, self._pick_journal, "journal_btn"
        ))

        # ---- 显示 Fluent 界面 ----
        self.show_gui = QCheckBox("显示 Fluent 界面")
        root.addLayout(self._browse_row("界面", self.show_gui, None))

        # ---- 校验提示 + 按钮 ----
        self.status = hint_label("", warn=True)
        root.addWidget(self.status)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("ghost")
        self.ok_btn = QPushButton("确定")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.setDefault(True)
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn.clicked.connect(self._on_ok)
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(self.ok_btn)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)

        # 4.5.7：正式启动失败时卡片叠在配置面板之上，面板保持可编辑
        self.card = ErrorCard(self)
        self.card.hide()
        self.card.modify_requested.connect(self.card.hide_card)

        self._apply_defaults(cfg)
        self._wire_validation()
        if takeover:
            self._apply_takeover_mode()
        keep_alive(self)

    # ------------------------------------------------------------------
    def _browse_row(self, label: str, field, picker,
                    button_attr: str = "") -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        lbl = QLabel(label)
        lbl.setFixedWidth(96)
        lbl.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_MAIN}; border: none;"
        )
        row.addWidget(lbl)
        row.addWidget(field, 1)
        if picker is not None:
            btn = QPushButton("浏览…")
            btn.setObjectName("ghost")
            btn.clicked.connect(picker)
            row.addWidget(btn)
            if button_attr:
                setattr(self, button_attr, btn)
        return row

    def _apply_defaults(self, cfg: dict):
        settings = settings_store.load()
        dim = cfg.get("dimension", settings.get("default_dimension", 3))
        self.dim_combo.setCurrentIndex(0 if dim == 3 else 1)
        prec = cfg.get("precision", settings.get("default_precision", "double"))
        self.prec_combo.setCurrentIndex(0 if prec == "double" else 1)
        cores = cfg.get("processor_count",
                        settings.get("default_processor_count", 1))
        self.cores_spin.setValue(int(cores or 1))
        self.gpu_check.setChecked(bool(cfg.get("gpu", False)))
        self.gpu_ids.setText(cfg.get("gpu_ids", "") or "")
        workdir = cfg.get("workdir")
        if not workdir and not self._takeover:
            workdir = settings.get("default_workdir", "") or str(Path.home())
        self.workdir_edit.setText(workdir or "")
        # 工程路径必须是 FLU 文件夹：历史记录里的 .cas 文件统一换成所在目录
        self.case_edit.setText(
            project_file.folder_of(str(cfg.get("case_path") or ""))
        )
        self.journal_edit.setText(";".join(cfg.get("journal", []) or []))
        self.show_gui.setChecked(bool(cfg.get("show_gui", False)))

    def _wire_validation(self):
        self.dim_combo.currentIndexChanged.connect(self._on_dim_changed)
        self.cores_spin.valueChanged.connect(self._validate)
        self.gpu_check.toggled.connect(self._on_gpu_toggled)
        self.case_edit.textChanged.connect(self._validate)
        self.workdir_edit.textChanged.connect(self._validate)
        self._on_dim_changed()
        self._on_gpu_toggled(self.gpu_check.isChecked())

    # ---- 联动 --------------------------------------------------------
    def _on_dim_changed(self):
        is_2d = self.dim_combo.currentData() == 2
        # 2D 下 GPU 在 PyFluent 中直接抛 GPUSolverSupportError，界面层先禁用
        for w in (self.gpu_check, self.gpu_ids):
            w.setEnabled(not is_2d and not self._takeover)
        if is_2d:
            self.gpu_check.setChecked(False)
        self._validate()

    def _on_gpu_toggled(self, checked: bool):
        self.gpu_ids.setEnabled(checked and self.gpu_check.isEnabled())
        self._validate()

    def _pick_dir(self):
        path = QFileDialog.getExistingDirectory(self, "选择工作目录")
        if path:
            self.workdir_edit.setText(path)

    def _pick_case(self):
        path = QFileDialog.getExistingDirectory(
            self, "选择 Workbench 的 FLU 文件夹"
        )
        if path:
            self.case_edit.setText(path)

    def _pick_journal(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择 Journal 文件", "", "Journal (*.jou)"
        )
        if paths:
            self.journal_edit.setText(";".join(paths))

    # ---- 校验（4.3.4）------------------------------------------------
    def _validate(self) -> bool:
        ok = True
        messages = []

        cores = self.cores_spin.value()
        if cores > self._max_cores:
            ok = False
            self.cores_spin.setStyleSheet(
                f"border: 1px solid {theme.SEV_FATAL};"
            )
            messages.append(f"并行核数不能超过本机逻辑核数（{self._max_cores}）")
        else:
            self.cores_spin.setStyleSheet("")

        case = self.case_edit.text().strip()
        if self._takeover:
            # 接管时算例由运行中的 Fluent 提供，路径仅作记录，可留空
            if case and not Path(case).is_dir():
                ok = False
                messages.append("工程路径不存在或不是文件夹")
            self.case_hint.setText(
                "接管状态：算例由运行中的 Fluent 提供；可手动指定 FLU 文件夹"
            )
            self.case_hint.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; border: none;"
                f" color: {theme.TEXT_DIM}"
            )
        else:
            if not case:
                ok = False
                messages.append("非接管状态必须选择工程路径（FLU 文件夹）")
            elif not Path(case).is_dir():
                ok = False
                messages.append("工程路径不存在或不是文件夹")
            else:
                self.case_hint.setText(
                    "工程路径含非 ASCII 字符，Fluent 可能无法读取"
                    if _has_non_ascii(case) else "非接管状态必填"
                )
                self.case_hint.setStyleSheet(
                    f"font-size: {theme.FONT_NOTE}px; border: none; color: "
                    + (theme.SEV_WARN if _has_non_ascii(case) else theme.TEXT_DIM)
                )
            workdir = self.workdir_edit.text().strip()
            if workdir and _has_non_ascii(workdir):
                messages.append("工作目录含非 ASCII 字符，可能导致求解异常（不阻止）")

        self.status.setText("；".join(messages))
        self.ok_btn.setEnabled(ok)
        return ok

    # ---- 接管只读（4.3.6）--------------------------------------------
    def _apply_takeover_mode(self):
        for w in (
            self.dim_combo, self.prec_combo, self.cores_spin,
            self.gpu_check, self.gpu_ids, self.journal_edit,
            self.show_gui,
        ):
            w.setEnabled(False)
        self.journal_btn.setEnabled(False)

        # 读不到的项统一显示「未知」（4.3.6），不把异常暴露给用户
        self.dim_combo.addItem(UNKNOWN, None)
        self.prec_combo.addItem(UNKNOWN, None)
        for combo, key in (
            (self.dim_combo, "dimension"),
            (self.prec_combo, "precision"),
        ):
            idx = combo.findText(str(self._info.get(key, UNKNOWN)))
            combo.setCurrentIndex(idx if idx >= 0 else combo.count() - 1)

        cores = self._info.get("processor_count")
        if isinstance(cores, int):
            self.cores_spin.setValue(cores)
        # 工作目录 / FLU 文件夹允许手动指定，并沿用上次接管的选择
        workdir = str(self._info.get("workdir") or "").strip()
        if workdir and workdir != UNKNOWN:
            self.workdir_edit.setText(workdir)
        case = str(self._info.get("case") or "").strip()
        if case and case != UNKNOWN:
            self.case_edit.setText(project_file.folder_of(case))
        self.workdir_edit.setEnabled(True)
        self.case_edit.setEnabled(True)
        self.workdir_edit.setPlaceholderText("可选：运行中 Fluent 的工作目录")
        self.case_edit.setPlaceholderText("可选：Workbench 的 FLU 文件夹")
        self._validate()

    # ---- 确定（4.3.5 D0）---------------------------------------------
    def _on_ok(self):
        if not self._validate():
            return
        if self._takeover:
            self._result = {
                "takeover": True,
                "workdir": self.workdir_edit.text().strip(),
                "case_path": self.case_edit.text().strip(),
            }
        else:
            self._result = {
                "takeover": False,
                "dimension": 3 if self.dim_combo.currentIndex() == 0 else 2,
                "precision": "double" if self.prec_combo.currentIndex() == 0
                else "single",
                "processor_count": self.cores_spin.value(),
                "gpu": self.gpu_check.isChecked(),
                "gpu_ids": self.gpu_ids.text().strip(),
                "workdir": self.workdir_edit.text().strip(),
                "case_path": self.case_edit.text().strip(),
                "journal": [
                    p for p in self.journal_edit.text().split(";") if p.strip()
                ],
                "show_gui": self.show_gui.isChecked(),
            }
        self.accepted_config.emit(self._result)
        self.accept()

    def result_config(self):
        return self._result
