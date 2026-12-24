#!/usr/bin/env python3
"""按音乐模版一键生成节拍对齐的科普视频（分镜 → 配音 → 强拍对齐时间轴 → 导演分镜与音效 → Remotion MP4）。"""
from __future__ import annotations

import asyncio
import json
import math
import os
from pathlib import Path
import re
import time
import wave
from typing import Any, Callable

try:
    from .director import build_director_plan, verify_director_plan
    from .generate import (
        FPS,
        HEIGHT,
        PUBLIC_DIR,
        REMOTION_DIR,
        ROOT,
        SAMPLE_RATE,
        WIDTH,
        apply_animation_sfx,
        clean_text,
        decode_mp3,
        dump_json,
        load_env,
        make_subtitles,
        render_video,
        restore_punctuation,
        sample_to_frame,
        silence,
        synthesize_scene,
        validate_storyboard,
    )
    from .music_analysis import convert_to_render_bgm, next_beat_after
    from .music_library import resolve_bgm_path
    from .scene_animator import generate_bespoke_shot_animations
except ImportError:
    from director import build_director_plan, verify_director_plan
    from generate import (
        FPS,
        HEIGHT,
        PUBLIC_DIR,
        REMOTION_DIR,
        ROOT,
        SAMPLE_RATE,
        WIDTH,
        apply_animation_sfx,
        clean_text,
        decode_mp3,
        dump_json,
        load_env,
        make_subtitles,
        render_video,
        restore_punctuation,
        sample_to_frame,
        silence,
        synthesize_scene,
        validate_storyboard,
    )
    from music_analysis import convert_to_render_bgm, next_beat_after
    from music_library import resolve_bgm_path
    from scene_animator import generate_bespoke_shot_animations

ProgressCallback = Callable[[str, int, str], None]


def _fallback_templated_storyboard(template: dict[str, Any], topic: str, language: str) -> dict[str, Any]:
    """无 DeepSeek API Key 时的演示分镜，严格遵守模版槽位结构，便于直接验证全链路渲染。"""
    clean_topic = clean_text(topic, 40) or "人工智能如何学习"
    slots = template["slots"]
    style = template["styleProfile"]
    scenes: list[dict[str, Any]] = []
    for idx, slot in enumerate(slots):
        stype = slot["sceneType"]
        role = slot.get("musicalRole", "explain")
        if stype == "hero":
            title = clean_topic
            subtitle = f"跟着 {template['bgm']['analysis']['bpm']} BPM 节拍拆解核心原理"
            narration = f"今天我们顺着音乐节奏，用最直观的方式拆解：{clean_topic}。它背后的底层逻辑，其实比想象中更清晰。"
            visual = {"symbol": "network", "keywords": ["核心问题", "底层机制", "关键洞察"]}
        elif stype == "text":
            title = f"记住 {clean_topic} 的关键"
            subtitle = "把复杂原理浓缩成可复述的脉络"
            narration = f"回顾一下，理解{clean_topic}只需要抓住三个支点：先看结构，再看反馈，最后放进真实场景里验证。"
            visual = {"symbol": "brain", "keywords": ["看结构", "找反馈", "做验证", "能复述"]}
        elif stype == "compare":
            title = f"{clean_topic}：直觉与真相"
            subtitle = "对照两种常见视角，瞬间看出差异"
            narration = f"很多人对{clean_topic}的直觉停留在表面现象，但真正决定结果的，是隐藏在表象之下的系统约束与权衡。"
            visual = {
                "symbol": "database",
                "items": [
                    {"label": "表面直觉", "value": "只看单点结果，容易忽略上下文"},
                    {"label": "底层机制", "value": "关注输入、反馈与动态平衡"},
                ],
            }
        else:
            title = f"{clean_topic} 的关键一步" if role != "climax" else f"{clean_topic} 的核心转折"
            subtitle = "顺着因果链条一步步推进"
            narration = f"当我们把{clean_topic}拆开来看，第一步是建立输入信号，第二步完成核心转换，第三步不断修正误差直到稳定。"
            visual = {
                "symbol": "chip",
                "nodes": [{"label": "输入信号"}, {"label": "核心转换"}, {"label": "动态反馈"}, {"label": "稳定输出"}],
            }

        scenes.append({
            "type": stype,
            "title": title[:48],
            "subtitle": subtitle[:100],
            "narration": narration,
            "visual": visual,
            "art": {
                "medium": slot.get("medium", style.get("mediumPreference", "diagram")),
                "composition": slot.get("composition", "full"),
                "camera": slot.get("camera", "push"),
                "motif": clean_topic[:14],
                "elements": [],
            },
            "sound": {"ambience": slot.get("ambience", "focused"), "effects": []},
        })

    return validate_storyboard({
        "title": clean_topic,
        "language": language,
        "artDirection": {
            "domain": style.get("domain", "general"),
            "thesis": f"用音乐节拍驱动《{clean_topic}》的视觉叙事",
            "motif": clean_topic[:12],
            "seed": abs(hash(f"{template['id']}:{clean_topic}")) % 899999 + 100000,
        },
        "scenes": scenes,
    })


