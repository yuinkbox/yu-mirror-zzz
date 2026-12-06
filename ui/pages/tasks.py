"""任务页：勾选要跑的应用，或单独启动一个助手。

开关控制「全自动流程里跑不跑」；右边的「运行」按钮只跑这一项，
跑完自动把计划恢复原样。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ok.ui.qt.kit import Button, Label, TabStrip

from app.catalog import GROUP_FILTERS, TaskSpec, display_name, tasks_in_group
from app.state import AppState
from ui.widgets import TaskRow, primary_button, scroll_area


class TasksPage(QWidget):
    runRequested = Signal(str)
    startRequested = Signal()

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._rows: dict[str, TaskRow] = {}
        self._filter = "all"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(12)

        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(Label("任务", "display"))
        heading.addWidget(Label("开关决定它是否进入全自动流程；「运行」只跑这一项。", "secondary"))
        outer.addLayout(heading)

        outer.addLayout(self._build_toolbar())

        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(14)
        outer.addWidget(scroll_area(self.list_container), 1)

        outer.addWidget(self._build_footer())

        state.planChanged.connect(self.sync_from_state)
        state.engineChanged.connect(self.sync_from_state)
        state.runStateChanged.connect(self._on_run_state)

        self.rebuild()
        self.sync_from_state()

    # ------------------------------------------------------------------ 构建

    def _build_toolbar(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)

        self.tabs = TabStrip(look="pill")
        self.tabs.blockSignals(True)
        for key, text in GROUP_FILTERS:
            self.tabs.add_tab(key, text)
        self.tabs.blockSignals(False)
        self.tabs.set_current("all")
        self.tabs.current_changed.connect(self._on_filter)
        row.addWidget(self.tabs)
        row.addStretch(1)

        select_all = Button("全选", variant="subtle", size="small")
        select_all.clicked.connect(lambda: self._bulk(True))
        clear_all = Button("清空", variant="subtle", size="small")
        clear_all.clicked.connect(lambda: self._bulk(False))
        save = Button("保存计划", icon="download", variant="secondary", size="small")
        save.clicked.connect(self._save_plan)
        row.addWidget(select_all)
        row.addWidget(clear_all)
        row.addWidget(save)
        return row

    def _build_footer(self) -> QWidget:
        from PySide6.QtWidgets import QFrame

        frame = QFrame()
        frame.setObjectName("sectionCard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(10)

        self.count_label = Label("已选 0 项", "secondary")
        row.addWidget(self.count_label)
        row.addStretch(1)

        self.start_button = primary_button("开始全自动", "play")
        self.start_button.clicked.connect(self.startRequested.emit)
        row.addWidget(self.start_button)
        return frame

    # ------------------------------------------------------------------ 列表

    def rebuild(self) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._rows.clear()

        specs = tasks_in_group(self._filter)
        for group, items in self._grouped(specs):
            self.list_layout.addWidget(self._group_header(group, len(items)))
            for spec in items:
                row = TaskRow(spec, self._is_enabled(spec.app_id))
                if spec.is_assistant:
                    row.switch.setVisible(False)
                    row.run_button.setText("启动")
                    row.setToolTip("助手是常驻功能，启动后会一直运行，直到你停止")
                row.toggled.connect(self._on_toggled)
                row.run.connect(self.runRequested.emit)
                self._rows[spec.app_id] = row
                self.list_layout.addWidget(row)
        self.list_layout.addStretch(1)
        self.sync_from_state()

    def _grouped(self, specs: list[TaskSpec]):  # noqa: ANN202 - 生成器
        current = None
        bucket: list[TaskSpec] = []
        for spec in specs:
            if spec.group != current:
                if bucket:
                    yield current, bucket
                current = spec.group
                bucket = [spec]
            else:
                bucket.append(spec)
        if bucket:
            yield current, bucket

    def _group_header(self, group: str, count: int) -> QWidget:
        from PySide6.QtWidgets import QFrame

        frame = QFrame()
        frame.setObjectName("groupCard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 6, 12, 6)
        title = Label(group, "section")
        title.setObjectName("taskGroupTitle")
        row.addWidget(title)
        row.addStretch(1)
        row.addWidget(Label(f"{count} 项", "caption"))
        return frame

    def _is_enabled(self, app_id: str) -> bool:
        return app_id in set(self.state.enabled_apps())

    def _on_filter(self, key: str) -> None:
        self._filter = key or "all"
        if not hasattr(self, "list_layout"):
            return
        self.rebuild()

    # ------------------------------------------------------------------ 交互

    def _on_toggled(self, app_id: str, checked: bool) -> None:
        self.state.toggle_app(app_id, checked)
        self._refresh_footer()

    def _bulk(self, enabled: bool) -> None:
        if enabled:
            ids = [spec.app_id for spec in tasks_in_group(self._filter) if not spec.is_assistant]
        else:
            ids = []
        self.state.set_enabled(ids)
        for app_id, row in self._rows.items():
            row.set_enabled_in_plan(app_id in set(ids))
        self._refresh_footer()

    def _save_plan(self) -> None:
        try:
            self.state.save_plan()
            self.state.notice.emit("success", "计划已保存")
        except Exception as error:  # noqa: BLE001 - 统一转成提示
            self.state.notice.emit("error", str(error))

    def sync_from_state(self) -> None:
        enabled = set(self.state.enabled_apps())
        for app_id, row in self._rows.items():
            if row.spec.is_assistant:
                continue
            row.set_enabled_in_plan(app_id in enabled)
        self._refresh_footer()

    def _refresh_footer(self) -> None:
        count = len(self.state.enabled_apps())
        self.count_label.setText(f"已选 {count} 项" + ("" if count else "　·　勾选后即可开始"))
        self.start_button.setEnabled(self.state.has_engine and count > 0 and not self.state.is_running())

    def _on_run_state(self, _state: str) -> None:
        running = self.state.is_running()
        self.start_button.setEnabled(self.state.has_engine and len(self.state.enabled_apps()) > 0 and not running)
        self.start_button.setText("运行中…" if running else "开始全自动")
        for row in self._rows.values():
            row.set_running(running)

    def select_app(self, app_id: str) -> None:
        """从别处跳过来时，把对应任务滚到可见处。"""

        row = self._rows.get(app_id)
        if row is not None:
            row.setFocus(Qt.FocusReason.OtherFocusReason)

    def dispose(self) -> None:
        pass
