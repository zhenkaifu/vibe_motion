#!/usr/bin/env python3
"""把配音时间轴拆成内容驱动的导演镜头，并定义动画同步音效事件。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import statistics
from typing import Any

try:
    from .art_direction import ensure_scene_art, normalize_direction
    from .scene_animator import (
        ARCHETYPES,
        build_fallback_visual_payload,
        build_shot_visual_payloads,
        normalize_visual_payload,
        select_shot_archetype,
        validate_visual_payload,
    )
    from .visual_themes import resolve_visual_style
except ImportError:
    from art_direction import ensure_scene_art, normalize_direction
    from scene_animator import (
        ARCHETYPES,
        build_fallback_visual_payload,
        build_shot_visual_payloads,
        normalize_visual_payload,
        select_shot_archetype,
        validate_visual_payload,
    )
    from visual_themes import resolve_visual_style

PUNCTUATION = "。．，,、；;：:—–－-…·~～！？!?"
TRANSITIONS = ("zoom-cut", "slide-left", "wipe-up", "slide-right", "scale-drop")

# 电影级镜头导演契约（与 remotion/src/director/types.ts 对齐）
SHOT_ARCHETYPES: tuple[str, ...] = ARCHETYPES
CINEMA_TRANSITIONS: tuple[str, ...] = ("mask-wipe", "zoom-through", "light-sweep", "cross-slide")
CAMERA_MOVES: tuple[str, ...] = ("dolly_in", "pan_soft", "tilt_3d", "static_lock")
MAX_BEAT_ACCENTS_PER_SHOT = 3
MIN_BEAT_ACCENT_GAP_FRAMES = 18


def _normalize_transition_value(value: Any) -> str:
    return str(value or "").strip().lower().replace("_", "-")


def choose_camera_move(archetype: str, shot_index: int = 0) -> str:
    """按构图原型匹配运镜（dolly_in / pan_soft / tilt_3d / static_lock）。"""
    mapping = {
        "kinetic_hero": "dolly_in",
        "split_compare": "pan_soft" if shot_index % 2 == 0 else "static_lock",
        "metric_spotlight": "dolly_in",
        "bento_showcase": "tilt_3d",
        "timeline_flow": "pan_soft",
        "quote_cinema": "static_lock",
        "isometric_diagram": "tilt_3d",
        "visual_metaphor": "dolly_in",
    }
    move = mapping.get(archetype, "dolly_in")
    return move if move in CAMERA_MOVES else "dolly_in"


def compute_beat_accent_frames(
    start_frame: int,
    duration_in_frames: int,
    downbeat_frames: list[int] | None = None,
    beat_frames: list[int] | None = None,
) -> list[int]:
    """把全局音乐重拍映射为镜头局部 ``beatAccentFrames``（克制稀疏：≤3 个且间隔 ≥18 帧）。

    优先选用重拍（downbeat），若镜头内没有重拍再参考普通节拍或句首 0 帧；
    返回值全部是相对镜头起点的局部帧号，便于 ShotStage 在 Sequence 内直接使用。
    """
    dur = max(1, int(duration_in_frames))
    s0 = int(start_frame)
    pool = [int(f) for f in (downbeat_frames or []) if s0 + 2 <= int(f) <= s0 + dur - 10]
    if not pool:
        pool = [int(f) for f in (beat_frames or []) if s0 + 4 <= int(f) <= s0 + dur - 12]
    locals_sorted = sorted({max(0, f - s0) for f in pool})
    if not locals_sorted:
        locals_sorted = [0] if dur >= 8 else []

    # 间隔抽稀
    thinned: list[int] = []
    for f in locals_sorted:
        if not thinned or f - thinned[-1] >= MIN_BEAT_ACCENT_GAP_FRAMES:
            thinned.append(f)
    if len(thinned) > MAX_BEAT_ACCENTS_PER_SHOT:
        last_idx = len(thinned) - 1
        idxs = sorted({0, round(last_idx / 2), last_idx})
        thinned = [thinned[i] for i in idxs]
    return [f for f in thinned if 0 <= f < dur][:MAX_BEAT_ACCENTS_PER_SHOT]


def validate_aesthetic_plan(plan: dict[str, Any]) -> list[str]:
    """美学规则护栏校验：相邻原型不重复、字数密度受控、转场/运镜/节拍枚举合法。"""
    failures: list[str] = []
    shots = plan.get("shots") if isinstance(plan, dict) else None
    if not isinstance(shots, list) or not shots:
        return ["美学校验：shots 为空或非法"]

    prev_arch: str | None = None
    for idx, shot in enumerate(shots):
        label = shot.get("id") or f"shot-{idx}"
        arch = shot.get("archetype")
        if arch not in SHOT_ARCHETYPES:
            failures.append(f"{label} 非法 archetype：{arch!r}")
        elif prev_arch is not None and arch == prev_arch:
            failures.append(f"{label} 与上一镜重复构图原型：{arch}")
        prev_arch = arch if isinstance(arch, str) else None

        trans = _normalize_transition_value(shot.get("transitionIn"))
        if trans not in CINEMA_TRANSITIONS:
            failures.append(f"{label} 非法 transitionIn：{shot.get('transitionIn')!r}")
        if shot.get("cameraMove") not in CAMERA_MOVES:
            failures.append(f"{label} 非法 cameraMove：{shot.get('cameraMove')!r}")

        dur = int(shot.get("durationInFrames") or 0)
        beats = shot.get("beatAccentFrames")
        if not isinstance(beats, list):
            failures.append(f"{label} beatAccentFrames 必须是数组")
        else:
            if len(beats) > MAX_BEAT_ACCENTS_PER_SHOT:
                failures.append(f"{label} beatAccentFrames 过密（{len(beats)} 个，上限 {MAX_BEAT_ACCENTS_PER_SHOT}）")
            prev_b: int | None = None
            for b in beats:
                if not isinstance(b, int) or isinstance(b, bool) or b < 0 or b >= max(1, dur):
                    failures.append(f"{label} beatAccentFrames 越界：{b!r}")
                elif prev_b is not None and b - prev_b < MIN_BEAT_ACCENT_GAP_FRAMES:
                    failures.append(f"{label} beatAccentFrames 间隔过密：{b - prev_b} 帧")
                if isinstance(b, int):
                    prev_b = b

        payload_errors = validate_visual_payload(shot.get("visualPayload"), str(arch or ""))
        failures.extend(f"{label} visualPayload：{msg}" for msg in payload_errors)
    return failures


def enforce_aesthetic_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """自动修正镜头的美学护栏违例（原地修正并返回 plan）。"""
    shots = plan.get("shots") if isinstance(plan, dict) else []
    if not isinstance(shots, list):
        return plan
    metadata = plan.get("metadata") if isinstance(plan.get("metadata"), dict) else {}
    rhythm = plan.get("rhythm") if isinstance(plan.get("rhythm"), dict) else {}
    beat_frames = rhythm.get("beatFrames") if isinstance(rhythm.get("beatFrames"), list) else []
    downbeat_frames = rhythm.get("downbeatFrames") if isinstance(rhythm.get("downbeatFrames"), list) else beat_frames
    language = str(metadata.get("language") or "zh-CN")
    chinese = language.lower().startswith("zh")

    prev_arch: str | None = None
    for idx, shot in enumerate(shots):
        arch = shot.get("archetype")
        if arch not in SHOT_ARCHETYPES or (prev_arch is not None and arch == prev_arch):
            arch = select_shot_archetype(str(shot.get("text", "")), "hero", idx, prev_arch, is_opening=(idx == 0))
        shot["archetype"] = arch
        prev_arch = arch

        trans = _normalize_transition_value(shot.get("transitionIn"))
        if trans not in CINEMA_TRANSITIONS:
            trans = CINEMA_TRANSITIONS[idx % len(CINEMA_TRANSITIONS)]
        shot["transitionIn"] = trans

        if shot.get("cameraMove") not in CAMERA_MOVES:
            shot["cameraMove"] = choose_camera_move(arch, idx)

        dur = int(shot.get("durationInFrames") or 0)
        beats = shot.get("beatAccentFrames")
        need_beats = not isinstance(beats, list) or len(beats) > MAX_BEAT_ACCENTS_PER_SHOT
        if not need_beats and isinstance(beats, list):
            for j, b in enumerate(beats):
                if not isinstance(b, int) or b < 0 or b >= max(1, dur):
                    need_beats = True
                elif j > 0 and b - beats[j - 1] < MIN_BEAT_ACCENT_GAP_FRAMES:
                    need_beats = True
        if need_beats:
            shot["beatAccentFrames"] = compute_beat_accent_frames(int(shot.get("startFrame") or 0), dur, downbeat_frames, beat_frames)

        vp = normalize_visual_payload(shot.get("visualPayload"), arch, fallback_text=str(shot.get("text", "")), chinese=chinese, seed_index=idx)
        shot["visualPayload"] = vp
    return plan


def clean_display(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().rstrip(PUNCTUATION)


def cue_text(cue: dict[str, Any], chinese: bool) -> str:
    separator = "" if chinese else " "
    return separator.join(str(word.get("text", "")) for word in cue.get("words", [])).strip()


SEMANTIC_SFX_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (("刷", "滑", "划", "滚动", "屏幕", "手机", "swipe", "scroll", "feed"), "swipe", "pop"),
    (("时间", "时钟", "沙漏", "小时", "分钟", "倒计时", "秒", "clock", "time", "hour"), "tick", "whoosh"),
    (("碎片", "切割", "碎", "打破", "撕裂", "崩塌", "shatter", "break", "fragment"), "shatter", "pulse"),
    (("多巴胺", "愉悦", "奖赏", "惊喜", "灵感", "顿悟", "火花", "神经", "dopamine", "spark", "reward"), "spark", "heartbeat"),
    (("算法", "扫描", "雷达", "探测", "推荐", "精准", "识别", "检索", "algorithm", "radar", "search"), "radar", "typing"),
    (("点赞", "通知", "提醒", "弹窗", "消息", "红点", "铃", "notification", "like", "alert"), "bell", "pop"),
    (("记录", "数据", "代码", "输入", "参数", "计算", "模型", "data", "code", "compute"), "typing", "radar"),
    (("齿轮", "机制", "系统", "运转", "循环", "链条", "引擎", "gear", "system", "loop", "cycle"), "gear", "pulse"),
    (("关闭", "停下", "停止", "控制", "锁", "拒绝", "设定", "限制", "stop", "off", "control", "lock"), "switch_off", "click"),
    (("画卷", "书", "历史", "古典", "哲学", "故事", "文字", "文明", "book", "history", "story", "philosophy"), "page_turn", "chime"),
    (("陷阱", "上瘾", "牵引", "力量", "真相", "隐藏", "危险", "控制", "诱惑", "trap", "addict", "hidden"), "tension", "heartbeat"),
    (("大脑", "情绪", "焦虑", "心跳", "专注", "注意", "感受", "brain", "emotion", "focus", "attention"), "heartbeat", "spark"),
    (("增长", "复利", "攀升", "跃升", "突破", "火箭", "进化", "growth", "rise", "exponential"), "rise", "spark"),
    (("对比", "区别", "不同", "相反", "一边", "另一边", "compare", "contrast", "versus"), "whoosh", "pop"),
    (("总结", "记住", "关键", "相处", "掌握", "自由", "答案", "summary", "key", "solution"), "success", "chime"),
]
FALLBACK_SFX_CYCLE = ("whoosh", "pop", "spark", "gear", "page_turn", "radar", "tick", "heartbeat", "rise", "chime")


def _pick_semantic_sfx(
    text: str,
    scene_type: str,
    shot_index: int,
    prev_primary: str = "",
) -> tuple[str, str]:
    """根据当前镜头的真实文案内容匹配最贴切的拟真音效，并严格避免相邻镜头重复同一种声音。"""
    lower = text.lower()
    matched: list[tuple[str, str]] = []
    for keywords, primary, secondary in SEMANTIC_SFX_RULES:
        if any(kw in lower for kw in keywords):
            matched.append((primary, secondary))

    for primary, secondary in matched:
        if primary != prev_primary:
            return primary, secondary
    if matched:
        # 命中但主音与上一镜相同，则把次音提为主音
        p, s = matched[0]
        return (s, p) if s != prev_primary else (FALLBACK_SFX_CYCLE[(shot_index + 3) % len(FALLBACK_SFX_CYCLE)], s)

    if scene_type == "text":
        cand = "success" if prev_primary != "success" else "spark"
        return cand, "chime"
    if scene_type == "compare":
        cand = "whoosh" if prev_primary != "whoosh" else "pop"
        return cand, "tick"
    if scene_type == "flow":
        cand = "gear" if prev_primary != "gear" else "radar"
        return cand, "pop"

    primary = FALLBACK_SFX_CYCLE[shot_index % len(FALLBACK_SFX_CYCLE)]
    if primary == prev_primary:
        primary = FALLBACK_SFX_CYCLE[(shot_index + 1) % len(FALLBACK_SFX_CYCLE)]
    secondary = FALLBACK_SFX_CYCLE[(shot_index + 4) % len(FALLBACK_SFX_CYCLE)]
    return primary, secondary


def animation_events(
    scene: dict[str, Any],
    shot_index: int,
    shot_count: int,
    shot_text: str = "",
    prev_sound: str = "",
    duration_frames: int = 120,
) -> list[dict[str, Any]]:
    """按镜头真实内容动态分配多样化拟真立体声音效（彻底消除全片单一“噔”声）。"""
    context = f"{shot_text} {scene.get('title', '')}"
    primary, secondary = _pick_semantic_sfx(context, str(scene.get("type", "hero")), shot_index, prev_sound)
    events: list[dict[str, Any]] = []
    pan_dir = -0.22 if shot_index % 2 == 0 else 0.22

    if shot_index == 0 and primary != "whoosh":
        events.append({"name": "shot-in", "frame": 0, "sound": "whoosh", "intensity": 0.16, "pan": 0.0})

    art_frame = min(max(4, duration_frames - 10), 6)
    events.append({
        "name": "art",
        "frame": art_frame,
        "sound": primary,
        "intensity": 0.24,
        "pan": pan_dir,
    })

    if duration_frames >= 75 and secondary != primary:
        mid_frame = min(duration_frames - 14, max(26, int(duration_frames * 0.42)))
        events.append({
            "name": "detail",
            "frame": mid_frame,
            "sound": secondary,
            "intensity": 0.18,
            "pan": -pan_dir,
        })

    if scene.get("type") == "text" and shot_index == shot_count - 1 and primary != "success":
        res_frame = min(duration_frames - 10, max(34, int(duration_frames * 0.65)))
        events.append({"name": "resolve", "frame": res_frame, "sound": "success", "intensity": 0.28, "pan": 0.0})
    return events


def group_cues(cues: list[dict[str, Any]], fps: int) -> list[list[dict[str, Any]]]:
    """先还原完整句，再在句边界切镜，避免切在半句话上。"""
    sentences: list[dict[str, Any]] = []
    buffered_words: list[dict[str, Any]] = []
    sentence_start = 0
    scene_id = cues[0].get("sceneId") if cues else ""
    for cue in cues:
        for word in cue.get("words", []):
            if not buffered_words:
                sentence_start = word["startFrame"]
            buffered_words.append(word)
            if re.search(r"[。！？!?；;]$", str(word.get("text", ""))):
                sentences.append({
                    "sceneId": scene_id,
                    "startFrame": sentence_start,
                    "endFrame": word["endFrame"],
                    "words": buffered_words,
                })
                buffered_words = []
    if buffered_words:
        sentences.append({
            "sceneId": scene_id,
            "startFrame": sentence_start,
            "endFrame": buffered_words[-1]["endFrame"],
            "words": buffered_words,
        })

    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for sentence in sentences:
        if current:
            start = current[0]["startFrame"]
            duration = sentence["endFrame"] - start
            current_duration = current[-1]["endFrame"] - start
            if current_duration >= 2.8 * fps and duration > 6.2 * fps:
                groups.append(current)
                current = []
        current.append(sentence)
        if current[-1]["endFrame"] - current[0]["startFrame"] >= 4.2 * fps:
            groups.append(current)
            current = []
    if current:
        if groups:
            previous = groups[-1]
            previous_duration = previous[-1]["endFrame"] - previous[0]["startFrame"]
            current_duration = current[-1]["endFrame"] - current[0]["startFrame"]
            if current_duration < 2.8 * fps and previous_duration + current_duration <= 8.5 * fps:
                groups[-1] = previous + current
                current = []
        if current:
            groups.append(current)
    return groups


def _clean_match_text(text: str) -> str:
    return re.sub(r"[\s。．，,、；;：:—–－\-…·~～！？!?\"'“”‘’()（）\[\]【】]+", "", text).lower()


def _find_word_trigger_frame(
    label: str,
    local_words: list[dict[str, Any]],
    min_frame: int,
    max_frame: int,
) -> int | None:
    """在真实 Edge-TTS 词时间戳中定位某个视觉节点/关键词首次被念到的帧位置（优先精确匹配全词，再退化到二字近似）。"""
    target = _clean_match_text(label)
    if not target or not local_words:
        return None

    # Pass 1: 全局优先查找精确匹配（完整 label 出现在连续 1-5 词内）
    n = len(local_words)
    for i in range(n):
        start_f = int(local_words[i]["startFrame"])
        if start_f < min_frame - 6 or start_f > max_frame:
            continue
        joined = ""
        for span in range(min(5, n - i)):
            joined += _clean_match_text(str(local_words[i + span].get("text", "")))
            if joined and target in joined:
                return max(min_frame, start_f)

    # Pass 2: 仅当整段都未精确念出该标签时，才做二字词干近似匹配（取靠前的非重叠词干）
    if len(target) >= 2:
        bigrams = [target[k : k + 2] for k in range(len(target) - 1)]
        for i in range(n):
            start_f = int(local_words[i]["startFrame"])
            if start_f < min_frame + 10 or start_f > max_frame:
                continue
            joined = ""
            for span in range(min(4, n - i)):
                joined += _clean_match_text(str(local_words[i + span].get("text", "")))
                if any(bg in joined for bg in bigrams):
                    return max(min_frame, start_f)
    return None


def _snap_local_to_beat(frame: int, scene_start: int, beat_frames: list[int], tolerance: int = 6) -> int:
    if not beat_frames:
        return frame
    global_f = scene_start + frame
    nearest = min(beat_frames, key=lambda b: abs(b - global_f))
    if abs(nearest - global_f) <= tolerance:
        return max(0, nearest - scene_start)
    return frame


def _extract_clause_chips(cues: list[dict[str, Any]], scene_start: int, chinese: bool) -> list[dict[str, Any]]:
    """把每幕旁白按短语边界切分为 2-3.5s 的视觉聚焦节拍，供动态大字/徽章随说话实时联动。"""
    words: list[dict[str, Any]] = []
    for cue in cues:
        for w in cue.get("words", []):
            words.append({
                "text": str(w.get("text", "")),
                "startFrame": max(0, int(w["startFrame"]) - scene_start),
                "endFrame": max(1, int(w["endFrame"]) - scene_start),
            })
    if not words:
        return []

    clauses: list[list[dict[str, Any]]] = []
    buf: list[dict[str, Any]] = []
    for w in words:
        buf.append(w)
        if re.search(r"[，,。！？!?；;：:]$", w["text"]) or len(buf) >= (8 if chinese else 6):
            clauses.append(buf)
            buf = []
    if buf:
        clauses.append(buf)

    chips: list[dict[str, Any]] = []
    sep = "" if chinese else " "
    for cl in clauses:
        raw = clean_display(sep.join(w["text"] for w in cl))
        if not raw:
            continue
        # 提炼简洁视觉短句（不超过 14 个字，避免变成大段文字墙）
        short = raw if len(raw) <= 16 else raw[:15] + "…"
        chips.append({
            "text": short,
            "startFrame": cl[0]["startFrame"],
            "endFrame": cl[-1]["endFrame"],
        })
    return chips


def build_scene_choreography(
    scene: dict[str, Any],
    scene_index: int,
    cues: list[dict[str, Any]],
    fps: int,
    chinese: bool,
    beat_frames: list[int],
) -> dict[str, Any]:
    """为单幕生成词级时间戳驱动的连续视觉编排（彻底消除同幕重画与文画脱节）。"""
    scene_start = int(scene["startFrame"])
    duration = int(scene["durationInFrames"])
    audio_start = max(4, int(scene.get("audioStartFrame", scene_start + 12)) - scene_start)
    audio_end = min(duration - 8, max(audio_start + fps, int(scene.get("audioEndFrame", scene_start + duration - 12)) - scene_start))

    local_words: list[dict[str, Any]] = []
    for cue in cues:
        for w in cue.get("words", []):
            local_words.append({
                "text": str(w.get("text", "")),
                "startFrame": max(0, int(w["startFrame"]) - scene_start),
                "endFrame": max(1, int(w["endFrame"]) - scene_start),
            })

    visual = scene.get("visual") if isinstance(scene.get("visual"), dict) else {}
    stype = str(scene.get("type", "hero"))

    raw_steps: list[dict[str, str]] = []
    if stype == "flow":
        for node in (visual.get("nodes") or [])[:5]:
            lbl = clean_display(str(node.get("label") if isinstance(node, dict) else node))
            if lbl:
                raw_steps.append({"kind": "node", "label": lbl, "detail": ""})
    elif stype == "compare":
        for item in (visual.get("items") or [])[:4]:
            if isinstance(item, dict) and item.get("label"):
                raw_steps.append({
                    "kind": "compare",
                    "label": clean_display(str(item["label"])),
                    "detail": clean_display(str(item.get("value", ""))),
                })

    if not raw_steps:
        for kw in (visual.get("keywords") or [])[:6]:
            lbl = clean_display(str(kw))
            if lbl:
                raw_steps.append({"kind": "keyword", "label": lbl, "detail": ""})

    if not raw_steps:
        # 从旁白短语中提取 3 个核心步骤，确保每幕都有丰富的动态视觉推进
        clauses = _extract_clause_chips(cues, scene_start, chinese)
        for cl in clauses[:4]:
            raw_steps.append({"kind": "keyword", "label": cl["text"][:12], "detail": ""})
        if not raw_steps:
            raw_steps.append({"kind": "keyword", "label": clean_display(scene.get("title", "核心观点"))[:14], "detail": ""})

    # 第一步：在整幕真实口播词时间戳里全局搜索每个步骤被念到的精确帧位置
    step_count = len(raw_steps)
    speech_span = max(fps, audio_end - audio_start)
    prelim: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_steps):
        matched = _find_word_trigger_frame(item["label"], local_words, max(4, audio_start - 4), duration - 16)
        prelim.append({
            **item,
            "origIdx": idx,
            "matchedFrame": matched,
        })

    # 若步骤在口播中实际出现顺序与列表略有偏差（如先说“愉悦”再说“惊喜”），按真实说话先后校准，确保严格说到哪亮到哪
    if sum(1 for p in prelim if p["matchedFrame"] is not None) >= 2:
        def _sort_key(p: dict[str, Any]) -> float:
            if p["matchedFrame"] is not None:
                return float(p["matchedFrame"])
            return float(audio_start + (speech_span * p["origIdx"]) / max(1, step_count))
        prelim.sort(key=_sort_key)

    steps: list[dict[str, Any]] = []
    cursor_min = max(6, audio_start - 4)
    for idx, item in enumerate(prelim):
        fallback_f = int(round(audio_start + (speech_span * idx) / max(1, step_count)))
        matched = item["matchedFrame"]
        if idx == 0:
            trigger = min(max(6, audio_start - 2), matched if matched is not None else max(8, audio_start))
        else:
            raw_f = matched if matched is not None else fallback_f
            trigger = max(cursor_min + 14, min(duration - 16, raw_f))
        trigger = _snap_local_to_beat(trigger, scene_start, beat_frames, tolerance=5)
        if steps and trigger <= steps[-1]["triggerFrame"] + 10:
            trigger = min(duration - 14, steps[-1]["triggerFrame"] + 16)
        cursor_min = trigger
        steps.append({
            "index": idx,
            "kind": item["kind"],
            "label": item["label"],
            "detail": item["detail"],
            "triggerFrame": trigger,
            "highlightEndFrame": duration,
            "matchedWord": matched is not None,
        })

    for idx in range(len(steps) - 1):
        steps[idx]["highlightEndFrame"] = steps[idx + 1]["triggerFrame"]

    return {
        "sceneId": scene["id"],
        "sceneIndex": scene_index,
        "type": stype,
        "startFrame": scene_start,
        "durationInFrames": duration,
        "transition": TRANSITIONS[scene_index % len(TRANSITIONS)],
        "steps": steps,
        "callouts": _extract_clause_chips(cues, scene_start, chinese),
    }


def build_director_plan(timeline: dict[str, Any]) -> dict[str, Any]:
    metadata = timeline["metadata"]
    fps = int(metadata["fps"])
    chinese = str(metadata.get("language", "zh-CN")).lower().startswith("zh")
    scene_text = " ".join(f"{scene.get('title', '')} {scene.get('narration', '')}" for scene in timeline["scenes"])
    direction = normalize_direction(timeline.get("artDirection"), metadata["title"], scene_text)
    timeline["artDirection"] = direction

    # 构造真实音乐节拍帧数组（若时间轴没有 BGM 节拍，按默认 110 BPM 生成均匀律动网格）
    bpm = float(metadata.get("bpm") or 110.0)
    raw_beats = metadata.get("beatFrames")
    raw_downbeats = metadata.get("downbeatFrames")
    total_frames = int(metadata["totalFrames"])
    if isinstance(raw_beats, list) and raw_beats:
        beat_frames = [int(f) for f in raw_beats if 0 <= int(f) <= total_frames]
    else:
        step_f = max(8.0, (60.0 / max(60.0, bpm)) * fps)
        beat_frames = [int(round(i * step_f)) for i in range(int(total_frames / step_f) + 1)]
    if isinstance(raw_downbeats, list) and raw_downbeats:
        downbeat_frames = [int(f) for f in raw_downbeats if 0 <= int(f) <= total_frames]
    else:
        downbeat_frames = beat_frames[::4]

    # 解析最终视觉风格（支持用户自选或 auto 动态匹配）
    resolved_theme = resolve_visual_style(
        metadata.get("visualStyle"),
        template={"sourceReference": {"palette": metadata.get("referencePalette") or []}},
        domain=str(direction.get("domain", "general")),
        mood=str(metadata.get("mood") or "focused"),
        bpm=bpm,
    )

    shots: list[dict[str, Any]] = []
    choreography: list[dict[str, Any]] = []
    prev_primary_sfx = ""

    for scene_index, scene in enumerate(timeline["scenes"]):
        ensure_scene_art(scene, scene_index, direction)
        scene_end = scene["startFrame"] + scene["durationInFrames"]
        cues = [cue for cue in timeline.get("subtitles", []) if cue.get("sceneId") == scene["id"]]
        scene_choreo = build_scene_choreography(scene, scene_index, cues, fps, chinese, beat_frames)
        choreography.append(scene_choreo)

        groups = group_cues(cues, fps) if cues else [[]]
        scene_shots: list[dict[str, Any]] = []
        cursor = scene["startFrame"]
        prev_arch: str | None = shots[-1]["archetype"] if shots else None
        for shot_index, group in enumerate(groups):
            next_group = groups[shot_index + 1] if shot_index + 1 < len(groups) else None
            end = scene_end if next_group is None else next_group[0]["startFrame"] - 2
            shot_dur = max(1, end - cursor)
            text = " ".join(cue_text(cue, chinese) for cue in group).strip()
            if not text:
                text = scene["subtitle"] or scene["title"]
            cleaned_text = clean_display(text)
            evts = animation_events(
                scene,
                shot_index,
                len(groups),
                shot_text=cleaned_text,
                prev_sound=prev_primary_sfx,
                duration_frames=shot_dur,
            )
            art_evt = next((e for e in evts if e["name"] == "art"), None)
            if art_evt:
                prev_primary_sfx = str(art_evt.get("sound", ""))
            global_idx = len(shots) + shot_index
            is_opening = scene_index == 0 and shot_index == 0
            is_summary = scene_index == len(timeline["scenes"]) - 1 and shot_index == len(groups) - 1
            kind = "opening" if is_opening else ("summary" if is_summary else "explain")
            archetype = select_shot_archetype(
                cleaned_text,
                str(scene.get("type") or "hero"),
                global_idx,
                prev_arch,
                is_opening=is_opening,
                is_summary=is_summary,
            )
            prev_arch = archetype
            transition_in = CINEMA_TRANSITIONS[global_idx % len(CINEMA_TRANSITIONS)]
            camera_move = choose_camera_move(archetype, global_idx)
            accent_frames = compute_beat_accent_frames(cursor, shot_dur, downbeat_frames, beat_frames)
            visual_payload = build_fallback_visual_payload(
                archetype,
                cleaned_text,
                title=str(scene.get("title") or ""),
                keywords=(scene.get("visual") or {}).get("keywords") if isinstance(scene.get("visual"), dict) else None,
                scene_type=str(scene.get("type") or "hero"),
                seed_index=global_idx,
                chinese=chinese,
            )
            scene_shots.append({
                "id": f"{scene['id']}-shot-{shot_index + 1:02d}",
                "sceneId": scene["id"],
                "sceneIndex": scene_index,
                "shotIndex": shot_index,
                "shotCount": len(groups),
                "startFrame": cursor,
                "durationInFrames": shot_dur,
                "text": cleaned_text,
                "events": evts,
                "kind": kind,
                "variant": (scene_index + shot_index) % 4,
                "archetype": archetype,
                "transitionIn": transition_in,
                "cameraMove": camera_move,
                "beatAccentFrames": accent_frames,
                "visualPayload": visual_payload,
            })
            cursor = end
        shots.extend(scene_shots)

    plan = {
        "metadata": {
            "title": metadata["title"],
            "fps": fps,
            "totalFrames": metadata["totalFrames"],
            "shotCount": len(shots),
            "visualStyle": resolved_theme["resolvedStyle"],
            "visualStyleName": resolved_theme["themeName"],
            "customAccent": resolved_theme["customAccent"],
            "bpm": bpm,
            "language": metadata.get("language", "zh-CN"),
            "soundDesign": "节拍与词级动画事件同步音效",
        },
        "artDirection": direction,
        "themeTokens": resolved_theme["themeTokens"],
        "rhythm": {
            "bpm": bpm,
            "beatFrames": beat_frames,
            "downbeatFrames": downbeat_frames,
        },
        "choreography": choreography,
        "shots": shots,
    }
    enforce_aesthetic_plan(plan)
    return plan


def verify_director_plan(plan: dict[str, Any], timeline: dict[str, Any], min_shot: float = 2.8) -> list[str]:
    failures: list[str] = []
    fps = plan["metadata"]["fps"]
    cursor = 0
    durations = []
    for shot in plan["shots"]:
        if shot["startFrame"] != cursor:
            failures.append(f"镜头不连续：{shot['id']}")
        cursor = shot["startFrame"] + shot["durationInFrames"]
        duration = shot["durationInFrames"] / fps
        durations.append(duration)
        if duration < min_shot:
            failures.append(f"镜头短于 {min_shot}s：{shot['id']} ({duration:.2f}s)")
        if shot["text"] and shot["text"][-1] in PUNCTUATION:
            failures.append(f"屏幕文案行尾有标点：{shot['id']}")
        for event in shot.get("events", []):
            if not 0 <= event["frame"] < shot["durationInFrames"]:
                failures.append(f"动画音效事件越界：{shot['id']} / {event['name']}")
    if cursor != timeline["metadata"]["totalFrames"]:
        failures.append("导演镜头没有覆盖完整时间轴")
    if not plan["shots"]:
        failures.append("没有导演镜头")
    else:
        print(
            f"导演审计：{len(durations)} 镜，平均 {statistics.mean(durations):.2f}s，"
            f"最短 {min(durations):.2f}s，最长 {max(durations):.2f}s"
        )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--min-shot", type=float, default=2.8)
    args = parser.parse_args()
    timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
    plan = build_director_plan(timeline)
    failures = verify_director_plan(plan, timeline, args.min_shot)
    if failures:
        for failure in failures:
            print(f"断言失败：{failure}")
        return 1
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"导演时间轴：{args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
