#!/usr/bin/env python3
"""提示词 → DeepSeek 分镜 JSON → Edge-TTS → 帧时间轴 → Remotion MP4。"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import wave
from typing import Any

#: 本文件既可作为脚本运行（``python pipeline/generate.py``），也可被测试按文件路径用
#: ``importlib`` 直接加载（此时没有父包，脚本目录也不在 ``sys.path`` 上）。
#: 这里显式把脚本所在目录挂进 ``sys.path``，让两种加载方式都能解析同目录兄弟模块。
_PIPELINE_DIR = str(Path(__file__).resolve().parent)
if _PIPELINE_DIR not in sys.path:
    sys.path.append(_PIPELINE_DIR)

try:
    from .art_direction import ensure_storyboard_art
except ImportError:
    from art_direction import ensure_storyboard_art


ROOT = Path(__file__).resolve().parents[1]
REMOTION_DIR = ROOT / "remotion"
PUBLIC_DIR = REMOTION_DIR / "public"
CACHE_DIR = REMOTION_DIR / "build" / "audio-cache"
FPS = 30
WIDTH = 1920
HEIGHT = 1080
SAMPLE_RATE = 48000
SCENE_TYPES = {"hero", "compare", "flow", "text"}
SYMBOLS = {"network", "brain", "chip", "database", "globe", "shield", "atom", "generic"}
AMBIENCES = {"calm", "curious", "focused", "warm", "tense", "bright"}
SOUND_EFFECTS = {"whoosh", "rise", "chime", "pulse", "click", "success"}


def default_sound(scene_type: str) -> dict[str, Any]:
    """旧分镜没有声音字段时，提供克制的默认声音设计。"""
    presets = {
        "hero": ("curious", [{"type": "rise", "at": 0.04, "intensity": 0.75, "pan": 0.0}]),
        "compare": ("focused", [
            {"type": "whoosh", "at": 0.03, "intensity": 0.62, "pan": 0.0},
            {"type": "chime", "at": 0.52, "intensity": 0.58, "pan": 0.15},
        ]),
        "flow": ("curious", [
            {"type": "whoosh", "at": 0.03, "intensity": 0.58, "pan": 0.0},
            {"type": "click", "at": 0.34, "intensity": 0.65, "pan": -0.2},
            {"type": "chime", "at": 0.70, "intensity": 0.55, "pan": 0.2},
        ]),
        "text": ("warm", [{"type": "success", "at": 0.05, "intensity": 0.68, "pan": 0.0}]),
    }
    ambience, effects = presets[scene_type]
    return {"ambience": ambience, "effects": effects}


def validate_sound(value: Any, scene_type: str) -> dict[str, Any]:
    fallback = default_sound(scene_type)
    if not isinstance(value, dict):
        return fallback
    ambience = str(value.get("ambience", fallback["ambience"]))
    if ambience not in AMBIENCES:
        ambience = fallback["ambience"]
    raw_effects = value.get("effects")
    if not isinstance(raw_effects, list):
        return {"ambience": ambience, "effects": fallback["effects"]}
    effects = []
    for cue in raw_effects[:3]:
        if not isinstance(cue, dict) or str(cue.get("type")) not in SOUND_EFFECTS:
            continue
        try:
            at = min(0.96, max(0.0, float(cue.get("at", 0.05))))
            intensity = min(1.0, max(0.2, float(cue.get("intensity", 0.7))))
            pan = min(0.8, max(-0.8, float(cue.get("pan", 0.0))))
        except (TypeError, ValueError):
            continue
        effects.append({"type": str(cue["type"]), "at": round(at, 3),
                        "intensity": round(intensity, 3), "pan": round(pan, 3)})
    return {"ambience": ambience, "effects": effects}


def load_env(path: Path) -> None:
    """读取项目根目录 .env；已存在的终端环境变量优先。"""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def dump_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def clean_text(value: Any, max_len: int = 500) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:max_len]


def validate_storyboard(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict) or not isinstance(raw.get("scenes"), list):
        raise ValueError("分镜 JSON 缺少 scenes 数组")
    scenes_raw = raw["scenes"]
    if not 1 <= len(scenes_raw) <= 12:
        raise ValueError("scenes 数量必须在 1–12 之间")
    title = clean_text(raw.get("title"), 60) or "AI 科普"
    language = clean_text(raw.get("language"), 20) or "zh-CN"
    type_aliases = {
        "HeroTitleScene": "hero", "CompareGridScene": "compare",
        "FlowPulseScene": "flow", "TextMorphScene": "text",
        "title": "hero", "grid": "compare", "process": "flow", "summary": "text",
    }
    scenes = []
    for index, item in enumerate(scenes_raw):
        if not isinstance(item, dict):
            raise ValueError(f"第 {index + 1} 幕不是 JSON 对象")
        scene_type = type_aliases.get(str(item.get("type", "")), str(item.get("type", "")))
        if scene_type not in SCENE_TYPES:
            raise ValueError(f"第 {index + 1} 幕 type={scene_type!r} 不受支持")
        narration = clean_text(item.get("narration"), 800)
        if len(narration) < 4:
            raise ValueError(f"第 {index + 1} 幕 narration 过短")
        visual = item.get("visual") if isinstance(item.get("visual"), dict) else {}
        symbol = str(visual.get("symbol", "generic"))
        if symbol not in SYMBOLS:
            symbol = "generic"
        items = []
        for entry in (visual.get("items") or [])[:6]:
            if isinstance(entry, dict):
                label = clean_text(entry.get("label"), 40)
                if label:
                    items.append({"label": label, "value": clean_text(entry.get("value"), 100)})
        nodes = []
        for entry in (visual.get("nodes") or [])[:7]:
            label = clean_text(entry.get("label") if isinstance(entry, dict) else entry, 36)
            if label:
                nodes.append({"label": label})
        keywords = [clean_text(x, 30) for x in (visual.get("keywords") or [])[:9]]
        scenes.append({
            "id": f"scene-{index + 1:02d}",
            "type": scene_type,
            "title": clean_text(item.get("title"), 48) or title,
            "subtitle": clean_text(item.get("subtitle"), 100),
            "narration": narration,
            "visual": {
                "symbol": symbol,
                "items": items,
                "nodes": nodes,
                "keywords": [x for x in keywords if x],
            },
            "art": item.get("art"),
            "sound": validate_sound(item.get("sound"), scene_type),
        })
    return ensure_storyboard_art({"title": title, "language": language, "scenes": scenes, "artDirection": raw.get("artDirection")})


def demo_storyboard() -> dict[str, Any]:
    return validate_storyboard({
        "title": "AI 为什么会学习",
        "language": "zh-CN",
        "scenes": [
            {
                "type": "hero", "title": "AI 为什么会学习？",
                "subtitle": "从数据到参数的反馈循环",
                "narration": "人工智能的学习，并不是突然理解世界，而是在一次次预测和修正中，逐渐调整内部参数。",
                "visual": {"symbol": "network", "keywords": ["数据", "预测", "误差", "更新"]},
            },
            {
                "type": "flow", "title": "学习是一个反馈循环",
                "subtitle": "每一次训练，都在缩小预测与答案的差距",
                "narration": "模型先根据输入生成预测，再用损失函数衡量误差，最后沿着让误差减小的方向更新参数。",
                "visual": {"symbol": "chip", "nodes": [{"label": x} for x in ["输入数据", "生成预测", "计算误差", "更新参数"]]},
            },
            {
                "type": "compare", "title": "训练数据与新数据",
                "subtitle": "会做题，不等于会举一反三",
                "narration": "训练数据负责帮助模型调整参数，而新数据用来检验它能否举一反三，这就是泛化能力。",
                "visual": {"symbol": "database", "items": [
                    {"label": "训练数据", "value": "用于调整参数"},
                    {"label": "新数据", "value": "检验泛化能力"},
                ]},
            },
            {
                "type": "text", "title": "把学习看成一个循环",
                "subtitle": "预测、比较、修正，然后重复",
                "narration": "所以，AI 学习的核心可以概括为四个动作：预测、比较、修正、重复。真正的智能，来自这个循环的不断积累。",
                "visual": {"symbol": "brain", "keywords": ["预测", "比较", "修正", "重复"]},
            },
        ],
    })


def request_storyboard(prompt: str, args: argparse.Namespace) -> dict[str, Any]:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DEEPSEEK_API_KEY；也可使用 --demo 或 --storyboard 跳过模型调用")
    try:
        from openai import OpenAI
    except ImportError as exc:
        raise RuntimeError("缺少 openai 包，请先安装 requirements.txt") from exc

    is_chinese = args.language.lower().startswith("zh")
    total_budget = round(args.duration * (4.4 if is_chinese else 2.5))
    per_scene_budget = max(10, round(total_budget / args.scenes))
    budget_unit = "个汉字" if is_chinese else "个英文单词"
    system = f"""你是严谨的 AI 科普编剧、导演和矢量美术指导。只输出一个 JSON 对象，不输出 Markdown 或解释。你不是给固定模板填字，而是为每条视频重新设计画面。
