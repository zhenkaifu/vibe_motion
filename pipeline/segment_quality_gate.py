#!/usr/bin/env python3
"""VibeMotion JSX 结构查重引擎与动效布局质检门禁。

职责：
1. ``extract_visual_fingerprint``：抽取标准化 JSX/SVG 标签树、几何特征与动效特征指纹；
2. ``check_visual_novelty``：跨段与段内结构相似度查重门禁，雷同时输出可执行的差异化重写诊断；
3. ``check_motion_and_layout_hygiene``：拦截纯线性 opacity 敷衍动画、旧版黑盒字幕/固定顶栏与文本过载；
4. 重导出 ``GateResult``、``VisualMemoryLedger`` 与 ``validate_segment_imports_and_assets``。
"""
from __future__ import annotations

from collections import Counter
import math
import re
from typing import Any

try:
    from .segment_security_gate import (
        GateResult,
        VisualMemoryLedger,
        validate_segment_imports_and_assets,
    )
except ImportError:
    from segment_security_gate import (
        GateResult,
        VisualMemoryLedger,
        validate_segment_imports_and_assets,
    )

__all__ = [
    "GateResult",
    "VisualMemoryLedger",
    "validate_segment_imports_and_assets",
    "extract_visual_fingerprint",
    "check_visual_novelty",
    "check_motion_and_layout_hygiene",
]

_JSX_TAG_RE = re.compile(r"<\s*([A-Za-z][A-Za-z0-9_]*)\b")
_SVG_SHAPE_TAGS = {"svg", "path", "circle", "rect", "polygon", "polyline", "line", "ellipse", "g", "defs", "linearGradient", "radialGradient"}
_MOTION_PRIMITIVE_RE = re.compile(
    r"\b(?:easeSpring|snappySpring|cinemaSpring|bounceSpring|spring|EASING|beatImpulse|popScale|slideOffset|staggerDelay)\b"
)
_GEOMETRIC_MOTION_RE = re.compile(
    r"\b(?:transform|translate|translate3d|translateX|translateY|scale|rotate|skew|strokeDashoffset|clipPath|perspective|matrix|cx|cy|r|d=|points=|x1|y1|x2|y2)\b"
)
_OPACITY_ONLY_RE = re.compile(r"\bopacity\s*:")
_LINEAR_INTERP_RE = re.compile(r"\binterpolate\s*\(")
_TEXT_LITERAL_RE = re.compile(r">([^<>{}\n]{4,})<")


def extract_visual_fingerprint(tsx_code: str) -> dict[str, Any]:
    """从原生分段 TSX 代码中提取标准化 JSX/SVG 结构指纹与动效特征。"""
    code = tsx_code or ""
    tags = _JSX_TAG_RE.findall(code)
    tag_counts = Counter(tags)
    svg_counts = {k: v for k, v in tag_counts.items() if k in _SVG_SHAPE_TAGS}

    # 提取 2-gram 标签序列（捕获布局骨架结构）
    tag_bigrams = Counter(f"{tags[i]}->{tags[i+1]}" for i in range(len(tags) - 1))

    # 提取布局特征词
    layout_tokens = Counter(
        re.findall(
            r"\b(?:gridTemplateColumns|flexDirection|radial-gradient|linear-gradient|perspective|rotateY|rotateX|clipPath|strokeDasharray|strokeDashoffset|viewBox|borderRadius|backdropFilter|mixBlendMode)\b",
            code,
        )
    )
    motion_tokens = Counter(_MOTION_PRIMITIVE_RE.findall(code))

    # 提取显著视觉元素类型
    dominant_elements = [tag for tag, _ in tag_counts.most_common(6) if tag not in {"div", "span", "AbsoluteFill"}]
    return {
        "tagCounts": dict(tag_counts),
        "svgCounts": svg_counts,
        "tagBigrams": dict(tag_bigrams),
        "layoutTokens": dict(layout_tokens),
        "motionTokens": dict(motion_tokens),
        "totalTags": len(tags),
        "dominantElements": dominant_elements[:6],
    }


def _cosine_similarity(a: dict[str, int], b: dict[str, int]) -> float:
    if not a or not b:
        return 0.0
    common = set(a.keys()) & set(b.keys())
    if not common:
        return 0.0
    dot = sum(a[k] * b[k] for k in common)
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a <= 0 or norm_b <= 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _fingerprint_similarity(fp_a: dict[str, Any], fp_b: dict[str, Any]) -> float:
    sim_tags = _cosine_similarity(fp_a.get("tagCounts", {}), fp_b.get("tagCounts", {}))
    sim_bigrams = _cosine_similarity(fp_a.get("tagBigrams", {}), fp_b.get("tagBigrams", {}))
    sim_svg = _cosine_similarity(fp_a.get("svgCounts", {}), fp_b.get("svgCounts", {}))
    sim_layout = _cosine_similarity(fp_a.get("layoutTokens", {}), fp_b.get("layoutTokens", {}))
    # 加权综合结构相似度
    return 0.30 * sim_tags + 0.35 * sim_bigrams + 0.20 * sim_svg + 0.15 * sim_layout


