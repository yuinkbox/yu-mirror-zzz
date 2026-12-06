"""本软件的设置项，落在 data/settings.json。

只存「界面与调度」相关的偏好；游戏内的识别、按键、账号等配置仍归引擎自己管理，
两边不重叠，避免同一份数据两个程序互相覆盖。
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from app.paths import SETTINGS_FILE, ensure_dirs

POWER_ACTIONS = ("none", "close", "shutdown", "sleep", "hibernate")

POWER_LABELS = {
    "none": "运行后什么都不做",
    "close": "运行后关闭游戏",
    "shutdown": "运行后关机",
    "sleep": "运行后睡眠",
    "hibernate": "运行后休眠",
}


@dataclass
class Settings:
    """全部设置项。字段增删时保持向后兼容：读不到就用默认值。"""

    engine_path: str = ""
    instance: str = ""  # 空字符串表示交给引擎的当前账号
    auto_detect: bool = True
    power_action: str = "close"
    shutdown_delay: int = 60
    dark: bool = True
    start_page: str = "dashboard"
    close_to_tray: bool = False

    # 窗口几何 (x, y, w, h)，空表示居中默认尺寸
    geometry: list[int] = field(default_factory=list)

    # 单任务运行时临时改计划，退出后恢复用
    plan_backup: dict[str, Any] = field(default_factory=dict)

    # 首次启动标记
    welcomed: bool = False

    def normalized(self) -> "Settings":
        if self.power_action not in POWER_ACTIONS:
            self.power_action = "close"
        if self.shutdown_delay < 0:
            self.shutdown_delay = 0
        if not isinstance(self.geometry, list) or len(self.geometry) != 4:
            self.geometry = []
        if not isinstance(self.plan_backup, dict):
            self.plan_backup = {}
        return self

    @classmethod
    def load(cls) -> "Settings":
        path = Path(SETTINGS_FILE)
        if not path.is_file():
            return cls()
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        known = {item.name for item in fields(cls)}
        data = {key: value for key, value in raw.items() if key in known}
        try:
            return cls(**data).normalized()
        except TypeError:
            return cls()

    def save(self) -> None:
        ensure_dirs()
        path = Path(SETTINGS_FILE)
        payload = json.dumps(asdict(self), ensure_ascii=False, indent=2)
        handle, temp_name = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload)
            os.replace(temp_name, path)
        except OSError:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
            raise

    def update(self, **kwargs: Any) -> None:
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        self.normalized()
        self.save()
