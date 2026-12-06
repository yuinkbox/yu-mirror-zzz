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


def _trace(stage: str) -> None:
    """启动阶段的留痕。

    pythonw 没有控制台，界面万一卡在启动过程中，只能靠这个文件判断走到了哪一步。
    """

    try:
        from app.paths import LOG_DIR, ensure_dirs

        ensure_dirs()
        import time

        with (LOG_DIR / "boot.log").open("a", encoding="utf-8") as stream:
            stream.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {stage}\n")
    except Exception:  # noqa: BLE001 - 留痕失败不能影响启动
        pass


_MUTEX_NAME = "Local\\yu-mirror-zenless-zone-zero"
_mutex_handle = None


def _already_running() -> bool:
    """单实例：再点一次快捷方式时，把已经开着的窗口叫到前面，而不是开第二个。"""

    global _mutex_handle
    if os.name != "nt":
        return False

    try:
        kernel32 = ctypes.windll.kernel32
        _mutex_handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
        if not _mutex_handle:
            return False
        if kernel32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
            return False

        from app import brand

        user32 = ctypes.windll.user32
        hwnd = user32.FindWindowW(None, brand.window_title())
        if hwnd:
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(hwnd)
        return True
    except Exception:  # noqa: BLE001 - 拿不到锁时宁可正常启动
        return False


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
    _trace(f"start argv={argv}")

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    application = QApplication(argv)
    application.setApplicationName(brand.APP_NAME)
    application.setApplicationDisplayName(brand.APP_NAME)
    application.setOrganizationName(brand.APP_PUBLISHER)
    _trace("qapplication ready")

    settings = Settings.load()
    theme_module.apply(settings.dark)
    _trace("theme applied")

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

    if _already_running():
        _trace("another instance is running, bring it to front and exit")
        return 0

    from ui.splash import show_splash
    from ui.motion import fade_in

    splash = show_splash()
    splash.set_progress(0.15, "正在读取设置…")
    application.processEvents()
    _trace("splash shown")

    state = AppState(settings)
    splash.set_progress(0.55, "正在初始化界面…")
    application.processEvents()
    _trace("state ready")

    window = AppWindow(state)
    splash.set_progress(0.9, "正在连接引擎…")
    application.processEvents()
    _trace(f"window built pages={len(window._pages)}")

    def launch() -> None:
        _trace("launch: show")
        window.show()
        window.raise_()
        window.activateWindow()
        _trace(f"launch: shown visible={window.isVisible()} hwnd={int(window.winId())}")
        fade_in(window, 220)
        QTimer.singleShot(150, splash.close)
        state.bootstrap()

    QTimer.singleShot(220, launch)
    _trace("enter event loop")
    code = application.exec()
    _trace(f"exit event loop code={code}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
