#!/usr/bin/env python3
"""校验模型生成的原创矢量画面，并为旧分镜提供可渲染的后备画面。"""
from __future__ import annotations

import hashlib
import re
from typing import Any, Callable

DOMAINS = {"humanities", "math", "science", "technology", "general"}
MEDIA = {"painting", "geometry", "diagram"}
COMPOSITIONS = ("full", "left", "right", "center", "split", "diagonal")
CAMERAS = {"push", "pull", "pan-left", "pan-right", "rise"}
KINDS = {"path", "rect", "circle", "ellipse", "line", "polygon", "text"}
ROLES = {"gold", "ivory", "copper", "umber", "charcoal", "smoke"}
STYLES = {"fill", "stroke", "wash"}
ANIMATIONS = {"draw", "fade", "rise", "float"}
PATH_RE = re.compile(r"^[MmLlHhVvCcSsQqTtAaZz0-9\s,.\-]+$")
POINTS_RE = re.compile(r"^[0-9\s,.\-]+$")


def clean(value: Any, limit: int = 100) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def infer_domain(*values: str) -> str:
    text = " ".join(values).lower()
    groups = (
        ("humanities", ("历史", "哲学", "文明", "王朝", "古代", "中世纪", "文艺复兴", "孔子", "老子", "道可道", "道德经", "道家", "柏拉图", "苏格拉底", "亚里士多德", "伦理", "存在主义", "美学", "文学", "艺术史", "history", "philosophy", "civilization")),
        ("math", ("数学", "几何", "代数", "微积分", "概率", "集合", "函数", "方程", "定理", "数论", "向量", "矩阵", "mathematics", "geometry", "algebra", "calculus")),
        ("science", ("物理", "化学", "生物", "量子", "相对论", "进化", "细胞", "天文", "宇宙", "引力", "physics", "chemistry", "biology")),
        ("technology", ("人工智能", "大模型", "神经网络", "计算机", "算法", "编程", "机器学习", "芯片", "transformer", "rag", "ai", "computer")),
    )
    for domain, keywords in groups:
        if any(keyword in text for keyword in keywords):
            return domain
    return "general"


def number(value: Any, default: float, low: float, high: float) -> float:
    try:
        return min(high, max(low, float(value)))
    except (TypeError, ValueError):
        return min(high, max(low, default))


def integer(value: Any, default: int, low: int, high: int) -> int:
    return round(number(value, default, low, high))


def normalize_direction(value: Any, title: str, scene_text: str = "") -> dict[str, Any]:
    raw = value if isinstance(value, dict) else {}
    domain = str(raw.get("domain", ""))
    inferred = infer_domain(title, scene_text)
    if domain not in DOMAINS or (domain == "general" and inferred != "general"):
        domain = inferred
    digest = hashlib.sha256(f"{title}|{scene_text}".encode("utf-8")).hexdigest()
    return {
        "domain": domain,
        "thesis": clean(raw.get("thesis"), 120) or "用原创画面解释一个核心问题",
        "motif": clean(raw.get("motif"), 60) or "光、结构与世界",
        "seed": integer(raw.get("seed"), int(digest[:6], 16), 1, 999_999),
    }


