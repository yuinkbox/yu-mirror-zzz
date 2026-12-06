"""程序入口。

启动顺序：主题 → 闪屏 → 读设置 → 建状态 → 建窗口 → 恢复上次引擎连接。
带 ``--selftest`` 时只做一次离屏构造，用于自动化检查。
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from pathlib import Path

# 允许直接 python main.py 运行（把项目根加进 sys.path）
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _set_app_identity() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yuinkbox.YuMirror.ZenlessZoneZero")
    except Exception:  # noqa: BLE001 - 老系统没有这个接口
        pass


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    selftest = "--selftest" in argv
    if selftest:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from app import brand
    from app import theme as theme_module
    from app.paths import icon_path
    from app.settings import Settings
    from app.state import AppState
    from ui.window import AppWindow

    logging.basicConfig(level=logging.INFO)
    _set_app_identity()

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    application = QApplication(argv)
    application.setApplicationName(brand.APP_NAME)
    application.setApplicationDisplayName(brand.APP_NAME)
    application.setOrganizationName(brand.APP_PUBLISHER)

    settings = Settings.load()
    theme_module.apply(settings.dark)

    icon_file = icon_path()
    if icon_file.is_file():
        application.setWindowIcon(QIcon(str(icon_file)))

    if selftest:
        state = AppState(settings)
        window = AppWindow(state)
        window.show()
        application.processEvents()
        print(
            "selftest ok:",
            f"pages={len(window._pages)}",
            f"engine={'yes' if state.has_engine else 'no'}",
            f"plan={len(state.enabled_apps())}",
            f"dark={settings.dark}",
        )
        return 0

    from ui.splash import show_splash
    from ui.motion import fade_in

    splash = show_splash()
    splash.set_progress(0.15, "正在读取设置…")
    application.processEvents()

    state = AppState(settings)
    splash.set_progress(0.55, "正在初始化界面…")
    application.processEvents()

    window = AppWindow(state)
    splash.set_progress(0.9, "正在连接引擎…")
    application.processEvents()

    def launch() -> None:
        window.show()
        window.raise_()
        window.activateWindow()
        fade_in(window, 220)
        QTimer.singleShot(150, splash.close)
        state.bootstrap()

    QTimer.singleShot(220, launch)
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
