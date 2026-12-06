"""界面主题。

在组件库自带的浅色/深色 token 之上，换成 shadcn 风格的中性色（zinc）：
圆角更小、描边更淡、主按钮用反色。只改 token 与样式字符串，不碰组件实现。
"""

from __future__ import annotations

import importlib

LIGHT = {
    "window": "#FFFFFF",
    "sidebar": "#FAFAFA",
    "surface": "#FFFFFF",
    "surface_alt": "#FAFAFA",
    "control": "#FFFFFF",
    "control_hover": "#F4F4F5",
    "control_pressed": "#E4E4E7",
    "border": "#E4E4E7",
    "border_strong": "#D4D4D8",
    "separator": "#E4E4E7",
    "text": "#09090B",
    "text_secondary": "#52525B",
    "text_tertiary": "#71717A",
    "text_disabled": "#A1A1AA",
    "switch_off": "#D4D4D8",
    "scrim": "rgba(0, 0, 0, 90)",
    "shadow": "#000000",
    "success": "#16A34A",
    "warning": "#CA8A04",
    "danger": "#DC2626",
    "on_accent": "#FAFAFA",
}

DARK = {
    "window": "#09090B",
    "sidebar": "#09090B",
    "surface": "#0F0F11",
    "surface_alt": "#18181B",
    "control": "#18181B",
    "control_hover": "#27272A",
    "control_pressed": "#3F3F46",
    "border": "#27272A",
    "border_strong": "#3F3F46",
    "separator": "#1F1F23",
    "text": "#FAFAFA",
    "text_secondary": "#A1A1AA",
    "text_tertiary": "#71717A",
    "text_disabled": "#52525B",
    "switch_off": "#3F3F46",
    "scrim": "rgba(0, 0, 0, 140)",
    "shadow": "#000000",
    "success": "#22C55E",
    "warning": "#EAB308",
    "danger": "#EF4444",
    "on_accent": "#09090B",
}

ACCENT = {"light": "#18181B", "dark": "#FAFAFA"}
ON_ACCENT = {"light": "#FAFAFA", "dark": "#09090B"}

FONT_FAMILY = (
    '"Inter", "Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI", "PingFang SC", sans-serif'
)
MONO_FONT_FAMILY = '"Geist Mono", "Cascadia Mono", "JetBrains Mono", Consolas, monospace'

_RADIUS_MAP = {
    "14px": "12px",
    "10px": "10px",
}

_BUILD_WRAPPED = False

# 本软件自己的控件样式。取 token 拼出来，跟随明暗主题。
_EXTRA_TEMPLATE = """
QWidget#appRoot, QWidget#appBody, QWidget#appContent, QStackedWidget#appStack,
QWidget#pageScroll, QWidget#pageViewport {{ background: transparent; }}
QFrame#appSidebar {{ background: {sidebar}; border-right: 1px solid {border}; }}
QFrame#appStatusBar {{ background: transparent; border-bottom: 1px solid {border}; }}
QFrame#heroCard {{ background: {surface}; border: 1px solid {border}; border-radius: 14px; }}
QFrame#statTile {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#sectionCard {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#taskRow {{ background: {surface}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#taskRow:hover {{ background: {hover}; border-color: {border_strong}; }}
QFrame#taskRow[enabled="true"] {{ border-color: {accent_border}; }}
QFrame#groupCard {{ background: {surface_alt}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#chip {{ background: {hover}; border: 1px solid {border}; border-radius: 9px; }}
QLabel#chipText {{ color: {text_secondary}; font-size: 12px; }}
QLabel#taskName {{ font-size: 13.5px; font-weight: 500; }}
QLabel#taskDesc {{ color: {text_tertiary}; font-size: 12px; }}
QLabel#taskGroupTitle {{ color: {text_secondary}; font-size: 12px; font-weight: 600; }}
QLabel#mono {{ font-family: {mono}; font-size: 12px; }}
QPlainTextEdit#logView {{
    background: {surface_alt}; border: 1px solid {border}; border-radius: 12px;
    color: {text}; font-family: {mono}; font-size: 12px; padding: 8px;
}}
QLineEdit#pathEdit {{
    background: {control}; border: 1px solid {border_strong}; border-radius: 8px;
    padding: 7px 10px; color: {text};
}}
QScrollArea {{ background: transparent; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px 2px 2px 0; }}
QScrollBar::handle:vertical {{ background: {border_strong}; border-radius: 4px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {text_tertiary}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
/* 主按钮是「反色」，文字/图标要用对应前景色，否则深色主题下白底白字 */
Button[variant="primary"] QLabel#buttonText,
Button[variant="primary"] QLabel#buttonIcon {{ color: {on_accent}; }}
Button[variant="primary"] QLabel[role="kbd"] {{ color: {on_accent}; background: rgba(127, 127, 127, 40); }}
"""


def _tokens(dark: bool) -> dict[str, str]:
    source = DARK if dark else LIGHT
    tokens = dict(source)
    tokens["hover"] = source["control_hover"]
    tokens["accent_border"] = "#3F3F46" if dark else "#D4D4D8"
    tokens["mono"] = MONO_FONT_FAMILY
    tokens["on_accent"] = ON_ACCENT["dark" if dark else "light"]
    return tokens


def _extra_qss(dark: bool) -> str:
    return _EXTRA_TEMPLATE.format(**_tokens(dark))


def apply(dark: bool) -> None:
    """在创建窗口前调用，一次性替换配色、字体与样式构建函数。

    可以重复调用（界面里切明暗主题会走这里），但样式构建函数只包一层，
    否则每切一次主题就会多叠一份 QSS。
    """

    kit_theme = importlib.import_module("ok.ui.qt.kit.theme")
    kit_qss = importlib.import_module("ok.ui.qt.kit.qss")

    kit_theme.LIGHT_TOKENS.clear()
    kit_theme.LIGHT_TOKENS.update(LIGHT)
    kit_theme.DARK_TOKENS.clear()
    kit_theme.DARK_TOKENS.update(DARK)

    kit_theme.FONT_FAMILY = FONT_FAMILY
    kit_theme.MONO_FONT_FAMILY = MONO_FONT_FAMILY
    kit_qss.FONT_FAMILY = FONT_FAMILY
    kit_qss.MONO_FONT_FAMILY = MONO_FONT_FAMILY

    global _BUILD_WRAPPED
    if not _BUILD_WRAPPED:
        original_build = kit_qss.build_stylesheet

        def build(manager):  # noqa: ANN001 - 保持组件库原有签名
            css = original_build(manager)
            for old, new in _RADIUS_MAP.items():
                css = css.replace(f"border-radius: {old}", f"border-radius: {new}")
            return css + _extra_qss(manager.is_dark())

        kit_qss.build_stylesheet = build
        _BUILD_WRAPPED = True

    # 主按钮用反色（浅色主题近黑、深色主题近白），与 shadcn 一致
    def accent_color(self):  # noqa: ANN001
        from PySide6.QtGui import QColor

        return QColor(ACCENT["dark" if self.is_dark() else "light"])

    kit_theme.ThemeManager.accent = accent_color
    kit_theme.ThemeManager.set_accent = lambda self, color: None  # noqa: ARG005

    kit_theme.theme.set_theme(kit_theme.Theme.DARK if dark else kit_theme.Theme.LIGHT)


def accent_text_color(dark: bool) -> str:
    return ON_ACCENT["dark" if dark else "light"]