def normalize_element(value: Any, medium: str, index: int) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    kind = str(value.get("kind", ""))
    if kind not in KINDS:
        return None
    role = str(value.get("role", "gold"))
    style = str(value.get("style", ""))
    animation = str(value.get("animation", "draw"))
    element: dict[str, Any] = {
        "kind": kind,
        "role": role if role in ROLES else "gold",
        "style": style if style in STYLES else ("wash" if medium == "painting" and kind not in {"line", "text"} else "stroke"),
        "animation": animation if animation in ANIMATIONS else "draw",
        "delay": integer(value.get("delay"), min(42, index * 3), 0, 60),
        "opacity": round(number(value.get("opacity"), 0.86, 0.06, 1.0), 3),
    }
    if kind == "path":
        path = clean(value.get("d"), 1800)
        if not path or not PATH_RE.fullmatch(path):
            return None
        element["d"] = path
    elif kind == "rect":
        element.update({
            "x": number(value.get("x"), 0, -100, 900),
            "y": number(value.get("y"), 0, -100, 620),
            "width": number(value.get("width"), 100, 1, 1000),
            "height": number(value.get("height"), 100, 1, 720),
            "rx": number(value.get("rx"), 0, 0, 200),
        })
    elif kind == "circle":
        element.update({
            "cx": number(value.get("cx"), 400, -100, 900),
            "cy": number(value.get("cy"), 260, -100, 620),
            "r": number(value.get("r"), 40, 1, 500),
        })
    elif kind == "ellipse":
        element.update({
            "cx": number(value.get("cx"), 400, -100, 900),
            "cy": number(value.get("cy"), 260, -100, 620),
            "rx": number(value.get("rx"), 80, 1, 600),
            "ry": number(value.get("ry"), 40, 1, 400),
        })
    elif kind == "line":
        element.update({
            "x1": number(value.get("x1"), 0, -100, 900),
            "y1": number(value.get("y1"), 0, -100, 620),
            "x2": number(value.get("x2"), 100, -100, 900),
            "y2": number(value.get("y2"), 100, -100, 620),
        })
        element["style"] = "stroke"
    elif kind == "polygon":
        points = clean(value.get("points"), 800)
        if not points or not POINTS_RE.fullmatch(points):
            return None
        coords = [part for part in re.split(r"[\s,]+", points) if part]
        if len(coords) < 6 or len(coords) % 2:
            return None
        element["points"] = points
    elif kind == "text":
        content = clean(value.get("content"), 48)
        if not content:
            return None
        element.update({
            "content": content,
            "x": number(value.get("x"), 400, -100, 900),
            "y": number(value.get("y"), 260, -100, 620),
            "fontSize": number(value.get("fontSize"), 28, 10, 76),
            "anchor": str(value.get("anchor", "middle")) if str(value.get("anchor", "middle")) in {"start", "middle", "end"} else "middle",
        })
        element["style"] = "fill"
    return element


