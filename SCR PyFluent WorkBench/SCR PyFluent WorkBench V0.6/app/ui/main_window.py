# -*- coding: utf-8 -*-
"""主窗口骨架（设计文档 5.5 / 5.7.2 / 5.8 / 4.6.2 / 4.7）。

左导航 200px + 右侧主工作区；导航四项固定：求解器 / 面活动配置 / 第三方插件 / 设置。
「连接」子界面不在导航列表中，仅点击左上角品牌区进入（4.7.1）。
5.8：自绘标题栏 + 8 方位缩放，不使用系统边框。
"""
from pathlib import Path

from PySide6.QtCore import (
    Property, QEasingCurve, QEvent, QPropertyAnimation, QRect, Qt, QTimer,
    Signal,
)
from PySide6.QtGui import QAction, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QMenuBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import fluent_session, project_file, settings_store
from app.face_config import FaceStore
from app.face_manager import FaceManager
from app.session_manager import SessionState
from app.ui import theme
from app.ui.brand_area import BrandArea
from app.ui.connection_page import ConnectionPage
from app.ui.face_page import FacePage
from app.ui.keepalive import keep_alive
from app.ui.locks import LockHintFilter
from app.ui.plugin_host import PluginHost
from app.ui.plugin_page import PluginPage
from app.ui.plugin_widgets import MenuHandle
from app.ui.settings_page import SettingsPage
from app.ui.solver_page import NoticeDialog, SolverPage
from app.ui.title_bar import ResizeGrip, TitleBar
from app.ui.tray import SolvingCloseDialog, TrayIcon

NAV_W = 200
NAV_ITEMS = ["求解器", "面活动配置", "第三方插件", "设置"]
GRIP = 6        # 边缘缩放手柄厚度
CORNER = 12     # 角落缩放手柄边长
GRIP_NAMES = [
    "left", "right", "top", "bottom",
    "top_left", "top_right", "bottom_left", "bottom_right",
]


