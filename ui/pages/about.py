"""关于页：说清这是什么、能做什么、有什么风险。"""

from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ok.ui.qt.kit import Label

from app import brand
from ui.widgets import Card, Chip, scroll_area


DISCLAIMER = (
    "本软件通过图像识别与模拟按键操作游戏，属于第三方辅助工具，可能违反游戏用户协议并带来封号风险。"
    "请自行评估后再使用，因使用产生的后果由使用者承担。"
)

LICENSE_NOTE = (
    "界面组件来自以 AGPL-3.0 发布的开源组件库，因此本软件同样以 AGPL-3.0 发布，"
    "源码随软件一同提供，可自行查看与修改。"
)


class AboutPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(14)

        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(Label("关于", "display"))
        heading.addWidget(Label(brand.APP_SLOGAN, "secondary"))
        layout.addLayout(heading)

        layout.addWidget(self._build_identity())
        layout.addWidget(self._build_how())
        layout.addWidget(self._build_disclaimer())
        layout.addWidget(self._build_license())
        layout.addStretch(1)

        outer.addWidget(scroll_area(content))

    def _build_identity(self) -> QWidget:
        card = Card()
        name = Label(brand.APP_NAME, "title")
        version = Label(f"版本 {brand.APP_VERSION}", "caption")
        card.add(name)
        card.add(version)

        row = QHBoxLayout()
        row.setSpacing(6)
        for text in (brand.GAME_NAME, "画面识别", "计划式调度"):
            row.addWidget(Chip(text))
        row.addStretch(1)
        card.add_layout(row)
        return card

    def _build_how(self) -> QWidget:
        card = Card("它怎么工作", "")
        lines = (
            "1. 你在「任务」里勾选要跑的日常，本软件把这份清单写进引擎的运行计划；",
            "2. 点「开始」后，引擎按计划依次执行：截图 → 识别当前画面 → 决定按键 → 进入下一步；",
            "3. 执行过程的输出实时回到「日志」，「运行」按钮可以把某一项单独跑一遍；",
            "4. 战斗由引擎的状态机脚本处理（连招、切人、闪避），不需要本软件参与。",
        )
        for line in lines:
            label = Label(line, "body")
            label.setWordWrap(True)
            card.add(label)
        return card

    def _build_disclaimer(self) -> QWidget:
        card = Card("风险提示", "")
        label = Label(DISCLAIMER, "body")
        label.setWordWrap(True)
        card.add(label)
        extra = Label(
            "本软件免费提供，若你是付费购买请立即退款。请勿用于商业代练或任何营利性用途。",
            "caption",
        )
        extra.setWordWrap(True)
        card.add(extra)
        return card

    def _build_license(self) -> QWidget:
        card = Card("许可", "")
        label = Label(LICENSE_NOTE, "body")
        label.setWordWrap(True)
        card.add(label)
        return card

    def dispose(self) -> None:
        pass
