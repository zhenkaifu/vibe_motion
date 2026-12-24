#!/usr/bin/env python3
"""VibeMotion 结构化视觉载荷生成器（替代旧版裸 SVG / 药丸标签拼代码方案）。

设计原则（对应蓝图 SPEC 反简陋红线）：
1. 不再让大模型盲写 SVG 坐标或拼接药丸标签，而是产出与 8 套电影级构图原型
   （``ARCHETYPES``）强类型对齐的结构化 ``visualPayload`` JSON；
2. 每套原型有明确的必填字段、字数/卡片密度上限与留白预算，由
   ``normalize_visual_payload`` + ``validate_visual_payload`` 双重把关；
3. 仅 ``visual_metaphor`` 原型开放受控意象槽（``mediaBackdrop`` 安全底图路径 +
   ``motif`` 几何光影母题枚举），其余原型一律不允许携带 ``mediaBackdrop``；
4. 无 API Key 或模型输出不合格时使用确定性的本地语义提炼器生成结构化载荷，
   绝不回退成粗糙简笔画或空白画面。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
from typing import Any, Callable

ProgressCb = Callable[[str], None]

ARCHETYPES: tuple[str, ...] = (
    "kinetic_hero",
    "split_compare",
    "metric_spotlight",
    "bento_showcase",
    "timeline_flow",
    "quote_cinema",
    "isometric_diagram",
    "visual_metaphor",
)

ARCHETYPE_LABELS: dict[str, str] = {
    "kinetic_hero": "动态大字冲击",
    "split_compare": "杂志双栏对照",
    "metric_spotlight": "大数数据聚焦",
    "bento_showcase": "Bento 信息矩阵",
    "timeline_flow": "过程时间线推演",
    "quote_cinema": "电影引语",
    "isometric_diagram": "2.5D 等轴测图解",
    "visual_metaphor": "精工意象画布",
}

MOTIF_KINDS: tuple[str, ...] = ("orbit", "wave", "prism", "horizon", "monolith", "bloom")

# 密度预算：中文按 1 字重、英文按 0.5 字重计，确保画面留白率 ≥30%。
MAX_HEADLINE_WEIGHT = 24.0
MAX_KICKER_CHARS = 24
MAX_EMPHASIS_COUNT = 4
MAX_EMPHASIS_CHARS = 8
MAX_CARDS = 4
MIN_CARDS = 2
MAX_CARD_TITLE_CHARS = 14
MAX_CARD_DETAIL_CHARS = 30
MAX_STEP_ITEMS = 4
MAX_STEP_LABEL_CHARS = 14
MAX_STEP_DETAIL_CHARS = 26
MAX_QUOTE_WEIGHT = 42.0
MAX_COMPARE_POINTS = 3
MAX_POINT_CHARS = 16
MAX_TOTAL_CARD_WEIGHT = 110.0

_PUNCT_SPLIT = re.compile(r"[。！？!?；;，,：:\n]+")
_TRAIL_PUNCT = "。．，,、；;：:—–－-…·~～！？!?"
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

GENERATED_TSX_PATH = Path(__file__).resolve().parents[1] / "remotion" / "src" / "director" / "GeneratedScenes.tsx"
DEFAULT_EMPTY_TSX = """import React from 'react';
import type {VisualTheme} from './themes';

export type ShotAnimProps = {
  frame: number;
  duration: number;
  fps: number;
  theme: VisualTheme;
};

