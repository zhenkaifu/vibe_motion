#!/usr/bin/env python3
"""高审美视觉风格体系：4 套精调电影/杂志主题 Token + 既有别名兼容。

4 套规范主题 ID（与 remotion/src/director/themes.ts 严格一一对应）：
- ``vox_magazine``      Vox 杂志科普（暖纸、墨黑、朱砂红，衬线大标题）
- ``apple_minimal``     Apple 极简白（纯净白、碳黑、钴蓝，大留白无衬线）
- ``black_gold_cinema`` 黑金电影（曜石黑、拉丝鎏金、琥珀光晕，电影暗角）
- ``deep_space_tech``   深空科技（深空蓝黑、电光青、极光紫，冷调网格光网）

每套主题除基础色板外，还携带 Cinema Motion Engine 直接消费的 Token：
``meshColors``（流体光网色团）、``grainOpacity``（胶片颗粒强度）、
``glassHighlight``（玻璃 1px 镜面高光强度）、``glassSurface``、``vignette``
与字体配对 ``typography``。旧版连字符主题键通过 ``THEME_ALIASES`` 平滑映射。
"""
from __future__ import annotations

from typing import Any

VISUAL_THEMES: list[dict[str, Any]] = [
    {
        "id": "auto",
        "name": "智能动态匹配",
        "subtitle": "自动跟随参考视频色板、题材或音乐情绪切换高审美画风",
        "mode": "auto",
        "swatches": ["#080705", "#F6F1E7", "#E8BC66", "#D93B22", "#38BDF8"],
    },
    {
        "id": "vox_magazine",
        "name": "Vox 杂志科普",
        "subtitle": "复古暖纸质感 + 墨黑衬线大字 + 朱砂红强调，杂志编排与知识图解首选",
        "mode": "light",
        "swatches": ["#F6F1E7", "#FFFDF8", "#D93B22", "#B87A1E", "#171614"],
        "meshColors": ["#F4D6BE", "#F2C57C", "#EBC2B2", "#FBF6EA"],
        "grainOpacity": 0.08,
        "glassHighlight": 0.62,
        "glassSurface": "rgba(255, 253, 248, 0.88)",
        "vignette": 0.22,
        "contrastRatio": 14.6,
        "typography": {
            "fontDisplay": "'Noto Serif SC', 'Songti SC', Georgia, serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.02,
        },
    },
    {
        "id": "apple_minimal",
        "name": "Apple 极简白",
        "subtitle": "纯净柔白 + 碳黑无衬线 + 钴蓝点睛，克制留白与精密几何比例",
        "mode": "light",
        "swatches": ["#F7F8FA", "#FFFFFF", "#2563EB", "#0EA5E9", "#0B1220"],
        "meshColors": ["#DCE8FF", "#E5F4FF", "#ECE8FF", "#FFFFFF"],
        "grainOpacity": 0.03,
        "glassHighlight": 0.86,
        "glassSurface": "rgba(255, 255, 255, 0.86)",
        "vignette": 0.10,
        "contrastRatio": 17.2,
        "typography": {
            "fontDisplay": "'Noto Sans SC', 'PingFang SC', 'Inter', system-ui, sans-serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.035,
        },
    },
    {
        "id": "black_gold_cinema",
        "name": "黑金电影",
        "subtitle": "曜石深黑 + 拉丝鎏金 + 暖琥珀氛围光，胶片颗粒与电影暗角拉满质感",
        "mode": "dark",
        "swatches": ["#080705", "#18130C", "#E8BC66", "#D98440", "#F7EFE0"],
        "meshColors": ["#6B4917", "#9A6A24", "#3A2610", "#C8963E"],
        "grainOpacity": 0.12,
        "glassHighlight": 0.72,
        "glassSurface": "rgba(24, 19, 12, 0.82)",
        "vignette": 0.58,
        "contrastRatio": 15.8,
        "typography": {
            "fontDisplay": "'Noto Serif SC', 'Songti SC', Georgia, serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 800,
            "headlineTracking": -0.015,
        },
    },
    {
        "id": "deep_space_tech",
        "name": "深空科技",
        "subtitle": "深空蓝黑 + 电光青 + 极光紫流体光网，适合 AI / 工程 / 系统架构拆解",
        "mode": "dark",
        "swatches": ["#060B16", "#0F1B30", "#38BDF8", "#818CF8", "#F1F5F9"],
        "meshColors": ["#124E78", "#2B3F8C", "#0D3550", "#38BDF8"],
        "grainOpacity": 0.09,
        "glassHighlight": 0.70,
        "glassSurface": "rgba(15, 27, 48, 0.78)",
        "vignette": 0.50,
        "contrastRatio": 16.4,
        "typography": {
            "fontDisplay": "'Noto Sans SC', 'PingFang SC', 'Inter', system-ui, sans-serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', 'Inter', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 780,
            "headlineTracking": -0.025,
        },
    },
    {
        "id": "neon-pulse",
        "name": "霓虹脉冲 · 高能卡点",
        "subtitle": "暗夜紫黑 + 激光粉青高饱和冲击，适合快节奏 / 高能卡点风格",
        "mode": "dark",
        "swatches": ["#07050F", "#141026", "#FF4D8D", "#00E5FF", "#F8FAFC"],
        "meshColors": ["#4A1658", "#0E5C6B", "#2B1248", "#FF4D8D"],
        "grainOpacity": 0.10,
        "glassHighlight": 0.68,
        "glassSurface": "rgba(20, 14, 38, 0.80)",
        "vignette": 0.52,
        "contrastRatio": 14.9,
        "typography": {
            "fontDisplay": "'Noto Sans SC', 'PingFang SC', system-ui, sans-serif",
            "fontBody": "'Noto Sans SC', 'PingFang SC', system-ui, sans-serif",
            "fontMono": "'SF Mono', 'JetBrains Mono', ui-monospace, monospace",
            "headlineWeight": 820,
            "headlineTracking": -0.02,
        },
    },
]