JSON 结构：{{"title": str, "language": "{args.language}", "artDirection": {{"domain": "humanities|math|science|technology|general", "thesis": str, "motif": str, "seed": int}}, "scenes": [{{"type": "hero|compare|flow|text", "title": str, "subtitle": str, "narration": str, "visual": {{"symbol": "network|brain|chip|database|globe|shield|atom|generic", "items": [{{"label": str, "value": str}}], "nodes": [{{"label": str}}], "keywords": [str]}}, "art": {{"medium": "painting|geometry|diagram", "composition": "full|left|right|center|split|diagonal", "camera": "push|pull|pan-left|pan-right|rise", "motif": str, "elements": [{{"kind": "path|rect|circle|ellipse|line|polygon|text", "role": "gold|ivory|copper|umber|charcoal|smoke", "style": "fill|stroke|wash", "animation": "draw|fade|rise|float", "delay": int, "opacity": number}}]}}, "sound": {{"ambience": "calm|curious|focused|warm|tense|bright", "effects": [{{"type": "whoosh|rise|chime|pulse|click|success", "at": number, "intensity": number, "pan": number}}]}}}}]}}。
硬性约束：全部使用 {args.language} 写作；第一幕用 hero，最后一幕用 text，中间按内容选择 compare 或 flow；compare 提供 2–4 个 items，flow 提供 3–5 个 nodes，text 提供 3–6 个 keywords。旁白必须口语、准确、彼此衔接；全片旁白约 {total_budget}{budget_unit}，平均每幕约 {per_scene_budget}{budget_unit}，总长度不得超过 {round(total_budget * 1.12)}{budget_unit}，时长预算优先于单幕内容扩张。不编造数字、年份或研究结论。标题简洁，subtitle 补充本幕核心观点。
每幕必须原创设计 art，画布坐标为 800×520。elements 每幕 8–20 个，内容必须具体且彼此不同。每个元素必须写全该 kind 的坐标字段，禁止只给图形名称而省略坐标：path 必须有 d；rect 必须有 x/y/width/height/rx；circle 必须有 cx/cy/r；ellipse 必须有 cx/cy/rx/ry；line 必须有 x1/y1/x2/y2；polygon 必须有 points；text 必须有 content/x/y/fontSize/anchor。d 只能填纯 SVG 路径数据，points 只能填坐标对。
有效元素示例（仅说明字段格式，不要照抄画面）：{{"kind": "path", "d": "M20 420 Q180 180 340 400 T760 380", "role": "gold", "style": "stroke", "animation": "draw", "delay": 0, "opacity": 0.8}}；{{"kind": "circle", "cx": 620, "cy": 120, "r": 54, "role": "copper", "style": "wash", "animation": "fade", "delay": 8, "opacity": 0.6}}。人文绘画至少包含 3 个带完整 d 的 path 或带完整 points 的 polygon，用它们绘制山体、人物、建筑或器物轮廓。不要输出 SVG 标签、HTML、JSX 或程序代码。wash 表示半透明绘画色块，stroke 表示描边，fill 表示实心。delay 为 0–60 帧。
domain 为 humanities 时 medium 必须用 painting：绘制有前中后景的叙事场景，例如人物、建筑、山峦、船只、书卷、剧场或象征性静物，用 path 和色块形成绘画，不得只画图标、网格和圆圈。domain 为 math 时 medium 必须用 geometry：绘制集合、坐标、函数、几何关系或证明结构，可用 text 标注简短公式。science 按内容选择 geometry 或 painting；technology 与 general 通常用 diagram，但也要根据概念改变结构。
全片至少使用 3 种 composition，相邻幕不得重复 composition 和 motif；不得把同心圆、网格、卡片或时间轴当成所有视频的默认设计。artDirection.thesis 说明这条视频独有的视觉隐喻，motif 是全片贯穿线索，seed 是 1–999999 的整数。
每幕必须设计 sound：ambience 是符合情绪的持续氛围；effects 放 1–3 个短音效，at 是音效在本幕中的相对位置（0 到 0.96），intensity 是 0.2 到 1，pan 是立体声位置（-0.8 到 0.8）。音效应克制且彼此错开。只返回上述参数，不返回音频文件、链接或代码。"""
    user = f"主题：{prompt}\n目标语言：{args.language}\n目标时长：约 {args.duration} 秒\n场景数量：{args.scenes} 幕\n请围绕一个核心问题展开，让普通观众看完能复述其基本原理。"
    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=120,
        max_retries=2,
    )
    response = client.chat.completions.create(
        model=args.model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("DeepSeek 返回了空内容")
    try:
        raw_storyboard = json.loads(content)
        dump_json(REMOTION_DIR / "build" / "last_deepseek_raw.json", raw_storyboard)
        return validate_storyboard(raw_storyboard)
    except (json.JSONDecodeError, ValueError) as exc:
        raise RuntimeError(f"DeepSeek 分镜不符合约束：{exc}") from exc


async def synthesize_scene(text: str, voice: str, rate: str, tries: int = 4) -> tuple[Path, list[dict[str, Any]]]:
    import edge_tts

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(f"{voice}|{rate}|{text}".encode("utf-8")).hexdigest()[:20]
    mp3_path = CACHE_DIR / f"{digest}.mp3"
    words_path = CACHE_DIR / f"{digest}.json"
    if mp3_path.exists() and words_path.exists() and mp3_path.stat().st_size > 0:
        return mp3_path, json.loads(words_path.read_text(encoding="utf-8"))

    for attempt in range(1, tries + 1):
        audio = bytearray()
        words = []
        try:
            communicator = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
            async for chunk in communicator.stream():
                if chunk["type"] == "audio":
                    audio.extend(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    words.append({
                        "text": chunk["text"],
                        "start": chunk["offset"] / 10_000_000,
                        "duration": chunk["duration"] / 10_000_000,
                    })
            if audio:
                mp3_path.write_bytes(audio)
                words_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
                return mp3_path, words
            reason = "端点返回空音频"
        except Exception as exc:  # 网络端点会间歇性失败，按有限次数退避
            reason = f"{type(exc).__name__}: {exc}"
        if attempt == tries:
            raise RuntimeError(f"Edge-TTS 连续 {tries} 次失败（{reason}）：{text[:36]}")
        await asyncio.sleep(1.5 * attempt)
    raise AssertionError("unreachable")


def decode_mp3(mp3_path: Path) -> bytes:
    wav_path = mp3_path.with_suffix(".wav")
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(mp3_path),
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(wav_path),
    ], check=True)
    with wave.open(str(wav_path), "rb") as source:
        if source.getsampwidth() != 2 or source.getnchannels() != 1 or source.getframerate() != SAMPLE_RATE:
            raise RuntimeError(f"音频解码格式异常：{wav_path}")
        return source.readframes(source.getnframes())


def silence(frames: int) -> bytes:
    return b"\x00\x00" * round(frames * SAMPLE_RATE / FPS)


def sample_to_frame(sample: int) -> int:
    return round(sample * FPS / SAMPLE_RATE)


def fallback_tokens(text: str, language: str) -> list[str]:
    if language.lower().startswith("zh"):
        return [char for char in text if not char.isspace()]
    return re.findall(r"\S+", text)


def text_units(text: str) -> float:
    return sum(1.0 if ord(char) >= 0x2E80 else 0.56 for char in text)


def restore_punctuation(words: list[dict[str, Any]], narration: str) -> list[dict[str, Any]]:
    """Edge 的词文本通常不含标点；按原旁白顺序把标点补回显示文本。"""
    cursor = 0
    restored = []
    for word in words:
        token = clean_text(word.get("text"), 80)
        found = narration.find(token, cursor)
        if found < 0:
            found = narration.lower().find(token.lower(), cursor)
        if found < 0:
            restored.append({**word, "text": token})
            continue
        prefix = re.sub(r"\s+", "", narration[cursor:found])
        end = found + len(token)
        tail = end
        while tail < len(narration) and not narration[tail].isalnum() and not ('一' <= narration[tail] <= '鿿'):
            tail += 1
        suffix = re.sub(r"\s+", "", narration[end:tail])
        restored.append({**word, "text": f"{prefix}{token}{suffix}"})
        cursor = tail
    return restored


def make_subtitles(scene: dict[str, Any], words: list[dict[str, Any]], language: str,
                   speech_start: int, speech_end: int) -> list[dict[str, Any]]:
    if not words:
        tokens = fallback_tokens(scene["narration"], language)
        total_weight = max(1.0, sum(max(1, len(token)) for token in tokens))
        cursor = float(speech_start)
        for token in tokens:
            span = (speech_end - speech_start) * max(1, len(token)) / total_weight
            words.append({
                "text": token, "startFrame": round(cursor),
                "endFrame": round(cursor + span),
            })
            cursor += span
    max_units = 20 if language.lower().startswith("zh") else 28
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    units = 0.0
    for word in words:
        token = clean_text(word.get("text"), 80)
        if not token:
            continue
        normalized = {
            "text": token,
            "startFrame": max(speech_start, int(word["startFrame"])),
            "endFrame": min(speech_end, max(int(word["startFrame"]) + 1, int(word["endFrame"]))),
        }
        token_units = text_units(token)
        if current and units + token_units > max_units:
            groups.append(current)
            current, units = [], 0.0
        current.append(normalized)
        units += token_units
        if units >= 9 and re.search(r"[。！？；.!?;]$", token):
            groups.append(current)
            current, units = [], 0.0
    if current:
        groups.append(current)
    return [{
        "sceneId": scene["id"],
        "startFrame": group[0]["startFrame"],
        "endFrame": group[-1]["endFrame"],
        "words": group,
    } for group in groups]


def create_audio_timeline(storyboard: dict[str, Any], voice: str, rate: str) -> dict[str, Any]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("未找到 ffmpeg，请先安装后再生成配音")

    async def synthesize_all() -> list[tuple[Path, list[dict[str, Any]]]]:
        results = []
        for index, scene in enumerate(storyboard["scenes"], 1):
            print(f"  配音 {index}/{len(storyboard['scenes'])}：{scene['title']}", flush=True)
            results.append(await synthesize_scene(scene["narration"], voice, rate))
        return results

    synthesized = asyncio.run(synthesize_all())
    master = bytearray()
    timeline_scenes = []
    subtitles = []
    language = storyboard["language"]
    for index, (scene, (mp3_path, words)) in enumerate(zip(storyboard["scenes"], synthesized)):
        pcm = decode_mp3(mp3_path)
        if not pcm:
            raise RuntimeError(f"第 {index + 1} 幕音频为空")
        scene_start_sample = len(master) // 2
        lead_frames = 30 if index == 0 else 12
        tail_frames = 60 if index == len(synthesized) - 1 else 18
        master.extend(silence(lead_frames))
        audio_start_sample = len(master) // 2
        master.extend(pcm)
        audio_end_sample = len(master) // 2
        master.extend(silence(tail_frames))
        scene_end_sample = len(master) // 2
        start_frame = sample_to_frame(scene_start_sample)
        audio_start_frame = sample_to_frame(audio_start_sample)
        audio_end_frame = sample_to_frame(audio_end_sample)
        end_frame = sample_to_frame(scene_end_sample)
        timeline_scenes.append({
            **scene, "startFrame": start_frame, "durationInFrames": max(1, end_frame - start_frame),
            "audioStartFrame": audio_start_frame, "audioEndFrame": audio_end_frame,
        })
        timed_words = restore_punctuation([{
            "text": word["text"],
            "startFrame": audio_start_frame + math.floor(word["start"] * FPS),
            "endFrame": audio_start_frame + math.ceil((word["start"] + word["duration"]) * FPS),
        } for word in words], scene["narration"])
        subtitles.extend(make_subtitles(scene, timed_words, language, audio_start_frame, audio_end_frame))
        print(f"    {end_frame / FPS:.2f}s，{len(words)} 个词边界", flush=True)

    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = PUBLIC_DIR / "voiceover.wav"
    with wave.open(str(wav_path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes(master)
    subprocess.run([
        "ffmpeg", "-y", "-v", "error", "-i", str(wav_path),
        "-codec:a", "libmp3lame", "-b:a", "192k", str(PUBLIC_DIR / "voiceover.mp3"),
    ], check=True)
    total_frames = sample_to_frame(len(master) // 2)
    return {
        "metadata": {
            "title": storyboard["title"], "language": language,
            "fps": FPS, "width": WIDTH, "height": HEIGHT,
            "totalFrames": total_frames, "durationSeconds": round(total_frames / FPS, 3),
            "hasAudio": True, "audioFile": "voiceover.wav",
            "hasBgm": (PUBLIC_DIR / "bgm.wav").exists(), "bgmFile": "bgm.wav", "bgmVolume": 0.08,
            "hasTransitionSfx": (PUBLIC_DIR / "transition.wav").exists(), "transitionSfxFile": "transition.wav",
            "hasSoundscape": False, "soundscapeFile": "soundscape.wav", "soundscapeVolume": 0.8,
            "soundEffectCount": 0, "soundCues": [],
            "voice": voice, "rate": rate,
        },
        "artDirection": storyboard["artDirection"],
        "scenes": timeline_scenes,
        "subtitles": subtitles,
    }


def create_silent_timeline(storyboard: dict[str, Any]) -> dict[str, Any]:
    cursor = 0
    scenes = []
    subtitles = []
    language = storyboard["language"]
    is_zh = language.lower().startswith("zh")
    for index, scene in enumerate(storyboard["scenes"]):
        lead = 30 if index == 0 else 12
        tail = 60 if index == len(storyboard["scenes"]) - 1 else 18
        amount = len(re.sub(r"\s", "", scene["narration"])) if is_zh else len(scene["narration"].split())
        speech_frames = math.ceil((amount / (5.3 if is_zh else 2.8)) * FPS)
        duration = lead + speech_frames + tail
        speech_start, speech_end = cursor + lead, cursor + lead + speech_frames
        timed_scene = {
            **scene, "startFrame": cursor, "durationInFrames": duration,
            "audioStartFrame": speech_start, "audioEndFrame": speech_end,
        }
        scenes.append(timed_scene)
        subtitles.extend(make_subtitles(scene, [], language, speech_start, speech_end))
        cursor += duration
    return {
        "metadata": {
            "title": storyboard["title"], "language": language,
            "fps": FPS, "width": WIDTH, "height": HEIGHT,
            "totalFrames": cursor, "durationSeconds": round(cursor / FPS, 3),
            "hasAudio": False, "audioFile": "", "hasBgm": False,
            "bgmFile": "bgm.wav", "bgmVolume": 0.08,
            "hasTransitionSfx": False, "transitionSfxFile": "transition.wav",
            "hasSoundscape": False, "soundscapeFile": "soundscape.wav", "soundscapeVolume": 0.8,
            "soundEffectCount": 0, "soundCues": [],
        },
        "artDirection": storyboard["artDirection"], "scenes": scenes, "subtitles": subtitles,
    }


def apply_soundscape(timeline: dict[str, Any], enabled: bool) -> None:
    if not enabled:
        timeline["metadata"].update({"hasSoundscape": False, "soundEffectCount": 0, "soundCues": []})
        return
    from sound_design import create_soundscape

    print("正在合成氛围底音与场景音效…", flush=True)
    config = create_soundscape(timeline, PUBLIC_DIR / "soundscape.wav", SAMPLE_RATE)
    timeline["metadata"].update(config)
    print(f"  已合成 {config['soundEffectCount']} 个音效，并按旁白自动降低氛围音量", flush=True)


def apply_animation_sfx(timeline: dict[str, Any], plan: dict[str, Any], enabled: bool) -> None:
    if not enabled:
        timeline["metadata"].update({
            "hasAnimationSfx": False, "hasSoundscape": False,
            "soundEffectCount": 0, "soundCues": [],
        })
        return
    from sfx_design import create_animation_sfx

    print("正在按动画事件合成纯音效轨…", flush=True)
    config = create_animation_sfx(plan, PUBLIC_DIR / "animation_sfx.wav", SAMPLE_RATE)
    timeline["metadata"].update(config)
    print(f"  已合成 {config['soundEffectCount']} 个动画同步音效，无音乐或持续底音", flush=True)


def render_video(output: Path, concurrency: int, frames: str | None, composition: str = "MainVideo") -> None:
    if not shutil.which("node") or not shutil.which("npm"):
        raise RuntimeError("未找到 Node.js / npm，无法调用 Remotion")
    if not (REMOTION_DIR / "node_modules").exists():
        print("首次运行，安装 Remotion 依赖…", flush=True)
        subprocess.run(["npm", "install"], cwd=REMOTION_DIR, check=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "npx", "remotion", "render", "src/index.ts", composition, str(output),
        "--codec=h264", "--crf=18", "--pixel-format=yuv420p", f"--concurrency={concurrency}",
    ]
    if frames:
        command.append(f"--frames={frames}")
    subprocess.run(command, cwd=REMOTION_DIR, check=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt", nargs="?", help="科普主题或完整提示词")
    parser.add_argument("--demo", action="store_true", help="使用内置分镜，不调用 DeepSeek")
    parser.add_argument("--storyboard", type=Path, help="从已有分镜 JSON 生成，不调用 DeepSeek")
    parser.add_argument("--render-only", action="store_true", help="使用现有 public/timeline.json 直接渲染")
    parser.add_argument("--no-audio", action="store_true", help="跳过 TTS，仅用于画面测试")
    parser.add_argument("--no-sound-effects", action="store_true", help="关闭自动氛围底音与场景音效")
    parser.add_argument("--director", action="store_true", help="按完整旁白句拆镜，使用深空检索实验室导演版画面")
    parser.add_argument("--skip-render", action="store_true", help="只生成分镜、音频和时间轴")
    parser.add_argument("--output", default="remotion/out/output.mp4", help="MP4 输出路径")
    parser.add_argument("--model", default="deepseek-chat")
    parser.add_argument("--language", default="zh-CN")
    parser.add_argument("--duration", type=int, default=90, help="提示模型使用的目标秒数")
    parser.add_argument("--scenes", type=int, default=6, help="提示模型生成的场景数，1–12")
    parser.add_argument("--voice", help="TTS 音色；默认按语言选择中文云希或英文 Andrew")
    parser.add_argument("--rate", default="+0%")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--frames", help="可选：只渲染指定帧区间，例如 0-89")
    args = parser.parse_args()
    if not 1 <= args.scenes <= 12:
        parser.error("--scenes 必须在 1–12 之间")
    selected = sum(bool(x) for x in [args.demo, args.storyboard, args.render_only])
    if selected > 1:
        parser.error("--demo、--storyboard、--render-only 只能选一个")
    if not selected and not args.prompt:
        parser.error("请输入提示词，或使用 --demo / --storyboard / --render-only")
    return args


def main() -> int:
    load_env(ROOT / ".env")
    args = parse_args()
    output = Path(args.output)
    if not output.is_absolute():
        output = (ROOT / output).resolve()
    if args.render_only:
        if not (PUBLIC_DIR / "timeline.json").exists():
            raise RuntimeError("没有找到 remotion/public/timeline.json")
        timeline = json.loads((PUBLIC_DIR / "timeline.json").read_text(encoding="utf-8"))
    else:
        if args.demo:
            storyboard = demo_storyboard()
        elif args.storyboard:
            storyboard = validate_storyboard(json.loads(args.storyboard.read_text(encoding="utf-8")))
        else:
            print("正在通过 DeepSeek 生成分镜…", flush=True)
            storyboard = request_storyboard(args.prompt, args)
        dump_json(PUBLIC_DIR / "storyboard.json", storyboard)
        print(f"分镜完成：{storyboard['title']}，共 {len(storyboard['scenes'])} 幕", flush=True)
        if args.no_audio:
            timeline = create_silent_timeline(storyboard)
        else:
            voice = args.voice or ("zh-CN-YunxiNeural" if storyboard["language"].lower().startswith("zh") else "en-US-AndrewNeural")
            timeline = create_audio_timeline(storyboard, voice, args.rate)
        apply_soundscape(timeline, not args.no_sound_effects)
        dump_json(PUBLIC_DIR / "timeline.json", timeline)
        print(f"时间轴完成：{timeline['metadata']['durationSeconds']}s / {timeline['metadata']['totalFrames']} 帧", flush=True)
    if args.director:
        from director import build_director_plan, verify_director_plan

        plan = build_director_plan(timeline)
        failures = verify_director_plan(plan, timeline)
        if failures:
            raise RuntimeError("导演时间轴审计失败：" + "；".join(failures))
        apply_animation_sfx(timeline, plan, not args.no_sound_effects)
        dump_json(PUBLIC_DIR / "timeline.json", timeline)
        dump_json(PUBLIC_DIR / "director_plan.json", plan)
        print(f"导演镜头完成：{plan['metadata']['shotCount']} 镜；动画与音效共用逐帧事件表", flush=True)
    if not args.skip_render:
        print("开始渲染 MP4…", flush=True)
        render_video(output, args.concurrency, args.frames, "DirectedVideo" if args.director else "MainVideo")
        print(f"成片：{output}", flush=True)
    print(f"分镜：{PUBLIC_DIR / 'storyboard.json'}")
    print(f"时间轴：{PUBLIC_DIR / 'timeline.json'}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        sys.exit(1)