export const GENERATED_SCENES: Record<string, React.FC<ShotAnimProps>> = {};
"""


def reset_generated_scenes() -> None:
    """清空旧的逐镜 SVG 代码表（新版镜头由 8 套原型组件统一渲染）。"""
    GENERATED_TSX_PATH.write_text(DEFAULT_EMPTY_TSX, encoding="utf-8")


def text_weight(text: str) -> float:
    """计算视觉字重：中日韩字符按 1.0，其余按 0.5。"""
    s = str(text or "")
    cjk = len(_CJK_RE.findall(s))
    other = sum(1 for ch in s if not ch.isspace()) - cjk
    return cjk + other * 0.5


def clean_segment(text: Any, max_chars: int) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip().strip(_TRAIL_PUNCT)
    if len(s) > max_chars:
        s = s[: max(1, max_chars - 1)].rstrip(_TRAIL_PUNCT) + "…"
    return s


def truncate_weight(text: Any, max_weight: float) -> str:
    """按视觉字重截断文案并去掉尾部标点，保证排版不挤爆。"""
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    out: list[str] = []
    used = 0.0
    truncated = False
    for ch in raw:
        w = 1.0 if _CJK_RE.match(ch) else 0.5
        if not ch.isspace() and used + w > max_weight:
            truncated = True
            break
        out.append(ch)
        used += w
    result = "".join(out).strip().strip(_TRAIL_PUNCT)
    if truncated and result and not result.endswith("…"):
        result = result[:-1].rstrip(_TRAIL_PUNCT) + "…" if len(result) > 2 else result
    return result


def _split_phrases(text: str, max_items: int = 6) -> list[str]:
    parts = [clean_segment(p, 30) for p in _PUNCT_SPLIT.split(str(text or ""))]
    return [p for p in parts if p][:max_items]


def _extract_numbers(text: str) -> tuple[float, str, int] | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(%|％|倍|万|亿|秒|分钟|次|个|位|元|ms|s)?", str(text or ""))
    if not m:
        return None
    num = float(m.group(1))
    suffix = m.group(2) or ""
    if suffix == "％":
        suffix = "%"
    decimals = len(m.group(1).split(".")[1]) if "." in m.group(1) else 0
    return num, suffix, decimals


def _guess_motif(text: str, seed_index: int = 0) -> str:
    rules = (
        (("星", "宇宙", "引力", "轨道", "循环", "系统", "生态"), "orbit"),
        (("水", "波", "流", "情绪", "心", "潮"), "wave"),
        (("棱镜", "光", "折射", "分解", "聚焦", "色"), "prism"),
        (("山", "地平线", "边界", "远方", "未来", "格局"), "horizon"),
        (("基石", "壁垒", "秩序", "结构", "稳定", "锚"), "monolith"),
        (("生长", "绽放", "种子", "爆发", "灵感", "花"), "bloom"),
    )
    for keys, kind in rules:
        if any(k in text for k in keys):
            return kind
    return MOTIF_KINDS[seed_index % len(MOTIF_KINDS)]


def select_shot_archetype(
    text: str,
    scene_type: str = "hero",
    shot_index: int = 0,
    prev_archetype: str | None = None,
    *,
    is_opening: bool = False,
    is_summary: bool = False,
) -> str:
    """结合语义信号挑选原型，并严格保证不与上一镜 archetype 重复。"""
    source = str(text or "")
    lower = source.lower()
    candidates: list[str] = []

    if is_opening:
        candidates.append("kinetic_hero")
    if _extract_numbers(source) and re.search(r"\d+\s*(%|％|倍|万|亿)|增长|提升|降低|达到|只有", source):
        candidates.append("metric_spotlight")
    if scene_type == "compare" or re.search(r"对比|区别|不同|相反|一边|另一边| versus |vs\.?|不是.{1,10}而是", lower):
        candidates.append("split_compare")
    if scene_type == "flow" or re.search(r"第一|首先|第一步|然后|接着|最后|流程|步骤|阶段", source):
        candidates.append("timeline_flow")
    if re.search(r"[:：]|「.+」|“.+”|所说|名言|告诉", source) and len(source) <= 64:
        candidates.append("quote_cinema")
    if re.search(r"架构|层级|底层|模型|网络|层|拓扑|模块|系统", source):
        candidates.append("isometric_diagram")
    if is_summary or re.search(r"总结|记住|核心|关键|所以|因此|答案", source):
        candidates.extend(["bento_showcase", "kinetic_hero"])
    if re.search(r"故事|像|如同|想象|比喻|道|河流|山|光|镜子", source):
        candidates.append("visual_metaphor")

    # 语义无强信号时按 8 原型黄金轮换表补齐，保证相邻构图多样性
    rotation_order = [
        "kinetic_hero",
        "bento_showcase",
        "split_compare",
        "metric_spotlight",
        "timeline_flow",
        "isometric_diagram",
        "quote_cinema",
        "visual_metaphor",
    ]
    start = shot_index % len(rotation_order)
    candidates.extend(rotation_order[start:] + rotation_order[:start])
    candidates.append("kinetic_hero")

    for cand in candidates:
        if cand in ARCHETYPES and cand != prev_archetype:
            return cand
    return "kinetic_hero" if prev_archetype != "kinetic_hero" else "split_compare"


def _is_safe_backdrop(value: Any) -> bool:
    if value is None:
        return True
    if not isinstance(value, str) or not value.strip():
        return value is None or value == ""
    v = value.strip()
    if ".." in v or "\\" in v or v.startswith("file:") or v.lower().startswith(("javascript:", "data:")):
        return False
    return True


def validate_visual_payload(payload: Any, archetype: str | None = None) -> list[str]:
    """校验 visualPayload 的结构、密度预算与原型专属约束；返回错误列表（空为通过）。"""
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["visualPayload 必须是对象"]
    kind = archetype or str(payload.get("archetype") or "")
    if kind not in ARCHETYPES:
        errors.append(f"未知 archetype：{kind!r}")

    if "ConceptPill" in payload or "conceptPills" in payload or "pills" in payload:
        errors.append("禁止包含 ConceptPill / 药丸标签字段")

    serialized = json.dumps(payload, ensure_ascii=False)
    if "<svg" in serialized.lower() or "<path" in serialized.lower() or "d=" in payload.get("svgPath", ""):
        errors.append("禁止裸 SVG 代码回退")

    kicker = payload.get("kicker", "")
    if not isinstance(kicker, str) or len(kicker) > MAX_KICKER_CHARS:
        errors.append("kicker 类型或长度不合规")

    headline = payload.get("headline", "")
    if not isinstance(headline, str):
        errors.append("headline 必须是字符串")
    elif text_weight(headline) > MAX_HEADLINE_WEIGHT + 2.0:
        errors.append(f"headline 字重 {text_weight(headline):.1f} 超出密度预算 {MAX_HEADLINE_WEIGHT}")

    emphasis = payload.get("emphasisWords", [])
    if not isinstance(emphasis, list) or len(emphasis) > MAX_EMPHASIS_COUNT:
        errors.append("emphasisWords 必须是长度 ≤4 的数组")
    elif any(not isinstance(w, str) or len(w) > MAX_EMPHASIS_CHARS for w in emphasis):
        errors.append("emphasisWords 单词超长或类型错误")

    cards = payload.get("cards", [])
    if not isinstance(cards, list) or len(cards) > MAX_CARDS:
        errors.append("cards 必须是不超过 4 项的数组")
    else:
        total_card_w = 0.0
        for c in cards:
            if not isinstance(c, dict) or not str(c.get("title", "")).strip():
                errors.append("cards 中每项都必须有非空 title")
                continue
            if len(str(c.get("title", ""))) > MAX_CARD_TITLE_CHARS + 2 or len(str(c.get("detail", ""))) > MAX_CARD_DETAIL_CHARS + 2:
                errors.append("卡片标题或详情超出字数预算")
            total_card_w += text_weight(c.get("title", "")) + text_weight(c.get("detail", ""))
        if total_card_w > MAX_TOTAL_CARD_WEIGHT:
            errors.append(f"卡片总字重 {total_card_w:.0f} 超出留白预算 {MAX_TOTAL_CARD_WEIGHT:.0f}")

    steps = payload.get("steps", [])
    if not isinstance(steps, list) or len(steps) > MAX_STEP_ITEMS:
        errors.append("steps 必须是不超过 4 项的数组")

    metric = payload.get("metric")
    if metric is not None and (not isinstance(metric, dict) or not isinstance(metric.get("value"), (int, float)) or isinstance(metric.get("value"), bool)):
        errors.append("metric 结构非法：需要数值 value")

    for side in ("compareLeft", "compareRight"):
        col = payload.get(side)
        if col is not None and (not isinstance(col, dict) or not isinstance(col.get("points", []), list) or len(col.get("points", [])) > MAX_COMPARE_POINTS):
            errors.append(f"{side} 结构非法")

    quote = payload.get("quote")
    if quote is not None and (not isinstance(quote, dict) or not isinstance(quote.get("text", ""), str)):
        errors.append("quote 结构非法")

    backdrop = payload.get("mediaBackdrop")
    if backdrop not in (None, ""):
        if kind != "visual_metaphor":
            errors.append("只有 visual_metaphor 原型允许挂载 mediaBackdrop 底图槽")
        if not _is_safe_backdrop(backdrop):
            errors.append("mediaBackdrop 路径不安全")

    # 各原型必填内容非空（杜绝空白屏）
    if kind in {"kinetic_hero", "visual_metaphor", "bento_showcase", "metric_spotlight"} and not str(headline or "").strip():
        errors.append(f"{kind} 必须提供非空 headline")
    if kind == "split_compare":
        for side in ("compareLeft", "compareRight"):
            col = payload.get(side) or {}
            if not isinstance(col, dict) or not str(col.get("title", "")).strip():
                errors.append(f"split_compare 缺少非空 {side}.title")
    elif kind == "metric_spotlight" and not isinstance(metric, dict):
        errors.append("metric_spotlight 必须提供 metric 对象")
    elif kind == "bento_showcase" and len(cards or []) < MIN_CARDS:
        errors.append(f"bento_showcase 至少需要 {MIN_CARDS} 张卡片")
    elif kind in {"timeline_flow", "isometric_diagram"} and len(steps or []) < 2:
        errors.append(f"{kind} 至少需要 2 个 steps 节点")
    elif kind == "quote_cinema" and (not isinstance(quote, dict) or not str(quote.get("text", "")).strip()):
        errors.append("quote_cinema 必须提供非空 quote.text")
    return errors


def normalize_visual_payload(
    raw: Any,
    archetype: str,
    *,
    fallback_text: str = "",
    fallback_title: str = "",
    chinese: bool = True,
    seed_index: int = 0,
) -> dict[str, Any]:
    """把任意 LLM 输出或旧字段清洗成通过密度护栏的强类型 visualPayload。"""
    kind = archetype if archetype in ARCHETYPES else "kinetic_hero"
    base_out = _base_payload_skeleton(kind, fallback_text or fallback_title or "核心观点", fallback_title, chinese, seed_index)
    src = raw if isinstance(raw, dict) else {}
    if any(k in src for k in ("ConceptPill", "conceptPills", "pills")):
        # 丢弃药丸字段，不把其内容扩散进新契约
        src = {k: v for k, v in src.items() if k not in {"ConceptPill", "conceptPills", "pills"}}

    kicker = clean_segment(src.get("kicker"), MAX_KICKER_CHARS) or base_out["kicker"]
    headline = truncate_weight(src.get("headline") or base_out["headline"], MAX_HEADLINE_WEIGHT) or base_out["headline"]

    raw_em = src.get("emphasisWords")
    emphasis: list[str] = []
    if isinstance(raw_em, list):
        for w in raw_em:
            cw = clean_segment(w, MAX_EMPHASIS_CHARS)
            if cw and cw not in emphasis:
                emphasis.append(cw)
            if len(emphasis) >= MAX_EMPHASIS_COUNT:
                break
    if not emphasis:
        emphasis = list(base_out["emphasisWords"])

    cards: list[dict[str, str]] = []
    if isinstance(src.get("cards"), list):
        for c in src["cards"][:MAX_CARDS]:
            if isinstance(c, dict):
                t = clean_segment(c.get("title"), MAX_CARD_TITLE_CHARS)
                d = clean_segment(c.get("detail") or c.get("value") or "", MAX_CARD_DETAIL_CHARS)
                tag = clean_segment(c.get("tag"), 8)
            elif isinstance(c, str):
                t, d, tag = clean_segment(c, MAX_CARD_TITLE_CHARS), "", ""
            else:
                continue
            if t:
                cards.append({"title": t, "detail": d, "tag": tag})
    for fb_c in base_out["cards"]:
        if len(cards) >= MIN_CARDS:
            break
        cards.append(dict(fb_c))
    while len(cards) > MAX_CARDS:
        cards.pop()
    # 超总字重预算时逐步精简 detail
    while sum(text_weight(c["title"]) + text_weight(c["detail"]) for c in cards) > MAX_TOTAL_CARD_WEIGHT and cards:
        longest = max(cards, key=lambda c: len(c["detail"]))
        if not longest["detail"]:
            break
        longest["detail"] = clean_segment(longest["detail"][: max(0, len(longest["detail"]) // 2)], MAX_CARD_DETAIL_CHARS)
        if all(len(c["detail"]) <= 2 for c in cards):
            break

    steps: list[dict[str, str]] = []
    if isinstance(src.get("steps"), list):
        for st in src["steps"][:MAX_STEP_ITEMS]:
            if isinstance(st, dict):
                lbl = clean_segment(st.get("label") or st.get("title"), MAX_STEP_LABEL_CHARS)
                det = clean_segment(st.get("detail") or "", MAX_STEP_DETAIL_CHARS)
            else:
                lbl, det = clean_segment(st, MAX_STEP_LABEL_CHARS), ""
            if lbl:
                steps.append({"label": lbl, "detail": det})
    for fb_s in base_out["steps"]:
        if len(steps) >= 3:
            break
        if fb_s not in steps:
            steps.append(dict(fb_s))
    steps = steps[:MAX_STEP_ITEMS]

    def _norm_col(raw_col: Any, fb_col: dict[str, Any]) -> dict[str, Any]:
        col = raw_col if isinstance(raw_col, dict) else {}
        pts = []
        if isinstance(col.get("points"), list):
            for p in col["points"][:MAX_COMPARE_POINTS]:
                cp = clean_segment(p, MAX_POINT_CHARS)
                if cp:
                    pts.append(cp)
        if not pts:
            pts = list(fb_col["points"])
        return {
            "title": clean_segment(col.get("title"), MAX_CARD_TITLE_CHARS) or fb_col["title"],
            "points": pts[:MAX_COMPARE_POINTS],
        }

    compare_left = _norm_col(src.get("compareLeft"), base_out["compareLeft"])
    compare_right = _norm_col(src.get("compareRight"), base_out["compareRight"])

    raw_metric = src.get("metric")
    metric: dict[str, Any] = dict(base_out["metric"])
    if isinstance(raw_metric, dict) and isinstance(raw_metric.get("value"), (int, float)) and not isinstance(raw_metric.get("value"), bool):
        metric = {
            "value": raw_metric["value"],
            "prefix": clean_segment(raw_metric.get("prefix"), 4),
            "suffix": clean_segment(raw_metric.get("suffix"), 8),
            "decimals": max(0, min(3, int(raw_metric.get("decimals") or 0))),
            "label": clean_segment(raw_metric.get("label"), 18) or metric["label"],
            "trend": clean_segment(raw_metric.get("trend"), 16),
        }

    raw_quote = src.get("quote")
    quote_text = ""
    quote_author = ""
    if isinstance(raw_quote, dict):
        quote_text = clean_segment(raw_quote.get("text"), 44)
        quote_author = clean_segment(raw_quote.get("author") or raw_quote.get("source"), 20)
    elif isinstance(raw_quote, str):
        quote_text = clean_segment(raw_quote, 44)
    quote = {
        "text": truncate_weight(quote_text, MAX_QUOTE_WEIGHT) or base_out["quote"]["text"],
        "author": quote_author or base_out["quote"]["author"],
    }

    motif = str(src.get("motif") or "").strip()
    if motif not in MOTIF_KINDS:
        motif = base_out["motif"] or MOTIF_KINDS[seed_index % len(MOTIF_KINDS)]
    media = src.get("mediaBackdrop") if _is_safe_backdrop(src.get("mediaBackdrop")) else None
    if not media:
        media = None

    out: dict[str, Any] = {
        "kicker": kicker,
        "headline": headline,
        "emphasisWords": emphasis,
        "cards": cards,
        "metric": metric,
        "steps": steps,
        "compareLeft": compare_left,
        "compareRight": compare_right,
        "quote": quote,
        "mediaBackdrop": media if kind == "visual_metaphor" else None,
        "motif": motif if kind == "visual_metaphor" else "",
    }
    return out


def _base_payload_skeleton(kind: str, text: str, title: str, chinese: bool, seed_index: int) -> dict[str, Any]:
    """不经递归的基础骨架构造（供 fallback 与 normalize 共用）。"""
    phrases = _split_phrases(text)
    clean_title = clean_segment(title, 18) or clean_segment(phrases[0] if phrases else text, 14) or "核心洞察"
    primary_phrase = clean_segment(phrases[0] if phrases else clean_title, 26) or clean_title
    secondary_phrase = clean_segment(phrases[1] if len(phrases) > 1 else primary_phrase, 24)
    raw_kw = [p for p in phrases if 2 <= len(p) <= MAX_EMPHASIS_CHARS]
    kw_list = [clean_segment(p, MAX_EMPHASIS_CHARS) for p in raw_kw[:MAX_EMPHASIS_COUNT]] or [clean_title[:6] or "核心"]

    card_source = phrases[1:5] if len(phrases) > 2 else []
    for i in range(len(card_source), MIN_CARDS):
        card_source.append(f"{kw_list[i % len(kw_list)]} · 解析" if chinese else f"Facet {i + 1}")
    cards = [
        {
            "title": clean_segment(item, MAX_CARD_TITLE_CHARS),
            "detail": clean_segment(phrases[min(idx + 1, max(0, len(phrases) - 1))] if phrases else item, MAX_CARD_DETAIL_CHARS),
            "tag": f"0{idx + 1}",
        }
        for idx, item in enumerate(card_source[:MAX_CARDS])
    ]

    step_labels = [clean_segment(p, MAX_STEP_LABEL_CHARS) for p in phrases[:MAX_STEP_ITEMS]]
    for prefix in ("洞察", "拆解", "验证", "沉淀"):
        if len(step_labels) >= 3:
            break
        cand = clean_segment(f"{prefix}·{clean_title}"[:MAX_STEP_LABEL_CHARS], MAX_STEP_LABEL_CHARS)
        if cand not in step_labels:
            step_labels.append(cand)
    steps = [{"label": lbl, "detail": clean_segment(lbl, MAX_STEP_DETAIL_CHARS)} for lbl in step_labels[:MAX_STEP_ITEMS]]

    num_hit = _extract_numbers(text)
    if num_hit is not None:
        val, suffix, decimals = num_hit
        metric = {"value": val, "prefix": "", "suffix": suffix, "decimals": decimals, "label": clean_segment(primary_phrase, 18), "trend": "核心指标" if chinese else "KEY METRIC"}
    else:
        metric = {"value": 3 if chinese else 2, "prefix": "", "suffix": "个关键维度" if chinese else "x", "decimals": 0, "label": clean_segment(clean_title, 18), "trend": "核心聚焦" if chinese else "FOCUS"}

    halves = re.split(r"(?:而|但|相比| versus | vs\.? )", str(text or ""), maxsplit=1, flags=re.IGNORECASE)
    left_src = clean_segment(halves[0], 14) or kw_list[0]
    right_src = clean_segment(halves[1] if len(halves) > 1 else secondary_phrase, 14) or (kw_list[-1] if kw_list else primary_phrase)
    compare_left = {"title": left_src or "A 面", "points": [clean_segment(p, MAX_POINT_CHARS) for p in phrases[:2]] or [clean_segment(left_src, MAX_POINT_CHARS)]}
    compare_right = {"title": right_src or "B 面", "points": [clean_segment(p, MAX_POINT_CHARS) for p in (phrases[-2:] or [secondary_phrase])] or [clean_segment(right_src, MAX_POINT_CHARS)]}

    quote_text = truncate_weight(clean_segment(text or primary_phrase, 44), MAX_QUOTE_WEIGHT) or clean_title
    headline = truncate_weight(primary_phrase if len(phrases) <= 1 else f"{clean_title[:8]}·{primary_phrase}", MAX_HEADLINE_WEIGHT) or clean_title

    return {
        "kicker": clean_segment(title, MAX_KICKER_CHARS) or ("核心洞察" if chinese else "KEY INSIGHT"),
        "headline": headline,
        "emphasisWords": kw_list[:MAX_EMPHASIS_COUNT],
        "cards": cards,
        "metric": metric,
        "steps": steps,
        "compareLeft": compare_left,
        "compareRight": compare_right,
        "quote": {"text": quote_text, "author": clean_segment(title, 20) or ""},
        "mediaBackdrop": None,
        "motif": _guess_motif(text, seed_index) if kind == "visual_metaphor" else "",
    }


def _build_fallback_clean(kind: str, text: str, title: str, keywords: list[str] | None, scene_type: str, chinese: bool, seed_index: int) -> dict[str, Any]:
    fb = _base_payload_skeleton(kind, text or title or "核心观点", title, chinese, seed_index)
    if keywords:
        kw_clean = []
        for k in keywords:
            ck = clean_segment(k, MAX_EMPHASIS_CHARS)
            if ck and ck not in kw_clean:
                kw_clean.append(ck)
            if len(kw_clean) >= MAX_EMPHASIS_COUNT:
                break
        if kw_clean:
            fb["emphasisWords"] = kw_clean
    if kind == "visual_metaphor":
        fb["headline"] = truncate_weight(fb["headline"], MAX_HEADLINE_WEIGHT)
    return normalize_visual_payload(fb, kind, fallback_text=text, fallback_title=title, chinese=chinese, seed_index=seed_index)


def build_fallback_visual_payload(
    archetype: str,
    text: str,
    *,
    title: str = "",
    keywords: list[str] | None = None,
    scene_type: str = "hero",
    seed_index: int = 0,
    chinese: bool = True,
) -> dict[str, Any]:
    return _build_fallback_clean(
        archetype if archetype in ARCHETYPES else "kinetic_hero",
        text,
        title,
        keywords,
        scene_type,
        chinese,
        seed_index,
    )


def _build_payload_system_prompt() -> str:
    return """你是顶级杂志/电影视觉设计师（审美对标 Vox、Apple Keynote、Linear 发布片）。
