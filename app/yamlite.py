"""只认计划文件那点语法的迷你 YAML 读写器。

为什么要它：计划文件只可能出现「两个字符串列表 + 少量其它键」，而 PyYAML 是
额外的安装负担（尤其在国内网络下）。这里只解析我们认识的形状，认不出来的块
原样保留，写回时逐字节还回去——不会被我们改坏。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")
ITEM_RE = re.compile(r"^\s*-\s+(.*)$")

PLAN_KEYS = ("app_order", "app_run_list")


def _strip_comment(text: str) -> str:
    """去掉行尾注释，简单跳过引号里的 #。"""

    quote = ""
    for index, char in enumerate(text):
        if char in ("'", '"'):
            if quote == char:
                quote = ""
            elif not quote:
                quote = char
        elif char == "#" and not quote and (index == 0 or text[index - 1] in " \t"):
            return text[:index]
    return text


def _unquote(text: str) -> str:
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _split_inline_list(text: str) -> list[str]:
    body = text.strip()
    if body.startswith("[") and body.endswith("]"):
        body = body[1:-1]
    if not body.strip():
        return []
    return [_unquote(part) for part in body.split(",") if _unquote(part)]


@dataclass
class Block:
    key: str
    lines: list[str] = field(default_factory=list)


def split_blocks(text: str) -> list[Block]:
    """按顶层 key 切块，保持原始顺序和缩进。"""

    blocks: list[Block] = []
    prefix: list[str] = []  # 文件开头的注释/空行
    current: Block | None = None

    for raw in text.splitlines():
        match = KEY_RE.match(raw)
        if match:
            if current is not None:
                blocks.append(current)
            elif prefix:
                blocks.append(Block("", prefix))
                prefix = []
            current = Block(match.group(1), [raw])
        elif current is not None:
            current.lines.append(raw)
        else:
            prefix.append(raw)

    if current is not None:
        blocks.append(current)
    if prefix:
        blocks.append(Block("", prefix))
    return blocks


def _parse_scalar(value: str) -> str:
    return _unquote(_strip_comment(value).strip())


def parse_list_block(block: Block) -> list[str] | None:
    """把一个块解析成字符串列表；形状不认识就返回 None。"""

    first = block.lines[0]
    match = KEY_RE.match(first)
    if match is None:
        return None
    inline = _strip_comment(match.group(2)).strip()
    if inline:
        if inline.startswith("["):
            return _split_inline_list(inline)
        return None

    items: list[str] = []
    for raw in block.lines[1:]:
        stripped = raw.strip()
        if not stripped:
            continue
        if stripped.startswith("#"):
            continue
        item_match = ITEM_RE.match(stripped)
        if item_match is None:
            return None
        items.append(_parse_scalar(item_match.group(1)))
    return items


def load_plan(text: str) -> tuple[dict[str, list[str]], list[Block]]:
    """读计划：已知键解析成列表，其它块原样返回。"""

    data: dict[str, list[str]] = {}
    unknown: list[Block] = []

    for block in split_blocks(text):
        if block.key in PLAN_KEYS:
            parsed = parse_list_block(block)
            if parsed is not None:
                data[block.key] = parsed
                continue
        unknown.append(block)

    return data, unknown


def dump_plan(data: dict[str, list[str]], unknown: list[Block] | None = None) -> str:
    """写计划：先写已知键，再把原样保留的块接回去。"""

    lines: list[str] = []
    for key in PLAN_KEYS:
        items = data.get(key) or []
        lines.append(f"{key}:")
        if items:
            for item in items:
                lines.append(f"- {item}")
        else:
            lines[-1] = f"{key}: []"

    for block in unknown or []:
        if block.key in PLAN_KEYS:
            continue
        lines.extend(block.lines)

    return "\n".join(lines).rstrip("\n") + "\n"


def iter_mapping_list(text: str, key: str) -> list[dict[str, str]]:
    """把 ``- idx: 1`` 这种「对象列表」读成字典列表（只支持一层、标量值）。

    引擎的账号配置就是这个形状；如果格式超出预期，返回空列表，调用方会退化处理。
    """

    result: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    active = False

    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        top = KEY_RE.match(raw)
        if top:
            active = top.group(1) == key
            if active and _strip_comment(top.group(2)).strip().startswith("["):
                active = False
            continue
        if not active:
            continue
        if stripped.startswith("- "):
            if current:
                result.append(current)
            current = {}
            pair = KEY_RE.match(stripped[2:].strip())
            if pair:
                current[pair.group(1)] = _parse_scalar(pair.group(2))
        elif current is not None:
            pair = KEY_RE.match(stripped)
            if pair:
                current[pair.group(1)] = _parse_scalar(pair.group(2))
            else:
                return []

    if current:
        result.append(current)
    return result
