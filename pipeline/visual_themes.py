#!/usr/bin/env python3
"""可选视觉风格体系：支持用户自由选择，或根据参考视频色板与音乐风格动态匹配。"""
from __future__ import annotations

from typing import Any

VISUAL_THEMES: list[dict[str, Any]] = [
    {
        "id": "auto",
        "name": "智能动态匹配",
        "subtitle": "自动跟随参考视频色板或音乐情绪切换最佳画风",
        "mode": "auto",
        "swatches": ["#070B14", "#38BDF8", "#F5EFE4", "#D94626", "#E8BC66"],
    },
    {
        "id": "cyber-studio",
        "name": "科技蓝青 · 动态信息图",
        "subtitle": "深邃蓝黑底 + 电光青紫 + 精密网格，适合 AI / 科技 / 工程拆解",
        "mode": "dark",
        "swatches": ["#070B14", "#10192D", "#38BDF8", "#818CF8", "#F1F5F9"],
    },
    {
        "id": "vox-editorial",
        "name": "暖纸报刊 · Vox 杂志风",
        "subtitle": "复古暖纸质感 + 墨黑大字 + 朱砂红强调，适合人文 / 社会 / 科普叙事",
        "mode": "light",
        "swatches": ["#F5EFE4", "#EBE2D2", "#D94626", "#C5832B", "#161513"],
    },
    {
        "id": "black-gold",
        "name": "黑金电影 · 奢华叙事",
        "subtitle": "曜石黑 + 拉丝鎏金 + 琥珀光晕，适合哲学 / 历史 / 深度思辨",
        "mode": "dark",
        "swatches": ["#090806", "#16120D", "#E8BC66", "#D98440", "#F7EFE0"],
    },
    {
        "id": "neon-pulse",
        "name": "霓虹脉冲 · 高能卡点",
        "subtitle": "暗夜紫黑 + 激光粉青高饱和冲击，适合快节奏 / 心理学 / 趣味科普",
        "mode": "dark",
        "swatches": ["#07060F", "#141026", "#FF4D8D", "#00E5FF", "#F8FAFC"],
    },
    {
        "id": "minimal-white",
        "name": "极简苹果 · 纯净几何",
        "subtitle": "纯净白底 + 碳黑排版 + 钴蓝点缀，适合数学 / 物理 / 逻辑推导",
        "mode": "light",
        "swatches": ["#F8FAFC", "#FFFFFF", "#2563EB", "#0EA5E9", "#0F172A"],
    },
]

VALID_THEME_IDS = {t["id"] for t in VISUAL_THEMES}
CONCRETE_THEME_IDS = {t["id"] for t in VISUAL_THEMES if t["id"] != "auto"}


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
        # 浅色底避免选太亮看不清的颜色；深色底避免选太暗看不清的颜色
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
    """解析最终生效的视觉风格 ID 与可选参考色板覆盖。"""
    req = str(requested_style or "").strip()
    if req in CONCRETE_THEME_IDS:
        meta = next(t for t in VISUAL_THEMES if t["id"] == req)
        return {
            "requestedStyle": req,
            "resolvedStyle": req,
            "themeName": meta["name"],
            "isAuto": False,
            "customAccent": None,
        }

    # auto 模式：优先依据参考视频提取出的真实色板，其次根据音乐情绪/BPM/领域动态选择
    custom_accent: str | None = None
    ref = (template or {}).get("sourceReference") if isinstance(template, dict) else None
    palette = ref.get("palette") if isinstance(ref, dict) and isinstance(ref.get("palette"), list) else []

    resolved = "cyber-studio"
    if palette:
        bg_luma = _hex_luma(palette[0])
        max_sat = max((_hex_saturation(c) for c in palette), default=0.2)
        if bg_luma >= 0.55:
            resolved = "vox-editorial" if domain in {"humanities", "general"} else "minimal-white"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=True)
        elif max_sat >= 0.48 and bpm >= 112:
            resolved = "neon-pulse"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
        elif domain == "humanities" or bpm <= 92:
            resolved = "black-gold"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
        else:
            resolved = "cyber-studio"
            custom_accent = _pick_vivid_accent(palette, is_light_bg=False)
    else:
        if domain == "math":
            resolved = "minimal-white"
        elif domain == "humanities":
            resolved = "black-gold" if bpm <= 95 else "vox-editorial"
        elif domain == "science" or mood == "bright" or bpm >= 120:
            resolved = "neon-pulse" if bpm >= 118 else "vox-editorial"
        elif domain == "technology" or mood == "focused":
            resolved = "cyber-studio"
        else:
            resolved = "vox-editorial" if mood == "warm" else "cyber-studio"

    meta = next(t for t in VISUAL_THEMES if t["id"] == resolved)
    return {
        "requestedStyle": "auto",
        "resolvedStyle": resolved,
        "themeName": meta["name"],
        "isAuto": True,
        "customAccent": custom_accent,
    }
