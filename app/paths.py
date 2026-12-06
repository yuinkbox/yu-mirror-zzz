"""项目内的固定路径。

全部以「绿色版」为前提：程序目录下读写 data/ 与 logs/，不写注册表、不写用户目录。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APPDIR = ROOT / "app"
UI_DIR = ROOT / "ui"
ASSETS = ROOT / "assets"
DATA_DIR = ROOT / "data"
LOG_DIR = ROOT / "logs"

SETTINGS_FILE = DATA_DIR / "settings.json"
APP_LOG_FILE = LOG_DIR / "app.log"
ENGINE_LOG_FILE = LOG_DIR / "engine.log"


def ensure_dirs() -> None:
    for folder in (DATA_DIR, LOG_DIR):
        folder.mkdir(parents=True, exist_ok=True)


def icon_path() -> Path:
    for name in ("icon.png", "icon.ico"):
        candidate = ASSETS / name
        if candidate.is_file():
            return candidate
    return ASSETS / "icon.png"