class NavButton(QWidget):
    """导航项：选中态 = 淡蓝底 + 左侧 3px 品牌蓝条（高等于行高）。

    5.6：选中态淡蓝底与蓝条 120ms 淡入；减弱动效时立即切换。
    """

    clicked = Signal(str)

    def __init__(self, text: str, selected: bool = False):
        super().__init__()
        self._text = text
        self._selected = selected
        self._fade = 1.0 if selected else 0.0
        self._anim = QPropertyAnimation(self, b"fade", self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)

    def _get_fade(self) -> float:
        return self._fade

    def _set_fade(self, value: float):
        self._fade = value
        self.update()

    fade = Property(float, _get_fade, _set_fade)

    def set_selected(self, selected: bool):
        self._selected = selected
        target = 1.0 if selected else 0.0
        if abs(target - self._fade) < 1e-3:
            return
        if settings_store.get("reduce_motion", False):
            self._set_fade(target)
            return
        self._anim.stop()
        self._anim.setStartValue(self._fade)
        self._anim.setEndValue(target)
        self._anim.start()

    def mouseReleaseEvent(self, event):
        self.clicked.emit(self._text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self._fade > 0.01:
            alpha = int(255 * self._fade)
            p.setPen(Qt.NoPen)
            p.setBrush(theme.qcolor(theme.SELECTED_BG, alpha))
            p.drawRoundedRect(self.rect().adjusted(8, 4, -8, -4), 8, 8)
            p.setPen(QPen(theme.qcolor(theme.BRAND_HEX, alpha), 3))
            p.drawLine(8, 4, 8, self.height() - 5)
        font = QFont(theme.UI_FAMILY)
        font.setPixelSize(theme.FONT_BODY)
        p.setFont(font)
        color = theme.TEXT_MAIN if self._selected else theme.TEXT_DIM
        p.setPen(theme.qcolor(color))
        p.drawText(
            QRect(24, 0, self.width() - 24, self.height()),
            Qt.AlignVCenter,
            self._text,
        )


class MainWindow(QWidget):

    def __init__(self, manager=None, registry=None):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("SCR PyFluent WorkBench")
        # 5.8：自绘标题栏，去掉系统边框
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        self.setMinimumSize(1080, 640)
        self.resize(1200, 720)
        # 背景样式统一写在应用级 QSS 里（见 main._build_qss）。
        # 此处不得用裸 `background:` 控件样式表：Qt 中控件级样式表优先级高于应用级，
        # 会连同子控件一起被染白，导致 #primary 按钮的蓝底被覆盖成白底白字。

        self.manager = manager
        self.registry = registry
        self.plugin_page = None
        self.face_store = FaceStore(self)
        try:
            timeout = float(settings_store.get("script_call_timeout", 10) or 10)
        except (TypeError, ValueError):
            timeout = 10.0
        self.face_manager = FaceManager(
            self.face_store, call_timeout=timeout, parent=self
        )
        self.face_page = None
        self.settings_page = None
        self.project_path = ""
        self.project_fluent_path = ""
        self._maximized_manual = False
        self._normal_geometry = None
        self._nav_buttons = []
        self._grips = {}
        self._force_close = False
        self.current_page = NAV_ITEMS[0]
        self._build_ui()
        self._build_tray()
        self.solver_page.solve_finished.connect(self._on_solve_finished)
        # 5.9：禁用控件不接收鼠标事件，锁定提示需全局过滤光标位置
        self._lock_hint = LockHintFilter(self)
        QApplication.instance().installEventFilter(self._lock_hint)
        if manager is not None:
            self.bind_manager(manager)
        keep_alive(self)   # 防局部变量 GC 连带销毁 C++ 窗口

    # ---- 构建 --------------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        # 无边框窗口首次显示时，Windows 可能把第一次点击用于激活窗口，
        # 导致导航按钮要点两次；映射完成后再主动抢一次前台焦点。
        QTimer.singleShot(0, self._ensure_foreground)

    def _ensure_foreground(self):
        if self.isVisible():
            self.raise_()
            self.activateWindow()
            self.setFocus()

    def _build_ui(self):
        self.title_bar = TitleBar("SCR PyFluent WorkBench", self)
        self.title_bar.minimize_requested.connect(self.showMinimized)
        self.title_bar.maximize_requested.connect(self._toggle_maximized)
        self.title_bar.close_requested.connect(self.close)

        self.brand = BrandArea()
        self.brand.clicked.connect(self.show_connection_page)

        nav_layout = QVBoxLayout()
        nav_layout.setContentsMargins(0, 8, 0, 8)
        nav_layout.setSpacing(4)
        nav_layout.addWidget(self.brand)
        for name in NAV_ITEMS:
            btn = NavButton(name, selected=(name == self.current_page))
            btn.clicked.connect(self._switch_page)
            self._nav_buttons.append(btn)
            nav_layout.addWidget(btn)
        nav_layout.addStretch(1)

        nav = QWidget(self)
        nav.setObjectName("nav")
        nav.setFixedWidth(NAV_W)
        nav.setLayout(nav_layout)

        # 四个导航页 + 连接子界面（不在导航列表，只能从品牌区进入）
        self.stack = QStackedWidget()
        self.pages = {}
        self.solver_page = None
        for name in NAV_ITEMS:
            if name == "第三方插件" and self.registry is not None:
                page = PluginPage(self.registry)
                self.plugin_page = page
            elif name == "求解器":
                page = SolverPage()
                self.solver_page = page
            elif name == "面活动配置":
                page = FacePage(self.face_store)
                self.face_page = page
            elif name == "设置":
                page = SettingsPage(self.face_manager)
                self.settings_page = page
            else:
                page = QWidget()
            page.setObjectName("page")
            self.pages[name] = page
            self.stack.addWidget(page)
        self.connection_page = ConnectionPage()
        self.stack.addWidget(self.connection_page)
        self.stack.setCurrentWidget(self.pages[self.current_page])

        # 6.5：主工作区面板 / 按钮 / 状态区的宿主，嵌入求解器页顶部
        self.plugin_host = PluginHost(self)
        self.solver_page.add_plugin_host(self.plugin_host)
        if self.registry is not None:
            self.registry.attach_host(self.plugin_host)

        content = QWidget(self)
        content.setObjectName("content")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.stack)

        # 工程菜单（7.4）+ 插件菜单项（6.5）
        self.menu_bar = QMenuBar(self)
        self._plugin_menus = {}
        self.project_menu = self.menu_bar.addMenu("工程")
        self.new_project_action = QAction("新建工程", self)
        self.new_project_action.setShortcut("Ctrl+N")
        self.new_project_action.triggered.connect(self.new_project)
        self.save_project_action = QAction("保存工程", self)
        self.save_project_action.setShortcut("Ctrl+S")
        self.save_project_action.triggered.connect(self.save_project)
        self.save_as_action = QAction("另存为…", self)
        self.save_as_action.setShortcut("Ctrl+Shift+S")
        self.save_as_action.triggered.connect(self.save_project_as)
        self.project_menu.addAction(self.new_project_action)
        self.project_menu.addSeparator()
        self.project_menu.addAction(self.save_project_action)
        self.project_menu.addAction(self.save_as_action)
        self.menu_bar.setVisible(True)
        content_layout.insertWidget(0, self.menu_bar)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(nav)
        body.addWidget(content, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.title_bar)
        layout.addLayout(body, 1)
        self._build_grips()

    # ---- 标题栏与缩放（5.8）------------------------------------------
    def is_window_maximized(self) -> bool:
        """是否处于最大化（含手动按可用区域最大化的状态）。"""
        return self._maximized_manual or self.isMaximized()

    def restore_from_maximized(self):
        """从最大化还原到之前的窗口位置与大小。"""
        if self.isMaximized():
            self.showNormal()
        if self._maximized_manual:
            self._maximized_manual = False
            if self._normal_geometry is not None:
                self.setGeometry(self._normal_geometry)
        self.title_bar.set_maximized(False)
        self._layout_grips()

    def _toggle_maximized(self):
        """无边框窗口最大化。

        不能用 showMaximized()：无边框窗口在 Windows 上会铺满整块屏幕、
        盖住任务栏。这里改为按屏幕可用区域（availableGeometry）手动最大化，
        恢复时回到最大化前的窗口位置与大小。
        """
        if self.is_window_maximized():
            self.restore_from_maximized()
            return
        self._normal_geometry = self.geometry()
        self._maximized_manual = True
        screen = self.screen() or QApplication.primaryScreen()
        if screen is not None:
            self.setGeometry(screen.availableGeometry())
        self.title_bar.set_maximized(True)
        self._layout_grips()

    def _build_grips(self):
        for name in GRIP_NAMES:
            self._grips[name] = ResizeGrip(name, self)
        self._layout_grips()

    def _layout_grips(self):
        if not self._grips:
            return
        w, h = self.width(), self.height()
        g, c = GRIP, CORNER
        geo = {
            "left": QRect(0, c, g, max(0, h - 2 * c)),
            "right": QRect(w - g, c, g, max(0, h - 2 * c)),
            "top": QRect(c, 0, max(0, w - 2 * c), g),
            "bottom": QRect(c, h - g, max(0, w - 2 * c), g),
            "top_left": QRect(0, 0, c, c),
            "top_right": QRect(w - c, 0, c, c),
            "bottom_left": QRect(0, h - c, c, c),
            "bottom_right": QRect(w - c, h - c, c, c),
        }
        hidden = self._maximized_manual or self.isMaximized() or self.isFullScreen()
        for name, rect in geo.items():
            grip = self._grips[name]
            grip.setGeometry(rect)
            grip.setVisible(not hidden)
            if not hidden:
                grip.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_grips()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self.title_bar.set_maximized(
                self._maximized_manual or self.isMaximized()
            )
            self._layout_grips()

    def _build_tray(self):
        self.tray = TrayIcon(self)
        self.tray.show_requested.connect(self._restore_from_tray)
        self.tray.disconnect_requested.connect(self._disconnect)
        self.tray.quit_requested.connect(self.request_full_close)
        self.tray.show()

    # ---- 会话绑定 ----------------------------------------------------
    def bind_manager(self, manager):
        self.manager = manager
        manager.state_changed.connect(self._on_state_changed)
        manager.reconnect_progress.connect(self.brand.set_reconnect_progress)
        manager.progress_changed.connect(self._on_progress)
        manager.solving_changed.connect(self._on_solving)
        if self.registry is not None:
            self.registry.bind_manager(manager)
        if self.solver_page is not None and self.solver_page.manager is not manager:
            self.solver_page.bind_manager(manager)
        self.face_manager.bind_manager(manager)
        if self.face_page is not None:
            self.face_page.bind_manager(manager, self.face_manager)
        if self.settings_page is not None:
            self.settings_page.bind_manager(manager)
        if self.solver_page is not None:
            self.solver_page.bind_face_manager(self.face_manager)
            self.solver_page.on_scripts_modified = (
                self.face_page.prompt_modified_scripts
                if self.face_page is not None else None
            )
        self.connection_page.toggle_requested.connect(self._on_toggle)
        self.connection_page.reconnect_target.connect(
            lambda t: manager.begin_reconnect()
        )
        if manager.info:
            self.brand.set_version(manager.info.get("version", "—"))
            self.connection_page.set_info(manager.info)
        self._on_state_changed(manager.state.value)

    def _on_solving(self, solving: bool):
        # 5.9：求解中锁定插件开关与刷新
        if self.plugin_page is not None:
            self.plugin_page.set_solving(solving)
        if self.face_page is not None:
            self.face_page.set_solving(solving)
        if self.settings_page is not None:
            self.settings_page.set_solving(solving)
        self._update_project_actions()

    def _on_solve_finished(self, count: int, transient: bool):
        # 5.11：求解完成系统通知（求解中不叠加托盘徽标）
        unit = "个时间步" if transient else "次迭代"
        self.tray.notify("求解完成", f"共 {count} {unit}")

    def _on_state_changed(self, value: str):
        state = SessionState(value)
        # 先写 info 再渲染状态：芯片在 set_state 内即时生成
        if state == SessionState.ACTIVE and self.manager is not None:
            self.connection_page.set_info(self.manager.info)
            self.brand.set_version(self.manager.info.get("version", "—"))
        self.brand.set_state(state)
        # 4.7.5：只有活跃态显示求解进度，其余一律空闲显示
        self.brand.set_progress_text(
            self.manager.progress_text()
            if (self.manager and state == SessionState.ACTIVE) else "- / -"
        )
        self.connection_page.set_state(
            state, self.manager.is_solving() if self.manager else False
        )
        self.tray.set_state(value)
        if self.plugin_page is not None:
            self.plugin_page.set_solving(
                self.manager.is_solving() if self.manager else False
            )
        self._update_project_actions()

    def _on_progress(self, current: int, total: int, is_transient: bool):
        self.brand.set_progress_text(
            f"{current} / {total}" if total else "- / -"
        )

    def _on_toggle(self):
        if self.manager is None:
            return
        if self.manager.state == SessionState.ACTIVE:
            self._disconnect()
        else:
            self.manager.manual_reconnect()

    def _disconnect(self):
        if self.manager is not None and self.manager.state == SessionState.ACTIVE:
            self.manager.close_session()

    # ---- 导航 --------------------------------------------------------
    def _switch_page(self, name: str):
        self.current_page = name
        self.stack.setCurrentWidget(self.pages[name])
        for btn in self._nav_buttons:
            btn.set_selected(btn._text == name)

    def show_connection_page(self):
        """4.7.1：仅品牌区可进入连接子界面。"""
        self.stack.setCurrentWidget(self.connection_page)
        for btn in self._nav_buttons:
            btn.set_selected(False)

    # ---- 插件菜单（6.5）----------------------------------------------
    def add_plugin_menu(self, label: str, items: list) -> MenuHandle:
        menu = self._plugin_menus.get(label)
        if menu is None:
            menu = self.menu_bar.addMenu(label)
            self._plugin_menus[label] = menu
        self.menu_bar.setVisible(True)
        actions = []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text", "")).strip()
            if not text:
                continue
            action = QAction(text, self)
            callback = item.get("on_click")
            if callable(callback):
                action.triggered.connect(lambda _=False, f=callback: f())
            else:
                action.setEnabled(False)
            menu.addAction(action)
            actions.append(action)
        return MenuHandle(
            menu, actions, on_empty=lambda: self._cleanup_plugin_menu(label)
        )

    def _cleanup_plugin_menu(self, label: str):
        """插件禁用后移除空菜单；工程菜单始终保留菜单栏。"""
        menu = self._plugin_menus.get(label)
        if menu is not None and not menu.actions():
            self.menu_bar.removeAction(menu.menuAction())
            self._plugin_menus.pop(label, None)

    # ---- 工程文件（7.4）----------------------------------------------
    def _case_ready(self) -> bool:
        if self.manager is None or self.manager.state != SessionState.ACTIVE:
            return False
        loaded = self.manager.info.get("case_loaded")
        if loaded is None and self.manager.session is not None:
            try:
                loaded = fluent_session.has_case(self.manager.session)
            except Exception:  # noqa: BLE001
                loaded = False
        return bool(loaded)

    def _update_project_actions(self):
        solving = self.manager.is_solving() if self.manager else False
        ready = self._case_ready()
        self.new_project_action.setEnabled(not solving)
        self.save_project_action.setEnabled(ready)
        self.save_as_action.setEnabled(ready)

    def _set_project_path(self, path: str):
        self.project_path = path
        if path:
            text = f"SCR PyFluent WorkBench — {Path(path).stem}"
        else:
            text = "SCR PyFluent WorkBench"
        self.setWindowTitle(text)
        self.title_bar.set_title(text)

    def new_project(self):
        if self.manager is not None and self.manager.is_solving():
            self._notice("无法新建工程", "求解进行中，请先停止求解")
            return
        self.face_manager.shutdown()
        self.face_store.clear()
        if self.solver_page is not None:
            self.solver_page.apply_project_settings(
                project_file.default_solver_settings()
            )
            self.solver_page.reset_panels()
        self._set_project_path("")
        self.project_fluent_path = ""
        settings_store.set_value("last_project", "")

    def save_project(self):
        if not self._case_ready():
            self._notice("无法保存工程", "请先连接 Fluent 并加载算例")
            return
        if not self.project_path:
            self.save_project_as()
            return
        self._write_project(self.project_path)

    def save_project_as(self):
        if not self._case_ready():
            self._notice("无法保存工程", "请先连接 Fluent 并加载算例")
            return
        start = self.project_path or str(Path.home() / "未命名工程.pfwb")
        path, _ = QFileDialog.getSaveFileName(
            self, "工程另存为", start, project_file.FILE_FILTER
        )
        if not path:
            return
        self._write_project(project_file.ensure_suffix(path))

    def _write_project(self, path: str):
        case_path = ""
        if self.manager is not None:
            case_path = (self.manager.info or {}).get("case_path", "")
        # 记忆的是 FLU 文件夹；若定位到的是 .cas 文件，取其所在目录
        data = project_file.build(
            project_file.folder_of(case_path),
            self.face_store.to_list(),
            self.solver_page.project_settings()
            if self.solver_page is not None else {},
        )
        try:
            project_file.write(path, data)
        except project_file.ProjectError as exc:
            self._notice("保存工程失败", str(exc))
            return
        self._set_project_path(path)
        self.project_fluent_path = data["fluent_project"]
        settings_store.set_value("last_project", path)

    def load_project(self, path: str) -> bool:
        if self.manager is not None and self.manager.is_solving():
            self._notice("无法加载工程", "求解进行中，请先停止求解")
            return False
        try:
            data = project_file.read(path)
        except project_file.ProjectError as exc:
            self._notice("加载工程失败", str(exc))
            return False
        self.face_manager.shutdown()
        self.face_store.load(data.get("face_configs") or [])
        if self.solver_page is not None:
            self.solver_page.apply_project_settings(data.get("solver") or {})
            self.solver_page.reset_panels()
        self._set_project_path(str(path))
        self.project_fluent_path = project_file.folder_of(
            str(data.get("fluent_project") or "")
        )
        settings_store.set_value("last_project", str(path))
        return True

    def load_last_project(self) -> bool:
        path = settings_store.get("last_project", "")
        if not path or not Path(path).is_file():
            return False
        return self.load_project(path)

    def _notice(self, title: str, message: str):
        NoticeDialog(title, message, self).exec()

    # ---- 关闭（4.6.2 / 4.6.3）----------------------------------------
    def _restore_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self._force_close:
            event.accept()
            return
        event.ignore()
        solving = self.manager.is_solving() if self.manager else False
        behavior = settings_store.get("close_behavior", "tray")

        if solving:
            # 4.6.3：求解中执行完整关闭前必须确认
            dlg = SolvingCloseDialog(self)
            dlg.exec()
            if dlg.choice == "tray":
                self._minimize_to_tray()
                return
            if dlg.choice == "cancel":
                return
            self.request_full_close()
            return

        if behavior == "tray":
            self._minimize_to_tray()
            return
        self.request_full_close()

    def _minimize_to_tray(self):
        self.hide()
        self.tray.show_once_hint()

    def request_full_close(self):
        """完整关闭：按归属决定杀进程或只断连（4.6.4）。"""
        self._force_close = True
        self.face_manager.shutdown()   # 7.3.7：关闭软件时终止脚本 worker
        if self.manager is not None:
            self.manager.close_session(on_done=QApplication.quit)
        else:
            QApplication.quit()
