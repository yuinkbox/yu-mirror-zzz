"""战斗页：自动战斗 / 闪避助手 / 委托助手。

这三项在引擎里是「常驻助手」——你在打游戏，它接管操作；引擎只在自己的界面里
提供开关，命令行计划里没有它们。所以本页做的是把引擎界面打开并给出准确路径，
而不是假装能在这里直接启动。
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from ok.ui.qt.kit import Button, Label, theme
from ok.ui.qt.kit.icons import icon as kit_icon

from app.catalog import task_spec
from app.state import AppState
from ui.widgets import Card, primary_button, scroll_area

STEPS = (
    "1. 点上面的「打开战斗助手」——引擎界面会自己弹出来；",
    "2. 在引擎界面左侧选「游戏助手」，页签切到「自动战斗」；",
    "3. 点右上角的「开始」。停止用同一个按钮，切页不会打断。",
)


class AssistantCard(QFrame):
    """一个助手的入口卡片。"""

    clicked = Signal()

    def __init__(self, title: str, desc: str, icon: str, action: str = "打开", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("assistantCard")
        self.setMinimumHeight(96)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(14)

        glyph = Label()
        glyph.setFixedSize(34, 34)
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        glyph.setPixmap(kit_icon(icon, "text_secondary", 1.6).pixmap(22, 22))
        layout.addWidget(glyph)

        text = QVBoxLayout()
        text.setSpacing(2)
        name = Label(title, "body")
        name.setObjectName("taskName")
        sub = Label(desc, "caption")
        sub.setObjectName("taskDesc")
        sub.setWordWrap(True)
        text.addWidget(name)
        text.addWidget(sub)
        layout.addLayout(text, 1)

        self.button = primary_button(action, "play", size="small")
        self.button.clicked.connect(self.clicked.emit)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignVCenter)


class BattlePage(QWidget):
    startRunRequested = Signal()
    openTasks = Signal()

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
        heading.addWidget(Label("战斗", "display"))
        heading.addWidget(Label("自动战斗开着，你只管走位和看戏。", "secondary"))
        layout.addLayout(heading)

        layout.addWidget(self._build_auto_battle())
        layout.addWidget(self._build_helpers())
        layout.addWidget(self._build_daily_shortcut())
        layout.addWidget(self._build_note())
        layout.addStretch(1)

        outer.addWidget(scroll_area(content))

        state.engineChanged.connect(self.refresh)
        state.engineGuiChanged.connect(self.refresh)
        state.planChanged.connect(self.refresh)
        state.runStateChanged.connect(lambda _state: self.refresh())

        self.refresh()

    # ------------------------------------------------------------------ 构建

    def _build_auto_battle(self) -> QWidget:
        card = QFrame()
        card.setObjectName("heroCard")
        card.setMinimumHeight(168)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(14)

        glyph = Label()
        glyph.setFixedSize(44, 44)
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        glyph.setPixmap(kit_icon("gamepad", "text", 1.6).pixmap(28, 28))
        top.addWidget(glyph)

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(Label("自动战斗", "title"))
        desc = task_spec("auto_battle")
        text.addWidget(Label(desc.desc if desc else "战斗中自动连招、切人、接终结技", "secondary"))
        top.addLayout(text, 1)

        self.auto_button = primary_button("打开战斗助手", "play")
        self.auto_button.setMinimumWidth(150)
        self.auto_button.clicked.connect(self._open_gui)
        top.addWidget(self.auto_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(top)

        self.status_label = Label("", "caption")
        layout.addWidget(self.status_label)
        return card

    def _build_helpers(self) -> QWidget:
        card = Card("其它助手", "同样在引擎界面的「游戏助手」里")
        dodge = AssistantCard(
            "闪避助手",
            "识别画面闪光自动闪避；和自动战斗二选一，不能同时开",
            "pulse",
            "一起去开",
        )
        dodge.clicked.connect(self._open_gui)
        card.add(dodge)

        commission = AssistantCard(
            "委托助手",
            "自动战斗 + 剧情点击 + 钓鱼，跑剧情时用",
            "chat",
            "一起去开",
        )
        commission.clicked.connect(self._open_gui)
        card.add(commission)
        return card

    def _build_daily_shortcut(self) -> QWidget:
        card = Card("日常一条龙", "不需要战斗的时候，让它自己把日常跑完")
        self.plan_label = Label("", "caption")
        self.plan_label.setWordWrap(True)
        card.add(self.plan_label)

        row = QHBoxLayout()
        row.setSpacing(8)
        edit = Button("调整日常计划", icon="tasks", variant="secondary", size="small")
        edit.clicked.connect(self.openTasks.emit)
        start = primary_button("开始全自动", "play", size="small")
        start.clicked.connect(self.startRunRequested.emit)
        self.daily_button = start

        row.addWidget(edit)
        row.addWidget(start)
        row.addStretch(1)
        card.add_layout(row)
        return card

    def _build_note(self) -> QWidget:
        card = Card("为什么助手不在这里直接开关")
        lines = list(STEPS)
        lines.append(
            "引擎把战斗助手定位成「你打游戏、它接管操作」的常驻功能，只在它自己的界面里开关；"
            "一条龙计划也不会执行这三项。所以本软件负责把引擎界面送到你面前，"
            "而不是绕开它去模拟点击。"
        )
        for line in lines:
            label = Label(line, "caption")
            label.setWordWrap(True)
            card.add(label)
        return card

    # ------------------------------------------------------------------ 行为

    def _open_gui(self) -> None:
        try:
            self.state.open_engine_gui()
        except Exception as error:  # noqa: BLE001 - 统一转成界面提示
            self.state.notice.emit("error", str(error))
        self.refresh()

    def refresh(self) -> None:
        engine = self.state.engine
        running_gui = self.state.engine_gui_running()
        opening = self.state.opening_engine_gui
        if engine is None:
            self.status_label.setText("引擎未连接：先到「设置」里选引擎安装目录，这个按钮才有用。")
            self.auto_button.setEnabled(False)
        else:
            self.auto_button.setEnabled(not opening)
            if opening:
                self.auto_button.setText("正在打开…")
                self.status_label.setText("引擎界面正在启动，首次可能要十几秒；窗口出来后按提示点开始。")
            else:
                self.auto_button.setText("打开战斗助手")
                if running_gui:
                    self.status_label.setText("引擎界面已经开着：左侧「游戏助手」→ 顶部「开始」。")
                else:
                    self.status_label.setText("引擎界面没开，点右边按钮打开它（第一次会弹 UAC，选是）。")

        count = len(self.state.enabled_apps())
        if engine is None:
            self.plan_label.setText("还没连接引擎，暂无计划。")
        elif count == 0:
            self.plan_label.setText("计划是空的：到「日常」页勾几项。")
        else:
            self.plan_label.setText(f"当前计划 {count} 项；开始后引擎会自己拉起游戏并按顺序执行。")
        self.daily_button.setEnabled(engine is not None and count > 0 and not self.state.is_running())

    def dispose(self) -> None:
        pass