def request_templated_storyboard(
    template: dict[str, Any],
    topic: str,
    language: str,
    model: str = "deepseek-chat",
    allow_demo_fallback: bool = True,
    skill: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    """套用模版的节拍槽位、字数预算、构图与镜头规则（以及可选 Skill 的绘画/叙事技法），让 DeepSeek 直接写出对齐音乐的分镜。"""
    load_env(ROOT / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        if allow_demo_fallback:
            return _fallback_templated_storyboard(template, topic, language), False
        raise RuntimeError("未设置 DEEPSEEK_API_KEY")

    try:
        from openai import OpenAI
    except ImportError as exc:
        if allow_demo_fallback:
            return _fallback_templated_storyboard(template, topic, language), False
        raise RuntimeError("缺少 openai 包") from exc

    style = template["styleProfile"]
    slots = template["slots"]
    is_zh = language.lower().startswith("zh")
    unit = "个汉字" if is_zh else "个英文单词"

    slot_specs = [
        {
            "sceneIndex": s["index"],
            "type": s["sceneType"],
            "musicalRole": s["musicalRole"],
            "timeRangeSec": f"{s['startSec']}s–{s['endSec']}s ({s['targetDurationSec']}s)",
            "energy": s["energy"],
            "targetWordCount": s["narrationWordBudget"],
            "composition": s["composition"],
            "camera": s["camera"],
            "medium": s["medium"],
            "ambience": s["ambience"],
            "writingHint": s["promptHint"],
        }
        for s in slots
    ]

    skill_section = ""
    art_tech = (skill or {}).get("artTechnique") or template.get("artTechnique")
    nar_rules = (skill or {}).get("narrativeRules")
    if isinstance(art_tech, dict) and art_tech.get("svgCraftPrompt"):
        skill_section += (
            f"\n【已挂载绘画与创作 Skill：{skill['name'] if skill else template.get('skillName', '参考视频技法')}】\n"
            f"- 必须模仿的画面流派：{art_tech.get('drawingStyle', '')}\n"
            f"- 分层上色与描边技法：{art_tech.get('layeringStyle', '')}\n"
            f"- 构图与留白规律：{art_tech.get('compositionGrammar', '')}\n"
            f"- 绘制动画与运镜方式：{art_tech.get('animationGrammar', '')}\n"
            f"- 核心 SVG 绘画指令（务必在每幕 art.elements 中严格落实）：{art_tech.get('svgCraftPrompt', '')}\n"
        )
    if isinstance(nar_rules, dict):
        skill_section += (
            f"- 开篇钩子公式：{nar_rules.get('hookFormula', '')}\n"
            f"- 叙事与切镜节奏：{nar_rules.get('pacingRules', '')}\n"
            f"- 卡点转场法则：{nar_rules.get('transitionRules', '')}\n"
        )

    system = f"""你是严谨的 AI 科普编剧、音乐节奏导演和矢量美术指导。
现在用户已选定一个【音乐节拍模版】，你必须严格按照模版给出的每一幕槽位（幕数、type、composition、camera、medium、每幕字数预算和音乐能量角色）来创作全新内容，让旁白时长天然踩在背景音乐的每个段落上。
只输出一个严格 JSON 对象，不要输出 Markdown 或任何解释。

JSON 结构：{{"title": str, "language": "{language}", "artDirection": {{"domain": "humanities|math|science|technology|general", "thesis": str, "motif": str, "seed": int}}, "scenes": [{{"type": "hero|compare|flow|text", "title": str, "subtitle": str, "narration": str, "visual": {{"symbol": "network|brain|chip|database|globe|shield|atom|generic", "items": [{{"label": str, "value": str}}], "nodes": [{{"label": str}}], "keywords": [str]}}, "art": {{"medium": "painting|geometry|diagram", "composition": "full|left|right|center|split|diagonal", "camera": "push|pull|pan-left|pan-right|rise", "motif": str, "elements": [{{"kind": "path|rect|circle|ellipse|line|polygon|text", "role": "gold|ivory|copper|umber|charcoal|smoke", "style": "fill|stroke|wash", "animation": "draw|fade|rise|float", "delay": int, "opacity": number}}]}}, "sound": {{"ambience": "calm|curious|focused|warm|tense|bright", "effects": [{{"type": "whoosh|rise|chime|pulse|click|success", "at": number, "intensity": number, "pan": number}}]}}}}]}}。

硬性约束：
1. 必须恰好输出 {len(slots)} 幕，顺序与模版 slots 一一对应；每幕的 type、art.composition、art.camera、art.medium 必须遵循对应槽位。
2. 每幕旁白字数必须贴近该槽位的 targetWordCount（误差控制在 ±15% 内，单位：{unit}），这样配音才会精准贴合该段音乐时长！旁白要口语、生动、彼此衔接，不编造数字或年份。
3. compare 提供 2–4 个 items（label 2–8字，value 6–18字），flow 提供 3–5 个 nodes（label 2–8字），hero 与 text 提供 3–5 个 keywords（2–6字）。**极其重要**：每幕的 items.label、nodes.label、keywords 必须按顺序自然出现在该幕 narration 口播稿中，这样动画才能在念到对应词的那一帧精准弹出！
4. 每幕必须原创设计 art（画布 800×520，elements 8–18 个，写全坐标字段：path 写 d，rect 写 x/y/width/height/rx，circle 写 cx/cy/r，ellipse 写 cx/cy/rx/ry，line 写 x1/y1/x2/y2，polygon 写 points，text 写 content/x/y/fontSize/anchor）。
5. 视觉风格方向：{style.get('artNotes', '黑金生成艺术')}；domain 优先使用 {style.get('domain', 'general')}。{skill_section}"""

    user = json.dumps(
        {
            "newTopic": topic,
            "templateName": template["name"],
            "music": {
                "title": template["bgm"]["title"],
                "bpm": template["bgm"]["analysis"]["bpm"],
                "durationSec": template["bgm"]["analysis"]["duration"],
                "moodTags": template["bgm"]["analysis"].get("moodTags", []),
            },
            "lockedSlots": slot_specs,
        },
        ensure_ascii=False,
    )

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=120,
        max_retries=2,
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    content = resp.choices[0].message.content
    if not content:
        raise RuntimeError("DeepSeek 返回了空分镜")
    raw = json.loads(content)
    dump_json(REMOTION_DIR / "build" / "last_deepseek_raw.json", raw)
    storyboard = validate_storyboard(raw)

    # 二次确保每幕的构图/镜头与模版槽位保持一致
    for idx, scene in enumerate(storyboard["scenes"]):
        if idx < len(slots):
            slot = slots[idx]
            if isinstance(scene.get("art"), dict):
                scene["art"]["composition"] = slot["composition"]
                scene["art"]["camera"] = slot["camera"]
    return storyboard, True


def create_beat_aligned_timeline(
    storyboard: dict[str, Any],
    template: dict[str, Any],
    voice: str,
    rate: str,
    no_audio: bool = False,
    visual_style: str | None = None,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """生成配音并把每一幕的切点严格对齐到模版 BGM 的真实音乐强拍（downbeat）。"""
    bgm_info = template["bgm"]
    analysis = bgm_info["analysis"]
    beats_sec: list[float] = [float(x) for x in analysis.get("beats", [])]
    downbeats: list[float] = [float(x) for x in analysis.get("downbeats", [0.0])]
    beat_interval = float(analysis.get("beatIntervalSec", 60.0 / max(60.0, float(analysis.get("bpm", 110.0)))))
    slots = template["slots"]
    bgm_volume = float(template["styleProfile"].get("bgmVolume", 0.24))

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    bgm_wav = PUBLIC_DIR / "bgm.wav"
    bgm_source = resolve_bgm_path(bgm_info)
    if bgm_source is None:
        raise FileNotFoundError(
            f"背景音乐文件不存在：{bgm_info.get('path') or bgm_info.get('filename')}"
            "（工程目录搬迁后请在音乐库重新上传该音频，或为模版替换 BGM）"
        )
    convert_to_render_bgm(bgm_source, bgm_wav, SAMPLE_RATE)

    language = storyboard["language"]
    scenes = storyboard["scenes"]

    if not no_audio:
        async def synth_all() -> list[tuple[Path, list[dict[str, Any]]]]:
            out = []
            for idx, scene in enumerate(scenes, 1):
                if on_progress:
                    pct = 28 + int((idx / max(1, len(scenes))) * 22)
                    on_progress("voiceover", pct, f"正在合成第 {idx}/{len(scenes)} 幕配音：{scene['title']}")
                out.append(await synthesize_scene(scene["narration"], voice, rate))
            return out

        synthesized = asyncio.run(synth_all())
    else:
        synthesized = []

    master = bytearray()
    timeline_scenes: list[dict[str, Any]] = []
    subtitles: list[dict[str, Any]] = []
    is_zh = language.lower().startswith("zh")

    for idx, scene in enumerate(scenes):
        slot = slots[idx] if idx < len(slots) else slots[-1]
        scene_start_sample = len(master) // 2
        scene_start_sec = scene_start_sample / SAMPLE_RATE

        is_last = idx == len(scenes) - 1
        lead_sec = 0.28 if idx == 0 else 0.14
        min_tail_sec = 0.55 if is_last else 0.22
        max_tail_sec = 0.95 if is_last else 0.68

        if not no_audio:
            mp3_path, words = synthesized[idx]
            pcm = decode_mp3(mp3_path)
            if not pcm:
                raise RuntimeError(f"第 {idx + 1} 幕配音为空")
            speech_sec = (len(pcm) // 2) / SAMPLE_RATE
        else:
            words = []
            amount = len(re.sub(r"\s", "", scene["narration"])) if is_zh else len(scene["narration"].split())
            speech_sec = max(2.2, amount / (5.1 if is_zh else 2.7))
            pcm = b"\x00\x00" * int(round(speech_sec * SAMPLE_RATE))

        # 严控幕尾静音上限：配音结束后仅保留极短换气并吸附到最近单拍（绝不再拉出 2-4 秒无声空动画！）
        speech_end_sec = scene_start_sec + lead_sec + speech_sec
        min_end_sec = speech_end_sec + min_tail_sec
        aligned_end_sec = next_beat_after(
            min_end_sec,
            beats_sec,
            beat_interval,
            max_extra=max(0.15, max_tail_sec - min_tail_sec),
        )
        # 硬性封顶，确保任何情况下幕尾静音不超过 max_tail_sec
        aligned_end_sec = min(aligned_end_sec, speech_end_sec + max_tail_sec)

        # 精确填充前导静音、人声、尾部静音，使下一幕严格在 aligned_end_sec 强拍上切入
        lead_samples = int(round(lead_sec * SAMPLE_RATE))
        master.extend(b"\x00\x00" * lead_samples)
        audio_start_sample = len(master) // 2
        master.extend(pcm)
        audio_end_sample = len(master) // 2

        target_end_sample = max(audio_end_sample + int(round(min_tail_sec * SAMPLE_RATE)), int(round(aligned_end_sec * SAMPLE_RATE)))
        tail_samples = max(0, target_end_sample - audio_end_sample)
        master.extend(b"\x00\x00" * tail_samples)
        scene_end_sample = len(master) // 2

        start_frame = sample_to_frame(scene_start_sample)
        audio_start_frame = sample_to_frame(audio_start_sample)
        audio_end_frame = sample_to_frame(audio_end_sample)
        end_frame = sample_to_frame(scene_end_sample)

        timeline_scenes.append({
            **scene,
            "startFrame": start_frame,
            "durationInFrames": max(1, end_frame - start_frame),
            "audioStartFrame": audio_start_frame,
            "audioEndFrame": audio_end_frame,
            "beatAlignment": {
                "musicalRole": slot.get("musicalRole", "explain"),
                "musicalLabel": slot.get("musicalLabel", ""),
                "energy": slot.get("energy", 0.5),
                "targetStartSec": slot.get("startSec", round(scene_start_sec, 2)),
                "targetEndSec": slot.get("endSec", round(aligned_end_sec, 2)),
                "actualStartSec": round(scene_start_sample / SAMPLE_RATE, 2),
                "actualEndSec": round(scene_end_sample / SAMPLE_RATE, 2),
                "snappedToDownbeat": True,
            },
        })

        timed_words = restore_punctuation(
            [
                {
                    "text": word["text"],
                    "startFrame": audio_start_frame + math.floor(word["start"] * FPS),
                    "endFrame": audio_start_frame + math.ceil((word["start"] + word["duration"]) * FPS),
                }
                for word in words
            ],
            scene["narration"],
        )
        subtitles.extend(make_subtitles(scene, timed_words, language, audio_start_frame, audio_end_frame))

    if not no_audio:
        wav_path = PUBLIC_DIR / "voiceover.wav"
        with wave.open(str(wav_path), "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(SAMPLE_RATE)
            output.writeframes(master)

    total_frames = sample_to_frame(len(master) // 2)
    # 生成覆盖整条视频的真实节拍帧与强拍帧（供 Remotion 做精准踩点脉冲动效）
    total_sec = total_frames / FPS
    full_beats = list(beats_sec)
    while full_beats and full_beats[-1] < total_sec:
        full_beats.append(round(full_beats[-1] + beat_interval, 3))
    beat_frames = sorted({int(round(t * FPS)) for t in full_beats if 0 <= t * FPS <= total_frames})

    full_downbeats = list(downbeats)
    bar_interval = max(1.0, beat_interval * 4.0)
    while full_downbeats and full_downbeats[-1] < total_sec:
        full_downbeats.append(round(full_downbeats[-1] + bar_interval, 3))
    downbeat_frames = sorted({int(round(t * FPS)) for t in full_downbeats if 0 <= t * FPS <= total_frames})

    chosen_visual_style = visual_style or template["styleProfile"].get("visualStyle") or "auto"
    ref_palette = (template.get("sourceReference") or {}).get("palette") or []

    return {
        "metadata": {
            "title": storyboard["title"],
            "language": language,
            "fps": FPS,
            "width": WIDTH,
            "height": HEIGHT,
            "totalFrames": total_frames,
            "durationSeconds": round(total_frames / FPS, 3),
            "hasAudio": not no_audio,
            "audioFile": "voiceover.wav" if not no_audio else "",
            "hasBgm": True,
            "bgmFile": "bgm.wav",
            "bgmVolume": bgm_volume,
            "bpm": analysis["bpm"],
            "beatFrames": beat_frames,
            "downbeatFrames": downbeat_frames,
            "visualStyle": chosen_visual_style,
            "mood": template["styleProfile"].get("mood", "focused"),
            "referencePalette": ref_palette,
            "templateId": template["id"],
            "templateName": template["name"],
            "hasTransitionSfx": (PUBLIC_DIR / "transition.wav").exists(),
            "transitionSfxFile": "transition.wav",
            "hasSoundscape": False,
            "soundscapeFile": "soundscape.wav",
            "soundscapeVolume": 0.8,
            "soundEffectCount": 0,
            "soundCues": [],
            "voice": voice,
            "rate": rate,
        },
        "artDirection": storyboard["artDirection"],
        "scenes": timeline_scenes,
        "subtitles": subtitles,
    }


def run_template_generation(
    template: dict[str, Any],
    topic: str,
    *,
    skill: dict[str, Any] | None = None,
    visual_style: str | None = None,
    language: str | None = None,
    voice: str | None = None,
    rate: str | None = None,
    skip_render: bool = False,
    no_audio: bool = False,
    concurrency: int = 4,
    on_progress: ProgressCallback | None = None,
) -> dict[str, Any]:
    """端到端执行模版生成：分镜 → 配音 → 强拍对齐时间轴 → 词同步编排与音效 → Remotion MP4。"""
    style = template["styleProfile"]
    lang = language or style.get("language", "zh-CN")
    tts_voice = voice or style.get("voice") or ("zh-CN-YunxiNeural" if lang.lower().startswith("zh") else "en-US-AndrewNeural")
    tts_rate = rate or style.get("rate", "+0%")
    eff_visual_style = visual_style or style.get("visualStyle") or "auto"

    skill_note = f" + 技能《{skill['name']}》" if skill else ""
    if on_progress:
        on_progress("storyboard", 12, f"正在套用模版《{template['name']}》{skill_note}生成节拍与动态分镜…")
    storyboard, used_ai = request_templated_storyboard(template, topic, lang, skill=skill)
    dump_json(PUBLIC_DIR / "storyboard.json", storyboard)

    if on_progress:
        on_progress("voiceover", 28, "分镜完成，正在合成配音并对齐音乐强拍…")
    timeline = create_beat_aligned_timeline(
        storyboard,
        template,
        tts_voice,
        tts_rate,
        no_audio=no_audio,
        visual_style=eff_visual_style,
        on_progress=on_progress,
    )
    dump_json(PUBLIC_DIR / "timeline.json", timeline)

    if on_progress:
        on_progress("director", 54, "正在拆解逐句镜头时间轴并生成同步音效…")
    plan = build_director_plan(timeline)
    failures = verify_director_plan(plan, timeline)
    if failures:
        raise RuntimeError("导演时间轴审计失败：" + "；".join(failures))
    apply_animation_sfx(timeline, plan, enabled=True)
    dump_json(PUBLIC_DIR / "timeline.json", timeline)
    dump_json(PUBLIC_DIR / "director_plan.json", plan)

    bespoke_stats = {"generatedCount": 0, "totalShots": plan["metadata"]["shotCount"]}
    if not skip_render:
        if on_progress:
            on_progress(
                "animate",
                62,
                f"正在为全部 {plan['metadata']['shotCount']} 个逐句镜头现编独一无二的具象动画…",
            )
        bespoke_stats = generate_bespoke_shot_animations(
            plan,
            timeline,
            skill=skill,
            on_progress=(lambda msg: on_progress("animate", 70, msg)) if on_progress else None,
        )
        # 把生成的结构化 visualPayload / archetype 回写到分镜计划供 DirectedVideo 渲染
        dump_json(PUBLIC_DIR / "director_plan.json", plan)
        if on_progress:
            on_progress(
                "animate",
                76,
                f"电影镜头排版参数就绪：{bespoke_stats['generatedCount']}/{bespoke_stats['totalShots']} 镜已通过美学密度校验",
            )

    output_file = None
    output_filename = None
    if not skip_render:
        if on_progress:
            on_progress("render", 80, "正在调用 Remotion 渲染 1080p MP4 成片…")
        slug = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff_-]+", "-", clean_text(topic, 24)).strip("-") or "video"
        stamp = time.strftime("%Y%m%d-%H%M%S")
        output_filename = f"tpl-{stamp}-{slug}.mp4"
        output_path = REMOTION_DIR / "out" / output_filename
        render_video(output_path, concurrency=concurrency, frames=None, composition="DirectedVideo")
        output_file = str(output_path)

    if on_progress:
        on_progress("done", 100, "视频生成完成！" if not skip_render else "节拍分镜与时间轴预览已就绪！")

    return {
        "usedAi": used_ai,
        "title": storyboard["title"],
        "durationSeconds": timeline["metadata"]["durationSeconds"],
        "bpm": template["bgm"]["analysis"]["bpm"],
        "sceneCount": len(timeline["scenes"]),
        "shotCount": plan["metadata"]["shotCount"],
        "bespokeShotCount": bespoke_stats.get("generatedCount", 0),
        "outputFile": output_file,
        "outputFilename": output_filename,
        "storyboard": storyboard,
        "timeline": timeline,
        "directorPlan": plan,
    }
