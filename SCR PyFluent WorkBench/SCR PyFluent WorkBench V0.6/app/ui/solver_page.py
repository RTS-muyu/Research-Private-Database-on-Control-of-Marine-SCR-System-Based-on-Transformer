# -*- coding: utf-8 -*-
"""求解器页（设计文档 7.2 / 5.13 / 5.9）。

左侧折叠面板（迭代/初始化/运行控制/监测），右侧残差与质量流量曲线，
底部求解进度条；未连接或未加载算例时显示空状态。
"""
import time

from PySide6.QtCore import (
    QEasingCurve, QElapsedTimer, QRectF, QThread, QTimer, QVariantAnimation,
    Qt, Signal,
)
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFrame,
    QHBoxLayout, QLabel, QPushButton, QScrollArea,
    QSpinBox, QVBoxLayout, QWidget,
)

from app import logs, settings_store
from app.face_worker import FaceScriptModified
from app.solver_api import SolverAPI
from app.session_manager import SessionState
from app.ui import theme
from app.ui.collapsible import CollapsibleSection
from app.ui.dialog_base import (
    DraggableDialog, form_row, hint_label, make_card, title_label,
)
from app.ui.locks import set_locked
from app.ui.residual_chart import MonitorChart

DATA_FILTER = "Fluent data (*.dat *.dat.h5 *.dat.gz);;所有文件 (*)"