请根据给定镜头的旁白与场景信息，输出【严格 JSON】视觉排版参数（不要输出任何代码、SVG、HTML、JSX 或 Markdown 代码块）。

JSON 字段契约（全部使用简体中文短语，宁缺毋滥，严禁文字墙）：
{
  "kicker": "不超过 12 字的栏目眉标",
  "headline": "不超过 20 字的主标题（核心观点凝练，非整句旁白照抄）",
  "emphasisWords": ["1~4 个重点词，每个不超过 6 字"],
  "cards": [{"title": "≤10字标题", "detail": "≤20字补充", "tag": "01"}],
  "metric": {"value": 数字, "prefix": "", "suffix": "单位", "decimals": 0, "label": "≤14字指标说明", "trend": "≤10字趋势标签"},
  "steps": [{"label": "≤10字步骤", "detail": "≤16字说明"}],
  "compareLeft": {"title": "≤10字左侧概念", "points": ["≤12字要点", "≤12字要点"]},
  "compareRight": {"title": "≤10字右侧概念", "points": ["≤12字要点", "≤12字要点"]},
  "quote": {"text": "≤34字精炼引语", "author": "出处或署名（可空）"},
  "mediaBackdrop": null,
  "motif": "仅 visual_metaphor 可填：orbit|wave|prism|horizon|monolith|bloom 之一"
}

