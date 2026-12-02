# -*- coding: utf-8 -*-
"""连接目标选择（设计文档 4.4.5 / 4.4.6）。

- TargetDialog：检测到运行中实例时弹出，默认焦点在「新建」；
  关闭弹框不退出软件，按默认「新建」继续（4.4.5）。
- ManualConnectDialog：版本弹框底部「连接已有实例…」进入，
  支持选 serverinfo 文件或手填 IP / 端口 / 密码（4.4.6）。
"""
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from app import errors, logs, serverinfo
from app.ui import theme
from app.ui.dialog_base import (
    DraggableDialog,
    hint_label,
    make_card,
    section_label,
    title_label,
)
from app.ui.error_card import ErrorCard
from app.ui.keepalive import keep_alive


class _InstanceCard(QFrame):
    """单个实例卡片：整卡可点选，选中态为淡蓝底 + 品牌蓝描边。"""

    picked = Signal(object)

    def __init__(self, inst: serverinfo.FluentInstance):
        super().__init__()
        self.inst = inst
        self._selected = False
        self.setCursor(Qt.PointingHandCursor)
        self.setObjectName("instCard")

        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)

        self.radio = QRadioButton()
        self.radio.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.radio, 0, Qt.AlignTop)

        text = QVBoxLayout()
        text.setSpacing(4)

        top = QLabel(f"{inst.display_version}　·　PID {inst.display_pid}")
        top.setStyleSheet(
            f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none;"
        )
        meta = QLabel(
            f"启动 {inst.display_start}　·　端口 {inst.port}"
        )
        meta.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM}; border: none;"
        )
        path = QLabel(str(inst.path))
        path.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM}; border: none;"
        )
        text.addWidget(top)
        text.addWidget(meta)
        text.addWidget(path)
        lay.addLayout(text, 1)

        self._apply_style()

    def _apply_style(self):
        if self._selected:
            self.setStyleSheet(
                f"QFrame#instCard {{ background: {theme.SELECTED_BG};"
                f" border: 1px solid {theme.BRAND_HEX};"
                f" border-radius: {theme.RADIUS_CARD}px; }}"
            )
        else:
            self.setStyleSheet(
                f"QFrame#instCard {{ background: {theme.CANVAS};"
                f" border: 1px solid {theme.DIVIDER};"
                f" border-radius: {theme.RADIUS_CARD}px; }}"
            )

    def set_selected(self, value: bool):
        self._selected = value
        self.radio.setChecked(value)
        self._apply_style()

    def mousePressEvent(self, event):
        self.picked.emit(self)
        super().mousePressEvent(event)


class TargetDialog(DraggableDialog):
    """4.4.5 新建 / 接管选择。"""

    chosen = Signal(dict)   # {"mode": "new"} 或 {"mode": "takeover", "instance": FluentInstance}

    def __init__(self, parent, instances: list):
        super().__init__(parent)
        self._instances = instances
        self._selected: _InstanceCard | None = None
        self._result = {"mode": "new"}

        card = make_card(620)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(14)

        root.addWidget(title_label("检测到运行中的 Fluent"))
        root.addWidget(section_label(
            "可新建一个实例，或接管下方已运行的实例。关闭本窗口将按「新建」继续。"
        ))

        for inst in instances:
            item = _InstanceCard(inst)
            item.picked.connect(self._select)
            root.addWidget(item)

        self.takeover_btn = QPushButton("接管所选")
        self.takeover_btn.setObjectName("ghost")
        self.takeover_btn.setEnabled(False)
        self.new_btn = QPushButton("新建")
        self.new_btn.setObjectName("primary")
        self.new_btn.setDefault(True)          # 默认焦点停在「新建」（4.4.5）
        self.takeover_btn.clicked.connect(self._on_takeover)
        self.new_btn.clicked.connect(self._on_new)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.takeover_btn)
        bottom.addWidget(self.new_btn)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)

        self.new_btn.setFocus()
        keep_alive(self)

    def _select(self, card: _InstanceCard):
        for child in self.findChildren(_InstanceCard):
            child.set_selected(child is card)
        self._selected = card
        self.takeover_btn.setEnabled(True)

    def _on_new(self):
        self._result = {"mode": "new"}
        self.chosen.emit(self._result)
        self.accept()

    def _on_takeover(self):
        if self._selected is None:
            return
        self._result = {"mode": "takeover", "instance": self._selected.inst}
        self.chosen.emit(self._result)
        self.accept()

    def reject(self):
        # 4.4.5：关闭弹框不退出软件，按默认「新建」继续
        self._result = {"mode": "new"}
        self.chosen.emit(self._result)
        super().reject()

    def result_choice(self):
        return self._result


