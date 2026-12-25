#!/usr/bin/env python3
"""VibeMotion Studio 纯美学视觉主题 Token（与 remotion/src/director/themes.ts 严格同源）。

仅保留 4 套纯设计 Token：
- ``vox_magazine``      Vox 杂志科普（暖纸、墨黑、朱砂红，衬线大标题）
- ``apple_minimal``     Apple 极简白（纯净白、碳黑、钴蓝，大留白无衬线）
- ``black_gold_cinema`` 黑金电影（曜石黑、拉丝鎏金、琥珀光晕，电影暗角）
- ``deep_space_tech``   深空科技（深空蓝黑、电光青、极光紫）

不绑定任何固定画面模板、场景原型或道具库。
"""
from __future__ import annotations

from typing import Any

CANONICAL_THEME_IDS: tuple[str, ...] = (
    "vox_magazine",
    "apple_minimal",
    "black_gold_cinema",
    "deep_space_tech",
)

THEME_ALIASES: dict[str, str] = {
    "vox-editorial": "vox_magazine",
    "vox-magazine": "vox_magazine",
    "minimal-white": "apple_minimal",
    "apple-minimal": "apple_minimal",
    "black-gold": "black_gold_cinema",
    "black-gold-cinema": "black_gold_cinema",
    "cyber-studio": "deep_space_tech",
    "deep-space-tech": "deep_space_tech",
}

THEME_TOKENS: dict[str, dict[str, Any]] = {
    "vox_magazine": {
        "id": "vox_magazine",
        "name": "Vox 杂志科普",
        "label": "VOX MAGAZINE",
        "subtitle": "复古暖纸质感 + 墨黑衬线大字 + 朱砂红强调，杂志编排与知识图解首选",
        "mode": "light",
        "isLight": True,
        "bg": "#F6F1E7",
        "bgGradient": "radial-gradient(ellipse at 22% 18%, #FBF7EE 0%, #F6F1E7 52%, #E9DFCC 100%)",
        "surface": "rgba(255, 253, 248, 0.88)",
        "text": "#171614",
        "muted": "#5C564C",
        "accent": "#D93B22",
        "accentBright": "#B92E18",
        "accentSecondary": "#B87A1E",
        "swatches": ["#F6F1E7", "#FFFDF8", "#D93B22", "#B87A1E", "#171614"],
        "meshColors": ["#F4D6BE", "#F2C57C", "#EBC2B2", "#FBF6EA"],
        "grainOpacity": 0.08,
        "glassHighlight": 0.62,
        "glassSurface": "rgba(255, 253, 248, 0.88)",
        "vignette": 0.22,
        "captionTone": "light",
        "contrastRatio": 14.6,
        "narrativeTone": "克制、锐利、纪录片杂志感",
        "colorDirectives": "暖纸底色配墨黑主字与朱砂红焦点，严禁高饱和霓虹色污染",
        "typographyRule": "衬线大标题与无衬线极细注释形成强层级对比，画面留白 ≥30%",
        "motionRule": "物理弹簧入场 + 精准几何生长与持续微动势，严禁纯线性淡入淡出",
        "typography": {
            "fontDisplay": "'Noto Serif SC', 'Songti SC', 'STSong', Georgia, serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.02,
        },
    },
    "apple_minimal": {
        "id": "apple_minimal",
        "name": "Apple 极简白",
        "label": "APPLE MINIMAL",
        "subtitle": "纯净柔白 + 碳黑无衬线 + 钴蓝点睛，克制留白与精密几何比例",
        "mode": "light",
        "isLight": True,
        "bg": "#F7F8FA",
        "bgGradient": "radial-gradient(ellipse at 76% 14%, #EEF4FF 0%, #F7F8FA 55%, #EDF1F6 100%)",
        "surface": "rgba(255, 255, 255, 0.86)",
        "text": "#0B1220",
        "muted": "#5B6472",
        "accent": "#2563EB",
        "accentBright": "#1D4ED8",
        "accentSecondary": "#0EA5E9",
        "swatches": ["#F7F8FA", "#FFFFFF", "#2563EB", "#0EA5E9", "#0B1220"],
        "meshColors": ["#DCE8FF", "#E5F4FF", "#ECE8FF", "#FFFFFF"],
        "grainOpacity": 0.03,
        "glassHighlight": 0.86,
        "glassSurface": "rgba(255, 255, 255, 0.86)",
        "vignette": 0.10,
        "captionTone": "light",
        "contrastRatio": 17.2,
        "narrativeTone": "纯净、克制、精密产品发布会感",
        "colorDirectives": "柔白画布配碳黑字与钴蓝点睛，保持极高明度对比与通透空气感",
        "typographyRule": "无衬线紧字距大字主视觉 + 极简数据标签，画面留白 ≥35%",
        "motionRule": "丝滑阻尼弹簧落位 + 轻盈缩放与空间景深，严禁生硬线性跳变",
        "typography": {
            "fontDisplay": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.035,
        },
    },
    "black_gold_cinema": {
        "id": "black_gold_cinema",
        "name": "黑金电影",
        "label": "BLACK GOLD CINEMA",
        "subtitle": "曜石深黑 + 拉丝鎏金 + 暖琥珀氛围光，胶片颗粒与电影暗角拉满质感",
        "mode": "dark",
        "isLight": False,
        "bg": "#080705",
        "bgGradient": "radial-gradient(ellipse at 66% 28%, #2B1D0D 0%, #120D07 48%, #060504 100%)",
        "surface": "rgba(24, 19, 12, 0.82)",
        "text": "#F7EFE0",
        "muted": "#B8A589",
        "accent": "#E8BC66",
        "accentBright": "#FAE09E",
        "accentSecondary": "#D98440",
        "swatches": ["#080705", "#18130C", "#E8BC66", "#D98440", "#F7EFE0"],
        "meshColors": ["#6B4917", "#9A6A24", "#3A2610", "#C8963E"],
        "grainOpacity": 0.12,
        "glassHighlight": 0.72,
        "glassSurface": "rgba(24, 19, 12, 0.82)",
        "vignette": 0.58,
        "captionTone": "dark",
        "contrastRatio": 15.8,
        "narrativeTone": "深邃、庄重、史诗纪录片质感",
        "colorDirectives": "曜石暗底配拉丝鎏金与暖琥珀高光，严禁廉价荧光绿紫",
        "typographyRule": "衬线史诗大字配极细金色分割线与注记，画面留白 ≥32%",
        "motionRule": "大阻尼电影级推进 + 光晕流转与笔画描绘，严禁纯线性淡入淡出",
        "typography": {
            "fontDisplay": "'Noto Serif SC', 'Songti SC', 'STSong', Georgia, serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.015,
        },
    },
    "deep_space_tech": {
        "id": "deep_space_tech",
        "name": "深空科技",
        "label": "DEEP SPACE TECH",
        "subtitle": "深空蓝黑 + 电光青 + 极光紫，适合 AI / 工程 / 系统架构深度拆解",
        "mode": "dark",
        "isLight": False,
        "bg": "#060B16",
        "bgGradient": "radial-gradient(ellipse at 70% 22%, #10284A 0%, #091528 50%, #050A14 100%)",
        "surface": "rgba(15, 27, 48, 0.78)",
        "text": "#F1F5F9",
        "muted": "#98A6BC",
        "accent": "#38BDF8",
        "accentBright": "#7DD3FC",
        "accentSecondary": "#818CF8",
        "swatches": ["#060B16", "#0F1B30", "#38BDF8", "#818CF8", "#F1F5F9"],
        "meshColors": ["#124E78", "#2B3F8C", "#0D3550", "#38BDF8"],
        "grainOpacity": 0.09,
        "glassHighlight": 0.70,
        "glassSurface": "rgba(15, 27, 48, 0.78)",
        "vignette": 0.50,
        "captionTone": "dark",
        "contrastRatio": 16.4,
        "narrativeTone": "冷峻、精密、前沿实验室工程感",
        "colorDirectives": "深空蓝黑底色配电光青与极光紫信号光，层次分明克制不刺眼",
        "typographyRule": "无衬线硬朗标题 + 等宽字体精密数值刻度，画面留白 ≥30%",
        "motionRule": "弹性矢量路径生长 + 节点信号脉动 + 空间透视，严禁纯线性淡入淡出",
        "typography": {
            "fontDisplay": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 780,
            "headlineTracking": -0.025,
        },
    },
}

