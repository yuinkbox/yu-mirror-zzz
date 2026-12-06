"""引擎接入层的单元测试：不需要真的装引擎，也不需要游戏。"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import engine  # noqa: E402


def make_source_engine(root: Path) -> Path:
    (root / "config" / "01").mkdir(parents=True)
    entry = root / "src" / "zzz_od" / "application" / "zzz_application_launcher.py"
    entry.parent.mkdir(parents=True)
    entry.write_text("# entry\n", encoding="utf-8")
    (root / "config" / "one_dragon.yml").write_text(
        "instance_list:\n"
        "- idx: 1\n"
        "  name: 主号\n"
        "  active: true\n"
        "  active_in_od: true\n"
        "- idx: 2\n"
        "  name: 小号\n"
        "  active: true\n"
        "  active_in_od: false\n",
        encoding="utf-8",
    )
    return root


class InspectTest(unittest.TestCase):
    def test_source_mode(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = make_source_engine(Path(folder))
            info = engine.inspect(root)
            self.assertEqual(info.mode, "source")
            self.assertIsNotNone(info.entry)
            self.assertEqual([item.name for item in info.instance_choices()], ["主号", "小号"])
            self.assertEqual(info.instance_name("2"), "小号")

    def test_integrated_mode_prefers_runtime_launcher(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()
            (root / "config" / "one_dragon.yml").write_text("instance_list: []\n", encoding="utf-8")
            (root / ".runtime").mkdir()
            (root / "Game-Launcher.exe").write_bytes(b"MZ")
            (root / "Game-RuntimeLauncher.exe").write_bytes(b"MZ")
            info = engine.inspect(root)
            self.assertEqual(info.mode, "integrated")
            assert info.launcher is not None
            self.assertIn("runtime", info.launcher.name.lower())

    def test_rejects_non_engine_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(engine.EngineError):
                engine.inspect(folder)

    def test_rejects_game_platform_folder(self) -> None:
        """游戏平台目录也是 config + launcher.exe 的形状，不能被当成引擎。"""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()
            (root / "config" / "activity.info").write_text("x", encoding="utf-8")
            (root / "client_launcher.exe").write_bytes(b"MZ")
            with self.assertRaises(engine.EngineError):
                engine.inspect(root)
            self.assertFalse(engine._looks_like_engine(root))

    def test_accepts_engine_with_instance_config(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config" / "01").mkdir(parents=True)
            (root / "config" / "01" / "one_dragon_app.yml").write_text("app_order: []\n", encoding="utf-8")
            (root / "Game-Launcher.exe").write_bytes(b"MZ")
            info = engine.inspect(root)
            self.assertEqual(info.mode, "integrated")

    def test_accepts_fresh_integrated_install(self) -> None:
        """刚解压、还没跑过、没有 config 的集成包也得能用。"""

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".runtime").mkdir()
            (root / "OneDragon-RuntimeLauncher.exe").write_bytes(b"MZ")
            info = engine.inspect(root)
            self.assertEqual(info.mode, "integrated")
            self.assertEqual([item.idx for item in info.instance_choices()], [1])
            plan = engine.read_plan(info, 1)
            self.assertEqual(plan.source, "default")


class PlanTest(unittest.TestCase):
    def test_default_plan_when_missing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            plan = engine.read_plan(info, 1)
            self.assertEqual(plan.source, "default")
            self.assertTrue(plan.app_run_list)
            self.assertNotIn("one_dragon", plan.app_order)

    def test_write_keeps_other_keys(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            path = info.plan_path(1)
            path.write_text(
                "custom_flag: keep-me\napp_order:\n- coffee\napp_run_list:\n- coffee\n",
                encoding="utf-8",
            )
            engine.write_plan(info, 1, ["coffee", "email"])

            text = path.read_text(encoding="utf-8")
            self.assertIn("custom_flag: keep-me", text)

            plan = engine.read_plan(info, 1)
            self.assertEqual(plan.app_run_list, ["coffee", "email"])
            # 已有顺序优先保留（用户可能在引擎里调过序），新任务补在后面
            self.assertLess(plan.app_order.index("coffee"), plan.app_order.index("email"))

    def test_unknown_app_kept_at_end(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            plan = engine.write_plan(info, 1, ["coffee", "new_app_from_engine"])
            self.assertEqual(plan.app_run_list, ["coffee", "new_app_from_engine"])
            self.assertIn("new_app_from_engine", plan.app_order)
            self.assertEqual(plan.app_order[-1], "new_app_from_engine")

    def test_plan_app_id_never_written(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            plan = engine.write_plan(info, 1, ["one_dragon", "coffee"])
            self.assertEqual(plan.app_run_list, ["coffee"])


class CommandTest(unittest.TestCase):
    def test_source_command(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            command, cwd = engine.build_command(
                info,
                engine.RunOptions(instance="2", close_game=True, power_action="none"),
            )
            self.assertEqual(cwd, info.root)
            self.assertIn(str(info.entry), command)
            self.assertIn("-c", command)
            self.assertEqual(command[command.index("-i") + 1], "2")
            self.assertNotIn("-o", command)

    def test_integrated_command_with_shutdown(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()
            (root / "config" / "one_dragon.yml").write_text("instance_list: []\n", encoding="utf-8")
            (root / "Game-RuntimeLauncher.exe").write_bytes(b"MZ")
            info = engine.inspect(root)
            command, _cwd = engine.build_command(
                info,
                engine.RunOptions(instance="1", close_game=True, power_action="shutdown", shutdown_delay=30),
            )
            self.assertEqual(command[1], "-o")
            self.assertIn("-c", command)
            self.assertEqual(command[command.index("-s") + 1], "30")

    def test_sleep_and_hibernate_flags(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            info = engine.inspect(make_source_engine(Path(folder)))
            sleep_cmd, _ = engine.build_command(info, engine.RunOptions(power_action="sleep"))
            hibernate_cmd, _ = engine.build_command(info, engine.RunOptions(power_action="hibernate"))
            self.assertIn("--sleep", sleep_cmd)
            self.assertIn("--hibernate", hibernate_cmd)


class DiscoveryTest(unittest.TestCase):
    def test_scan_finds_engine(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            target = make_source_engine(base / "Games" / "auto")
            found = engine.scan(roots=[base], max_depth=4, limit=200)
            self.assertIn(target, [Path(item) for item in found])


if __name__ == "__main__":
    unittest.main(verbosity=2)