class OrphanFluentDialog(DraggableDialog):
    """检测到 Fluent 进程但无 serverinfo：说明为何无法接管（4.4 兜底）。"""

    manual_requested = Signal()

    def __init__(self, parent, processes: list):
        super().__init__(parent)

        card = make_card(600)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(12)

        root.addWidget(title_label("检测到 Fluent 正在运行，但无法接管"))
        body = QLabel(
            "该实例未开启 gRPC 服务，也没有写出 serverinfo 文件，"
            "因此无法读取地址与密码。\n"
            "从开始菜单或 Workbench 直接打开的 Fluent 属于这种情况。"
        )
        body.setWordWrap(True)
        body.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none;"
        )
        root.addWidget(body)

        for proc in processes:
            line = QLabel(
                f"{proc['version_name'] or '未知版本'}　·　PID {proc['pid']}"
                f"　·　{proc['start_time']}"
            )
            line.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_MAIN};"
                f" background: {theme.HOVER}; border: none;"
                f" border-radius: {theme.RADIUS_CONTROL}px; padding: 8px 12px;"
            )
            root.addWidget(line)

        tip = QLabel(
            "如需接管，请用服务模式启动 Fluent：\n"
            "fluent.exe -sifile=<任意路径>\\serverinfo.txt"
        )
        tip.setWordWrap(True)
        tip.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            f" background: {theme.HOVER}; border: none;"
            f" border-radius: {theme.RADIUS_CONTROL}px; padding: 8px 12px;"
        )
        root.addWidget(tip)

        bottom = QHBoxLayout()
        link = QPushButton("手动连接…")
        link.setObjectName("link")
        link.setCursor(Qt.PointingHandCursor)
        link.clicked.connect(self._manual)
        ok = QPushButton("新建实例")
        ok.setObjectName("primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        bottom.addWidget(link)
        bottom.addStretch(1)
        bottom.addWidget(ok)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)
        keep_alive(self)

    def _manual(self):
        self.manual_requested.emit()
        self.accept()


class _ConnectWorker(QThread):
    """后台建立连接，避免阻塞界面。"""

    done = Signal(object, str)   # (session, error_text)

    def __init__(self, ip: str, port: int, password: str):
        super().__init__()
        self._args = (ip, port, password)

    def run(self):
        from app import fluent_session

        try:
            session = fluent_session.connect(*self._args)
            self.done.emit(session, "")
        except Exception as exc:  # noqa: BLE001
            self.done.emit(None, f"{type(exc).__name__}: {exc}")


