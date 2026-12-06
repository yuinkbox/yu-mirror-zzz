"""主窗口外壳：左侧导航 + 顶部状态条 + 页面栈。

窗口本体用组件库的 KitWindow（原生无边框 + 系统背板），内容区是本项目自己的信息架构。
"""

from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ok.ui.qt.kit import Button, Label, theme
from ok.ui.qt.kit.icons import icon as kit_icon
from ok.ui.qt.kit.window import KitWindow

from app import brand
from app.engine import EngineError
from app.paths import icon_path
from app.state import AppState, STATE_STOPPING
from ui.motion import NavItem, slide_in
from ui.pages.about import AboutPage
from ui.pages.dashboard import DashboardPage
from ui.pages.logs import LogsPage
from ui.pages.settings import SettingsPage
from ui.pages.tasks import TasksPage
from ui.widgets import primary_button

SIDEBAR_WIDTH = 212
SECTION_RUN = "工作台"
SECTION_SYSTEM = "系统"


class Sidebar(QFrame):
    """品牌区 + 导航 + 底部引擎状态。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("appSidebar")
        self.setFixedWidth(SIDEBAR_WIDTH)

        self.nav_layout = QVBoxLayout()
        self.nav_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_layout.setSpacing(2)
        self._items: list[NavItem] = []

        brand_box = QHBoxLayout()
        brand_box.setSpacing(9)
        logo = QLabel()
        logo.setFixedSize(26, 26)
        logo.setPixmap(kit_icon("gamepad", "text", 1.6).pixmap(QSize(22, 22)))
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = Label("Yu-Mirror", "strong")
        subtitle = Label(brand.GAME_NAME, "caption")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        brand_box.addWidget(logo)
        brand_box.addLayout(title_box, 1)

        bottom = QVBoxLayout()
        bottom.setSpacing(6)
        self.engine_label = Label("引擎未连接", "caption")
        self.engine_label.setWordWrap(True)
        self.version_label = Label(f"v{brand.APP_VERSION}", "caption")
        bottom.addWidget(self.engine_label)
        bottom.addWidget(self.version_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 16, 12, 12)
        layout.setSpacing(10)
        layout.addLayout(brand_box)
        layout.addSpacing(6)
        layout.addLayout(self.nav_layout)
        layout.addStretch(1)
        layout.addLayout(bottom)

    def add_section(self, text: str) -> None:
        label = Label(text, "section")
        label.setContentsMargins(8, 10, 0, 4)
        self.nav_layout.addWidget(label)

    def add_item(self, item: NavItem) -> None:
        self._items.append(item)
        self.nav_layout.addWidget(item)

    def select(self, item: NavItem | None) -> None:
        for candidate in self._items:
            candidate.set_selected(candidate is item)


class StatusBar(QFrame):
    """顶部一条：连接状态、当前动作、主操作。"""

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.setObjectName("appStatusBar")
        self.setFixedHeight(56)

        self.dot = QLabel()
        self.dot.setFixedSize(8, 8)
        self.status_label = Label("引擎未连接", "secondary")
        self.notice_label = Label("", "caption")

        left = QHBoxLayout()
        left.setSpacing(8)
        left.addWidget(self.dot)
        left.addWidget(self.status_label)
        left.addSpacing(10)
        left.addWidget(self.notice_label)
        left.addStretch(1)

        self.stop_button = Button("停止", icon="stop", variant="secondary", size="small")
        self.stop_button.setVisible(False)
        self.start_button = primary_button("开始全自动", "play", size="small")

        right = QHBoxLayout()
        right.setSpacing(8)
        right.addWidget(self.stop_button)
        right.addWidget(self.start_button)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 0, 16, 0)
        layout.setSpacing(12)
        layout.addLayout(left, 1)
        layout.addLayout(right)

        self._notice_timer = QTimer(self)
        self._notice_timer.setSingleShot(True)
        self._notice_timer.timeout.connect(lambda: self.notice_label.setText(""))

    def show_notice(self, level: str, text: str) -> None:
        color = theme.color("danger" if level == "error" else ("warning" if level == "warn" else "text_tertiary")).name()
        self.notice_label.setStyleSheet(f"color: {color};")
        self.notice_label.setText(text)
        self._notice_timer.start(6000)

    def refresh(self) -> None:
        state = self.state
        running = state.is_running()
        if state.detecting:
            message, color = "正在查找引擎…", "#A1A1AA"
        elif state.engine is None:
            message, color = "引擎未连接", "#A1A1AA"
        elif running:
            elapsed = max(0, int(time.time() - state.started_at)) if state.started_at else 0
            minutes, seconds = divmod(elapsed, 60)
            label = "正在停止…" if state.run_state == STATE_STOPPING else "运行中"
            message = f"{label}　·　已用时 {minutes:02d}:{seconds:02d}"
            color = "#22C55E" if state.run_state != STATE_STOPPING else "#EAB308"
        else:
            message = f"就绪　·　计划 {len(state.enabled_apps())} 项"
            color = "#22C55E"

        self.status_label.setText(message)
        self.dot.setStyleSheet(f"border-radius: 4px; background: {color};")
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(state.run_state != STATE_STOPPING)
        self.start_button.setEnabled(state.engine is not None and not running)
        self.start_button.setText("运行中…" if running else "开始全自动")


class AppWindow(KitWindow):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._pages: dict[str, QWidget] = {}
        self._nav: dict[str, NavItem] = {}

        self.setObjectName("appRoot")
        self.setWindowTitle(brand.window_title())
        icon_file = icon_path()
        if icon_file.is_file():
            self.setWindowIcon(QIcon(str(icon_file)))

        self.sidebar = Sidebar()
        self.stack = QStackedWidget()
        self.stack.setObjectName("appStack")
        self.status_bar = StatusBar(state)

        self.dashboard = DashboardPage(state)
        self.tasks_page = TasksPage(state)
        self.logs_page = LogsPage(state)
        self.settings_page = SettingsPage(state)
        self.about_page = AboutPage()

        self.sidebar.add_section(SECTION_RUN)
        self._add_page("dashboard", "工作台", "grid", self.dashboard)
        self._add_page("tasks", "任务", "tasks", self.tasks_page)
        self._add_page("logs", "日志", "terminal", self.logs_page)
        self.sidebar.add_section(SECTION_SYSTEM)
        self._add_page("settings", "设置", "gear", self.settings_page)
        self._add_page("about", "关于", "info", self.about_page)

        content = QVBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        content.addWidget(self.status_bar)
        content.addWidget(self.stack, 1)
        content_holder = QWidget()
        content_holder.setObjectName("appContent")
        content_holder.setLayout(content)

        body_layout = QHBoxLayout(self.body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)
        body_layout.addWidget(self.sidebar)
        body_layout.addWidget(content_holder, 1)

        theme.install(self)
        self._wire()
        self._restore_geometry()
        self.switch_to(self.state.settings.start_page if self.state.settings.start_page in self._pages else "dashboard")
        self._sync_chrome()

        self._clock = QTimer(self)
        self._clock.setInterval(1000)
        self._clock.timeout.connect(self._tick)
        self._clock.start()

    # ------------------------------------------------------------------ 构建

    def _add_page(self, key: str, text: str, icon_name: str, page: QWidget) -> None:
        item = NavItem(key, text, icon_name)
        item.clicked.connect(lambda target=key: self.switch_to(target))
        self.sidebar.add_item(item)
        self._nav[key] = item
        self._pages[key] = page
        self.stack.addWidget(page)

    def _wire(self) -> None:
        state = self.state

        self.dashboard.startRequested.connect(self.start_run)
        self.dashboard.stopRequested.connect(self.stop_run)
        self.dashboard.openTasks.connect(lambda: self.switch_to("tasks"))
        self.dashboard.openSettings.connect(lambda: self.switch_to("settings"))

        self.tasks_page.startRequested.connect(self.start_run)
        self.tasks_page.runRequested.connect(self.start_single)

        self.settings_page.themeChangeRequested.connect(self.apply_theme)

        self.status_bar.start_button.clicked.connect(self.start_run)
        self.status_bar.stop_button.clicked.connect(self.stop_run)

        state.runStateChanged.connect(lambda _value: self._sync_chrome())
        state.engineChanged.connect(self._sync_chrome)
        state.planChanged.connect(self._sync_chrome)
        state.detectingChanged.connect(lambda _value: self._sync_chrome())
        state.notice.connect(self.status_bar.show_notice)
        state.notice.connect(self._on_notice)

    # ------------------------------------------------------------------ 动作

    def start_run(self) -> None:
        try:
            self.state.start()
        except EngineError as error:
            self.status_bar.show_notice("error", str(error))
            return
        self.switch_to("logs")
        self._sync_chrome()

    def start_single(self, app_id: str) -> None:
        if self.state.is_running():
            self.status_bar.show_notice("warn", "引擎已经在运行了")
            return
        try:
            self.state.start(single_app=app_id)
        except EngineError as error:
            self.status_bar.show_notice("error", str(error))
            return
        self.switch_to("logs")
        self._sync_chrome()

    def stop_run(self) -> None:
        self.state.stop()
        self._sync_chrome()

    def apply_theme(self, dark: bool) -> None:
        from app import theme as theme_module

        theme_module.apply(dark)
        theme.install(self)
        for page in self._pages.values():
            page.update()
            page.style().unpolish(page)
            page.style().polish(page)
        self.update()

    def switch_to(self, key: str) -> None:
        page = self._pages.get(key)
        item = self._nav.get(key)
        if page is None:
            return
        changed = self.stack.currentWidget() is not page
        self.sidebar.select(item)
        self.stack.setCurrentWidget(page)
        if changed:
            # 只移动、不做整页透明度动画：整页 opacity effect 一旦没跑起来就是一片黑
            slide_in(self.stack, 14, 180)
        page.update()

    def _on_notice(self, level: str, text: str) -> None:
        if level == "error":
            self.state.log(text, "error")

    def _tick(self) -> None:
        if self.state.is_running():
            self.status_bar.refresh()

    def _sync_chrome(self) -> None:
        engine = self.state.engine
        if engine is None:
            self.sidebar.engine_label.setText("引擎未连接")
        else:
            name = engine.instance_name(self.state.instance)
            self.sidebar.engine_label.setText(f"引擎已连接 · {name}")
        self.status_bar.refresh()
        self.dashboard.refresh()

    # ------------------------------------------------------------------ 窗口

    def _restore_geometry(self) -> None:
        geometry = self.state.settings.geometry
        self.setMinimumSize(1000, 680)
        if isinstance(geometry, list) and len(geometry) == 4:
            self.setGeometry(*[int(value) for value in geometry])
        else:
            self.resize(1200, 800)
            screen = self.screen()
            if screen is not None:
                area = screen.availableGeometry()
                self.move(area.center() - self.rect().center())

    def _save_geometry(self) -> None:
        rect = self.geometry()
        self.state.settings.update(geometry=[rect.x(), rect.y(), rect.width(), rect.height()])

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if self.state.is_running():
            answer = QMessageBox.question(
                self,
                "引擎还在运行",
                "现在退出会先停止引擎。要继续吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        self._save_geometry()
        self._clock.stop()
        for page in self._pages.values():
            dispose = getattr(page, "dispose", None)
            if callable(dispose):
                try:
                    dispose()
                except Exception:  # noqa: BLE001 - 退出路径不阻塞
                    pass
        self.state.shutdown()
        super().closeEvent(event)
