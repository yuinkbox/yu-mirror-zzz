"""日志页：引擎与本软件的输出都汇到这里。"""

from __future__ import annotations

import html
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from ok.ui.qt.kit import Button, Label, Switch, theme

from app.state import AppState
from ui.widgets import scroll_area


class LogsPage(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)

        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(Label("日志", "display"))
        heading.addWidget(Label("引擎每执行一步都会写在这里；出问题先看这一段。", "secondary"))
        layout.addLayout(heading)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        clear = Button("清空", icon="trash", variant="subtle", size="small")
        clear.clicked.connect(lambda: self.view.clear())
        open_folder = Button("日志目录", icon="folder", variant="subtle", size="small")
        open_folder.clicked.connect(self.state.open_log_folder)
        toolbar.addWidget(clear)
        toolbar.addWidget(open_folder)
        toolbar.addStretch(1)
        self.autoscroll = Switch(True)
        toolbar.addWidget(Label("自动滚动", "caption"))
        toolbar.addWidget(self.autoscroll)
        layout.addLayout(toolbar)

        self.view = QPlainTextEdit()
        self.view.setObjectName("logView")
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(4000)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.view, 1)

        state.logLine.connect(self.append_line)
        self.append_line("info", "界面就绪，等待引擎连接…")

    def append_line(self, level: str, text: str) -> None:
        color = {
            "error": theme.color("danger").name(),
            "warn": theme.color("warning").name(),
            "debug": theme.color("text_tertiary").name(),
        }.get(level, theme.color("text_secondary").name())
        stamp = time.strftime("%H:%M:%S")
        self.view.appendHtml(
            f'<span style="color:{theme.color("text_tertiary").name()}">{stamp}</span> '
            f'<span style="color:{color}">{html.escape(text)}</span>'
        )
        if self.autoscroll.isChecked():
            bar = self.view.verticalScrollBar()
            bar.setValue(bar.maximum())