class ManualConnectDialog(DraggableDialog):
    """4.4.6 手动连接入口。"""

    connect_requested = Signal(dict)   # {"ip", "port", "password", "source"}

    def __init__(self, parent):
        super().__init__(parent)
        self._result = None
        self._session = None
        self._worker = None

        card = make_card(560)
        root = QVBoxLayout(card)
        root.setContentsMargins(28, 28, 28, 24)
        root.setSpacing(14)

        root.addWidget(title_label("连接已有实例"))
        root.addWidget(section_label("选择 serverinfo 文件，或直接填写地址与密码"))

        self.mode_group = QButtonGroup(self)
        self.mode_file = QRadioButton("选择 serverinfo 文件")
        self.mode_manual = QRadioButton("手动填写地址")
        self.mode_file.setChecked(True)
        self.mode_group.addButton(self.mode_file, 0)
        self.mode_group.addButton(self.mode_manual, 1)
        mode_row = QHBoxLayout()
        mode_row.setSpacing(20)
        mode_row.addWidget(self.mode_file)
        mode_row.addWidget(self.mode_manual)
        mode_row.addStretch(1)
        root.addLayout(mode_row)

        # 方式一：serverinfo 文件
        file_row = QHBoxLayout()
        self.file_edit = QLineEdit()
        self.file_edit.setPlaceholderText("serverinfo-*.txt 完整路径")
        browse = QPushButton("浏览…")
        browse.setObjectName("ghost")
        browse.clicked.connect(self._browse)
        file_row.addWidget(self.file_edit, 1)
        file_row.addWidget(browse)
        root.addLayout(file_row)

        # 方式二：手填
        self.ip_edit = QLineEdit()
        self.ip_edit.setPlaceholderText("IP 或主机名，如 127.0.0.1")
        self.port_edit = QLineEdit()
        self.port_edit.setPlaceholderText("端口")
        self.pwd_edit = QLineEdit()
        self.pwd_edit.setPlaceholderText("密码")
        self.pwd_edit.setEchoMode(QLineEdit.Password)
        manual_row = QHBoxLayout()
        manual_row.setSpacing(10)
        manual_row.addWidget(self.ip_edit, 2)
        manual_row.addWidget(self.port_edit, 1)
        manual_row.addWidget(self.pwd_edit, 2)
        root.addLayout(manual_row)

        self.hint = hint_label("")
        root.addWidget(self.hint)

        bottom = QHBoxLayout()
        bottom.addStretch(1)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.setObjectName("ghost")
        self.ok_btn = QPushButton("连接")
        self.ok_btn.setObjectName("primary")
        self.ok_btn.setDefault(True)
        self.cancel_btn.clicked.connect(self.reject)
        self.ok_btn.clicked.connect(self._on_connect)
        bottom.addWidget(self.cancel_btn)
        bottom.addWidget(self.ok_btn)
        root.addLayout(bottom)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 20, 28, 28)
        outer.addWidget(card)

        # 4.5.7：失败卡片叠在弹框之上，弹框保持可见可编辑（不加遮罩）
        self.card = ErrorCard(self)
        self.card.hide()
        self.card.retry_requested.connect(self._on_connect)
        self.card.modify_requested.connect(self.card.hide_card)

        self.mode_group.idClicked.connect(self._on_mode_changed)
        self._on_mode_changed(0)
        keep_alive(self)

    def _on_mode_changed(self, index: int):
        file_mode = index == 0
        for w in (self.file_edit,):
            w.setEnabled(file_mode)
        for w in (self.ip_edit, self.port_edit, self.pwd_edit):
            w.setEnabled(not file_mode)
        for btn in self.findChildren(QPushButton):
            if btn.text() == "浏览…":
                btn.setEnabled(file_mode)
        self.hint.setText("")

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 serverinfo 文件", "", "serverinfo (serverinfo-*.txt)"
        )
        if path:
            self.file_edit.setText(path)
            parsed = serverinfo.parse_server_info(Path(path))
            if parsed is None:
                self.hint.setText("该文件格式无法识别")
            else:
                ip, port, _ = parsed
                self.hint.setText(f"已识别 {ip}:{port}")

    def _on_connect(self):
        self.hint.setText("")
        if self.mode_file.isChecked():
            text = self.file_edit.text().strip()
            if not text:
                self.hint.setText("请选择 serverinfo 文件")
                return
            parsed = serverinfo.parse_server_info(Path(text))
            if parsed is None:
                self.hint.setText("该文件格式无法识别")
                return
            ip, port, password = parsed
            source = text
        else:
            ip = self.ip_edit.text().strip()
            port_text = self.port_edit.text().strip()
            password = self.pwd_edit.text()
            if not ip or not port_text:
                self.hint.setText("IP 与端口必填")
                return
            try:
                port = int(port_text)
            except ValueError:
                self.hint.setText("端口必须是数字")
                return
            source = "manual"
        self._result = {
            "ip": ip, "port": port, "password": password, "source": source
        }
        # 4.4.6：必须实际连接成功才接受
        self.hint.setText("正在连接…")
        self.ok_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self._worker = _ConnectWorker(ip, port, password)
        self._worker.done.connect(self._on_connect_done)
        self._worker.start()

    def _on_connect_done(self, session, error: str):
        self.cancel_btn.setEnabled(True)
        if session is None:
            self.ok_btn.setEnabled(True)
            self.hint.setText("")
            failure = errors.classify(error, "接管")
            log_path = logs.write_failure(
                "接管", failure,
                snapshot={
                    "ip": self._result.get("ip"),
                    "port": self._result.get("port"),
                    "来源": self._result.get("source"),
                },
            )
            self.card.show_failure(
                failure, log_path,
                snapshot={
                    "地址": f"{self._result.get('ip')}:{self._result.get('port')}",
                    "来源": self._result.get("source"),
                },
            )
            return
        self.card.mark_success()
        self._session = session
        self.connect_requested.emit(self._result)
        self.accept()

    def result_target(self):
        return self._result

    def result_session(self):
        return self._session
