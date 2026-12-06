"""界面里反复用到的小部件。"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ok.ui.qt.kit import Button, Label, Switch, theme
from ok.ui.qt.kit.icons import icon as kit_icon

from app.catalog import TaskSpec

PRIMARY_ICON_COLOR = "#71717A"


def primary_button(text: str, icon_name: str | None = None, size: str = "normal") -> Button:
    """主按钮。

    组件库默认给 primary 按钮配白色图标，在我们的反色主按钮（深色主题下接近白底）
    上会看不见，所以这里显式换一个两种主题都看得清的灰。
    """

    icon = kit_icon(icon_name, PRIMARY_ICON_COLOR, 1.7) if icon_name else None
    return Button(text, icon=icon, variant="primary", size=size)


class Card(QFrame):
    """带标题的区域卡片。"""

    def __init__(self, title: str = "", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sectionCard")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 14)
        self._layout.setSpacing(10)

        if title:
            header = QHBoxLayout()
            header.setSpacing(8)
            title_label = Label(title, "strong")
            header.addWidget(title_label)
            header.addStretch(1)
            if subtitle:
                header.addWidget(Label(subtitle, "caption"))
            self._layout.addLayout(header)

        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        self._layout.addLayout(self.body)

    def add(self, widget: QWidget) -> QWidget:
        self.body.addWidget(widget)
        return widget

    def add_layout(self, layout) -> None:  # noqa: ANN001
        self.body.addLayout(layout)

    def add_stretch(self) -> None:
        self.body.addStretch(1)


class StatTile(QFrame):
    """一行指标：数字 + 说明。"""

    def __init__(self, label: str, value: str = "—", hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statTile")
        self.setMinimumHeight(74)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)

        self.value_label = Label(value, "title")
        self.name_label = Label(label, "caption")
        self.hint_label = Label(hint, "caption")
        self.hint_label.setVisible(bool(hint))

        layout.addWidget(self.name_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.hint_label)

    def set_value(self, value: str, hint: str = "") -> None:
        self.value_label.setText(value)
        self.hint_label.setText(hint)
        self.hint_label.setVisible(bool(hint))


class Chip(QFrame):
    """小标签。"""

    def __init__(self, text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("chip")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(9, 3, 9, 3)
        layout.setSpacing(0)
        label = QLabel(text)
        label.setObjectName("chipText")
        layout.addWidget(label)


class KeyValueRow(QWidget):
    """设置页里「标题 + 控件」的一行。"""

    def __init__(self, title: str, control: QWidget, hint: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(4)

        row = QHBoxLayout()
        row.setSpacing(12)
        name = Label(title, "body")
        name.setMinimumWidth(132)
        row.addWidget(name, 0)
        control.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row.addWidget(control, 1)
        outer.addLayout(row)

        if hint:
            hint_label = Label(hint, "caption")
            hint_label.setWordWrap(True)
            hint_label.setContentsMargins(144, 0, 0, 0)
            outer.addWidget(hint_label)


class TaskRow(QFrame):
    """任务列表里的一行：图标、名称、说明、开关、单独运行。"""

    toggled = Signal(str, bool)
    run = Signal(str)

    def __init__(self, spec: TaskSpec, enabled: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("taskRow")
        self.setProperty("enabled", enabled)
        self.setMinimumHeight(58)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        glyph = QLabel()
        glyph.setFixedSize(26, 26)
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        glyph.setPixmap(kit_icon(spec.icon, "text_secondary", 1.6).pixmap(QSize(18, 18)))
        layout.addWidget(glyph)

        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        name = Label(spec.name, "body")
        name.setObjectName("taskName")
        desc = Label(spec.desc, "caption")
        desc.setObjectName("taskDesc")
        desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        text_box.addWidget(name)
        text_box.addWidget(desc)
        layout.addLayout(text_box, 1)

        self.run_button = Button("运行", icon="play", variant="subtle", size="small")
        self.run_button.setToolTip(f"只运行「{spec.name}」，结束后恢复原计划")
        self.run_button.clicked.connect(lambda: self.run.emit(spec.app_id))
        layout.addWidget(self.run_button)

        self.switch = Switch(enabled)
        self.switch.setToolTip("是否加入全自动流程")
        self.switch.toggled.connect(self._on_toggle)
        layout.addWidget(self.switch)

    def _on_toggle(self, checked: bool) -> None:
        self.setProperty("enabled", checked)
        self.style().unpolish(self)
        self.style().polish(self)
        self.toggled.emit(self.spec.app_id, checked)

    def set_enabled_in_plan(self, enabled: bool) -> None:
        self.switch.blockSignals(True)
        self.switch.setChecked(enabled)
        self.switch.blockSignals(False)
        self.setProperty("enabled", enabled)
        self.style().unpolish(self)
        self.style().polish(self)

    def set_running(self, running: bool) -> None:
        self.run_button.setEnabled(not running)


def scroll_area(content: QWidget) -> QScrollArea:
    """把一页内容包进滚动区。"""

    area = QScrollArea()
    area.setObjectName("pageScroll")
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    content.setObjectName("pageViewport")
    area.setWidget(content)
    area.viewport().setObjectName("pageViewport")
    return area


def muted(text: str) -> Label:
    label = Label(text, "caption")
    label.setWordWrap(True)
    return label


def current_theme_is_dark() -> bool:
    return theme.is_dark()
