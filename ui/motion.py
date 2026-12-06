"""轻量动效与自绘控件。

组件库自带的按钮、卡片已经够用，这里只补两个它没有的：
侧栏导航项（带滑动/淡入的选中块）和淡入工具函数。
"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from ok.ui.qt.kit import theme
from ok.ui.qt.kit.icons import icon as kit_icon

DURATION_HOVER = 160
DURATION_PILL = 220


class NavItem(QWidget):
    """侧栏一项：图标 + 文字，选中时铺一块圆角底。"""

    clicked = Signal()

    def __init__(self, key: str, text: str, icon_name: str = "grid", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._text = text
        self._icon_name = icon_name
        self._selected = False
        self._hover = 0.0

        self.setObjectName("navItem")
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self._hover_anim = QVariantAnimation(self)
        self._hover_anim.setDuration(DURATION_HOVER)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._hover_anim.valueChanged.connect(self._on_hover)

        theme.changed.connect(self.update)

    # -- 状态 --------------------------------------------------------------

    def set_selected(self, selected: bool) -> None:
        if self._selected == selected:
            return
        self._selected = selected
        self.update()

    @property
    def selected(self) -> bool:
        return self._selected

    def _on_hover(self, value) -> None:
        self._hover = float(value)
        self.update()

    def _animate_hover(self, target: float) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(target)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._animate_hover(1.0)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._animate_hover(0.0)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # -- 绘制 --------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = 8.0

        if self._selected:
            fill = QColor(theme.color("control_hover"))
        elif self._hover > 0:
            fill = QColor(theme.color("control_hover"))
            fill.setAlphaF(0.55 * self._hover)
        else:
            fill = QColor(0, 0, 0, 0)

        if fill.alpha() > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, radius, radius)

        if self._selected:
            edge = QColor(theme.color("border_strong"))
            painter.setPen(QPen(edge, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect, radius, radius)

        icon_size = 17
        icon_x = 10.0
        icon_y = (self.height() - icon_size) / 2
        color_token = "text" if self._selected else "text_secondary"
        qicon = kit_icon(self._icon_name, color_token, 1.7)
        if not qicon.isNull():
            pixmap = qicon.pixmap(QSize(icon_size, icon_size), self.devicePixelRatioF())
            painter.drawPixmap(QPointF(icon_x, icon_y), pixmap)

        font = QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold if self._selected else QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.color("text" if self._selected else "text_secondary")))
        text_rect = QRectF(icon_x + icon_size + 9, 0, self.width() - icon_x - icon_size - 18, self.height())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)
        painter.end()


def slide_in(widget: QWidget, offset: int = 14, duration: int = 180) -> None:
    """切换页面时让内容轻微横向滑入。

    故意不用 QGraphicsOpacityEffect：它会把整页先渲染进一张离屏位图，在带
    Mica 背板的窗口里那张位图没有背景，页面上屏就成了一块纯黑（文字也会发虚）。
    这里只改控件位置，代价小、不会影响绘制。
    """

    if widget is None or not widget.isVisible():
        return
    end = widget.pos()
    start = type(end)(end.x() + offset, end.y())
    widget.move(start)
    animation = QPropertyAnimation(widget, b"pos", widget)
    animation.setDuration(duration)
    animation.setStartValue(start)
    animation.setEndValue(end)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    widget._slide_animation = animation  # type: ignore[attr-defined]


def fade_in(widget: QWidget, duration: int = 220) -> None:
    """小区域淡入；动画结束会把 effect 摘掉，避免一直走离屏渲染。"""

    if widget is None:
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    effect.setOpacity(0.0)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.Type.OutCubic)
    animation.finished.connect(lambda: widget.setGraphicsEffect(None))
    animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
    widget._fade_animation = animation  # type: ignore[attr-defined]
