"""引擎接入层。

本软件不自带自动化能力：识别、操作、战斗全部由外部引擎执行。这里只做四件事：

1. 找到引擎安装目录（用户指定优先，其次自动扫描）；
2. 读写引擎的「运行计划」——也就是哪些应用参与本次运行、按什么顺序；
3. 按计划拉起引擎进程，并给它传运行参数；
4. 把引擎的输出实时转成本软件的日志，并负责停止。

计划文件的格式由引擎定义，本模块只认识两个键：``app_order`` / ``app_run_list``，
其它键原样保留，避免破坏用户已有的配置。
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from app.catalog import DEFAULT_PLAN, DEFAULT_TASKS, PLAN_APP_ID, ordered_app_ids
from app import yamlite

logger = logging.getLogger(__name__)

PLAN_FILENAME = "one_dragon_app.yml"
INSTANCE_CONFIG = "one_dragon.yml"

_LAUNCHER_RE = re.compile(r"(?i)^[^\\/]*launcher\.exe$")
_SKIP_DIRS = {
    "windows",
    "$recycle.bin",
    "system volume information",
    "node_modules",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "appdata",
    "recovery",
    "perflogs",
}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class EngineError(RuntimeError):
    """引擎相关操作失败，消息可直接展示给用户。"""


@dataclass
class InstanceInfo:
    """引擎里的一个账号实例。"""

    idx: int
    name: str
    enabled: bool = True


@dataclass
class EngineInfo:
    root: Path
    mode: str  # integrated=集成启动器，source=源码/自带 Python
    launcher: Path | None = None
    python: Path | None = None
    entry: Path | None = None
    version: str = ""
    instances: list[InstanceInfo] = field(default_factory=list)

    @property
    def config_dir(self) -> Path:
        return self.root / "config"

    @property
    def mode_label(self) -> str:
        return "集成启动器" if self.mode == "integrated" else "源码启动"

    def instance_dir(self, instance: str | int) -> Path:
        idx = int(instance) if str(instance).isdigit() else 1
        return self.config_dir / f"{idx:02d}"

    def plan_path(self, instance: str | int) -> Path:
        return self.instance_dir(instance) / PLAN_FILENAME

    def instance_choices(self) -> list[InstanceInfo]:
        return list(self.instances) or [InstanceInfo(1, "01")]

    def instance_name(self, instance: str | int) -> str:
        target = str(instance or "").strip()
        for item in self.instance_choices():
            if str(item.idx) == target:
                return item.name
        return f"{int(target):02d}" if target.isdigit() else "当前账号"


@dataclass
class Plan:
    """引擎计划。"""

    app_order: list[str] = field(default_factory=list)
    app_run_list: list[str] = field(default_factory=list)
    source: str = "default"  # default / file
    unknown_blocks: list = field(default_factory=list)  # 原样保留的其它配置块

    @property
    def enabled(self) -> set[str]:
        return set(self.app_run_list)

    @property
    def counts(self) -> tuple[int, int]:
        return len(self.app_run_list), len(self.app_order)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as error:
        raise EngineError(f"读取配置失败：{path}\n{error}") from error


def inspect(root: str | Path) -> EngineInfo:
    """校验并描述一个引擎目录，失败抛 EngineError。"""

    path = Path(root).expanduser()
    if not path.is_dir():
        raise EngineError(f"目录不存在：{path}")
    root = path.resolve()

    config_dir = root / "config"
    runtime_dir = root / ".runtime"
    source_entry = root / "src" / "zzz_od" / "application" / "zzz_application_launcher.py"

    launcher: Path | None = None
    candidates = [item for item in root.iterdir() if item.is_file() and _LAUNCHER_RE.match(item.name)]
    if candidates:
        # 集成启动器优先：名字里带 runtime 的那个是给普通用户用的
        candidates.sort(key=lambda item: (0 if "runtime" in item.name.lower() else 1, len(item.name)))
        launcher = candidates[0]

    # 刚解压、还没运行过的集成包没有 config 目录，不能因此判成「不是引擎」
    if not config_dir.is_dir() and not runtime_dir.is_dir():
        raise EngineError("这不像是引擎目录：缺少 config（或 .runtime）文件夹。请选择引擎安装目录（含启动器）。")
    if launcher is None and not source_entry.is_file():
        raise EngineError("这个目录里没有找到启动器，也没有找到源码入口。请重新选择引擎安装目录。")
    if not has_engine_markers(root):
        raise EngineError(
            "这个目录里没有引擎的特征配置（config/one_dragon.yml、config/01 或 .runtime 之一）。\n"
            "别选到游戏平台或启动器的安装目录，要选自动化程序自己的安装根目录。"
        )

    mode = "integrated" if launcher is not None else "source"
    python: Path | None = None
    if mode == "source":
        for candidate in (
            root / ".venv" / "Scripts" / "python.exe",
            root / "venv" / "Scripts" / "python.exe",
        ):
            if candidate.is_file():
                python = candidate
                break
        if python is None:
            found = shutil.which("python")
            python = Path(found) if found else None

    info = EngineInfo(
        root=root,
        mode=mode,
        launcher=launcher,
        python=python,
        entry=source_entry if source_entry.is_file() else None,
        version=_version_of(root, launcher),
    )
    info.instances = read_instances(info)
    return info


def has_engine_markers(root: Path) -> bool:
    """是否具备引擎的「特征配置」。

    光有 config 目录和某个 launcher.exe 不够——游戏平台（WeGame 之类）也是这个形状，
    所以这里再要求至少一个只有引擎才会写出来的东西。
    """

    if (root / "src" / "zzz_od").is_dir():
        return True
    if (root / ".runtime").is_dir():
        return True

    config_dir = root / "config"
    if not config_dir.is_dir():
        return False
    if (config_dir / INSTANCE_CONFIG).is_file():
        return True
    try:
        for child in config_dir.iterdir():
            if child.is_dir() and child.name.isdigit() and (child / PLAN_FILENAME).is_file():
                return True
    except OSError:
        return False
    return False


def _version_of(root: Path, launcher: Path | None) -> str:
    """尽量给出一个人类可读的版本标记，读不到就用启动器的日期。"""

    for name in ("version.txt", "VERSION"):
        candidate = root / name
        if candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8", errors="ignore").strip()
            except OSError:
                continue
            if text:
                return text.splitlines()[0][:32]

    anchor = launcher or (root / "src")
    try:
        import datetime

        stamp = datetime.datetime.fromtimestamp(anchor.stat().st_mtime)
        return stamp.strftime("%Y-%m-%d")
    except OSError:
        return ""


def read_instances(info: EngineInfo) -> list[InstanceInfo]:
    """读账号列表；读不到就退化成「按目录推断」，再不行就只有一个 01。"""

    entries: list[dict[str, str]] = []
    config_file = info.config_dir / INSTANCE_CONFIG
    if config_file.is_file():
        try:
            entries = yamlite.iter_mapping_list(_read_text(config_file), "instance_list")
        except EngineError:
            entries = []

    result: list[InstanceInfo] = []
    for entry in entries:
        try:
            idx = int(entry.get("idx", len(result) + 1))
        except (TypeError, ValueError):
            continue
        result.append(
            InstanceInfo(
                idx=idx,
                name=str(entry.get("name") or f"{idx:02d}"),
                enabled=str(entry.get("active_in_od", "true")).lower() not in ("false", "no", "0"),
            )
        )

    if result:
        return sorted(result, key=lambda item: item.idx)

    folders = sorted(
        int(item.name)
        for item in info.config_dir.iterdir()
        if item.is_dir() and item.name.isdigit()
    ) if info.config_dir.is_dir() else []
    if folders:
        return [InstanceInfo(idx=idx, name=f"{idx:02d}") for idx in folders]
    return [InstanceInfo(idx=1, name="01")]


def read_plan(info: EngineInfo, instance: str | int) -> Plan:
    """读取运行计划；文件不存在时给出与引擎默认一致的初始化计划。"""

    path = info.plan_path(instance)
    if not path.is_file():
        order = ordered_app_ids([task.app_id for task in DEFAULT_TASKS])
        return Plan(app_order=order, app_run_list=list(DEFAULT_PLAN), source="default")

    data, unknown = yamlite.load_plan(_read_text(path))
    order = [item for item in data.get("app_order", []) if item.strip()]
    run_list = [item for item in data.get("app_run_list", []) if item.strip()]
    if not order:
        order = ordered_app_ids(run_list or [task.app_id for task in DEFAULT_TASKS])
    return Plan(app_order=order, app_run_list=run_list, source="file", unknown_blocks=unknown)


def merge_order(existing: Iterable[str], selected: Iterable[str]) -> list[str]:
    """在已有顺序上补齐新选中的任务，保持稳定的相对次序。"""

    order = [item for item in existing if item]
    selected_ids = ordered_app_ids(selected)

    for app_id in ordered_app_ids([task.app_id for task in DEFAULT_TASKS]):
        if app_id not in order:
            order.append(app_id)

    for app_id in selected_ids:
        if app_id not in order:
            order.append(app_id)

    # 计划里不能出现流程总控自身（它负责调度，不是可选任务）
    return [item for item in order if item != PLAN_APP_ID]


def write_plan(
    info: EngineInfo,
    instance: str | int,
    run_list: Iterable[str],
    order: Iterable[str] | None = None,
) -> Plan:
    """写回计划。只动两个键，其它内容原样保留。"""

    path = info.plan_path(instance)
    path.parent.mkdir(parents=True, exist_ok=True)

    data: dict[str, list[str]] = {}
    unknown: list = []
    if path.is_file():
        try:
            data, unknown = yamlite.load_plan(_read_text(path))
        except EngineError:
            data, unknown = {}, []

    run_ids = [app_id for app_id in dict.fromkeys(run_list) if app_id and app_id != PLAN_APP_ID]
    existing_order = list(order) if order is not None else data.get("app_order", [])
    data["app_order"] = merge_order(existing_order, run_ids)
    data["app_run_list"] = run_ids

    text = yamlite.dump_plan(data, unknown)
    temp = path.with_suffix(".yml.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)

    logger.info("写入计划 %s：%s", path, ", ".join(run_ids) or "(空)")
    return Plan(
        app_order=data["app_order"],
        app_run_list=run_ids,
        source="file",
        unknown_blocks=unknown,
    )


# ---------------------------------------------------------------- 应用组开关

# 引擎真正执行「一条龙」时读的是应用组配置，不是上面那份计划；
# 两边都写，界面上勾的和实际跑起来的才一致。
GROUP_DIR = "one_dragon"
GROUP_FILENAME = "_group.yml"


def group_path(info: EngineInfo, instance: str | int) -> Path:
    return info.instance_dir(instance) / GROUP_DIR / GROUP_FILENAME


def read_group_enabled(info: EngineInfo, instance: str | int) -> list[str]:
    """读出应用组里当前启用的 app（按文件顺序）。"""

    path = group_path(info, instance)
    if not path.is_file():
        return []
    try:
        entries = yamlite.iter_mapping_list(_read_text(path), "app_list")
    except EngineError:
        return []
    enabled: list[str] = []
    for entry in entries:
        app_id = str(entry.get("app_id") or "").strip()
        if not app_id:
            continue
        flag = str(entry.get("enabled", "true")).strip().lower()
        if flag not in ("false", "0", "no", "off"):
            enabled.append(app_id)
    return enabled


def write_group_enabled(info: EngineInfo, instance: str | int, enabled_ids: Iterable[str]) -> bool:
    """把启用状态写回应用组配置。

    文件不存在时不动它——那是引擎还没初始化，交回它自己创建。
    返回是否真的写了。
    """

    path = group_path(info, instance)
    if not path.is_file():
        return False

    try:
        entries = yamlite.iter_mapping_list(_read_text(path), "app_list")
    except EngineError:
        return False
    if not entries:
        return False

    enabled = set(enabled_ids)
    lines = ["app_list:"]
    for entry in entries:
        app_id = str(entry.get("app_id") or "").strip()
        if not app_id:
            continue
        lines.append(f"- app_id: {app_id}")
        lines.append(f"  enabled: {'true' if app_id in enabled else 'false'}")

    temp = path.with_suffix(".yml.tmp")
    temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temp, path)
    logger.info("写入应用组开关：%s", ", ".join(sorted(enabled)) or "(全关)")
    return True


# ---------------------------------------------------------------- 引擎界面

def find_gui_window(info: EngineInfo) -> int | None:
    """找引擎自己的主窗口（不是命令行模式），找到就返回句柄。"""

    if os.name != "nt":
        return None

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    candidates: list[tuple[int, int]] = []  # (面积, 句柄)
    root = str(info.root).lower()

    def callback(hwnd, _lparam):
        try:
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if not buffer.value:
                return True
            if not user32.IsWindowVisible(hwnd):
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            handle = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED_INFORMATION
            if not handle:
                return True
            try:
                size = wintypes.DWORD(1024)
                path_buf = ctypes.create_unicode_buffer(1024)
                if kernel32.QueryFullProcessImageNameW(handle, 0, path_buf, ctypes.byref(size)):
                    exe = path_buf.value.lower()
                    if exe.startswith(root):
                        rect = wintypes.RECT()
                        user32.GetWindowRect(hwnd, ctypes.byref(rect))
                        area = max(0, rect.right - rect.left) * max(0, rect.bottom - rect.top)
                        candidates.append((area, int(hwnd)))
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 - 枚举窗口时不能因为单个窗口报错中断
            return True
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    if not candidates:
        return None
    # 取面积最大的那个：启动器可能同时有启动画面/提示窗
    candidates.sort(reverse=True)
    return candidates[0][1]


def focus_window(hwnd: int) -> None:
    if os.name != "nt":
        return
    import ctypes

    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)


def launch_gui(info: EngineInfo) -> int | None:
    """启动引擎界面；已经在运行就直接拉到前台。返回窗口句柄（拿不到就 None）。"""

    hwnd = find_gui_window(info)
    if hwnd is not None:
        focus_window(hwnd)
        return hwnd

    if info.launcher is None:
        raise EngineError("这台引擎没有启动器，无法打开界面。")

    logger.info("打开引擎界面：%s", info.launcher)
    try:
        subprocess.Popen(
            [str(info.launcher)],
            cwd=str(info.root),
            creationflags=CREATE_NO_WINDOW,
        )
    except OSError as error:
        raise EngineError(f"打开引擎界面失败：{error}") from error

    # 启动器自解压/自更新需要时间，给 30 秒
    deadline = time.time() + 30
    while time.time() < deadline:
        hwnd = find_gui_window(info)
        if hwnd is not None:
            focus_window(hwnd)
            return hwnd
        time.sleep(0.5)
    return None


@dataclass
class RunOptions:
    """一次运行的参数，映射到引擎启动器的命令行开关。"""

    instance: str = ""
    close_game: bool = True
    power_action: str = "none"  # none / shutdown / sleep / hibernate
    shutdown_delay: int = 60

    def to_args(self) -> list[str]:
        args: list[str] = []
        if self.close_game:
            args.append("-c")
        if self.power_action == "shutdown":
            args.extend(["-s", str(max(0, int(self.shutdown_delay)))])
        elif self.power_action == "sleep":
            args.append("--sleep")
        elif self.power_action == "hibernate":
            args.append("--hibernate")
        if self.instance:
            args.extend(["-i", str(self.instance)])
        return args


def build_command(info: EngineInfo, options: RunOptions) -> tuple[list[str], Path]:
    """拼出启动命令，返回 (命令, 工作目录)。"""

    if info.mode == "integrated" and info.launcher is not None:
        return [str(info.launcher), "-o", *options.to_args()], info.root

    if info.entry is None or info.python is None:
        raise EngineError("源码模式下缺少 Python 解释器或入口文件，无法启动。请改用集成启动器。")

    # 源码入口本身就是「整条流程」，不需要 -o
    return [str(info.python), str(info.entry), *options.to_args()], info.root


class EngineRunner:
    """管理引擎子进程：拉起、读输出、停止。

    刻意不依赖 Qt，方便在无界面环境下测试；界面层用 QTimer 轮询状态或通过回调
    接收输出。
    """

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._lock = threading.Lock()
        self._on_line: Callable[[str, str], None] | None = None
        self._on_exit: Callable[[int], None] | None = None

    # -- 状态 ---------------------------------------------------------------

    @property
    def pid(self) -> int | None:
        process = self._process
        return process.pid if process is not None and process.poll() is None else None

    def is_running(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    def attach_callbacks(
        self,
        on_line: Callable[[str, str], None] | None = None,
        on_exit: Callable[[int], None] | None = None,
    ) -> None:
        self._on_line = on_line
        self._on_exit = on_exit

    # -- 生命周期 -----------------------------------------------------------

    def start(self, command: list[str], cwd: Path) -> int:
        if self.is_running():
            raise EngineError("引擎已经在运行了。")

        logger.info("启动引擎：%s (cwd=%s)", " ".join(command), cwd)
        try:
            process = subprocess.Popen(
                command,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as error:
            raise EngineError(f"启动失败：{error}") from error

        with self._lock:
            self._process = process
            self._reader = threading.Thread(target=self._pump, args=(process,), daemon=True)
            self._reader.start()
        return process.pid

    def _pump(self, process: subprocess.Popen) -> None:
        stream = process.stdout
        if stream is not None:
            for raw in stream:
                line = raw.rstrip("\r\n")
                if not line.strip():
                    continue
                if self._on_line is not None:
                    try:
                        self._on_line(_level_of(line), line)
                    except Exception:  # noqa: BLE001 - 回调出错不能拖垮读取线程
                        logger.exception("输出回调异常")
        code = process.wait()
        logger.info("引擎退出，代码 %s", code)
        if self._on_exit is not None:
            try:
                self._on_exit(code)
            except Exception:  # noqa: BLE001
                logger.exception("退出回调异常")

    def stop(self, timeout: float = 8.0) -> None:
        process = self._process
        if process is None or process.poll() is not None:
            return
        logger.info("停止引擎 pid=%s", process.pid)
        _kill_tree(process.pid)
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()


def _level_of(line: str) -> str:
    lowered = line.lower()
    if "error" in lowered or "错误" in line or "异常" in line or "失败" in line:
        return "error"
    if "warn" in lowered or "警告" in line:
        return "warn"
    if "debug" in lowered:
        return "debug"
    return "info"


def _kill_tree(pid: int) -> None:
    try:
        import psutil  # 有就用，能连子进程一起收掉

        parent = psutil.Process(pid)
        for child in parent.children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
        parent.kill()
        return
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        logger.debug("psutil 结束进程失败，退回 taskkill", exc_info=True)

    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
    else:  # pragma: no cover - 非 Windows 仅做兜底
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def engine_processes(info: EngineInfo) -> list[int]:
    """找出目录属于这个引擎的进程，用于提示「已被其它方式拉起」。"""

    try:
        import psutil
    except ImportError:
        return []

    found: list[int] = []
    root = str(info.root).lower()
    for process in psutil.process_iter(["pid", "exe", "cmdline"]):
        try:
            exe = (process.info.get("exe") or "").lower()
            cmdline = " ".join(process.info.get("cmdline") or []).lower()
        except (psutil.Error, TypeError):
            continue
        if (exe and exe.startswith(root)) or (root in cmdline):
            if process.pid != os.getpid():
                found.append(process.pid)
    return found


# ---------------------------------------------------------------- 目录发现

def _looks_like_engine(folder: Path) -> bool:
    try:
        if not (folder / "config").is_dir() and not (folder / ".runtime").is_dir():
            return False
        if not has_engine_markers(folder):
            return False
        if (folder / "src" / "zzz_od").is_dir():
            return True
        for item in folder.iterdir():
            if item.is_file() and _LAUNCHER_RE.match(item.name):
                return True
    except (OSError, PermissionError):
        return False
    return False


def discover_roots() -> list[Path]:
    """可能藏着引擎的起点目录。深度有限，不会真的扫全盘。"""

    roots: list[Path] = []
    if os.name == "nt":
        for letter in "CDEFGH":
            drive = Path(f"{letter}:\\")
            if drive.exists():
                roots.append(drive)
    home = Path.home()
    for name in ("Downloads", "Desktop", "Documents"):
        candidate = home / name
        if candidate.is_dir():
            roots.append(candidate)
    return roots


def scan(
    roots: Iterable[Path] | None = None,
    max_depth: int = 3,
    limit: int = 4000,
    stop: threading.Event | None = None,
) -> list[Path]:
    """在有限预算内找引擎目录。返回候选目录（未验证）。"""

    found: list[Path] = []
    visited = 0
    for start in roots or discover_roots():
        if not start.is_dir():
            continue
        stack: list[tuple[Path, int]] = [(start, 0)]
        while stack:
            if stop is not None and stop.is_set():
                return found
            folder, depth = stack.pop()
            visited += 1
            if visited > limit:
                return found
            try:
                if _looks_like_engine(folder):
                    found.append(folder)
                    continue
                if depth >= max_depth:
                    continue
                for child in folder.iterdir():
                    if not child.is_dir():
                        continue
                    if child.name.lower() in _SKIP_DIRS:
                        continue
                    if child.name.startswith("."):
                        continue
                    stack.append((child, depth + 1))
            except (OSError, PermissionError):
                continue
    return found


def auto_detect(stop: threading.Event | None = None) -> EngineInfo | None:
    """自动扫描并返回第一个能验证通过的引擎。"""

    for candidate in scan(stop=stop):
        try:
            return inspect(candidate)
        except EngineError:
            continue
    return None


def open_in_explorer(path: Path) -> None:
    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":  # pragma: no cover
            subprocess.Popen(["open", str(path)])
        else:  # pragma: no cover
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        logger.warning("打开目录失败：%s", path)