硬红线：
1. 严禁输出药丸标签堆砌字段（ConceptPill/pills），严禁裸 SVG 路径或坐标；
2. 字数必须克制，给画面留足 ≥30% 呼吸留白；内容必须紧扣本句旁白语义；
3. cards 2~4 张、steps 3~4 步、compareLeft/Right 各 1~3 个要点；
4. mediaBackdrop 一律填 null（底图由系统受控素材库绑定）；非 visual_metaphor 的 motif 填空字符串。
只返回一个 JSON 对象。"""


def _request_payload_json(
    shot: dict[str, Any],
    archetype: str,
    *,
    video_title: str,
    domain: str,
    model: str,
) -> dict[str, Any]:
    load_env = _load_env_helper()
    load_env(_project_root() / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DEEPSEEK_API_KEY")
    from openai import OpenAI

    user = json.dumps({
        "videoTitle": video_title,
        "domain": domain,
        "archetype": archetype,
        "sceneTitle": shot.get("sceneTitle", ""),
        "narrationSentence": shot.get("text", ""),
        "durationFrames": shot.get("durationInFrames", 120),
    }, ensure_ascii=False)

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=90,
        max_retries=2,
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": _build_payload_system_prompt()}, {"role": "user", "content": user}],
        temperature=0.45,
        max_tokens=1800,
        response_format={"type": "json_object"},
    )
    content = resp.choices[0].message.content or "{}"
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", content)
        data = json.loads(m.group(0)) if m else {}
    if not isinstance(data, dict):
        raise ValueError("模型返回的 visualPayload 不是 JSON 对象")
    return data


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_env_helper():
    try:
        from .generate import load_env
    except ImportError:
        try:
            from generate import load_env  # type: ignore
        except ImportError:
            def load_env(_path: Path) -> None:
                return None
    return load_env


def build_shot_visual_payloads(
    plan: dict[str, Any],
    timeline: dict[str, Any] | None = None,
    *,
    use_ai: bool = True,
    model: str = "deepseek-chat",
    on_progress: ProgressCb | None = None,
) -> dict[str, Any]:
    """为 director_plan 的所有镜头生成并校验结构化 visualPayload，原地写回 shot。"""
    shots = list(plan.get("shots") or [])
    scene_meta = {s.get("id"): s for s in (timeline or {}).get("scenes", [])}
    chinese = not str(plan.get("metadata", {}).get("language") or "zh-CN").lower().startswith("en")
    domain = str(plan.get("artDirection", {}).get("domain", "general"))
    video_title = str(plan.get("metadata", {}).get("title", "科普短片"))

    assigned: list[str] = []
    prev_arch: str | None = None
    for idx, shot in enumerate(shots):
        existing = str(shot.get("archetype") or "")
        scene_type = str(scene_meta.get(shot.get("sceneId"), {}).get("type") or shot.get("kind") or "hero")
        if existing in ARCHETYPES and existing != prev_arch:
            arch = existing
        else:
            arch = select_shot_archetype(
                str(shot.get("text", "")),
                scene_type,
                idx,
                prev_arch,
                is_opening=idx == 0,
                is_summary=idx == len(shots) - 1 and len(shots) > 1,
            )
        shot["archetype"] = arch
        assigned.append(arch)
        prev_arch = arch

    fallback_map: dict[str, dict[str, Any]] = {}
    for idx, shot in enumerate(shots):
        sc = scene_meta.get(shot.get("sceneId"), {})
        visual = sc.get("visual") if isinstance(sc.get("visual"), dict) else {}
        keywords = visual.get("keywords") if isinstance(visual.get("keywords"), list) else None
        fb = build_fallback_visual_payload(
            assigned[idx],
            str(shot.get("text", "")),
            title=str(sc.get("title") or ""),
            keywords=keywords,
            scene_type=str(sc.get("type") or "hero"),
            seed_index=idx,
            chinese=chinese,
        )
        fallback_map[shot["id"]] = fb
        shot["visualPayload"] = fb

    used_ai = False
    ai_count = 0
    load_env = _load_env_helper()
    load_env(_project_root() / ".env")
    if use_ai and shots and os.environ.get("DEEPSEEK_API_KEY"):
        if on_progress:
            on_progress(f"正在为 {len(shots)} 个电影镜头提炼高审美结构化排版参数…")
        enriched: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=min(6, len(shots))) as pool:
            futs = {}
            for shot, arch in zip(shots, assigned):
                item = {**shot, "sceneTitle": scene_meta.get(shot.get("sceneId"), {}).get("title", "")}
                futs[pool.submit(_request_payload_json, item, arch, video_title=video_title, domain=domain, model=model)] = shot["id"]
            done = 0
            for fut in as_completed(futs):
                sid = futs[fut]
                done += 1
                try:
                    enriched[sid] = fut.result()
                except Exception:
                    # 单镜 LLM 失败时沿用其确定性语义载荷，不污染画面、不产简笔画
                    enriched[sid] = {}
                if on_progress and (done % 4 == 0 or done == len(shots)):
                    on_progress(f"视觉排版参数设计进度：{done}/{len(shots)} 镜")

        for shot, arch in zip(shots, assigned):
            merged = normalize_visual_payload(
                enriched.get(shot["id"]),
                arch,
                fallback_text=str(shot.get("text", "")),
                fallback_title=str(shot.get("kicker") or ""),
                chinese=chinese,
            )
            shot["visualPayload"] = merged
            if not validate_visual_payload(merged, arch):
                ai_count += 1
            else:
                shot["visualPayload"] = fallback_map[shot["id"]]
        used_ai = ai_count > 0

    valid_count = sum(
        1 for shot in shots if not validate_visual_payload(shot.get("visualPayload"), str(shot.get("archetype")))
    )
    if on_progress:
        on_progress(f"结构化电影排版参数就绪：{valid_count}/{len(shots)} 镜通过美学密度校验")
    return {
        "generatedCount": valid_count,
        "totalShots": len(shots),
        "payloadCount": valid_count,
        "usedAi": used_ai,
    }


def generate_bespoke_shot_animations(
    plan: dict[str, Any],
    timeline: dict[str, Any],
    *,
    skill: dict[str, Any] | None = None,
    model: str = "deepseek-chat",
    on_progress: ProgressCb | None = None,
) -> dict[str, Any]:
    """保持既有调用签名：为每个镜头生成结构化 visualPayload（原地写回 plan）。"""
    return build_shot_visual_payloads(
        plan,
        timeline,
        use_ai=True,
        model=model,
        on_progress=on_progress,
    )
