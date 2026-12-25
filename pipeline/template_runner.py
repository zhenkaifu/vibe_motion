#!/usr/bin/env python3
"""VibeMotion 纯分段原创端到端编排器。

彻底移除旧版预制视觉模板装配逻辑，提供三大核心入口：
1. ``create_vibemotion_plan``：接收主题/已审查脚本、视觉基调与 BGM，构建句级时间轴并调用 Phase 1 导演生成 ``DirectorPlan``；
2. ``run_vibemotion_job``：执行全部分段原创代码生成 + 四重门禁自愈 + 同步 ``director_plan.json`` + 导出各段关键静帧 + 可选渲染成片；
3. ``regenerate_job_segment``：携带用户修改意见仅重写指定单个分段，并仅刷新该段关键静帧（不破坏其余分段）。
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any
import uuid

try:
    from .director import build_director_plan, verify_director_plan
    from .music_analysis import convert_to_render_bgm
    from .music_library import get_bgm, resolve_bgm_path
    from .scene_animator import generate_all_segments, regenerate_single_segment
    from .segment_codegen import LlmClient, MissingApiKeyError, SegmentGenerationError
    from .vibemotion_render import JobStore, export_segment_stills, render_job_video, validate_safe_id
    from .visual_themes import canonical_theme_id, resolve_visual_style
except ImportError:
    from director import build_director_plan, verify_director_plan
    from music_analysis import convert_to_render_bgm
    from music_library import get_bgm, resolve_bgm_path
    from scene_animator import generate_all_segments, regenerate_single_segment
    from segment_codegen import LlmClient, MissingApiKeyError, SegmentGenerationError
    from vibemotion_render import JobStore, export_segment_stills, render_job_video, validate_safe_id
    from visual_themes import canonical_theme_id, resolve_visual_style

ROOT = Path(__file__).resolve().parents[1]
REMOTION_PUBLIC_DIR = ROOT / "remotion" / "public"
REMOTION_OUT_DIR = ROOT / "remotion" / "out"


def _split_script_sentences(script_text: str, topic: str) -> list[str]:
    raw = (script_text or "").strip()
    if not raw:
        raw = (
            f"今天我们来深入拆解「{topic}」背后的核心逻辑。"
            f"表面上它看起来复杂难懂，但拆开底层结构后会发现非常清晰。"
            f"首先看它的起点与关键矛盾，再看核心机制如何运转。"
            f"理解这一层规律之后，我们就能在真实世界里一眼看穿同类现象。"
        )
    parts = [p.strip() for p in re.split(r"[。！？!?;\n]+", raw) if p.strip()]
    return parts if parts else [raw]


def build_timeline_from_script(
    script_text: str,
    *,
    topic: str = "",
    language: str = "zh-CN",
    fps: int = 30,
    has_bgm: bool = False,
) -> dict[str, Any]:
    """将用户/AI 确认后的脚本快速切分为连续帧时间轴（每句 3.5~6.5 秒估算，后续可对接真实 TTS 词边界）。"""
    sentences = _split_script_sentences(script_text, topic)
    subtitles: list[dict[str, Any]] = []
    cursor = 0
    is_en = not language.lower().startswith("zh")

    for text in sentences:
        units = len(text.split()) if is_en else len(text)
        sec = max(3.2, min(7.5, units / (3.2 if is_en else 4.2)))
        dur = max(fps * 3, int(round(sec * fps)))
        subtitles.append(
            {
                "startFrame": cursor,
                "endFrame": cursor + dur,
                "text": text,
                "words": [],
            }
        )
        cursor += dur

    return {
        "metadata": {
            "fps": fps,
            "width": 1920,
            "height": 1080,
            "totalFrames": max(fps * 3, cursor),
            "language": language,
            "hasAudio": False,
            "hasBgm": has_bgm,
        },
        "subtitles": subtitles,
        "scenes": [],
    }


def create_vibemotion_plan(
    topic: str,
    *,
    script_text: str = "",
    visual_style: str | None = None,
    bgm_id: str | None = None,
    language: str = "zh-CN",
    script_session_id: str | None = None,
    store: JobStore | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
) -> dict[str, Any]:
    """Phase 1：生成全局艺术总纲与互斥分段导演规划，并创建持久化任务记录。"""
    clean_topic = str(topic or "").strip()
    if not clean_topic and not str(script_text or "").strip():
        raise ValueError("请输入视频主题或完整口播文案")

    bgm_entry = get_bgm(bgm_id) if bgm_id else None
    bgm_analysis = (bgm_entry or {}).get("analysis")
    style = canonical_theme_id(visual_style) if visual_style else resolve_visual_style(title=clean_topic)

    timeline = build_timeline_from_script(
        script_text,
        topic=clean_topic,
        language=language,
        has_bgm=bool(bgm_entry),
    )

    job_id = f"vm_{uuid.uuid4().hex[:10]}"
    plan = build_director_plan(
        timeline,
        topic=clean_topic or "知识科普",
        visual_style=style,
        job_id=job_id,
        bgm_analysis=bgm_analysis,
        api_key=api_key,
        llm_client=llm_client,
    )

    now = int(time.time())
    job: dict[str, Any] = {
        "jobId": job_id,
        "topic": clean_topic,
        "scriptText": script_text,
        "scriptSessionId": script_session_id,
        "visualStyle": style,
        "bgmId": bgm_id,
        "language": language,
        "status": "planned",
        "createdAt": now,
        "updatedAt": now,
        "plan": plan,
        "segmentStates": {
            seg["id"]: {"status": "queued", "title": seg.get("title", ""), "attempt": 0}
            for seg in plan["segments"]
        },
        "stills": [],
        "outputVideo": None,
        "error": None,
    }
    active_store = store or JobStore()
    return active_store.save(job)


def run_vibemotion_job(
    job_id: str,
    *,
    plan_override: dict[str, Any] | None = None,
    render_video: bool = True,
    export_stills: bool = True,
    store: JobStore | None = None,
    generated_dir: Path | None = None,
    remotion_dir: Path | None = None,
    public_dir: Path | None = None,
    out_dir: Path | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
    run_tsc: bool = True,
    run_cmd: Any = None,
) -> dict[str, Any]:
    """Phase 2~4：逐段生成原生 TSX、四重门禁自愈、同步 director_plan.json、导出静帧并可选渲染成片。"""
    active_store = store or JobStore()
    job = active_store.get(validate_safe_id(job_id, "job_id"))
    if job is None:
        raise KeyError(f"找不到任务：{job_id}")

    plan = plan_override if plan_override is not None else job["plan"]
    errs = verify_director_plan(plan)
    if errs:
        raise ValueError("分段导演规划校验未通过：" + "；".join(errs))
    job["plan"] = plan
    job["status"] = "generating"
    job["error"] = None
    active_store.save(job)

    def _on_status(seg_id: str, st: str, detail: dict[str, Any]) -> None:
        job.setdefault("segmentStates", {})[seg_id] = {
            **job.get("segmentStates", {}).get(seg_id, {}),
            "status": st,
            **detail,
        }
        active_store.save(job)

    try:
        gen_result = generate_all_segments(
            plan,
            generated_dir=generated_dir,
            remotion_dir=remotion_dir,
            api_key=api_key,
            llm_client=llm_client,
            run_tsc=run_tsc,
            on_segment_status=_on_status,
        )
        job["ledger"] = gen_result["ledger"]

        # 同步写入 remotion/public/director_plan.json，并在启用 BGM 时准备 bgm.wav 避免 Remotion 404
        pub = (public_dir or REMOTION_PUBLIC_DIR).resolve()
        pub.mkdir(parents=True, exist_ok=True)
        meta = plan.setdefault("metadata", {})
        if meta.get("hasBgm") and job.get("bgmId"):
            bgm_entry = get_bgm(str(job["bgmId"]))
            bgm_src = resolve_bgm_path(bgm_entry) if bgm_entry else None
            if bgm_src is not None:
                convert_to_render_bgm(bgm_src, pub / "bgm.wav", 48000)
                meta["bgmFile"] = "bgm.wav"
            else:
                meta["hasBgm"] = False
        (pub / "director_plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        if export_stills:
            job["status"] = "exporting_stills"
            active_store.save(job)
            job["stills"] = export_segment_stills(
                job_id,
                plan,
                store=active_store,
                remotion_dir=remotion_dir,
                run_cmd=run_cmd,
            )

        if render_video:
            job["status"] = "rendering"
            active_store.save(job)
            out_root = (out_dir or REMOTION_OUT_DIR).resolve()
            out_mp4 = out_root / f"{job_id}.mp4"
            render_info = render_job_video(
                job_id,
                plan,
                out_mp4,
                remotion_dir=remotion_dir,
                run_cmd=run_cmd,
            )
            job["outputVideo"] = {
                **render_info,
                "url": f"/api/vibemotion/jobs/{job_id}/video",
            }

        job["status"] = "completed"
        return active_store.save(job)
    except (MissingApiKeyError, SegmentGenerationError, Exception) as exc:
        job["status"] = "failed"
        job["error"] = str(exc)
        if isinstance(exc, SegmentGenerationError):
            job["failedSegmentId"] = exc.segment_id
        active_store.save(job)
        raise


def regenerate_job_segment(
    job_id: str,
    segment_id: str,
    *,
    user_notes: str = "",
    export_stills: bool = True,
    store: JobStore | None = None,
    generated_dir: Path | None = None,
    remotion_dir: Path | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
    run_tsc: bool = True,
    run_cmd: Any = None,
) -> dict[str, Any]:
    """仅重写单个指定分段并仅刷新该段静帧，不影响其他已通过分段。"""
    active_store = store or JobStore()
    jid = validate_safe_id(job_id, "job_id")
    sid = validate_safe_id(segment_id, "segment_id")
    job = active_store.get(jid)
    if job is None:
        raise KeyError(f"找不到任务：{jid}")

    plan = job["plan"]

    def _on_status(cur_sid: str, st: str, detail: dict[str, Any]) -> None:
        job.setdefault("segmentStates", {})[cur_sid] = {
            **job.get("segmentStates", {}).get(cur_sid, {}),
            "status": st,
            **detail,
        }
        active_store.save(job)

    regen_res = regenerate_single_segment(
        plan,
        sid,
        user_notes=user_notes,
        generated_dir=generated_dir,
        remotion_dir=remotion_dir,
        api_key=api_key,
        llm_client=llm_client,
        run_tsc=run_tsc,
        on_segment_status=_on_status,
    )

    refreshed_still: dict[str, Any] | None = None
    if export_stills:
        refreshed = export_segment_stills(
            jid,
            plan,
            segment_ids=[sid],
            store=active_store,
            remotion_dir=remotion_dir,
            run_cmd=run_cmd,
        )
        if refreshed:
            refreshed_still = refreshed[0]
            existing = [s for s in (job.get("stills") or []) if s.get("segmentId") != sid]
            existing.append(refreshed_still)
            existing.sort(key=lambda s: s.get("frame", 0))
            job["stills"] = existing

    job["error"] = None
    active_store.save(job)
    return {
        "job": job,
        "regenerated": regen_res,
        "still": refreshed_still,
    }