def validate_art(
    value: Any,
    scene_index: int,
    domain: str,
    fallback: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    raw = value if isinstance(value, dict) else {}
    default_medium = "painting" if domain == "humanities" else "geometry" if domain in {"math", "science"} else "diagram"
    requested_medium = str(raw.get("medium", ""))
    medium = "painting" if domain == "humanities" else "geometry" if domain == "math" else (
        requested_medium if requested_medium in MEDIA else default_medium
    )
    composition = str(raw.get("composition", ""))
    camera = str(raw.get("camera", ""))
    elements = []
    for index, item in enumerate((raw.get("elements") or [])[:28] if isinstance(raw.get("elements"), list) else []):
        element = normalize_element(item, medium, index)
        if element:
            elements.append(element)
    painting_has_scene = medium != "painting" or any(item["kind"] in {"path", "polygon"} for item in elements)
    if (len(elements) < 2 or not painting_has_scene) and fallback:
        return validate_art(fallback(), scene_index, domain)
    return {
        "medium": medium,
        "composition": composition if composition in COMPOSITIONS else COMPOSITIONS[scene_index % len(COMPOSITIONS)],
        "camera": camera if camera in CAMERAS else ("push" if scene_index % 2 == 0 else "pan-right"),
        "motif": clean(raw.get("motif"), 80) or "原创黑金矢量场景",
        "elements": elements,
    }


def fallback_art(scene: dict[str, Any], scene_index: int, domain: str) -> dict[str, Any]:
    """旧分镜或模型漏项时的后备画面；正常 DeepSeek 生成不会使用这些图形。"""
    composition = COMPOSITIONS[scene_index % len(COMPOSITIONS)]
    if domain == "humanities":
        return {
            "medium": "painting", "composition": composition, "camera": "pan-right", "motif": "山、远行的人与文明遗迹",
            "elements": [
                {"kind": "rect", "x": 0, "y": 0, "width": 800, "height": 520, "role": "charcoal", "style": "wash", "opacity": 0.9},
                {"kind": "circle", "cx": 590 - scene_index * 35, "cy": 125, "r": 72, "role": "copper", "style": "wash", "opacity": 0.6},
                {"kind": "path", "d": "M0 330 Q150 130 300 320 Q450 90 800 340 L800 520 L0 520Z", "role": "umber", "style": "wash", "opacity": 0.88},
                {"kind": "path", "d": "M0 420 Q230 330 410 410 Q610 480 800 350", "role": "gold", "style": "stroke", "opacity": 0.72},
                {"kind": "rect", "x": 510, "y": 220, "width": 22, "height": 170, "role": "ivory", "style": "fill", "opacity": 0.42},
                {"kind": "rect", "x": 570, "y": 205, "width": 22, "height": 185, "role": "ivory", "style": "fill", "opacity": 0.34},
                {"kind": "path", "d": "M480 220 L620 220 L600 190 L500 190Z", "role": "copper", "style": "fill", "opacity": 0.55},
                {"kind": "circle", "cx": 300, "cy": 335, "r": 13, "role": "gold", "style": "fill"},
                {"kind": "path", "d": "M300 350 L292 415 M300 365 L330 395 M296 410 L270 465 M296 410 L320 465", "role": "gold", "style": "stroke"},
            ],
        }
    labels = [clean(node.get("label"), 18) for node in scene.get("visual", {}).get("nodes", []) if isinstance(node, dict)]
    if not labels:
        labels = [clean(item.get("label"), 18) for item in scene.get("visual", {}).get("items", []) if isinstance(item, dict)]
    if not labels:
        labels = scene.get("visual", {}).get("keywords", [])[:4] or ["输入", "关系", "结果"]
    points = [(150, 350), (320, 140), (510, 320), (680, 155), (620, 440)]
    elements: list[dict[str, Any]] = []
    for index in range(max(2, min(5, len(labels) + 1))):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % min(5, max(2, len(labels) + 1))]
        elements.append({"kind": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "role": "copper", "style": "stroke", "opacity": 0.65})
    for index, label in enumerate(labels[:5]):
        x, y = points[index]
        elements.extend([
            {"kind": "circle", "cx": x, "cy": y, "r": 48 if index == scene_index % 3 else 30, "role": "charcoal", "style": "fill"},
            {"kind": "circle", "cx": x, "cy": y, "r": 48 if index == scene_index % 3 else 30, "role": "gold", "style": "stroke"},
            {"kind": "text", "x": x, "y": y + 82, "content": label, "fontSize": 25, "role": "ivory", "style": "fill"},
        ])
    if domain in {"math", "science"}:
        elements.extend([
            {"kind": "line", "x1": 70, "y1": 460, "x2": 740, "y2": 460, "role": "smoke", "style": "stroke"},
            {"kind": "line", "x1": 90, "y1": 490, "x2": 90, "y2": 50, "role": "smoke", "style": "stroke"},
            {"kind": "path", "d": "M90 430 Q260 420 350 250 T710 80", "role": "gold", "style": "stroke", "opacity": 0.75},
        ])
    return {"medium": "geometry" if domain in {"math", "science"} else "diagram", "composition": composition, "camera": "push", "motif": "关系结构", "elements": elements}


def ensure_scene_art(scene: dict[str, Any], scene_index: int, direction: dict[str, Any]) -> None:
    domain = str(direction.get("domain", "general"))
    scene["art"] = validate_art(
        scene.get("art"), scene_index, domain,
        fallback=lambda: fallback_art(scene, scene_index, domain),
    )


def ensure_storyboard_art(storyboard: dict[str, Any]) -> dict[str, Any]:
    scene_text = " ".join(f"{scene.get('title', '')} {scene.get('narration', '')}" for scene in storyboard.get("scenes", []))
    direction = normalize_direction(storyboard.get("artDirection"), storyboard.get("title", ""), scene_text)
    storyboard["artDirection"] = direction
    for index, scene in enumerate(storyboard.get("scenes", [])):
        ensure_scene_art(scene, index, direction)
    previous = ""
    for index, scene in enumerate(storyboard.get("scenes", [])):
        art = scene["art"]
        if art["composition"] == previous:
            art["composition"] = next(item for item in COMPOSITIONS if item not in {previous, art["composition"]})
        previous = art["composition"]
        if len(storyboard["scenes"]) >= 3 and index >= 2:
            used = {item["art"]["composition"] for item in storyboard["scenes"][:index + 1]}
            if len(used) < 3 and index == len(storyboard["scenes"]) - 1:
                art["composition"] = next(item for item in COMPOSITIONS if item not in used)
    return storyboard
