"""离屏截图：把每个页面渲染成 PNG，方便看排版 / 放进文档。

用法：
    .venv\\Scripts\\python.exe tools\\capture.py
截图输出到 docs/screenshots/。运行时会临时造一个「假的引擎目录」，
让界面处于已连接状态，截图才不会全是空状态。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from app import engine as engine_mod  # noqa: E402
from app import theme as theme_module  # noqa: E402
from app.catalog import DEFAULT_PLAN  # noqa: E402
from app.settings import Settings  # noqa: E402
from app.state import AppState  # noqa: E402
from ui.window import AppWindow  # noqa: E402


def build_demo_engine(folder: Path) -> Path:
    root = folder / "auto"
    (root / "config" / "01").mkdir(parents=True)
    entry = root / "src" / "zzz_od" / "application" / "zzz_application_launcher.py"
    entry.parent.mkdir(parents=True)
    entry.write_text("# demo\n", encoding="utf-8")
    (root / "config" / "one_dragon.yml").write_text(
        "instance_list:\n- idx: 1\n  name: 主号\n  active: true\n  active_in_od: true\n",
        encoding="utf-8",
    )
    plan = "\n".join(f"- {app_id}" for app_id in DEFAULT_PLAN)
    (root / "config" / "01" / "one_dragon_app.yml").write_text(
        "app_order:\n" + plan + "\napp_run_list:\n" + plan + "\n", encoding="utf-8"
    )
    return root


def main() -> int:
    output = ROOT / "docs" / "screenshots"
    output.mkdir(parents=True, exist_ok=True)

    application = QApplication([])
    settings = Settings()
    settings.dark = True
    settings.instance = "1"
    theme_module.apply(settings.dark)

    state = AppState(settings)

    with tempfile.TemporaryDirectory() as folder:
        demo = build_demo_engine(Path(folder))
        state.engine = engine_mod.inspect(demo)
        state.reload_plan()

        window = AppWindow(state)
        window.resize(1200, 800)
        window.show()
        state.engineChanged.emit()
        window._sync_chrome()

        state.log("引擎已连接，读取到 7 项计划")
        state.log("引擎已启动（全自动流程，pid=1234）")
        for index, app_id in enumerate(DEFAULT_PLAN[:4], start=1):
            state.log(f"[{index}/4] 正在执行：{app_id}")
        state.log("第 2 项执行失败，已跳过：识别超时", "warn")
        for _ in range(3):
            application.processEvents()

        for key in ("dashboard", "tasks", "logs", "settings", "about"):
            window.switch_to(key)
            deadline = time.time() + 0.4
            while time.time() < deadline:
                application.processEvents()
                time.sleep(0.02)
            target = output / f"{key}.png"
            window.grab().save(str(target))
            print(f"saved {target.relative_to(ROOT)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
