"""应用身份信息。所有界面文案从这里取，避免散落。"""

from __future__ import annotations

APP_NAME = "Yu-Mirror · 绝区零"
APP_ID = "yu-mirror-zenless-zone-zero"
APP_VERSION = "0.1.0"
APP_PUBLISHER = "Yu-Mirror"
GAME_NAME = "绝区零"

APP_SLOGAN = "画面识别驱动的新艾利都日常助手"
APP_DESCRIPTION = "把重复的日常交给它，你只负责抽卡和打好看的仗。"


def window_title() -> str:
    return APP_NAME
