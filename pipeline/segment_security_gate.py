#!/usr/bin/env python3
"""VibeMotion 分段安全门禁与滑动视觉记忆账本。

职责：
1. ``GateResult``：统一门禁校验结果结构；
2. ``VisualMemoryLedger``：记录已完成分段的精简视觉元数据（绝不保存或泄漏历史 TSX 源码）；
3. ``validate_segment_imports_and_assets``：零素材与沙箱路径安全门禁，强制拦截非白名单导入、
   ``staticFile``、媒体标签、外链媒体、危险运行时 API、废弃预制视觉组件及路径穿越。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
GENERATED_SEGMENTS_DIR = ROOT / "remotion" / "src" / "director" / "generated"

ALLOWED_IMPORTS: frozenset[str] = frozenset(
    {
        "react",
        "remotion",
        "../themes",
        "../../motion/primitives",
        "../types",
    }
)

BANNED_LEGACY_IDENTIFIERS: tuple[str, ...] = (
    "VisualProps",
    "FallbackScenes",
    "AnimatedWorlds",
    "GenerativeArt",
    "MotionStage",
    "DirectedScene",
    "BlackGoldBackground",
    "GeneratedScenes",
    "archetypes",
    "ProjectLaunchVideo",
)


@dataclass
class GateResult:
    passed: bool
    gate: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    feedback: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "gate": self.gate,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "feedback": self.feedback,
            "details": dict(self.details),
        }


class VisualMemoryLedger:
    """滑动视觉记忆账本：仅维护轻量视觉摘要与禁用模式清单，绝不存储 TSX 源码。"""

    def __init__(self) -> None:
        self.completed_segments: list[dict[str, Any]] = []
        self.fingerprints: dict[str, dict[str, Any]] = {}
        self.forbidden_patterns: list[str] = []

    def record_segment(
        self,
        segment_id: str,
        *,
        used_concept: str,
        used_composition: str,
        used_motion: str,
        dominant_elements: list[str] | None = None,
        ending_visual_state: str = "",
        fingerprint: dict[str, Any] | None = None,
    ) -> None:
        # 清洗：严禁任何 TSX 代码片段混入账本
        clean_concept = self._sanitize_summary_text(used_concept)
        clean_comp = self._sanitize_summary_text(used_composition)
        clean_motion = self._sanitize_summary_text(used_motion)
        clean_ending = self._sanitize_summary_text(ending_visual_state)
        elements = [self._sanitize_summary_text(e, max_len=48) for e in (dominant_elements or []) if str(e).strip()][:8]

        entry = {
            "segmentId": str(segment_id),
            "usedConcept": clean_concept,
            "usedComposition": clean_comp,
            "usedMotion": clean_motion,
            "dominantElements": elements,
            "endingVisualState": clean_ending,
        }
        # 若同 segment_id 覆盖更新（单段重生成），保持顺序替换
        replaced = False
        for i, existing in enumerate(self.completed_segments):
            if existing["segmentId"] == entry["segmentId"]:
                self.completed_segments[i] = entry
                replaced = True
                break
        if not replaced:
            self.completed_segments.append(entry)

        if fingerprint is not None:
            self.fingerprints[str(segment_id)] = dict(fingerprint)

        self._rebuild_forbidden_patterns()

    def _rebuild_forbidden_patterns(self) -> None:
        patterns: list[str] = []
        for seg in self.completed_segments:
            if seg["usedConcept"]:
                patterns.append(f"禁止再次使用与「{seg['usedConcept']}」雷同的视觉隐喻")
            if seg["usedComposition"]:
                patterns.append(f"禁止再次采用「{seg['usedComposition']}」构图骨架")
        self.forbidden_patterns = patterns

    @staticmethod
    def _sanitize_summary_text(text: str, max_len: int = 120) -> str:
        s = re.sub(r"```[\s\S]*?```", "", str(text or ""))
        s = re.sub(r"<[^>]+>", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s[:max_len]

    def get_peer_fingerprints(self, exclude_segment_id: str | None = None) -> dict[str, dict[str, Any]]:
        return {
            sid: fp
            for sid, fp in self.fingerprints.items()
            if exclude_segment_id is None or sid != exclude_segment_id
        }

    def to_prompt_summary(self, exclude_segment_id: str | None = None) -> dict[str, Any]:
        """输出传给 DeepSeek 的精简账本 JSON（保证零 TSX 源码泄漏）。"""
        completed = [
            dict(seg)
            for seg in self.completed_segments
            if exclude_segment_id is None or seg["segmentId"] != exclude_segment_id
        ]
        forbidden = []
        for seg in completed:
            if seg["usedConcept"]:
                forbidden.append(f"禁止再次使用与「{seg['usedConcept']}」雷同的视觉隐喻")
            if seg["usedComposition"]:
                forbidden.append(f"禁止再次采用「{seg['usedComposition']}」构图骨架")
        last_ending = completed[-1]["endingVisualState"] if completed else ""
        return {
            "completedSegments": completed,
            "lastSegmentEndingCue": last_ending,
            "forbiddenPatterns": forbidden,
        }


_IMPORT_FROM_RE = re.compile(
    r"""^\s*import\s+(?:type\s+)?(?:[\s\S]*?)\s+from\s+['"]([^'"]+)['"]""",
    re.MULTILINE,
)
_BARE_IMPORT_RE = re.compile(r"""^\s*import\s+['"]([^'"]+)['"]""", re.MULTILINE)
_DYNAMIC_IMPORT_RE = re.compile(r"""\b(?:import|require)\s*\(""")
_MEDIA_TAG_RE = re.compile(r"""<\s*(?:img|Img|video|Video|OffthreadVideo|audio|Audio|iframe|embed|object)\b""")
_EXTERNAL_URL_RE = re.compile(r"""https?://|data:image/|url\(\s*['"]?https?://""", re.IGNORECASE)
_DANGEROUS_API_RE = re.compile(
    r"""\b(?:eval|Function|fetch|XMLHttpRequest|WebSocket|dangerouslySetInnerHTML|innerHTML|outerHTML|document\.|window\.open|process\.env|child_process)\b"""
)


def validate_segment_sandbox_path(
    target_path: Path | str,
    generated_root: Path | None = None,
) -> tuple[bool, str]:
    """校验写入路径严格位于 remotion/src/director/generated/ 沙箱内，防止路径穿越。"""
    root = (generated_root or GENERATED_SEGMENTS_DIR).resolve()
    raw_str = str(target_path)
    if ".." in Path(raw_str).parts:
        return False, f"检测到非法路径穿越：{raw_str}"
    resolved = Path(raw_str).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        return False, f"目标路径越出生成沙箱目录（{root}）：{resolved}"
    if resolved.suffix not in {".ts", ".tsx"}:
        return False, f"仅允许写入 .ts/.tsx 文件：{resolved.name}"
    return True, ""


def validate_segment_imports_and_assets(
    tsx_code: str,
    *,
    target_path: Path | str | None = None,
    generated_root: Path | None = None,
) -> GateResult:
    """零素材与安全门禁：白名单导入 + 禁 staticFile/媒体标签/外链/危险 API/旧预制组件 + 沙箱路径校验。"""
    errors: list[str] = []
    warnings: list[str] = []

    if target_path is not None:
        ok_path, path_err = validate_segment_sandbox_path(target_path, generated_root=generated_root)
        if not ok_path:
            errors.append(path_err)

    code = tsx_code or ""
    if not code.strip():
        errors.append("生成的分段 TSX 代码为空")
        return GateResult(passed=False, gate="security", errors=errors, feedback="；".join(errors))

    # 1. 白名单导入检查
    imported_modules = set(_IMPORT_FROM_RE.findall(code)) | set(_BARE_IMPORT_RE.findall(code))
    for mod in sorted(imported_modules):
        if mod not in ALLOWED_IMPORTS:
            errors.append(
                f"禁止导入非白名单模块 '{mod}'（仅允许：{', '.join(sorted(ALLOWED_IMPORTS))}）"
            )

    if _DYNAMIC_IMPORT_RE.search(code):
        errors.append("禁止使用动态 import() 或 require()")

    # 2. 零素材硬红线：禁止 staticFile / 媒体标签 / 外链媒体
    if re.search(r"\bstaticFile\b", code):
        errors.append("分段组件严禁调用 staticFile() 引用本地图片、音视频或静态素材")

    media_matches = _MEDIA_TAG_RE.findall(code)
    if media_matches:
        errors.append(f"分段组件严禁使用媒体/嵌入标签：{', '.join(sorted(set(media_matches)))}")

    if _EXTERNAL_URL_RE.search(code):
        errors.append("分段组件严禁包含外部网络 URL 或 data:image 内联图片")

    # 3. 危险运行时 API 检查
    danger_matches = _DANGEROUS_API_RE.findall(code)
    if danger_matches:
        errors.append(f"检测到禁止的危险 API 调用：{', '.join(sorted(set(danger_matches)))}")

    # 4. 禁止引用已下线的旧预制视觉组件/模板
    for legacy in BANNED_LEGACY_IDENTIFIERS:
        if re.search(rf"\b{re.escape(legacy)}\b", code):
            errors.append(f"严禁引用已废弃的预制视觉组件或模块：{legacy}")

    passed = len(errors) == 0
    feedback = "" if passed else "安全与零素材门禁未通过：" + "；".join(errors)
    return GateResult(passed=passed, gate="security", errors=errors, warnings=warnings, feedback=feedback)