# 旧版主题键 → 4 套规范高审美主题键（neon-pulse 自身保留）
THEME_ALIASES: dict[str, str] = {
    "vox-editorial": "vox_magazine",
    "minimal-white": "apple_minimal",
    "black-gold": "black_gold_cinema",
    "cyber-studio": "deep_space_tech",
    # 规范名的连字符写法也一并兼容
    "vox-magazine": "vox_magazine",
    "apple-minimal": "apple_minimal",
    "black-gold-cinema": "black_gold_cinema",
    "deep-space-tech": "deep_space_tech",
}

# 额外视觉 Token 里对应的旧基础色（同步精调后的高对比版本）
LEGACY_BASE_COLORS: dict[str, dict[str, Any]] = {
    "vox_magazine": {
        "bg": "#F6F1E7", "surface": "#FFFDF8", "text": "#171614", "muted": "#5C564C",
        "accent": "#D93B22", "accentSecondary": "#B87A1E", "isLight": True,
        "bgGradient": "radial-gradient(ellipse at 22% 18%, #FBF7EE 0%, #F6F1E7 52%, #E9DFCC 100%)",
        "pattern": "dots", "label": "VOX MAGAZINE",
    },
    "apple_minimal": {
        "bg": "#F7F8FA", "surface": "#FFFFFF", "text": "#0B1220", "muted": "#5B6472",
        "accent": "#2563EB", "accentSecondary": "#0EA5E9", "isLight": True,
        "bgGradient": "radial-gradient(ellipse at 76% 14%, #EEF4FF 0%, #F7F8FA 55%, #EDF1F6 100%)",
        "pattern": "clean", "label": "APPLE MINIMAL",
    },
    "black_gold_cinema": {
        "bg": "#080705", "surface": "#18130C", "text": "#F7EFE0", "muted": "#B8A589",
        "accent": "#E8BC66", "accentSecondary": "#D98440", "isLight": False,
        "bgGradient": "radial-gradient(ellipse at 66% 28%, #2B1D0D 0%, #120D07 48%, #060504 100%)",
        "pattern": "rings", "label": "BLACK GOLD CINEMA",
    },
    "deep_space_tech": {
        "bg": "#060B16", "surface": "#0F1B30", "text": "#F1F5F9", "muted": "#98A6BC",
        "accent": "#38BDF8", "accentSecondary": "#818CF8", "isLight": False,
        "bgGradient": "radial-gradient(ellipse at 70% 22%, #10284A 0%, #091528 50%, #050A14 100%)",
        "pattern": "grid", "label": "DEEP SPACE TECH",
    },
    "neon-pulse": {
        "bg": "#07050F", "surface": "#141026", "text": "#F8FAFC", "muted": "#A5A0C4",
        "accent": "#FF4D8D", "accentSecondary": "#00E5FF", "isLight": False,
        "bgGradient": "radial-gradient(ellipse at 74% 22%, #24103B 0%, #100820 48%, #06040D 100%)",
        "pattern": "scan", "label": "NEON PULSE",
    },
}

_THEME_BY_ID = {t["id"]: t for t in VISUAL_THEMES}
CONCRETE_THEME_IDS = {t["id"] for t in VISUAL_THEMES if t["id"] != "auto"}
VALID_THEME_IDS = CONCRETE_THEME_IDS | {"auto"} | set(THEME_ALIASES.keys())


def canonical_theme_id(theme_id: str | None) -> str | None:
    """把旧别名映射到规范主题 ID；未知值返回 None。"""
    req = str(theme_id or "").strip()
    if req in CONCRETE_THEME_IDS:
        return req
    return THEME_ALIASES.get(req)


