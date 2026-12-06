"""启动闪屏：只负责在重活干完前给个回应，不参与业务。"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from app import brand
from ok.ui.qt.kit import theme


class Splash(QWidget):
    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(420, 236)
        self._progress = 0.05
        self._message = "正在准备…"
        self._center()

    def _center(self) -> None:
        screen = self.screen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(area.center() - self.rect().center())

    def set_progress(self, value: float, message: str = "") -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        if message:
            self._message = message
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)

        dark = theme.is_dark()
        painter.fillPath(path, QColor(20, 21, 24, 245) if dark else QColor(255, 255, 255, 246))
        painter.setPen(QColor(255, 255, 255, 28) if dark else QColor(0, 0, 0, 20))
        painter.drawPath(path)

        painter.setPen(QColor(theme.color("text")))
        font = QFont(self.font())
        font.setPixelSize(19)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.drawText(QRectF(28, 46, 364, 32), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, brand.APP_NAME)

        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.color("text_tertiary")))
        painter.drawText(
            QRectF(28, 80, 364, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            brand.APP_SLOGAN,
        )

        bar = QRectF(28, 168, 364, 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.color("border")))
        painter.drawRoundedRect(bar, 2, 2)
        painter.setBrush(QColor(theme.color("text")))
        painter.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * self._progress, bar.height()), 2, 2)

        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor(theme.color("text_tertiary")))
        painter.drawText(
            QRectF(28, 186, 364, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._message,
        )
        painter.end()


def show_splash() -> Splash:
    splash = Splash()
    splash.show()
    splash.raise_()

    steps = iter((0.25, 0.45, 0.65, 0.8))

    def advance() -> None:
        try:
            value = next(steps)
        except StopIteration:
            return
        splash.set_progress(value, "正在加载组件…" if value < 0.6 else "正在初始化界面…")
        QTimer.singleShot(120, advance)

    QTimer.singleShot(60, advance)
    return splash
