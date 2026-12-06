"""工作台：一眼看清引擎状态、本次计划，并能直接开跑。"""

from __future__ import annotations

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from ok.ui.qt.kit import Button, Label, theme

from app import brand
from app.catalog import display_name
from app.state import AppState, STATE_RUNNING, STATE_STOPPING
from ui.widgets import Card, Chip, StatTile, primary_button, scroll_area


class DashboardPage(QWidget):
    startRequested = Signal()
    stopRequested = Signal()
    openTasks = Signal()
    openSettings = Signal()

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        layout.addLayout(self._build_heading())
        layout.addWidget(self._build_hero())
        layout.addLayout(self._build_stats())
        layout.addWidget(self._build_plan_card())
        layout.addWidget(self._build_output_card(), 1)

        outer.addWidget(scroll_area(content))

        state.engineChanged.connect(self.refresh)
        state.planChanged.connect(self.refresh)
        state.runStateChanged.connect(lambda _state: self.refresh())
        state.logLine.connect(self._on_log)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        self._chips_for: tuple[str, ...] = ()

    # ------------------------------------------------------------------ 构建

    def _build_heading(self) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(2)
        title = Label("工作台", "display")
        subtitle = Label("选好今天的活儿，点开始，剩下的交给引擎。", "secondary")
        box.addWidget(title)
        box.addWidget(subtitle)
        return box

    def _build_hero(self) -> QWidget:
        from PySide6.QtWidgets import QFrame

        card = QFrame()
        card.setObjectName("heroCard")
        card.setMinimumHeight(132)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(16)

        text_box = QVBoxLayout()
        text_box.setSpacing(4)
        name = Label(brand.APP_NAME, "title")
        slogan = Label(brand.APP_SLOGAN, "secondary")
        desc = Label(brand.APP_DESCRIPTION, "caption")
        self.status_line = Label("正在检查引擎…", "caption")
        text_box.addWidget(name)
        text_box.addWidget(slogan)
        text_box.addWidget(desc)
        text_box.addSpacing(4)
        text_box.addWidget(self.status_line)
        layout.addLayout(text_box, 1)

        buttons = QVBoxLayout()
        buttons.setSpacing(8)
        self.start_button = primary_button("开始全自动", "play")
        self.start_button.setMinimumWidth(128)
        self.start_button.clicked.connect(self.startRequested.emit)
        self.stop_button = Button("停止", icon="stop", variant="secondary")
        self.stop_button.setMinimumWidth(128)
        self.stop_button.setVisible(False)
        self.stop_button.clicked.connect(self.stopRequested.emit)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return card

    def _build_stats(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.engine_tile = StatTile("引擎", "未连接")
        self.plan_tile = StatTile("本次计划", "— 项")
        self.account_tile = StatTile("账号实例", "—")
        row.addWidget(self.engine_tile, 1)
        row.addWidget(self.plan_tile, 1)
        row.addWidget(self.account_tile, 1)
        return row

    def _build_plan_card(self) -> QWidget:
        card = Card("本次计划", "按顺序执行")
        self.plan_hint = Label("还没有连接引擎。", "caption")
        self.plan_hint.setWordWrap(True)
        card.add(self.plan_hint)

        self.chip_row = QHBoxLayout()
        self.chip_row.setSpacing(6)
        self.chip_row.setContentsMargins(0, 0, 0, 0)
        card.add_layout(self.chip_row)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        edit = Button("调整计划", icon="tasks", variant="secondary", size="small")
        edit.clicked.connect(self.openTasks.emit)
        connect = Button("引擎设置", icon="gear", variant="subtle", size="small")
        connect.clicked.connect(self.openSettings.emit)
        actions.addWidget(edit)
        actions.addWidget(connect)
        actions.addStretch(1)
        card.add_layout(actions)
        return card

    def _build_output_card(self) -> QWidget:
        card = Card("最近输出", "来自引擎的实时日志")
        self.output = QPlainTextEdit()
        self.output.setObjectName("logView")
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(200)
        self.output.setMinimumHeight(140)
        card.add(self.output)
        card.add_stretch()
        return card

    # ------------------------------------------------------------------ 刷新

    def refresh(self) -> None:
        state = self.state
        engine = state.engine
        running = state.is_running()

        if engine is None:
            self.status_line.setText("引擎未连接：到「设置」里选择引擎安装目录，或让它自动查找。")
            self.engine_tile.set_value("未连接", "点右侧「引擎设置」")
        else:
            self.status_line.setText(
                f"引擎：{engine.root}　·　{engine.mode_label}　·　{brand.GAME_NAME} 1920×1080 窗口模式"
            )
            self.engine_tile.set_value("已连接", engine.mode_label)

        plan_count = len(state.enabled_apps())
        self.plan_tile.set_value(f"{plan_count} 项", "全自动流程")

        if engine is not None:
            self.account_tile.set_value(engine.instance_name(state.instance), "实例")

        self._refresh_chips()
        self.start_button.setEnabled(engine is not None and not running)
        self.start_button.setText("运行中…" if running else "开始全自动")
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(state.run_state != STATE_STOPPING)
        if running:
            self.status_line.setText(self._running_text())

    def _running_text(self) -> str:
        elapsed = max(0, int(time.time() - self.state.started_at)) if self.state.started_at else 0
        minutes, seconds = divmod(elapsed, 60)
        return f"引擎运行中　·　已用时 {minutes:02d}:{seconds:02d}　·　停止请点右侧按钮"

    def _refresh_chips(self) -> None:
        apps = self.state.enabled_apps()
        if tuple(apps) == self._chips_for:
            return
        self._chips_for = tuple(apps)

        while self.chip_row.count():
            item = self.chip_row.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()

        if not apps:
            self.plan_hint.setText("计划为空：到「调整计划」里勾选要跑的任务。")
            return
        self.plan_hint.setText(f"共 {len(apps)} 项，按下面的顺序执行：")
        for app_id in apps[:8]:
            self.chip_row.addWidget(Chip(display_name(app_id)))
        if len(apps) > 8:
            self.chip_row.addWidget(Chip(f"+{len(apps) - 8}"))
        self.chip_row.addStretch(1)

    def _tick(self) -> None:
        if self.state.is_running():
            self.status_line.setText(self._running_text())

    def _on_log(self, level: str, text: str) -> None:
        color = {
            "error": theme.color("danger").name(),
            "warn": theme.color("warning").name(),
            "debug": theme.color("text_tertiary").name(),
        }.get(level, theme.color("text_secondary").name())
        escaped = (
            text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        self.output.appendHtml(f'<span style="color:{color}">{escaped}</span>')

    def dispose(self) -> None:
        self._timer.stop()