class _Task(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class _FaceRunTask(QThread):
    """7.3.8：逐迭代运行，每次迭代结束后调用面脚本。"""

    step = Signal(int)
    failed = Signal(str)
    done = Signal()

    def __init__(self, api, face_manager, total: int, control: dict):
        super().__init__()
        self._api = api
        self._face_manager = face_manager
        self._total = int(total)
        self._control = control

    def run(self):
        try:
            for index in range(self._total):
                if self._control.get("stop") or self._control.get("pause"):
                    break
                phase = f"本次运行第 {index + 1} 轮：求解推进"
                with logs.solver_trace(phase):
                    self._api.run(1)
                if self._control.get("stop") or self._control.get("pause"):
                    self.step.emit(index + 1)
                    break
                phase = f"本次运行第 {index + 1} 轮：面脚本周期"
                with logs.solver_trace(phase):
                    self._face_manager.run_cycle()
                self.step.emit(index + 1)
            self.done.emit()
        except FaceScriptModified as exc:
            self.failed.emit("SCRIPT_MODIFIED:" + str(exc))
        except Exception as exc:  # noqa: BLE001
            message = f"{phase}\n{type(exc).__name__}: {exc}\n诊断日志：{logs.log_dir() / 'solver-trace.log'}"
            detail = getattr(exc, "detail", "")
            if detail:
                message += "\n\n" + detail
            self.failed.emit(message)


class _PollTask(QThread):
    """求解期间的后台监测轮询（5.6 / 7.2）。

    Fluent 忙于求解时，任何查询都会阻塞数秒；这类查询必须离开界面线程，
    否则界面在一个时间步结束、脚本执行期间会显示「未响应」。
    """

    tick = Signal(int, object, object)   # 当前步 / 迭代, 残差, 质量流量

    def __init__(self, api, faces_provider, transient: bool,
                 interval_ms: int = 500):
        super().__init__()
        self._api = api
        self._faces = faces_provider
        self._transient = transient
        self._interval = max(100, int(interval_ms))
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        while not self._stop:
            try:
                current = (self._api.current_time_step() if self._transient
                           else self._api.current_iteration())
            except Exception:  # noqa: BLE001
                current = 0
            try:
                residual = self._api.residual_data()
            except Exception:  # noqa: BLE001
                residual = ([], {})
            try:
                mass = self._api.mass_flow_data(self._faces(), current)
            except Exception:  # noqa: BLE001
                mass = ([], {})
            if self._stop:
                return
            self.tick.emit(int(current), residual, mass)
            slept = 0
            while slept < self._interval and not self._stop:
                self.msleep(50)
                slept += 50


class _ChartTask(QThread):
    """求解结束后补一次曲线数据：同样放在后台，避免界面线程等待 Fluent。"""

    data = Signal(object, object)

    def __init__(self, api, faces, current: int):
        super().__init__()
        self._api = api
        self._faces = faces
        self._current = current

    def run(self):
        try:
            residual = self._api.residual_data()
        except Exception:  # noqa: BLE001
            residual = ([], {})
        try:
            mass = self._api.mass_flow_data(self._faces(), self._current)
        except Exception:  # noqa: BLE001
            mass = ([], {})
        self.data.emit(residual, mass)


class NoticeDialog(DraggableDialog):
    """统一视觉的提示小窗。"""

    def __init__(self, title: str, message: str, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(440)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(14)
        lay.addWidget(title_label(title))
        lay.addWidget(hint_label(message, warn=True))
        row = QHBoxLayout()
        row.addStretch(1)
        btn = QPushButton("知道了")
        btn.setObjectName("primary")
        btn.clicked.connect(self.accept)
        row.addWidget(btn)
        lay.addLayout(row)
        outer.addWidget(card)
        self.adjustSize()


class _ProgressTrack(QWidget):
    """5.6：求解中进度条内亮色窄带流动（1.6s 循环），条宽恒定。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(8)
        self._value = 0.0
        self._running = False
        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self.update)

    def set_value(self, value: float):
        self._value = max(0.0, min(1.0, value))
        self.update()

    def value(self) -> int:
        """与 QProgressBar 的 0~1000 刻度保持一致（供既有校验读取）。"""
        return int(round(self._value * 1000))

    def set_running(self, running: bool):
        self._running = running
        if running and not settings_store.get("reduce_motion", False):
            self._elapsed.start()
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        radius = self.height() / 2.0
        p.setPen(Qt.NoPen)
        p.setBrush(theme.qcolor(theme.HOVER))
        p.drawRoundedRect(
            QRectF(0, 0, self.width(), self.height()), radius, radius
        )
        width = self.width() * self._value
        if width <= 0:
            p.end()
            return

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, width, self.height()),
                            radius, radius)
        p.setClipPath(clip)
        p.setBrush(theme.qcolor(theme.BRAND_HEX))
        p.drawRect(QRectF(0, 0, width, self.height()))

        if self._running and self.width() > 0:
            band = max(24.0, self.width() * 0.18)
            if settings_store.get("reduce_motion", False):
                x = (self.width() - band) / 2.0
            else:
                phase = (self._elapsed.elapsed() % 1600) / 1600.0
                x = -band + phase * (self.width() + band)
            grad = QLinearGradient(x, 0, x + band, 0)
            grad.setColorAt(0.0, theme.qcolor(theme.BRAND_HEX, 0))
            grad.setColorAt(0.5, theme.qcolor("#FFFFFF", 115))
            grad.setColorAt(1.0, theme.qcolor(theme.BRAND_HEX, 0))
            p.setBrush(grad)
            p.drawRect(QRectF(x, 0, band, self.height()))
        p.end()


class RunProgressBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(6)
        row = QHBoxLayout()
        self.left = QLabel("求解进度")
        self.left.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        self.right = QLabel("未运行")
        self.right.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        self.iteration = QLabel()
        self.iteration.setStyleSheet(self.left.styleSheet())
        self.iteration.hide()
        row.addWidget(self.left)
        row.addWidget(self.iteration)
        row.addStretch(1)
        row.addWidget(self.right)
        root.addLayout(row)
        self.bar = _ProgressTrack()
        root.addWidget(self.bar)

        # 5.6：数值刷新高亮后 120ms 淡出
        self._last_text = "未运行"
        self._flash = QVariantAnimation(self)
        self._flash.setDuration(120)
        self._flash.setEasingCurve(QEasingCurve.OutCubic)
        self._flash.setStartValue(1.0)
        self._flash.setEndValue(0.0)
        self._flash.valueChanged.connect(self._apply_value_color)

    def _apply_value_color(self, ratio: float):
        base = QColor(theme.TEXT_DIM)
        hot = QColor(theme.BRAND_DEEP_HEX)
        color = QColor(
            int(base.red() + (hot.red() - base.red()) * ratio),
            int(base.green() + (hot.green() - base.green()) * ratio),
            int(base.blue() + (hot.blue() - base.blue()) * ratio),
        )
        self.right.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {color.name()};"
            " border: none; background: transparent;"
        )

    def _set_value_text(self, text: str):
        if text == self._last_text:
            return
        self._last_text = text
        self.right.setText(text)
        if settings_store.get("reduce_motion", False):
            self._apply_value_color(0.0)
        else:
            self._flash.stop()
            self._flash.start()

    def set_iteration(self, index: int | None):
        self.iteration.setVisible(index is not None)
        if index is not None:
            self.iteration.setText(f"残差迭代号：{index}")

    def set_status(self, current: int, total: int, transient: bool,
                   state: str = "running", eta: str = ""):
        self.left.setText("时间步进度" if transient else "迭代进度")
        if not transient or state == "idle":
            self.set_iteration(None)
        if total > 0:
            value = max(0, min(1000, int(current / total * 1000)))
        else:
            value = 0
        self.bar.set_value(value / 1000.0)
        self.bar.set_running(state == "running" and 0 < current < total)
        if state == "idle":
            self._set_value_text("未运行")
        elif state == "done":
            self._set_value_text(f"已完成 · {total} / {total}")
        elif state == "paused":
            self._set_value_text(f"已暂停 · {current} / {total}")
        elif state == "stopped":
            self._set_value_text(f"已停止 · {current} / {total}")
        else:
            suffix = f" · 预计剩余 {eta}" if eta else ""
            if transient:
                # 瞬态只显示物理时间步，绝不混入残差迭代号
                self._set_value_text(f"第 {current} / {total} 步{suffix}")
            else:
                self._set_value_text(f"{current} / {total}{suffix}")


class CaseInfoDialog(DraggableDialog):
    def __init__(self, info: dict, case_path: str = "", parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = make_card(560)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        head = QHBoxLayout()
        head.addWidget(title_label("算例信息"), 1)
        close = QPushButton("关闭")
        close.setObjectName("ghost")
        close.clicked.connect(self.accept)
        head.addWidget(close)
        lay.addLayout(head)

        if case_path:
            info = dict(info)
            info["算例文件"] = case_path
        for key, value in info.items():
            row = QHBoxLayout()
            row.setSpacing(12)
            label = QLabel(key)
            label.setFixedWidth(72)
            label.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
                " border: none;"
            )
            row.addWidget(label, 0, Qt.AlignTop)
            content = QLabel(str(value))
            content.setWordWrap(True)
            content.setStyleSheet(
                f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_MAIN};"
                " border: none;"
            )
            row.addWidget(content, 1)
            lay.addLayout(row)
        outer.addWidget(card)
        self.adjustSize()


def _card(title: str) -> tuple:
    frame = QFrame()
    frame.setObjectName("solverCard")
    frame.setStyleSheet(
        f"QFrame#solverCard {{ background: {theme.CANVAS};"
        f" border: 1px solid {theme.DIVIDER};"
        f" border-radius: {theme.RADIUS_CARD}px; }}"
    )
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(16, 14, 16, 16)
    lay.setSpacing(10)
    head = QLabel(title)
    head.setStyleSheet(
        f"font-size: {theme.FONT_BODY}px; font-weight: 500;"
        f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
    )
    lay.addWidget(head)
    return frame, lay


class SolverPage(QWidget):
    solve_finished = Signal(int, bool)   # 5.11：完成次数, 是否瞬态

    def __init__(self, parent=None):
        super().__init__(parent)
        self.manager = None
        self.api = None
        self._running = False
        self._paused = False
        self._stopped = False
        self._run_total = 0
        self._current_step = 0
        self._step_base = 0
        self._last_progress = 0
        self._run_transient = False
        self._run_before = None
        self._started_at = 0.0
        self._task = None
        self._stop_task = None
        self._face_task = None
        self._poll_task = None
        self._chart_task = None
        self._orphan_polls = []
        self._control = {}
        self.face_manager = None
        self.on_scripts_modified = None
        self._build_ui()
        self._show_empty("未连接 Fluent", "请从左上角品牌区进入连接界面")

    # ---- 构建 --------------------------------------------------------
    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(32, 24, 32, 20)
        root.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        title = QLabel("求解器")
        title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; font-weight: 500;"
            f" color: {theme.TEXT_MAIN}; border: none; background: transparent;"
        )
        head.addWidget(title)
        head.addStretch(1)
        self.info_btn = QPushButton("查看信息")
        self.import_btn = QPushButton("导入 data")
        self.export_btn = QPushButton("导出 data")
        self.actions = QWidget()
        act = QHBoxLayout(self.actions)
        act.setContentsMargins(0, 0, 0, 0)
        act.setSpacing(8)
        for btn in (self.info_btn, self.import_btn, self.export_btn):
            btn.setObjectName("ghost")
            btn.setCursor(Qt.PointingHandCursor)
            act.addWidget(btn)
        head.addWidget(self.actions)
        self.info_btn.clicked.connect(self._show_info)
        self.import_btn.clicked.connect(self._import_data)
        self.export_btn.clicked.connect(self._export_data)
        root.addLayout(head)

        # 6.5：插件面板插槽（主工作区）
        self.plugin_slot = QVBoxLayout()
        self.plugin_slot.setSpacing(12)
        root.addLayout(self.plugin_slot)

        self.empty = QWidget()
        empty_lay = QVBoxLayout(self.empty)
        empty_lay.setContentsMargins(0, 0, 0, 0)
        empty_lay.setSpacing(10)
        empty_lay.addStretch(1)
        self.empty_title = QLabel()
        self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_title.setStyleSheet(
            f"font-size: {theme.FONT_TITLE}px; color: {theme.TEXT_MAIN};"
            " border: none; background: transparent;"
        )
        empty_lay.addWidget(self.empty_title)
        self.empty_hint = QLabel()
        self.empty_hint.setAlignment(Qt.AlignCenter)
        self.empty_hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        empty_lay.addWidget(self.empty_hint)
        empty_lay.addStretch(1)
        root.addWidget(self.empty, 1)

        self.body = QWidget()
        body_lay = QHBoxLayout(self.body)
        body_lay.setContentsMargins(0, 0, 0, 0)
        body_lay.setSpacing(16)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFixedWidth(360)
        panels = QWidget()
        self.panels_layout = QVBoxLayout(panels)
        self.panels_layout.setContentsMargins(0, 0, 4, 0)
        self.panels_layout.setSpacing(2)
        self._build_panels()
        self.panels_layout.addStretch(1)
        scroll.setWidget(panels)
        body_lay.addWidget(scroll)

        charts = QVBoxLayout()
        charts.setSpacing(12)
        residual_card, residual_lay = _card("残差曲线")
        self.residual_chart = MonitorChart(
            log_scale=True, x_label="迭代", empty_text="暂无残差数据"
        )
        residual_lay.addWidget(self.residual_chart, 1)
        charts.addWidget(residual_card, 3)

        mass_card, mass_lay = _card("质量流量")
        self.mass_hint = hint_label(
            "在面配置中添加面后，自动显示各面的质量流量"
        )
        mass_lay.addWidget(self.mass_hint)
        self.mass_chart = MonitorChart(
            log_scale=False, x_label="迭代", empty_text="暂无质量流量数据"
        )
        mass_lay.addWidget(self.mass_chart, 1)
        charts.addWidget(mass_card, 2)
        self.mass_card = mass_card
        self.mass_card.setVisible(True)
        body_lay.addLayout(charts, 1)
        root.addWidget(self.body, 1)

        self.progress = RunProgressBar()
        root.addWidget(self.progress)
        self.body.setVisible(False)
        self.progress.setVisible(False)

    def _build_panels(self):
        # 迭代次数 / 时间步
        self.iter_section = CollapsibleSection("迭代次数 / 时间步")
        self.time_combo = QComboBox()
        self.time_combo.addItems(["稳态", "瞬态"])
        self.time_combo.currentIndexChanged.connect(self._on_time_type_changed)
        self.iter_section.add_layout(form_row("求解类型", self.time_combo, 76))
        self.steady_row = QWidget()
        steady = QHBoxLayout(self.steady_row)
        steady.setContentsMargins(0, 0, 0, 0)
        self.iter_spin = QSpinBox()
        self.iter_spin.setRange(1, 1000000)
        self.iter_spin.setValue(100)
        steady.addLayout(form_row("迭代次数", self.iter_spin, 76))
        self.transient_row = QWidget()
        transient = QVBoxLayout(self.transient_row)
        transient.setContentsMargins(0, 0, 0, 0)
        transient.setSpacing(8)
        self.dt_spin = QDoubleSpinBox()
        self.dt_spin.setDecimals(6)
        self.dt_spin.setRange(1e-9, 1e9)
        self.dt_spin.setValue(0.01)
        self.step_spin = QSpinBox()
        self.step_spin.setRange(1, 1000000)
        self.step_spin.setValue(10)
        self.max_iter_spin = QSpinBox()
        self.max_iter_spin.setRange(1, 100000)
        self.max_iter_spin.setValue(20)
        transient.addLayout(form_row("时间步长", self.dt_spin, 108))
        transient.addLayout(form_row("时间步数", self.step_spin, 108))
        transient.addLayout(form_row("每步最大迭代", self.max_iter_spin, 108))
        self.iter_section.add_widget(self.steady_row)
        self.iter_section.add_widget(self.transient_row)
        self.settings_hint = QLabel(
            "求解设置暂不可用：算例可能尚未初始化，或 Fluent 正在切换求解状态。"
        )
        self.settings_hint.setWordWrap(True)
        self.settings_hint.setStyleSheet(
            f"font-size: {theme.FONT_NOTE}px; color: {theme.TEXT_DIM};"
            " border: none; background: transparent;"
        )
        self.settings_hint.setVisible(False)
        self.iter_section.add_widget(self.settings_hint)
        self.panels_layout.addWidget(self.iter_section)

        # 初始化
        self.init_section = CollapsibleSection("初始化")
        self.init_combo = QComboBox()
        self.init_combo.addItems(["混合初始化", "标准初始化"])
        self.init_section.add_layout(form_row("初始化方法", self.init_combo, 76))
        self.init_btn = QPushButton("执行初始化")
        self.init_btn.setObjectName("ghost")
        self.init_btn.setCursor(Qt.PointingHandCursor)
        self.init_btn.clicked.connect(self._do_initialize)
        row = QHBoxLayout()
        row.addWidget(self.init_btn)
        row.addStretch(1)
        self.init_section.add_layout(row)
        self.panels_layout.addWidget(self.init_section)

        # 运行控制
        self.run_section = CollapsibleSection("运行控制")
        self.run_btn = QPushButton("开始求解")
        self.run_btn.setObjectName("primary")
        self.pause_btn = QPushButton("暂停")
        self.stop_btn = QPushButton("停止")
        for btn in (self.run_btn, self.pause_btn, self.stop_btn):
            btn.setCursor(Qt.PointingHandCursor)
        self.pause_btn.setObjectName("ghost")
        self.stop_btn.setObjectName("ghost")
        self.run_btn.clicked.connect(self._start_run)
        self.pause_btn.clicked.connect(self._pause_run)
        self.stop_btn.clicked.connect(self._stop_run)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.run_btn)
        row.addWidget(self.pause_btn)
        row.addWidget(self.stop_btn)
        row.addStretch(1)
        self.run_section.add_layout(row)
        self.pause_btn.setEnabled(False)
        self.stop_btn.setEnabled(False)
        self.panels_layout.addWidget(self.run_section)

        # 监测
        self.monitor_section = CollapsibleSection("监测")
        self.residual_cb = QCheckBox("残差曲线")
        self.residual_cb.setChecked(True)
        self.residual_cb.toggled.connect(
            lambda on: self.residual_chart.setVisible(on)
        )
        self.monitor_section.add_widget(self.residual_cb)
        self.panels_layout.addWidget(self.monitor_section)

        for spin in (self.iter_spin, self.step_spin, self.max_iter_spin):
            spin.editingFinished.connect(self._apply_iteration_settings)
        self.dt_spin.editingFinished.connect(self._apply_iteration_settings)
        self.transient_row.setVisible(False)

    # ---- 绑定 --------------------------------------------------------
    def bind_manager(self, manager):
        if self.manager is manager:
            self.refresh()
            return
        self.manager = manager
        manager.state_changed.connect(self._on_state_changed)
        manager.progress_changed.connect(self._on_progress)
        manager.solving_changed.connect(self._on_solving_changed)
        self.refresh()

    def add_plugin_host(self, widget):
        self.plugin_slot.addWidget(widget)

    def bind_face_manager(self, face_manager):
        self.face_manager = face_manager

    def reset_panels(self):
        """5.12：工程切换后折叠面板全部恢复默认展开。"""
        for section in (self.iter_section, self.init_section,
                        self.run_section, self.monitor_section):
            section.set_expanded(True)

    # ---- 工程文件（7.4）----------------------------------------------
    def project_settings(self) -> dict:
        return {
            "iter_count": self.iter_spin.value(),
            "time_step_size": self.dt_spin.value(),
            "time_step_count": self.step_spin.value(),
            "max_iter_per_time_step": self.max_iter_spin.value(),
            "init_method": self.init_combo.currentIndex(),
            "residual_monitor": self.residual_cb.isChecked(),
            "mass_flow_monitor": True,
        }

    def apply_project_settings(self, data: dict):
        if not isinstance(data, dict):
            return
        if isinstance(data.get("iter_count"), (int, float)):
            self.iter_spin.setValue(int(data["iter_count"]))
        if isinstance(data.get("time_step_size"), (int, float)):
            self.dt_spin.setValue(float(data["time_step_size"]))
        if isinstance(data.get("time_step_count"), (int, float)):
            self.step_spin.setValue(int(data["time_step_count"]))
        if isinstance(data.get("max_iter_per_time_step"), (int, float)):
            self.max_iter_spin.setValue(int(data["max_iter_per_time_step"]))
        index = data.get("init_method")
        if isinstance(index, int) and 0 <= index < self.init_combo.count():
            self.init_combo.setCurrentIndex(index)
        if isinstance(data.get("residual_monitor"), bool):
            self.residual_cb.setChecked(data["residual_monitor"])

    def _on_state_changed(self, value: str):
        self.refresh()

    def _on_solving_changed(self, solving: bool):
        self._update_lock()

    def _on_progress(self, current: int, total: int, transient: bool):
        if self._running:
            self._update_progress(current, total, transient)

    # ---- 状态 --------------------------------------------------------
    def refresh(self):
        if self.manager is None:
            self._show_empty("未连接 Fluent", "请从左上角品牌区进入连接界面")
            return
        if self.manager.state != SessionState.ACTIVE:
            self._show_empty("未连接 Fluent", "请从左上角品牌区进入连接界面")
            return
        if self.api is None or self.api.session is not self.manager.session:
            self.api = SolverAPI(self.manager.session)
        loaded = self.manager.info.get("case_loaded")
        if loaded is None:
            loaded = self.api.has_case()
        if not loaded:
            self._show_empty("尚未加载算例", "请在配置界面选择 FLU 文件夹后重新连接")
            return
        self.empty.setVisible(False)
        self.actions.setVisible(True)
        self.body.setVisible(True)
        self.progress.setVisible(True)
        self._load_values()
        self._update_lock()
        self._refresh_charts()

    def _show_empty(self, title: str, hint: str):
        self.empty_title.setText(title)
        self.empty_hint.setText(hint)
        self.empty.setVisible(True)
        self.actions.setVisible(False)
        self.body.setVisible(False)
        self.progress.setVisible(False)

    def _load_values(self):
        if self.api is None:
            return
        transient = self.api.is_transient
        self.time_combo.blockSignals(True)
        self.time_combo.setCurrentIndex(1 if transient else 0)
        self.time_combo.blockSignals(False)
        self.transient_row.setVisible(transient)
        self.steady_row.setVisible(not transient)
        widgets = (self.iter_spin, self.dt_spin, self.step_spin,
                   self.max_iter_spin)
        for widget in widgets:
            widget.blockSignals(True)
        # 只读当前模式下激活的字段：瞬态没有 iter-count，稳态没有时间步字段
        if transient:
            dt = self.api.time_step_size
            steps = self.api.time_step_count
            max_iter = self.api.max_iter_per_time_step
            if isinstance(dt, (int, float)) and dt > 0:
                self.dt_spin.setValue(float(dt))
            if isinstance(steps, (int, float)):
                self.step_spin.setValue(int(steps))
            if isinstance(max_iter, (int, float)) and max_iter > 0:
                self.max_iter_spin.setValue(int(max_iter))
            ready = (isinstance(dt, (int, float)) and dt > 0
                     and isinstance(steps, (int, float)))
        else:
            value = self.api.iter_count
            if isinstance(value, (int, float)):
                self.iter_spin.setValue(int(value))
            ready = isinstance(value, (int, float))
        for widget in widgets:
            widget.blockSignals(False)
        self.settings_hint.setVisible(not ready)
        self.residual_chart.set_x_label("时间步" if transient else "迭代")
        self.mass_chart.set_x_label("时间步" if transient else "迭代")

    def _on_time_type_changed(self, index: int):
        """手动切换稳态 / 瞬态（写入 setup.general.solver.time）。"""
        if self.api is None or not self.body.isVisible() or self._running:
            return
        transient = index == 1
        if transient == self.api.is_transient:
            return
        try:
            self.api.set_transient(transient)
        except Exception as exc:  # noqa: BLE001
            self._warn("切换求解类型失败", f"{type(exc).__name__}: {exc}")
            self._load_values()     # 回滚下拉框显示
            return
        self._load_values()
        self._refresh_charts()

    def _apply_iteration_settings(self) -> bool:
        if self.api is None or not self.body.isVisible():
            return True
        try:
            if self.api.is_transient:
                self.api.set_time_step_size(self.dt_spin.value())
                self.api.set_time_step_count(self.step_spin.value())
                self.api.set_max_iter_per_time_step(self.max_iter_spin.value())
            else:
                self.api.set_iter_count(self.iter_spin.value())
            self.settings_hint.setVisible(False)
            return True
        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            if "not active" in message.lower():
                # datamodel 尚未激活（未初始化或正在切换模式），不弹模态框
                self.settings_hint.setVisible(True)
            else:
                self._warn("设置失败", message)
            return False

    # ---- 求解 --------------------------------------------------------
    def _start_run(self):
        if self.api is None or self._running:
            return
        if not self._apply_iteration_settings():
            return
        transient = self.api.is_transient
        total = self.step_spin.value() if transient else self.iter_spin.value()
        self._run_total = int(total)
        self._current_step = 0
        self._step_base = (self.api.current_time_step() if transient else 0)
        self._last_progress = 0
        self._run_transient = transient
        self._run_before = None
        self._started_at = time.time()
        self._running = True
        self._paused = False
        self._stopped = False
        self.api.reset_mass_history()
        self._update_lock()
        if self.manager is not None:
            self.manager.set_solving(True)
            self.manager.set_progress(0, self._run_total, transient)
        self.progress.set_iteration(None)
        self.progress.set_status(0, self._run_total, transient)
        self._start_poll()
        if self.face_manager is not None and self.face_manager.has_enabled():
            # 7.3.8：有启用的面配置时逐迭代运行，每次迭代后调用脚本
            self._control = {"stop": False, "pause": False}
            self._face_task = _FaceRunTask(
                self.api, self.face_manager, self._run_total, self._control
            )
            self._face_task.step.connect(self._on_face_step)
            self._face_task.done.connect(self._on_run_done)
            self._face_task.failed.connect(self._on_face_run_failed)
            self._face_task.start()
            return
        count = self._run_total
        if not transient:
            # 瞬态下 iter-count 不激活，不能读；进度按时间步计算
            try:
                self._run_before = int(self.api.iter_count or 0)
            except Exception:  # noqa: BLE001
                self._run_before = None
        self._task = _Task(lambda: self.api.run(count))
        self._task.done.connect(self._on_run_done)
        self._task.failed.connect(self._on_run_failed)
        self._task.start()

    def _on_face_step(self, current: int):
        self._current_step = int(current)
        self._last_progress = max(self._last_progress, self._current_step)
        if self.manager is not None:
            self.manager.set_progress(
                current, self._run_total, self._run_transient
            )
        self.progress.set_status(
            current, self._run_total, self._run_transient, "running",
            self._eta_text(current),
        )

    def _on_face_run_failed(self, error: str):
        # interrupt 会阻塞到当前迭代结束，放到后台线程，避免错误处理时卡住界面
        self._interrupt_async("中断求解失败")
        self._finish_run("stopped")
        if error.startswith("SCRIPT_MODIFIED:"):
            if callable(self.on_scripts_modified):
                self.on_scripts_modified()
            else:
                self._warn("脚本已修改", "脚本已修改，需重启脚本进程")
            return
        self._warn("脚本调用失败", error)

    def _on_run_done(self, _result=None):
        state = "stopped" if self._stopped else (
            "paused" if self._paused else "done"
        )
        self._finish_run(state)

    def _on_run_failed(self, error: str):
        self._finish_run("stopped")
        self._warn("求解失败", error)

    def _finish_run(self, state: str):
        self._running = False
        self._stop_poll()
        if self.manager is not None:
            self.manager.set_solving(False)
            if state == "done":
                self.manager.set_progress(
                    self._run_total, self._run_total, self._run_transient
                )
        self._update_lock()
        current = self._run_total if state == "done" else max(
            self._last_progress, self._current_step
        )
        if state == "done":
            # 收尾的曲线补一次也放到后台线程，界面线程不再查询 Fluent
            self._refresh_charts_async(min(current, self._run_total))
        self.progress.set_status(
            min(current, self._run_total), self._run_total,
            self._run_transient, state
        )
        if state == "done":
            # 5.11：通知里的 N 用实际完成的迭代数（收敛提前结束时小于请求值）
            actual = self._run_total
            if self._run_before is not None and not self._run_transient:
                try:
                    actual = max(
                        0, int(self.api.iter_count or 0) - self._run_before
                    )
                except Exception:  # noqa: BLE001
                    actual = self._run_total
            self.solve_finished.emit(actual, self._run_transient)

    def _interrupt_async(self, title: str):
        """interrupt 会阻塞到当前迭代结束，放到后台线程避免界面卡死。"""
        task = _Task(self.api.interrupt)
        task.failed.connect(lambda msg, t=title: self._warn(t, msg))
        task.finished.connect(task.deleteLater)
        self._stop_task = task
        task.start()

    def _pause_run(self):
        if self.api is None or not self._running:
            return
        self._paused = True
        self._control["pause"] = True
        self._interrupt_async("暂停失败")

    def _stop_run(self):
        if self.api is None or not self._running:
            return
        self._stopped = True
        self._control["stop"] = True
        self._interrupt_async("停止失败")

    def _update_lock(self):
        # 5.9：求解中锁定所有会改变求解状态的操作
        locked = self._running or (
            self.manager is not None and self.manager.is_solving()
        )
        for widget in (
            self.run_btn, self.init_btn, self.import_btn, self.export_btn,
            self.iter_spin, self.dt_spin, self.step_spin,
            self.max_iter_spin, self.init_combo, self.time_combo,
        ):
            set_locked(widget, locked)
        self.pause_btn.setEnabled(self._running)
        self.stop_btn.setEnabled(self._running)

    # ---- 初始化 / 数据 ----------------------------------------------
    def _do_initialize(self):
        if self.api is None or self._running:
            return
        method = "hybrid" if self.init_combo.currentIndex() == 0 else "standard"
        self.init_btn.setEnabled(False)
        self.init_btn.setText("初始化中…")
        self.run_btn.setEnabled(False)
        self.import_btn.setEnabled(False)
        self.export_btn.setEnabled(False)

        def done(_):
            self.init_btn.setText("执行初始化")
            self._update_lock()
            # 初始化后 run-calculation 可能才激活，重新读取并隐藏提示
            self._load_values()

        def failed(error):
            self.init_btn.setText("执行初始化")
            self._update_lock()
            self._warn("初始化失败", error)

        self._task = _Task(lambda: self.api.initialize(method))
        self._task.done.connect(done)
        self._task.failed.connect(failed)
        self._task.start()

    def _import_data(self):
        if self.api is None:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "导入 data", "", DATA_FILTER
        )
        if not path:
            return
        self._run_file_task(
            lambda: self.api.read_data(path), "导入 data 失败"
        )

    def _export_data(self):
        if self.api is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 data", "case.dat", DATA_FILTER
        )
        if not path:
            return
        self._run_file_task(
            lambda: self.api.write_data(path), "导出 data 失败"
        )

    def _run_file_task(self, fn, error_title: str):
        self.import_btn.setEnabled(False)
        self.export_btn.setEnabled(False)

        def restore():
            self.import_btn.setEnabled(True)
            self.export_btn.setEnabled(True)

        def done(_):
            restore()
            self._refresh_charts()

        def failed(error):
            restore()
            self._warn(error_title, error)

        self._task = _Task(fn)
        self._task.done.connect(done)
        self._task.failed.connect(failed)
        self._task.start()

    def _show_info(self):
        if self.api is None:
            return
        info = self.api.case_info()
        case_path = self.manager.info.get("case_path", "") if self.manager else ""
        dlg = CaseInfoDialog(info, case_path, self)
        dlg.exec()

    # ---- 曲线与进度 --------------------------------------------------
    def _mass_faces(self):
        if self.face_manager is None:
            return []
        store = getattr(self.face_manager, "store", None)
        if store is None:
            return []
        return [
            {"face_id": config.face_id, "zone_id": config.zone_id}
            for config in store.items()
        ]

    def _refresh_charts_async(self, current: int):
        if self.api is None:
            return
        task = _ChartTask(self.api, self._mass_faces, current)
        task.data.connect(self._on_chart_data)
        task.finished.connect(task.deleteLater)
        self._chart_task = task
        task.start()

    def _on_chart_data(self, residual, mass):
        if self.residual_cb.isChecked():
            self.residual_chart.set_data(residual[0], residual[1])
        if self._run_transient and residual[0]:
            self.progress.set_iteration(int(residual[0][-1]))
        self.mass_hint.setVisible(not self._mass_faces())
        self.mass_chart.set_data(mass[0], mass[1])

    def _refresh_charts(self, iteration=None):
        if self.api is None:
            return
        if self.residual_cb.isChecked():
            x, series = self.api.residual_data()
            self.residual_chart.set_data(x, series)
        faces = self._mass_faces()
        self.mass_hint.setVisible(not faces)
        x, series = self.api.mass_flow_data(faces, iteration)
        self.mass_chart.set_data(x, series)

    def _start_poll(self):
        """启动后台轮询；界面线程不再直接查询 Fluent。"""
        self._stop_poll()
        if self.api is None:
            return
        task = _PollTask(self.api, self._mass_faces, self._run_transient)
        task.tick.connect(self._on_poll_tick)
        self._poll_task = task
        task.start()

    def _stop_poll(self):
        task = self._poll_task
        self._poll_task = None
        if task is None:
            return
        task.stop()
        # 不在界面线程等待：轮询可能正卡在一次 Fluent 查询里，
        # wait() 会让界面重新卡住。线程自行退出后清理。
        # 保留引用直到 finished，避免 QThread 在运行中被回收。
        self._orphan_polls.append(task)
        task.finished.connect(task.deleteLater)

    def _on_poll_tick(self, current: int, residual, mass):
        if not self._running or self.api is None:
            return
        self._on_chart_data(residual, mass)
        value = self._progress_value(current)
        self._last_progress = max(self._last_progress, value)
        if self.manager is not None:
            self.manager.set_progress(value, self._run_total, self._run_transient)
        self.progress.set_status(
            value, self._run_total, self._run_transient, "running",
            self._eta_text(value),
        )

    def _progress_value(self, raw_step: int) -> int:
        """把轮询到的原始计数换算成进度显示值。

        瞬态只用物理时间步（减去本次运行起始步号），稳态才用迭代号。
        """
        if not self._run_transient:
            return max(0, int(raw_step))
        if raw_step <= 0:
            return max(0, min(self._current_step, self._run_total))
        return max(0, min(raw_step - self._step_base, self._run_total))

    def _update_progress(self, current: int, total: int, transient: bool):
        self.progress.set_status(
            current, total, transient, "running",
            self._eta_text(current, total),
        )

    def _eta_text(self, current: int, total: int | None = None) -> str:
        total = total if total is not None else self._run_total
        if not self._running or current <= 0 or total <= 0 or current >= total:
            return ""
        elapsed = time.time() - self._started_at
        remaining = elapsed / current * (total - current)
        if remaining < 0:
            return ""
        minutes, seconds = divmod(int(remaining), 60)
        if minutes >= 60:
            hours, minutes = divmod(minutes, 60)
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _warn(self, title: str, message: str):
        NoticeDialog(title, message, self).exec()