VISUAL_THEMES: list[dict[str, Any]] = [dict(THEME_TOKENS[k]) for k in CANONICAL_THEME_IDS]


def list_visual_themes() -> list[dict[str, Any]]:
    """返回四套纯美学视觉主题 Token 列表。"""
    return [dict(THEME_TOKENS[k]) for k in CANONICAL_THEME_IDS]


def canonical_theme_id(style_id: str | None) -> str:
    raw = str(style_id or "").strip()
    if raw in THEME_TOKENS:
        return raw
    if raw in THEME_ALIASES:
        return THEME_ALIASES[raw]
    return "deep_space_tech"


def get_theme_tokens(style_id: str | None) -> dict[str, Any]:
    """按主题 ID（含旧别名兼容）返回纯设计 Token 字典副本。"""
    key = canonical_theme_id(style_id)
    return dict(THEME_TOKENS[key])


def resolve_visual_style(
    requested_style: str | None = None,
    domain: str = "general",
    mood: str = "focused",
    title: str = "",
) -> str:
    """将用户选择的风格或题材情绪解析为 4 套规范视觉主题之一。"""
    raw = str(requested_style or "").strip()
    if raw in THEME_TOKENS:
        return raw
    if raw in THEME_ALIASES:
        return THEME_ALIASES[raw]
    text = f"{domain} {mood} {title}".lower()
    if any(k in text for k in ("历史", "哲学", "人文", "史诗", "文化", "humanities", "warm")):
        return "black_gold_cinema"
    if any(k in text for k in ("经济", "社会", "心理", "商业", "杂志", "科普", "vox", "bright")):
        return "vox_magazine"
    if any(k in text for k in ("数学", "几何", "极简", "设计", "产品", "apple", "math", "curious")):
        return "apple_minimal"
    return "deep_space_tech"
