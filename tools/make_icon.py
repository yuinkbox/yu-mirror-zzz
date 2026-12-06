"""生成应用图标（assets/icon.png）。

图标用组件库自带的线性图标画在圆角底上，跟界面里的图标语言保持一致。
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ok.ui.qt.kit.icons import icon as kit_icon  # noqa: E402

SIZE = 256


def main() -> int:
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QApplication([])

    pixmap = QPixmap(SIZE, SIZE)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    rect = QRectF(8, 8, SIZE - 16, SIZE - 16)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor("#2A2A31"))
    gradient.setColorAt(1.0, QColor("#0B0B0E"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(gradient)
    painter.drawRoundedRect(rect, 60, 60)

    painter.setPen(QColor(255, 255, 255, 28))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 60, 60)

    glyph = kit_icon("gamepad", "#F4F4F5", 1.6)
    glyph_size = 132
    painter.drawPixmap(
        int((SIZE - glyph_size) / 2),
        int((SIZE - glyph_size) / 2),
        glyph.pixmap(glyph_size, glyph_size),
    )
    painter.end()

    target = ROOT / "assets" / "icon.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    pixmap.save(str(target))
    print(f"saved {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
