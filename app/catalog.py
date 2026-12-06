"""任务目录。

每一项对应引擎里的一个自动化应用（app_id 是两边唯一的约定）。
本软件只负责「选哪些、按什么顺序跑」，具体流程全部由引擎执行。
"""

from __future__ import annotations

from dataclasses import dataclass, field

GROUP_DAILY = "日常"
GROUP_WEEKLY = "周常"
GROUP_ASSISTANT = "战斗助手"
GROUP_TOOL = "工具"

GROUPS: tuple[str, ...] = (GROUP_DAILY, GROUP_WEEKLY, GROUP_ASSISTANT, GROUP_TOOL)

# 界面上筛选标签的顺序（助手不在这里，它们有自己的页面）
GROUP_FILTERS: tuple[tuple[str, str], ...] = (
    ("all", "全部"),
    (GROUP_DAILY, GROUP_DAILY),
    (GROUP_WEEKLY, GROUP_WEEKLY),
    (GROUP_TOOL, GROUP_TOOL),
)


@dataclass(frozen=True)
class TaskSpec:
    """一个可勾选的任务。"""

    app_id: str
    name: str
    desc: str
    group: str
    icon: str = "tasks"
    kind: str = "run"  # run = 一次性流程；assistant = 常驻助手；tool = 辅助工具

    @property
    def is_assistant(self) -> bool:
        return self.kind == "assistant"


DEFAULT_TASKS: tuple[TaskSpec, ...] = (
    # ---------------- 日常 ----------------
    TaskSpec("redemption_code", "兑换码", "自动兑换当前可用的兑换码", GROUP_DAILY, "link"),
    TaskSpec("daily_signin", "每日签到", "完成每日签到类领取", GROUP_DAILY, "calendar"),
    TaskSpec("email", "邮件", "领取邮箱里的全部附件", GROUP_DAILY, "file"),
    TaskSpec("coffee", "咖啡店", "每日点单，恢复电量并拿增益", GROUP_DAILY, "bell"),
    TaskSpec("suibian_temple", "随便观", "完成随便观的每日委托", GROUP_DAILY, "grid"),
    TaskSpec("random_play", "录像店营业", "把录像店营业流程跑完", GROUP_DAILY, "play"),
    TaskSpec("scratch_card", "刮刮卡", "每日刮刮卡奖励", GROUP_DAILY, "layers"),
    TaskSpec("trigrams_collection", "卦象集录", "每日卦象集录玩法", GROUP_DAILY, "layers"),
    TaskSpec("engagement_reward", "活跃度奖励", "按活跃度领取阶段奖励", GROUP_DAILY, "check"),
    TaskSpec("city_fund", "丽都城募", "领取丽都城募奖励", GROUP_DAILY, "download"),
    TaskSpec("ridu_weekly", "丽都周纪", "领取丽都周纪奖励", GROUP_DAILY, "calendar"),
    TaskSpec("charge_plan", "体力刷本", "按体力计划自动清空电量", GROUP_DAILY, "timer"),
    TaskSpec("drive_disc_dismantle", "驱动盘拆解", "按规则拆解多余驱动盘", GROUP_DAILY, "trash"),
    TaskSpec("hou_hou_bakery", "吼吼饼铺", "完成饼铺玩法", GROUP_DAILY, "grid"),
    # ---------------- 周常 ----------------
    TaskSpec("notorious_hunt", "恶名狩猎", "每周恶名狩猎流程", GROUP_WEEKLY, "gamepad"),
    TaskSpec("withered_domain", "枯萎之都", "空洞玩法：枯萎之都", GROUP_WEEKLY, "layers"),
    TaskSpec("lost_void", "迷失之地", "空洞玩法：迷失之地", GROUP_WEEKLY, "grid"),
    TaskSpec("hollow_eval_speed", "零号业绩速刷", "快速刷取零号业绩", GROUP_WEEKLY, "bolt"),
    TaskSpec("shiyu_defense", "式舆防卫战", "防卫战挑战与领取", GROUP_WEEKLY, "pulse"),
    TaskSpec("intel_board", "情报板", "每周情报板委托", GROUP_WEEKLY, "tasks"),
    TaskSpec("world_patrol", "锄大地", "清理野怪攒基础材料", GROUP_WEEKLY, "history"),
    TaskSpec("life_on_line", "真·拿命验收", "刷取丁尼（引擎侧已标记为待移除）", GROUP_WEEKLY, "alert"),
    # ---------------- 战斗助手 ----------------
    TaskSpec("auto_battle", "自动战斗", "战斗中自动连招、切人、接终结技", GROUP_ASSISTANT, "gamepad", "assistant"),
    TaskSpec("dodge_assistant", "闪避助手", "识别画面闪光自动闪避", GROUP_ASSISTANT, "pulse", "assistant"),
    TaskSpec("commission_assistant", "委托助手", "自动战斗 + 剧情点击 + 钓鱼", GROUP_ASSISTANT, "chat", "assistant"),
    # ---------------- 工具 ----------------
    TaskSpec("notify", "通知", "把运行结果推送到外部渠道", GROUP_TOOL, "bell"),
    TaskSpec("mouse_sensitivity_checker", "鼠标灵敏度检测", "检查游戏内鼠标灵敏度是否可用", GROUP_TOOL, "scan"),
    TaskSpec("predefined_team_checker", "预备编队识别", "检查预备编队是否与配置一致", GROUP_TOOL, "users"),
)

TASKS_BY_ID: dict[str, TaskSpec] = {task.app_id: task for task in DEFAULT_TASKS}

# 常驻助手：引擎的一条龙流程不会执行它们，只能在引擎界面里开关
ASSISTANT_IDS: frozenset[str] = frozenset(
    task.app_id for task in DEFAULT_TASKS if task.kind == "assistant"
)

# 全新安装时默认勾选的日常套装
DEFAULT_PLAN: tuple[str, ...] = (
    "redemption_code",
    "email",
    "coffee",
    "charge_plan",
    "engagement_reward",
    "city_fund",
    "drive_disc_dismantle",
)

# 引擎里负责串起整条流程的 app，不当作普通任务展示
PLAN_APP_ID = "one_dragon"


def tasks_in_group(group: str) -> list[TaskSpec]:
    if group == "all":
        return list(DEFAULT_TASKS)
    return [task for task in DEFAULT_TASKS if task.group == group]


def task_spec(app_id: str) -> TaskSpec | None:
    return TASKS_BY_ID.get(app_id)


def is_assistant(app_id: str) -> bool:
    return app_id in ASSISTANT_IDS


def is_group_app(app_id: str) -> bool:
    """是否是「一条龙」能调度的应用（助手类不是）。"""

    return app_id not in ASSISTANT_IDS


def display_name(app_id: str) -> str:
    spec = TASKS_BY_ID.get(app_id)
    return spec.name if spec else app_id


def ordered_app_ids(app_ids) -> list[str]:
    """按目录顺序整理用户选中的任务，保证每次写进计划的顺序稳定。"""

    wanted = set(app_ids)
    ordered = [task.app_id for task in DEFAULT_TASKS if task.app_id in wanted]
    # 目录里没有的（引擎新增的应用）也不要丢，排在后面
    ordered.extend(sorted(wanted - set(ordered)))
    return ordered


def unknown_app_ids(app_ids) -> list[str]:
    return [app_id for app_id in app_ids if app_id not in TASKS_BY_ID and app_id != PLAN_APP_ID]
