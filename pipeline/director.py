#!/usr/bin/env python3
"""VibeMotion Phase 1 全局艺术总纲、分段导演规划与跨段隐喻互斥校验。

核心职责：
1. 基于逐句时间轴与音乐节拍构建 ``GlobalArtBible`` 与每段 2~4 镜的 ``DirectorSegment[]``；
2. 缺失 ``DEEPSEEK_API_KEY`` 时立即抛出 ``MissingApiKeyError``（附中文配置指引），绝不静默回退；
3. ``validate_plan_concept_uniqueness`` 检测跨段视觉隐喻与构图撞车，支持自动重写消冲突或显式报错；
4. 保持 ``build_director_plan`` / ``verify_director_plan`` 导出契约，与 ``remotion/src/director/types.ts`` 严格同源。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

try:
    from .segment_codegen import LlmClient, MissingApiKeyError, call_deepseek_chat, require_deepseek_api_key
    from .visual_themes import CANONICAL_THEME_IDS, canonical_theme_id, get_theme_tokens, resolve_visual_style
except ImportError:
    from segment_codegen import LlmClient, MissingApiKeyError, call_deepseek_chat, require_deepseek_api_key
    from visual_themes import CANONICAL_THEME_IDS, canonical_theme_id, get_theme_tokens, resolve_visual_style

TRANSITION_TYPES: tuple[str, ...] = (
    "mask-wipe",
    "zoom-through",
    "light-sweep",
    "cross-slide",
)


def _tokenize_zh_en(text: str) -> set[str]:
    cleaned = re.sub(r"[^\w\u4e00-\u9fff]+", " ", str(text or "").lower()).strip()
    tokens: set[str] = set()
    for part in cleaned.split():
        if re.search(r"[\u4e00-\u9fff]", part):
            # 中文按 2-gram 切分以便语义重合检测
            if len(part) <= 2:
                tokens.add(part)
            else:
                for i in range(len(part) - 1):
                    tokens.add(part[i : i + 2])
        elif len(part) >= 2:
            tokens.add(part)
    return tokens


def _text_similarity(a: str, b: str) -> float:
    ta = _tokenize_zh_en(a)
    tb = _tokenize_zh_en(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / max(1, union)


def group_shots_into_segments(
    shots: list[dict[str, Any]],
    *,
    fps: int = 30,
    min_shots_per_seg: int = 2,
    max_shots_per_seg: int = 4,
    target_seg_seconds: float = 14.0,
) -> list[list[dict[str, Any]]]:
    """将扁平镜头列表自然拆分为每段 2~4 镜（约 10~20 秒）的叙事段落。"""
    if not shots:
        return []
    n = len(shots)
    if n <= max_shots_per_seg:
        return [list(shots)]

    groups: list[list[dict[str, Any]]] = []
    cur: list[dict[str, Any]] = []
    cur_frames = 0
    target_frames = int(round(target_seg_seconds * fps))

    for i, shot in enumerate(shots):
        cur.append(shot)
        cur_frames += max(1, int(shot.get("durationInFrames", fps * 4)))
        remaining = n - (i + 1)

        # 避免下一轮因 remaining == 1 导致 cur 超过 max_shots_per_seg
        if len(cur) == max_shots_per_seg - 1 and remaining == 2:
            groups.append(cur)
            cur = []
            cur_frames = 0
            continue

        should_cut = (
            len(cur) >= max_shots_per_seg
            or (len(cur) >= min_shots_per_seg and cur_frames >= target_frames)
        )
        if should_cut and (remaining == 0 or remaining >= min_shots_per_seg):
            if len(cur) > max_shots_per_seg:
                mid = len(cur) // 2
                groups.append(cur[:mid])
                groups.append(cur[mid:])
            else:
                groups.append(cur)
            cur = []
            cur_frames = 0

    if cur:
        if len(cur) > max_shots_per_seg:
            mid = len(cur) // 2
            groups.append(cur[:mid])
            groups.append(cur[mid:])
        elif len(cur) < min_shots_per_seg and groups and len(groups[-1]) + len(cur) <= max_shots_per_seg:
            groups[-1].extend(cur)
        elif len(cur) < min_shots_per_seg and groups and len(groups[-1]) > min_shots_per_seg:
            borrowed = groups[-1].pop()
            groups.append([borrowed] + cur)
        else:
            groups.append(cur)

    return groups


def extract_shots_from_timeline(timeline: dict[str, Any]) -> list[dict[str, Any]]:
    """从 timeline.json（subtitles 或 scenes）提取规范化的逐句镜头列表。"""
    fps = int((timeline.get("metadata") or {}).get("fps") or 30)
    subtitles = timeline.get("subtitles") or []
    shots: list[dict[str, Any]] = []

    if subtitles:
        for idx, cue in enumerate(subtitles):
            start_f = max(0, int(cue.get("startFrame", 0)))
            end_f = max(start_f + fps, int(cue.get("endFrame", start_f + fps * 3)))
            shots.append(
                {
                    "id": f"shot_{idx + 1:02d}",
                    "startFrame": start_f,
                    "durationInFrames": max(1, end_f - start_f),
                    "text": str(cue.get("text", "")).strip(),
                    "words": list(cue.get("words") or []),
                }
            )
    else:
        cursor = 0
        for idx, scene in enumerate(timeline.get("scenes") or []):
            dur = max(fps * 2, int(scene.get("durationInFrames", fps * 5)))
            start_f = int(scene.get("startFrame", cursor))
            shots.append(
                {
                    "id": f"shot_{idx + 1:02d}",
                    "startFrame": start_f,
                    "durationInFrames": dur,
                    "text": str(scene.get("narration") or scene.get("title") or "").strip(),
                    "words": [],
                }
            )
            cursor = start_f + dur

    # 确保连续无空隙
    total_frames = int((timeline.get("metadata") or {}).get("totalFrames") or 0)
    if shots:
        shots.sort(key=lambda s: s["startFrame"])
        for i in range(len(shots)):
            if i == 0:
                shots[i]["startFrame"] = 0
            else:
                shots[i]["startFrame"] = shots[i - 1]["startFrame"] + shots[i - 1]["durationInFrames"]
            if i + 1 < len(shots):
                next_s = max(shots[i]["startFrame"] + 30, shots[i + 1]["startFrame"])
                shots[i]["durationInFrames"] = max(30, next_s - shots[i]["startFrame"])
        if total_frames > 0:
            last = shots[-1]
            rem = total_frames - last["startFrame"]
            if rem >= 30:
                last["durationInFrames"] = rem
    return shots


def _extract_json_block(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*\n([\s\S]*?)\n```", text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("DeepSeek 返回的总纲规划不是有效 JSON 对象")
    return data


def _compute_segment_beat_frames(
    start_frame: int,
    duration_frames: int,
    beat_times_sec: list[float],
    fps: int,
) -> list[int]:
    if not beat_times_sec:
        step = max(12, int(round(fps * 1.2)))
        return list(range(step // 2, duration_frames, step))
    seg_beats: list[int] = []
    for bt in beat_times_sec:
        f = int(round(float(bt) * fps))
        local = f - start_frame
        if 0 <= local < duration_frames:
            seg_beats.append(local)
    return sorted(set(seg_beats))


def validate_plan_concept_uniqueness(
    plan: dict[str, Any],
    *,
    similarity_threshold: float = 0.55,
    llm_client: LlmClient | None = None,
    api_key: str | None = None,
    auto_resolve: bool = True,
) -> tuple[bool, list[str]]:
    """检测全片各分段的视觉隐喻与构图是否存在撞车；冲突时可触发重写或返回冲突列表。"""
    segments = plan.get("segments") or []

    def _find_collisions() -> list[tuple[int, int, str]]:
        hits: list[tuple[int, int, str]] = []
        for i in range(len(segments)):
            for j in range(i + 1, len(segments)):
                si, sj = segments[i], segments[j]
                ci = str(si.get("assignedVisualConcept", "")).strip()
                cj = str(sj.get("assignedVisualConcept", "")).strip()
                pi = str(si.get("assignedComposition", "")).strip()
                pj = str(sj.get("assignedComposition", "")).strip()
                sim_c = _text_similarity(ci, cj)
                sim_p = _text_similarity(pi, pj)
                if not ci or not cj:
                    hits.append((i, j, f"{si['id']} 或 {sj['id']} 缺少 assignedVisualConcept"))
                elif ci == cj or sim_c >= similarity_threshold:
                    hits.append(
                        (i, j, f"{si['id']} 与 {sj['id']} 视觉隐喻撞车（相似度 {sim_c:.2f}）：「{ci}」 vs 「{cj}」")
                    )
                elif pi and pj and (pi == pj or sim_p >= 0.75):
                    hits.append(
                        (i, j, f"{si['id']} 与 {sj['id']} 构图骨架撞车（相似度 {sim_p:.2f}）：「{pi}」 vs 「{pj}」")
                    )
        return hits

    collisions = _find_collisions()
    if not collisions:
        return True, []

    if auto_resolve and (llm_client is not None or api_key):
        # 针对冲突段落调用一次定向重写以消除隐喻与构图撞车
        conflict_indices = sorted({j for _, j, _ in collisions})
        used_concepts = [segments[k].get("assignedVisualConcept", "") for k in range(len(segments)) if k not in conflict_indices]
        used_comps = [segments[k].get("assignedComposition", "") for k in range(len(segments)) if k not in conflict_indices]
        sys_p = (
            "你是电影动态视觉总导演。以下分段的视觉隐喻或构图与前序段落撞车，请为这些冲突段落重新设计完全原创、"
            "互不重复的 assignedVisualConcept、assignedComposition、assignedMotion，返回 JSON："
            '{"rewrites": [{"id": "segment_02", "assignedVisualConcept": "...", "assignedComposition": "...", "assignedMotion": "..."}]}'
        )
        usr_p = json.dumps(
            {
                "conflicts": [msg for _, _, msg in collisions],
                "alreadyUsedConcepts": used_concepts,
                "alreadyUsedCompositions": used_comps,
                "segmentsToRewrite": [
                    {"id": segments[idx]["id"], "title": segments[idx].get("title", ""), "shots": [s["text"] for s in segments[idx].get("shots", [])]}
                    for idx in conflict_indices
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        raw = llm_client(sys_p, usr_p) if llm_client is not None else call_deepseek_chat(sys_p, usr_p, api_key=api_key, temperature=0.8)
        try:
            parsed = _extract_json_block(raw)
            rewrite_map = {str(r["id"]): r for r in (parsed.get("rewrites") or []) if isinstance(r, dict) and r.get("id")}
            for idx in conflict_indices:
                sid = segments[idx]["id"]
                if sid in rewrite_map:
                    rw = rewrite_map[sid]
                    for field in ("assignedVisualConcept", "assignedComposition", "assignedMotion"):
                        if rw.get(field):
                            segments[idx][field] = str(rw[field]).strip()
        except Exception:
            pass
        collisions = _find_collisions()

    return len(collisions) == 0, [msg for _, _, msg in collisions]


def verify_director_plan(plan: dict[str, Any]) -> list[str]:
    """校验 DirectorPlan 是否严格符合 remotion/src/director/types.ts 契约。"""
    errors: list[str] = []
    if not isinstance(plan, dict):
        return ["DirectorPlan 必须是 JSON 对象"]

    meta = plan.get("metadata")
    if not isinstance(meta, dict):
        errors.append("缺少 metadata 字段")
    else:
        for req in ("fps", "width", "height", "totalFrames", "visualStyle", "jobId"):
            if req not in meta:
                errors.append(f"metadata 缺少必要字段：{req}")
        if meta.get("visualStyle") not in CANONICAL_THEME_IDS:
            errors.append(f"metadata.visualStyle 非法：{meta.get('visualStyle')}")

    bible = plan.get("artBible")
    if not isinstance(bible, dict):
        errors.append("缺少 artBible 字段")
    else:
        for req in ("themeId", "narrativeTone", "colorDirectives", "typographyRule", "motionRule", "seed"):
            if req not in bible:
                errors.append(f"artBible 缺少必要字段：{req}")

    segments = plan.get("segments")
    if not isinstance(segments, list) or not segments:
        errors.append("segments 必须是非空数组")
    else:
        cursor = 0
        for idx, seg in enumerate(segments):
            for req in (
                "id",
                "index",
                "title",
                "startFrame",
                "durationInFrames",
                "transitionIn",
                "assignedVisualConcept",
                "assignedComposition",
                "assignedMotion",
                "beatAccentFrames",
                "shots",
            ):
                if req not in seg:
                    errors.append(f"segments[{idx}] 缺少字段：{req}")
            if seg.get("transitionIn") not in TRANSITION_TYPES:
                errors.append(f"{seg.get('id')} transitionIn 非法：{seg.get('transitionIn')}")
            if int(seg.get("startFrame", -1)) != cursor:
                errors.append(f"{seg.get('id')} startFrame 不连续：期望 {cursor} 实际 {seg.get('startFrame')}")
            dur = int(seg.get("durationInFrames", 0))
            if dur <= 0:
                errors.append(f"{seg.get('id')} durationInFrames 必须 > 0")
            cursor += max(0, dur)
            if not seg.get("shots"):
                errors.append(f"{seg.get('id')} shots 不能为空")

    ok_unique, collisions = validate_plan_concept_uniqueness(plan, auto_resolve=False)
    if not ok_unique:
        errors.extend(collisions)

    return errors


def build_director_plan(
    timeline: dict[str, Any],
    *,
    topic: str = "",
    visual_style: str | None = None,
    job_id: str = "job_default",
    bgm_analysis: dict[str, Any] | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
) -> dict[str, Any]:
    """Phase 1：基于逐句时间轴与音乐节拍规划 GlobalArtBible 与互斥分段导演方案。

    若未配置 DEEPSEEK_API_KEY 且未注入测试用 llm_client，立即抛出 MissingApiKeyError，
    绝不静默回退到预制模板。
    """
    if llm_client is None:
        api_key = require_deepseek_api_key(api_key)

    meta_in = timeline.get("metadata") or {}
    fps = int(meta_in.get("fps") or 30)
    width = int(meta_in.get("width") or 1920)
    height = int(meta_in.get("height") or 1080)
    theme_id = canonical_theme_id(visual_style) if visual_style in CANONICAL_THEME_IDS else resolve_visual_style(visual_style, title=topic)
    theme_tokens = get_theme_tokens(theme_id)

    raw_shots = extract_shots_from_timeline(timeline)
    if not raw_shots:
        raise ValueError("时间轴中没有可用的台词或镜头，无法生成分段导演规划")

    groups = group_shots_into_segments(raw_shots, fps=fps)
    beat_times = list((bgm_analysis or {}).get("downbeats") or (bgm_analysis or {}).get("beats") or [])

    segment_skeletons: list[dict[str, Any]] = []
    for idx, grp in enumerate(groups):
        seg_id = f"segment_{idx + 1:02d}"
        start_frame = grp[0]["startFrame"]
        end_frame = grp[-1]["startFrame"] + grp[-1]["durationInFrames"]
        dur_frames = max(30, end_frame - start_frame)
        local_shots = []
        for s_idx, sh in enumerate(grp):
            local_shots.append(
                {
                    "id": f"seg{idx + 1:02d}_shot{s_idx + 1:02d}",
                    "startOffsetFrame": max(0, sh["startFrame"] - start_frame),
                    "durationInFrames": max(1, int(sh["durationInFrames"])),
                    "text": sh["text"],
                    "words": sh.get("words") or [],
                }
            )
        segment_skeletons.append(
            {
                "id": seg_id,
                "index": idx,
                "startFrame": start_frame,
                "durationInFrames": dur_frames,
                "beatAccentFrames": _compute_segment_beat_frames(start_frame, dur_frames, beat_times, fps),
                "shots": local_shots,
            }
        )

    total_frames = sum(s["durationInFrames"] for s in segment_skeletons)
    seed = int(hashlib.sha256(f"{job_id}:{topic}:{theme_id}".encode("utf-8")).hexdigest()[:8], 16) % 999999

    # 调用 DeepSeek 生成 GlobalArtBible 与互不重复的分段视觉隐喻/构图/动效规划
    system_prompt = (
        "你是顶级电影级科普视频总导演。请根据主题、美学基调与分段台词，输出严格的 JSON 规划：\n"
        "1. artBible：包含 narrativeTone、colorDirectives、typographyRule、motionRule、motif；\n"
        "2. segments：数组长度与输入段落严格一致，每项含 id、title、transitionIn（仅限 mask-wipe/zoom-through/light-sweep/cross-slide）、"
        "assignedVisualConcept、assignedComposition、assignedMotion。\n"
        "硬性要求：全片每一段的视觉隐喻（assignedVisualConcept）与构图骨架（assignedComposition）必须截然不同、绝不撞车；"
        "严禁使用简笔画套壳或线性 opacity 淡入淡出。"
    )
    user_prompt = json.dumps(
        {
            "topic": topic or "知识科普视频",
            "themeId": theme_id,
            "themeTokens": {
                "name": theme_tokens["name"],
                "narrativeTone": theme_tokens["narrativeTone"],
                "colorDirectives": theme_tokens["colorDirectives"],
                "typographyRule": theme_tokens["typographyRule"],
                "motionRule": theme_tokens["motionRule"],
            },
            "segments": [
                {
                    "id": s["id"],
                    "durationSeconds": round(s["durationInFrames"] / fps, 2),
                    "texts": [sh["text"] for sh in s["shots"]],
                }
                for s in segment_skeletons
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    raw_reply = llm_client(system_prompt, user_prompt) if llm_client is not None else call_deepseek_chat(system_prompt, user_prompt, api_key=api_key, temperature=0.75)
    parsed = _extract_json_block(raw_reply)

    bible_in = parsed.get("artBible") or {}
    art_bible: dict[str, Any] = {
        "themeId": theme_id,
        "narrativeTone": str(bible_in.get("narrativeTone") or theme_tokens["narrativeTone"]).strip(),
        "colorDirectives": str(bible_in.get("colorDirectives") or theme_tokens["colorDirectives"]).strip(),
        "typographyRule": str(bible_in.get("typographyRule") or theme_tokens["typographyRule"]).strip(),
        "motionRule": str(bible_in.get("motionRule") or theme_tokens["motionRule"]).strip(),
        "seed": seed,
        "motif": str(bible_in.get("motif") or topic[:24] or theme_tokens["name"]).strip(),
    }

    ai_seg_map = {str(item.get("id")): item for item in (parsed.get("segments") or []) if isinstance(item, dict)}
    final_segments: list[dict[str, Any]] = []
    for idx, skel in enumerate(segment_skeletons):
        ai_seg = ai_seg_map.get(skel["id"]) or {}
        trans = str(ai_seg.get("transitionIn") or TRANSITION_TYPES[idx % len(TRANSITION_TYPES)]).strip().lower().replace("_", "-")
        if trans not in TRANSITION_TYPES:
            trans = TRANSITION_TYPES[idx % len(TRANSITION_TYPES)]
        final_segments.append(
            {
                **skel,
                "title": str(ai_seg.get("title") or f"第 {idx + 1} 幕").strip(),
                "transitionIn": trans,
                "assignedVisualConcept": str(ai_seg.get("assignedVisualConcept") or "").strip(),
                "assignedComposition": str(ai_seg.get("assignedComposition") or "").strip(),
                "assignedMotion": str(ai_seg.get("assignedMotion") or "物理弹簧入场与矢量路径生长").strip(),
            }
        )

    plan: dict[str, Any] = {
        "metadata": {
            "fps": fps,
            "width": width,
            "height": height,
            "totalFrames": total_frames,
            "visualStyle": theme_id,
            "jobId": job_id,
            "language": str(meta_in.get("language") or "zh-CN"),
            "hasAudio": bool(meta_in.get("hasAudio", False)),
            "audioFile": str(meta_in.get("audioFile") or "voiceover.wav"),
            "hasBgm": bool(meta_in.get("hasBgm", False)),
            "bgmFile": str(meta_in.get("bgmFile") or "bgm.wav"),
            "bgmVolume": float(meta_in.get("bgmVolume", 0.24)),
            "hasAnimationSfx": bool(meta_in.get("hasAnimationSfx", False)),
            "animationSfxFile": str(meta_in.get("animationSfxFile") or "animation_sfx.wav"),
            "animationSfxVolume": float(meta_in.get("animationSfxVolume", 0.72)),
            "hasSoundscape": bool(meta_in.get("hasSoundscape", False)),
            "soundscapeFile": str(meta_in.get("soundscapeFile") or "soundscape.wav"),
            "soundscapeVolume": float(meta_in.get("soundscapeVolume", 0.35)),
            "hasTransitionSfx": bool(meta_in.get("hasTransitionSfx", False)),
            "transitionSfxFile": str(meta_in.get("transitionSfxFile") or "transition.wav"),
        },
        "artBible": art_bible,
        "segments": final_segments,
    }

    ok_unique, collisions = validate_plan_concept_uniqueness(
        plan,
        llm_client=llm_client,
        api_key=api_key,
        auto_resolve=True,
    )
    if not ok_unique:
        raise ValueError("跨段视觉隐喻/构图互斥校验未通过：" + "；".join(collisions))

    schema_errors = verify_director_plan(plan)
    if schema_errors:
        raise ValueError("DirectorPlan 契约校验失败：" + "；".join(schema_errors))

    return plan
