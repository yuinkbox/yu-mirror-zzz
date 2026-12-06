"""设置页：引擎位置、运行参数、界面与计划维护。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ok.ui.qt.kit import Button, Label, Switch

from app.catalog import DEFAULT_PLAN
from app.engine import EngineError
from app.settings import POWER_LABELS
from app.state import AppState
from ui.widgets import Card, KeyValueRow, scroll_area

POWER_ORDER = ("none", "close", "shutdown", "sleep", "hibernate")


class SettingsPage(QWidget):
    themeChangeRequested = Signal(bool)

    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(Label("设置", "display"))
        heading.addWidget(Label("改动即时保存；识别、按键这类游戏内配置请到引擎自己的界面里改。", "secondary"))
        layout.addLayout(heading)

        layout.addWidget(self._build_engine_card())
        layout.addWidget(self._build_run_card())
        layout.addWidget(self._build_ui_card())
        layout.addWidget(self._build_plan_card())
        layout.addStretch(1)

        outer.addWidget(scroll_area(content))

        state.engineChanged.connect(self.sync_from_state)
        self.sync_from_state()

    # ------------------------------------------------------------------ 引擎

    def _build_engine_card(self) -> QWidget:
        card = Card("引擎", "自动化能力的来源")

        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        self.path_edit = QLineEdit()
        self.path_edit.setObjectName("pathEdit")
        self.path_edit.setPlaceholderText(r"例如 D:\Games\ZenlessZoneZero-Auto")
        self.path_edit.setText(self.state.settings.engine_path)
        self.path_edit.editingFinished.connect(self._on_path_edited)
        line.addWidget(self.path_edit, 1)

        browse = Button("浏览", icon="folder", variant="secondary", size="small")
        browse.clicked.connect(self._browse)
        detect = Button("自动查找", icon="search", variant="secondary", size="small")
        detect.clicked.connect(self._auto_detect)
        line.addWidget(browse)
        line.addWidget(detect)
        card.add(row)

        self.engine_hint = Label("尚未连接引擎。", "caption")
        self.engine_hint.setWordWrap(True)
        card.add(self.engine_hint)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.open_engine = Button("引擎目录", icon="export", variant="subtle", size="small")
        self.open_engine.clicked.connect(self.state.open_engine_folder)
        self.open_config = Button("配置目录", icon="code", variant="subtle", size="small")
        self.open_config.clicked.connect(self.state.open_engine_config)
        disconnect = Button("断开", icon="x", variant="subtle", size="small")
        disconnect.clicked.connect(self.state.detach_engine)
        actions.addWidget(self.open_engine)
        actions.addWidget(self.open_config)
        actions.addStretch(1)
        actions.addWidget(disconnect)
        card.add_layout(actions)
        return card

    def _on_path_edited(self) -> None:
        text = self.path_edit.text().strip()
        if not text:
            return
        if text == self.state.settings.engine_path and self.state.has_engine:
            return
        self._connect(text)

    def _connect(self, path: str) -> None:
        try:
            self.state.use_engine(path)
            self.state.notice.emit("success", "引擎已连接")
        except EngineError as error:
            self.state.notice.emit("error", str(error))
        self.sync_from_state()

    def _browse(self) -> None:
        start = self.state.settings.engine_path or str(Path.home())
        chosen = QFileDialog.getExistingDirectory(self, "选择引擎安装目录", start)
        if chosen:
            self.path_edit.setText(chosen)
            self._connect(chosen)

    def _auto_detect(self) -> None:
        self.state.auto_detect()

    # ------------------------------------------------------------------ 运行

    def _build_run_card(self) -> QWidget:
        card = Card("运行", "只影响本软件拉起引擎时传的参数")

        self.instance_box = QComboBox()
        self.instance_box.currentIndexChanged.connect(self._on_instance_changed)
        card.add(KeyValueRow("账号实例", self.instance_box, "不确定就选「跟随引擎当前账号」。"))

        self.power_box = QComboBox()
        for key in POWER_ORDER:
            self.power_box.addItem(POWER_LABELS[key], key)
        self.power_box.currentIndexChanged.connect(self._on_power_changed)
        card.add(KeyValueRow("运行结束后", self.power_box, "关机/睡眠/休眠会先关闭游戏再执行。"))

        self.delay_box = QSpinBox()
        self.delay_box.setRange(0, 600)
        self.delay_box.setSuffix(" 秒")
        self.delay_box.setValue(self.state.settings.shutdown_delay)
        self.delay_box.valueChanged.connect(self._on_delay_changed)
        card.add(KeyValueRow("关机延迟", self.delay_box, "给引擎留出收尾时间，默认 60 秒。"))
        return card

    def _refresh_instances(self) -> None:
        self.instance_box.blockSignals(True)
        self.instance_box.clear()
        self.instance_box.addItem("跟随引擎当前账号", "")
        engine = self.state.engine
        if engine is not None:
            for item in engine.instance_choices():
                label = f"{item.name}（实例 {item.idx:02d}）"
                self.instance_box.addItem(label, str(item.idx))
        target = self.state.settings.instance
        index = self.instance_box.findData(target)
        self.instance_box.setCurrentIndex(max(0, index))
        self.instance_box.blockSignals(False)

    def _on_instance_changed(self, _index: int) -> None:
        value = self.instance_box.currentData() or ""
        self.state.settings.update(instance=value)
        self.state.reload_plan()
        self.state.engineChanged.emit()

    def _on_power_changed(self, _index: int) -> None:
        value = self.power_box.currentData() or "none"
        self.state.settings.update(power_action=value)
        self.delay_box.setEnabled(value == "shutdown")

    def _on_delay_changed(self, value: int) -> None:
        self.state.settings.update(shutdown_delay=int(value))

    # ------------------------------------------------------------------ 界面

    def _build_ui_card(self) -> QWidget:
        card = Card("界面", "")
        self.dark_switch = Switch(self.state.settings.dark)
        self.dark_switch.toggled.connect(self._on_dark_changed)
        card.add(KeyValueRow("深色模式", self.dark_switch, "切换后立即生效。"))

        self.auto_detect_switch = Switch(self.state.settings.auto_detect)
        self.auto_detect_switch.toggled.connect(
            lambda checked: self.state.settings.update(auto_detect=bool(checked))
        )
        card.add(KeyValueRow("启动时自动查找引擎", self.auto_detect_switch, "找不到可以手动指定目录。"))
        return card

    def _on_dark_changed(self, checked: bool) -> None:
        self.state.settings.update(dark=bool(checked))
        self.themeChangeRequested.emit(bool(checked))

    # ------------------------------------------------------------------ 计划

    def _build_plan_card(self) -> QWidget:
        card = Card("计划维护", "计划文件由引擎读取，本软件只改其中「跑哪些」和顺序")
        hint = Label(
            "「重置为默认」只改本软件管理的两个键，引擎里的其它配置（账号、按键、识别模型）不会被动。",
            "caption",
        )
        hint.setWordWrap(True)
        card.add(hint)

        row = QHBoxLayout()
        row.setSpacing(8)
        reload_button = Button("重新读取", icon="refresh", variant="secondary", size="small")
        reload_button.clicked.connect(self._reload_plan)
        reset = Button("重置为默认", icon="reset", variant="subtle", size="small")
        reset.clicked.connect(self._reset_plan)
        row.addWidget(reload_button)
        row.addWidget(reset)
        row.addStretch(1)
        card.add_layout(row)
        return card

    def _reload_plan(self) -> None:
        self.state.reload_plan()
        self.state.notice.emit("info", "已重新读取计划")

    def _reset_plan(self) -> None:
        self.state.set_enabled(DEFAULT_PLAN)
        try:
            self.state.save_plan()
            self.state.notice.emit("success", "计划已重置为默认")
        except EngineError as error:
            self.state.notice.emit("error", str(error))

    # ------------------------------------------------------------------ 同步

    def sync_from_state(self) -> None:
        engine = self.state.engine
        if engine is None:
            self.engine_hint.setText("尚未连接引擎：点「浏览」选择安装目录，或点「自动查找」让它自己找。")
            self.open_engine.setEnabled(False)
            self.open_config.setEnabled(False)
        else:
            instances = "、".join(item.name for item in engine.instance_choices()[:4])
            self.engine_hint.setText(
                f"已连接：{engine.root}\n"
                f"启动方式：{engine.mode_label}　版本标记：{engine.version or '—'}\n"
                f"账号实例：{instances}"
            )
            self.open_engine.setEnabled(True)
            self.open_config.setEnabled(True)
            if not self.path_edit.hasFocus() and self.path_edit.text() != str(engine.root):
                self.path_edit.setText(str(engine.root))

        self._refresh_instances()
        index = self.power_box.findData(self.state.settings.power_action)
        self.power_box.blockSignals(True)
        self.power_box.setCurrentIndex(max(0, index))
        self.power_box.blockSignals(False)
        self.delay_box.setEnabled(self.state.settings.power_action == "shutdown")

    def dispose(self) -> None:
        pass