def _check_intra_segment_duplication(tsx_code: str) -> tuple[bool, str]:
    """检测同一分段内不同镜头分支是否存在直接复制粘贴的 JSX 结构块。"""
    # 按常见 shot 分支或组件块粗略切分检查重复大段 JSX
    blocks = re.split(r"\b(?:if\s*\(|case\s+|activeShotIndex\s*===|shotIndex\s*===)", tsx_code)
    if len(blocks) < 3:
        return True, ""
    fps = [extract_visual_fingerprint(b) for b in blocks[1:] if len(b.strip()) > 120]
    for i in range(len(fps)):
        for j in range(i + 1, len(fps)):
            if fps[i]["totalTags"] >= 6 and fps[j]["totalTags"] >= 6:
                sim = _fingerprint_similarity(fps[i], fps[j])
                if sim >= 0.90:
                    return (
                        False,
                        f"本段内第 {i + 1} 与第 {j + 1} 个镜头分支 JSX 结构高度雷同（相似度 {sim:.2f}），请重新设计差异化构图与视觉隐喻",
                    )
    return True, ""


def check_visual_novelty(
    tsx_code: str,
    ledger: VisualMemoryLedger,
    *,
    segment_id: str | None = None,
    threshold: float = 0.80,
) -> GateResult:
    """全局视觉去重门禁：校验当前段与所有前序分段及段内镜头是否结构雷同。"""
    errors: list[str] = []
    warnings: list[str] = []
    current_fp = extract_visual_fingerprint(tsx_code)

    # 1. 跨段查重
    peers = ledger.get_peer_fingerprints(exclude_segment_id=segment_id)
    max_sim = 0.0
    most_similar_id = ""
    for peer_id, peer_fp in peers.items():
        sim = _fingerprint_similarity(current_fp, peer_fp)
        if sim > max_sim:
            max_sim = sim
            most_similar_id = peer_id
        if sim >= threshold:
            errors.append(
                f"与已完成分段 {peer_id} 的 JSX/SVG 结构相似度过高（{sim:.2f} >= {threshold:.2f}），"
                f"请更换完全不同的空间构图、几何载体与动效机制"
            )

    # 2. 段内查重
    ok_intra, intra_err = _check_intra_segment_duplication(tsx_code)
    if not ok_intra:
        errors.append(intra_err)

    passed = len(errors) == 0
    feedback = "" if passed else "视觉去重门禁未通过：" + "；".join(errors)
    return GateResult(
        passed=passed,
        gate="novelty",
        errors=errors,
        warnings=warnings,
        feedback=feedback,
        details={
            "fingerprint": current_fp,
            "maxSimilarity": round(max_sim, 4),
            "mostSimilarSegment": most_similar_id,
        },
    )


def check_motion_and_layout_hygiene(tsx_code: str) -> GateResult:
    """动效与美学布局质检门禁。

    检查项：
    1. 严禁纯线性 opacity 淡入淡出充当唯一动效（必须具备物理弹簧/非线性缓动与几何位移/形变）；
    2. 严禁退化回旧版底部黑盒字幕或固定顶栏；
    3. 防止文字密度严重超载导致重叠裁切。
    """
    errors: list[str] = []
    warnings: list[str] = []
    code = tsx_code or ""

    has_motion_primitive = bool(_MOTION_PRIMITIVE_RE.search(code))
    has_geometric_motion = bool(_GEOMETRIC_MOTION_RE.search(code))
    has_opacity = bool(_OPACITY_ONLY_RE.search(code))
    has_linear_interp = bool(_LINEAR_INTERP_RE.search(code))

    if not has_motion_primitive:
        errors.append(
            "缺少物理弹簧或非线性缓动原语（请使用 easeSpring/snappySpring/cinemaSpring/bounceSpring/EASING/beatImpulse）"
        )
    if not has_geometric_motion:
        if has_opacity or has_linear_interp:
            errors.append("严禁仅靠线性 opacity 淡入淡出充当唯一动效，必须结合几何位移、缩放、路径描绘或透视形变")
        else:
            errors.append("缺少可见的几何/空间动效驱动（transform/strokeDashoffset/SVG 动态几何属性等）")

    # 拦截旧版黑盒字幕或固定顶栏模式
    if re.search(r"rgba\(\s*0\s*,\s*0\s*,\s*0\s*,\s*0\.9[0-9]?\s*\)", code):
        errors.append("检测到高不透明度黑盒背景（rgba(0,0,0,0.9x)），严禁退化回旧版黑盒字幕或黑框卡片")
    if re.search(r"DirectedSubtitles|KineticSubtitles", code):
        errors.append("分段组件不得自行渲染字幕层，字幕由顶层 DirectedVideo 统一叠加")

    # 文本字数密度静态抽检（避免单段塞满大段文字）
    literals = [m.strip() for m in _TEXT_LITERAL_RE.findall(code) if not m.strip().startswith("{")]
    total_chars = sum(len(s) for s in literals)
    if total_chars > 650:
        errors.append(f"画面静态文本密度超载（{total_chars} 字符 > 650 上限），请精简画面文字并保证 ≥30% 留白")
    elif total_chars > 420:
        warnings.append(f"画面静态文本偏多（{total_chars} 字符），建议进一步留白")

    passed = len(errors) == 0
    feedback = "" if passed else "动效与布局质检门禁未通过：" + "；".join(errors)
    return GateResult(
        passed=passed,
        gate="hygiene",
        errors=errors,
        warnings=warnings,
        feedback=feedback,
        details={"staticTextChars": total_chars},
    )
