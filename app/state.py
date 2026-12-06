"""运行时状态：设置、引擎、计划、正在运行的进程。

界面只跟这个对象打交道：它发信号，页面刷新；页面调方法，它落盘或拉起进程。
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QObject, Signal

from app import engine as engine_mod
from app.brand import APP_VERSION
from app.catalog import DEFAULT_PLAN, DEFAULT_TASKS, is_assistant, ordered_app_ids
from app.engine import EngineError, EngineInfo, EngineRunner, Plan, RunOptions
from app.paths import APP_LOG_FILE, ENGINE_LOG_FILE, LOG_DIR, ensure_dirs
from app.settings import Settings

logger = logging.getLogger(__name__)

STATE_IDLE = "idle"
STATE_RUNNING = "running"
STATE_STOPPING = "stopping"


class _QtLogHandler(logging.Handler):
    """把 logging 记录转发到界面日志页。"""

    def __init__(self, state: "AppState") -> None:
        super().__init__(logging.INFO)
        self._state = state

    def emit(self, record: logging.LogRecord) -> None:  # noqa: D102 - logging 约定
        # 组件库自己的启动日志（例如 "ok:app path ..."）不往界面里灌
        if record.name == "ok" or record.name.startswith("ok."):
            return
        try:
            self._state.logLine.emit(record.levelname.lower(), record.getMessage())
        except (RuntimeError, AttributeError):
            # 窗口已经销毁，忽略
            pass


class AppState(QObject):
    """全局状态。页面通过信号刷新，不直接互相引用。"""

    engineChanged = Signal()
    planChanged = Signal()
    runStateChanged = Signal(str)
    logLine = Signal(str, str)
    notice = Signal(str, str)
    detectingChanged = Signal(bool)
    detectedOne = Signal()
    engineGuiChanged = Signal()
    _detectFinished = Signal(object)

    def __init__(self, settings: Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.engine: EngineInfo | None = None
        self.plan: Plan | None = None
        self.runner = EngineRunner()
        self.runner.attach_callbacks(on_line=self._on_engine_line, on_exit=self._on_engine_exit)

        self._state = STATE_IDLE
        self._started_at = 0.0
        self._single_app: str | None = None
        self._gui_opening = False
        self._detect_thread: threading.Thread | None = None
        self._detect_stop = threading.Event()
        self._detecting = False

        self._install_logging()
        self._detectFinished.connect(self._on_detected)

    # ------------------------------------------------------------------ 日志

    def _install_logging(self) -> None:
        ensure_dirs()
        root = logging.getLogger()
        root.setLevel(logging.INFO)

        has_file = any(getattr(handler, "_ym_zzz", False) for handler in root.handlers)
        if not has_file:
            from logging.handlers import RotatingFileHandler

            file_handler = RotatingFileHandler(
                APP_LOG_FILE, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
            file_handler._ym_zzz = True  # type: ignore[attr-defined]
            root.addHandler(file_handler)

            signal_handler = _QtLogHandler(self)
            signal_handler.setFormatter(logging.Formatter("%(message)s"))
            signal_handler._ym_zzz = True  # type: ignore[attr-defined]
            root.addHandler(signal_handler)

    def log(self, text: str, level: str = "info") -> None:
        """给界面发一条日志，同时落盘——出问题时用户能直接把文件发过来。"""

        self.logLine.emit(level, text)
        try:
            ensure_dirs()
            with APP_LOG_FILE.open("a", encoding="utf-8") as stream:
                stream.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{level}] {text}\n")
        except OSError:
            pass

    # ------------------------------------------------------------------ 引擎

    @property
    def has_engine(self) -> bool:
        return self.engine is not None

    @property
    def detecting(self) -> bool:
        return self._detecting

    def bootstrap(self) -> None:
        """启动时恢复上次的引擎与计划。"""

        self.log(f"启动：{APP_VERSION}")
        path = self.settings.engine_path.strip()
        if path:
            try:
                self.use_engine(path, quiet=True)
                return
            except EngineError as error:
                logger.warning("上次记录的引擎路径已失效：%s", error)
                self.log(f"上次的引擎目录不可用：{error}", "warn")

        if self.settings.auto_detect:
            self.auto_detect()
        else:
            self.log("未配置引擎，且已关闭自动查找", "warn")

    def auto_detect(self) -> None:
        if self._detecting:
            return
        self._detect_stop.clear()
        self._detecting = True
        self.detectingChanged.emit(True)
        self.log("正在本机查找引擎安装目录…")

        def work() -> None:
            found = None
            try:
                found = engine_mod.auto_detect(stop=self._detect_stop)
            except Exception as error:  # noqa: BLE001 - 后台线程不能抛到主线程
                logger.exception("自动查找引擎失败")
                self.notice.emit("error", f"自动查找失败：{error}")
            finally:
                self._detecting = False
                self.detectingChanged.emit(False)
            self._detectFinished.emit(found)

        self._detect_thread = threading.Thread(target=work, name="engine-detect", daemon=True)
        self._detect_thread.start()

    def _on_detected(self, found: EngineInfo | None) -> None:
        """自动查找的回调，保证在主线程里改状态。"""

        if found is not None:
            try:
                self._apply_engine(found)
                self.settings.update(engine_path=str(found.root))
                self.log(f"已找到引擎：{found.root}")
            except EngineError as error:
                logger.warning("应用自动查找结果失败：%s", error)
        else:
            self.log("没有自动找到引擎，请在「设置」里手动选择安装目录", "warn")
        self.detectedOne.emit()

    def cancel_detect(self) -> None:
        self._detect_stop.set()

    def use_engine(self, path: str | Path, quiet: bool = False) -> EngineInfo:
        info = engine_mod.inspect(path)
        self._apply_engine(info)
        self.settings.update(engine_path=str(info.root))
        self.log(f"引擎已连接：{info.root}（{info.mode_label}）")
        return info

    def _apply_engine(self, info: EngineInfo) -> None:
        self.engine = info
        if self.settings.instance and not any(
            str(item.idx) == self.settings.instance for item in info.instance_choices()
        ):
            self.settings.update(instance="")
        self.reload_plan()
        self.engineChanged.emit()
        self.restore_pending_backup()

    def detach_engine(self) -> None:
        self.engine = None
        self.plan = None
        self.settings.update(engine_path="")
        self.engineChanged.emit()
        self.planChanged.emit()

    # ------------------------------------------------------------------ 引擎界面

    def engine_gui_running(self) -> bool:
        if self.engine is None:
            return False
        return engine_mod.find_gui_window(self.engine) is not None

    @property
    def opening_engine_gui(self) -> bool:
        return self._gui_opening

    def open_engine_gui(self) -> None:
        """打开（或前置）引擎自己的界面。

        战斗助手是常驻功能，引擎只在自己的界面里提供开关，命令行跑不了，
        所以「启动自动战斗」最终落在这里。启动可能要十几秒，放到后台线程，
        免得界面卡住。
        """

        if self.engine is None:
            raise EngineError("还没有连接引擎，请先在「设置」里选择引擎安装目录。")
        if self._gui_opening:
            return

        if self.engine_gui_running():
            hwnd = engine_mod.find_gui_window(self.engine)
            if hwnd is not None:
                engine_mod.focus_window(hwnd)
                self.log("引擎界面已在运行，已切到前面")
                self.engineGuiChanged.emit()
                return

        self._gui_opening = True
        self.engineGuiChanged.emit()
        self.log("正在打开引擎界面…（首次要解压/更新，可能要十几秒）")

        engine = self.engine

        def work() -> None:
            hwnd = None
            try:
                hwnd = engine_mod.launch_gui(engine)
            except EngineError as error:
                self.notice.emit("error", str(error))
            finally:
                self._gui_opening = False
            if hwnd is not None:
                self.log("引擎界面已就绪")
            else:
                self.log("引擎界面已启动，但没等到窗口，请看任务栏", "warn")
            self.engineGuiChanged.emit()

        threading.Thread(target=work, name="engine-gui", daemon=True).start()

    # ------------------------------------------------------------------ 计划

    @property
    def instance(self) -> str:
        if self.settings.instance:
            return self.settings.instance
        if self.engine is not None:
            return str(self.engine.instance_choices()[0].idx)
        return ""

    def reload_plan(self) -> Plan:
        if self.engine is None:
            self.plan = None
            return Plan(app_order=[], app_run_list=list(DEFAULT_PLAN), source="default")
        try:
            self.plan = engine_mod.read_plan(self.engine, self.instance)
        except EngineError as error:
            logger.warning("读取计划失败：%s", error)
            self.plan = Plan(
                app_order=ordered_app_ids([task.app_id for task in DEFAULT_TASKS]),
                app_run_list=list(DEFAULT_PLAN),
                source="default",
            )
        self.planChanged.emit()
        return self.plan

    def enabled_apps(self) -> list[str]:
        if self.plan is None:
            return []
        return list(self.plan.app_run_list)

    def toggle_app(self, app_id: str, enabled: bool) -> None:
        current = set(self.enabled_apps())
        if enabled:
            current.add(app_id)
        else:
            current.discard(app_id)
        self.set_enabled(current)

    def set_enabled(self, app_ids: Iterable[str]) -> None:
        if self.plan is None:
            return
        self.plan.app_run_list = ordered_app_ids(app_ids)
        self.planChanged.emit()

    def save_plan(self) -> None:
        if self.engine is None or self.plan is None:
            raise EngineError("还没有连接引擎，无法保存计划。")
        engine_mod.write_plan(
            self.engine,
            self.instance,
            self.plan.app_run_list,
            order=self.plan.app_order,
        )
        # 引擎执行「一条龙」时读的是应用组开关，这里必须一起写，否则界面上勾了也不生效
        engine_mod.write_group_enabled(
            self.engine,
            self.instance,
            [app_id for app_id in self.plan.app_run_list if not is_assistant(app_id)],
        )
        self.reload_plan()
        self.log(f"计划已保存：{len(self.plan.app_run_list)} 项任务")

    # ------------------------------------------------------------------ 运行

    @property
    def run_state(self) -> str:
        return self._state

    @property
    def started_at(self) -> float:
        return self._started_at

    def is_running(self) -> bool:
        return self._state in (STATE_RUNNING, STATE_STOPPING)

    def run_options(self) -> RunOptions:
        action = self.settings.power_action if self.settings.power_action in (
            "none", "close", "shutdown", "sleep", "hibernate"
        ) else "none"
        return RunOptions(
            instance=self.settings.instance or "",
            close_game=action in ("close", "shutdown", "sleep", "hibernate"),
            power_action=action if action in ("shutdown", "sleep", "hibernate") else "none",
            shutdown_delay=self.settings.shutdown_delay,
        )

    def start(self, single_app: str | None = None) -> None:
        if self.engine is None:
            raise EngineError("还没有连接引擎，请先在「设置」里选择引擎安装目录。")
        if self.is_running():
            raise EngineError("引擎已经在运行了。")

        instance = self.instance
        if single_app:
            if is_assistant(single_app):
                raise EngineError("战斗助手不能这样启动，要用「战斗」页的按钮打开引擎界面。")
            self._backup_plan(instance)
            engine_mod.write_plan(self.engine, instance, [single_app])
            engine_mod.write_group_enabled(self.engine, instance, [single_app])
        else:
            self.save_plan()

        command, cwd = engine_mod.build_command(self.engine, self.run_options())
        try:
            pid = self.runner.start(command, cwd)
        except EngineError:
            if single_app:
                self.restore_pending_backup()
            raise

        self._single_app = single_app
        self._started_at = time.time()
        self._set_state(STATE_RUNNING)
        label = "单项任务" if single_app else "全自动流程"
        self.log(f"引擎已启动（{label}，pid={pid}）")

    def stop(self) -> None:
        if not self.is_running():
            return
        self._set_state(STATE_STOPPING)
        self.log("正在停止引擎…", "warn")
        threading.Thread(target=self._stop_worker, name="engine-stop", daemon=True).start()

    def _stop_worker(self) -> None:
        self.runner.stop()
        # 进程退出回调会负责收尾；这里兜底防止回调没来
        if not self.runner.is_running() and self._state != STATE_IDLE:
            self._finish(0)

    def _on_engine_line(self, level: str, text: str) -> None:
        self._append_engine_log(text)
        self.logLine.emit(level, text)

    def _append_engine_log(self, text: str) -> None:
        try:
            ensure_dirs()
            with Path(ENGINE_LOG_FILE).open("a", encoding="utf-8") as stream:
                stream.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
        except OSError:
            pass

    def _on_engine_exit(self, code: int) -> None:
        self._finish(code)

    def _finish(self, code: int) -> None:
        if self._state == STATE_IDLE:
            return
        if self._single_app:
            self.restore_pending_backup()
            self._single_app = None
        self._started_at = 0.0
        self._set_state(STATE_IDLE)
        if code == 0:
            self.log("引擎已结束")
        else:
            self.log(f"引擎已退出（代码 {code}）", "warn" if code else "info")
        self.detectedOne.emit()

    def _set_state(self, state: str) -> None:
        if self._state == state:
            return
        self._state = state
        self.runStateChanged.emit(state)

    # ------------------------------------------------------- 单任务运行的计划备份

    def _backup_plan(self, instance: str) -> None:
        backup = {
            "instance": instance,
            "app_order": list(self.plan.app_order) if self.plan else [],
            "app_run_list": list(self.plan.app_run_list) if self.plan else [],
        }
        if self.engine is not None:
            backup["group_enabled"] = engine_mod.read_group_enabled(self.engine, instance)
        self.settings.update(plan_backup=backup)

    def restore_pending_backup(self) -> None:
        """把单任务运行临时改掉的计划还原回去（崩溃后下次启动也会执行）。"""

        backup = self.settings.plan_backup or {}
        run_list = backup.get("app_run_list")
        if not isinstance(run_list, list):
            return
        if self.engine is None:
            return
        instance = str(backup.get("instance") or self.instance)
        try:
            engine_mod.write_plan(self.engine, instance, run_list, order=backup.get("app_order") or None)
            group_enabled = backup.get("group_enabled")
            if isinstance(group_enabled, list):
                engine_mod.write_group_enabled(self.engine, instance, group_enabled)
        except EngineError as error:
            logger.warning("还原计划失败：%s", error)
        finally:
            self.settings.update(plan_backup={})
            self.reload_plan()
            self.log("已还原运行前的计划")

    # ------------------------------------------------------------------ 杂项

    def open_log_folder(self) -> None:
        engine_mod.open_in_explorer(LOG_DIR)

    def open_engine_folder(self) -> None:
        if self.engine is not None:
            engine_mod.open_in_explorer(self.engine.root)

    def open_engine_config(self) -> None:
        if self.engine is not None:
            engine_mod.open_in_explorer(self.engine.config_dir)

    def shutdown(self) -> None:
        self.cancel_detect()
        if self.runner.is_running():
            if self.settings.plan_backup:
                self.restore_pending_backup()
            self._set_state(STATE_STOPPING)
            self.runner.stop(timeout=5.0)