def get_theme_tokens(theme_id: str | None, custom_accent: str | None = None) -> dict[str, Any]:
    """返回指定主题（含旧别名）的完整视觉 Token，供前端/Remotion 共享校验。"""
    cid = canonical_theme_id(theme_id) or "deep_space_tech"
    meta = _THEME_BY_ID[cid]
    base = LEGACY_BASE_COLORS[cid]
    tokens: dict[str, Any] = {
        "id": cid,
        "mode": meta["mode"],
        "isLight": base["isLight"],
        "label": base["label"],
        "bg": base["bg"],
        "bgGradient": base["bgGradient"],
        "surface": base["surface"],
        "text": base["text"],
        "muted": base["muted"],
        "accent": custom_accent if (custom_accent and custom_accent.startswith("#")) else base["accent"],
        "accentSecondary": base["accentSecondary"],
        "pattern": base["pattern"],
        "swatches": list(meta["swatches"]),
        "meshColors": list(meta["meshColors"]),
        "grainOpacity": meta["grainOpacity"],
        "glassHighlight": meta["glassHighlight"],
        "glassSurface": meta["glassSurface"],
        "vignette": meta["vignette"],
        "typography": dict(meta["typography"]),
    }
    return tokens


def list_visual_themes() -> list[dict[str, Any]]:
    return VISUAL_THEMES


def _hex_luma(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 0.3
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 0.3
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def _hex_saturation(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return 0.2
    try:
        r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    except ValueError:
        return 0.2
    mx, mn = max(r, g, b), min(r, g, b)
    return 0.0 if mx <= 1e-4 else (mx - mn) / mx


def _pick_vivid_accent(palette: list[str], is_light_bg: bool) -> str | None:
    best = None
    best_score = -1.0
    for c in palette:
        if not isinstance(c, str) or not c.startswith("#") or len(c) != 7:
            continue
        sat = _hex_saturation(c)
        luma = _hex_luma(c)
        if is_light_bg and luma > 0.72:
            continue
        if not is_light_bg and luma < 0.28:
            continue
        score = sat * 2.0 + (0.6 - abs(luma - 0.52))
        if score > best_score and sat >= 0.26:
            best_score = score
            best = c
    return best


def resolve_visual_style(
    requested_style: str | None,
    *,
    template: dict[str, Any] | None = None,
    domain: str = "general",
    mood: str = "focused",
    bpm: float = 110.0,
) -> dict[str, Any]:
    """解析最终生效的规范视觉风格 ID、主题 Token 与可选参考色板覆盖。"""
    req = str(requested_style or "").strip()
    canonical_req = canonical_theme_id(req)
    if canonical_req:
        meta = _THEME_BY_ID[canonical_req]
        tokens = get_theme_tokens(canonical_req)
        return {
            "requestedStyle": req or canonical_req,
            "resolvedStyle": canonical_req,
            "themeName": meta["name"],
            "isAuto": False,
            "customAccent": None,
            "themeTokens": tokens,
        }

    # auto 模式：优先参考视频色板，其次按领域/音乐情绪在 4 套高审美画风间选择
    custom_accent: str | None = None
    ref = (template or {}).get("sourceReference") if isinstance(template, dict) else None
    palette = ref.get("palette") if isinstance(ref, dict) and isinstance(ref.get("palette"), list) else []

    resolved = "deep_space_tech"
    if palette:
        bg_luma = _hex_luma(palette[0])
        max_sat = max((_hex_saturation(c) for c in palette), default=0.2)
        if bg_luma >= 0.55:
            resolved = "vox_magazine" if domain in {"humanities", "general"} else "apple_minimal"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=True)
        elif max_sat >= 0.48 and bpm >= 118:
            resolved = "deep_space_tech"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
        elif domain == "humanities" or bpm <= 92:
            resolved = "black_gold_cinema"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
        else:
            resolved = "deep_space_tech"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
    else:
        if domain == "math":
            resolved = "apple_minimal"
        elif domain == "humanities":
            resolved = "black_gold_cinema" if bpm <= 95 else "vox_magazine"
        elif domain == "science" or mood == "bright" or bpm >= 120:
            resolved = "vox_magazine" if bpm < 120 else "deep_space_tech"
        elif domain == "technology" or mood == "focused":
            resolved = "deep_space_tech"
        else:
            resolved = "vox_magazine" if mood == "warm" else "deep_space_tech"

    meta = _THEME_BY_ID[resolved]
    tokens = get_theme_tokens(resolved, custom_accent)
    return {
        "requestedStyle": "auto",
        "resolvedStyle": resolved,
        "themeName": meta["name"],
        "isAuto": True,
        "customAccent": custom_accent,
        "themeTokens": tokens,
    }
