# -*- coding: utf-8 -*-
"""Fluent 版本选择弹框（设计文档 4.2.4 / 4.2.5 / 5.7.3）。

- 圆角方框 12px + 轻微阴影，居中叠在主界面之上；不加全屏遮罩，靠阴影区分层级
- 每个已安装版本一项；支持范围外列出但置灰标注「PyFluent 0.43 不支持」
- 默认选中上次使用版本；检测到 0 个版本时强制进入自定义路径
- 取消 / 关闭 = 退出软件
- 自定义入口：fluent.exe 路径 + 「20xx R1/R2」下拉；与识别结果不一致弹警告
- 底部「连接已有实例…」文字链：阶段 4 实现，此处占位置灰
"""
import sys
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from app import fluent_detect as fd
from app.ui import theme
from app.ui.dialog_base import (
    DraggableDialog,
    make_card,
    section_label,
    title_label,
)
from app.ui.keepalive import keep_alive


class MiniDialog(DraggableDialog):
    """5.10 第 1 层模态小窗：版本不符警告（返回修改 / 仍然继续）。"""

    def __init__(self, parent, title: str, body: str):
        super().__init__(parent)

        card = make_card(440)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 24, 24, 20)
        lay.setSpacing(12)

        t = QLabel(title)
        t.setStyleSheet(f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
                        f" color: {theme.TEXT_MAIN}; border: none;")
        b = QLabel(body)
        b.setWordWrap(True)
        b.setStyleSheet(f"font-size: {theme.FONT_BODY}px; color: {theme.TEXT_DIM};"
                        " border: none;")
        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("返回修改")
        cancel.setObjectName("ghost")
        ok = QPushButton("仍然继续")
        ok.setObjectName("primary")
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self.accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        lay.addWidget(t)
        lay.addWidget(b)
        lay.addLayout(btns)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 16, 24, 24)   # 给阴影留空间
        outer.addWidget(card)
        keep_alive(self)


class VersionDialog(DraggableDialog):

    accepted_version = Signal(dict)   # {"vnum", "name", "exe"}
    manual_connect_requested = Signal()

    def __init__(
        self,
        parent,
        versions: list,
        last_version_name: str | None = None,
        preset_version: str | None = None,
    ):
        super().__init__(parent)
        self._versions = versions
        self._result = None
        self._preset = preset_version

        card = make_card(560)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(16)

        root.addWidget(title_label("选择 Fluent 版本"))

        # ---- 已安装版本下拉（4.2.4）----
        if versions:
            root.addWidget(section_label("已安装版本"))
            self.combo = QComboBox()
            model = QStandardItemModel()
            self._combo_versions = []
            for v in versions:
                label = f"{v['name']}（{v['root']}）"
                item = QStandardItem(label)
                if not v["supported"]:
                    item.setEnabled(False)
                    item.setText(f"{label}  · PyFluent 0.43 不支持")
                model.appendRow(item)
                self._combo_versions.append(v)
            self.combo.setModel(model)
            root.addWidget(self.combo)
            # 默认选中上次使用的版本
            for i, v in enumerate(self._combo_versions):
                if v["name"] == last_version_name:
                    self.combo.setCurrentIndex(i)
                    break
            # 接管场景：自动填入实例版本，允许更改（4.2.4）
            if preset_version:
                idx = next(
                    (i for i, v in enumerate(self._combo_versions)
                     if v["name"] == preset_version),
                    -1,
                )
                if idx >= 0:
                    self.combo.setCurrentIndex(idx)
                else:
                    self.combo.insertItem(0, f"{preset_version}（接管实例）")
                    self._combo_versions.insert(0, {
                        "vnum": 0,
                        "name": preset_version,
                        "root": "接管实例",
                        "exe": None,
                        "supported": True,
                    })
                    self.combo.setCurrentIndex(0)
        else:
            hint = section_label("未检测到已安装的 Fluent，请填写自定义路径")
            hint.setStyleSheet(f"color: {theme.SEV_WARN}; border: none;")
            root.addWidget(hint)

        # ---- 自定义入口（4.2.5）----
        root.addWidget(section_label("自定义（可选）"))
        path_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("fluent.exe 完整路径")
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit, 1)
        path_row.addWidget(browse)
        root.addLayout(path_row)

        self.version_combo = QComboBox()
        self.version_combo.addItem("")
        for vnum in sorted(fd.VNUM_TO_NAME, reverse=True):
            self.version_combo.addItem(fd.version_name(vnum), vnum)
        root.addWidget(self.version_combo)

        self.hint = QLabel("")
        self.hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.SEV_FATAL}; border: none;"
        )
        root.addWidget(self.hint)

        # ---- 底部：手动连接占位 + 按钮 ----
        bottom = QHBoxLayout()
        # 4.4.6 手动连接入口：文字链，点击进入手动连接弹框
        link = QPushButton("连接已有实例…")
        link.setObjectName("link")
        link.setCursor(Qt.PointingHandCursor)
        link.clicked.connect(self.manual_connect_requested.emit)
        bottom.addWidget(link)
        bottom.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        ok = QPushButton("确定")
        ok.setObjectName("primary")
        ok.setDefault(True)
        cancel.clicked.connect(self.reject)
        ok.clicked.connect(self._on_ok)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)
        keep_alive(self)

    # ------------------------------------------------------------------
    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 fluent.exe", "", "Fluent (fluent.exe)"
        )
        if path:
            self.path_edit.setText(path)
            # 自动预填版本（4.2.5 识别顺序：路径 → Build 文件）
            guess = (
                fd.guess_version_from_path(path)
                or fd.guess_version_from_build_file(path)
            )
            if guess:
                idx = self.version_combo.findData(guess)
                if idx >= 0:
                    self.version_combo.setCurrentIndex(idx)

    def _on_ok(self):
        self.hint.setText("")
        custom = self.path_edit.text().strip()
        if custom:
            exe = Path(custom)
            if not exe.is_file():
                self.hint.setText("fluent.exe 路径不存在")
                return
            vnum = self.version_combo.currentData()
            if not vnum:
                self.hint.setText("请选择自定义路径对应的版本号")
                return
            # 一致性校验（4.2.5）
            guess = (
                fd.guess_version_from_path(custom)
                or fd.guess_version_from_build_file(custom)
            )
            if guess and guess != vnum:
                warn = MiniDialog(
                    self,
                    "版本与路径不一致",
                    f"路径识别为 {fd.version_name(guess)}，"
                    f"所选为 {fd.version_name(vnum)}。\n是否仍以所选版本为准？",
                )
                if warn.exec() != MiniDialog.Accepted:
                    return   # 返回修改
        else:
            if not self._versions:
                self.hint.setText("未检测到版本，必须填写自定义路径")
                return
            v = self._combo_versions[self.combo.currentIndex()]
            vnum = v["vnum"]
            exe = v["exe"]
        self._result = {
            "vnum": vnum,
            "name": fd.version_name(vnum),
            "exe": exe,
        }
        self.accepted_version.emit(self._result)
        self.accept()

    def result_version(self):
        return self._result


if __name__ == "__main__":
    # 控制台冒烟：检测 + 打印
    rows = fd.detect()
    for r in rows:
        print(r["name"], r["root"], r["supported"])
    if not rows:
        print("（无已安装版本，需自定义路径）")
    sys.exit(0)
