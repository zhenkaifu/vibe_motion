"""按导演动画事件合成无音乐、无持续底音的立体声音效轨。"""
from __future__ import annotations

import math
from pathlib import Path
import wave

import numpy as np

try:
    from .sound_design import _effect
except ImportError:
    from sound_design import _effect


def create_animation_sfx(plan: dict, output_path: Path, sample_rate: int = 48000) -> dict:
    fps = int(plan["metadata"]["fps"])
    total_frames = int(plan["metadata"]["totalFrames"])
    sample_count = max(1, round(total_frames / fps * sample_rate))
    mix = np.zeros((sample_count, 2), dtype=np.float32)
    rendered_cues = []

    for shot_index, shot in enumerate(plan["shots"]):
        for event_index, event in enumerate(shot.get("events", [])):
            kind = event.get("sound")
            if not kind:
                continue
            absolute_frame = shot["startFrame"] + int(event["frame"])
            start = round(absolute_frame / fps * sample_rate)
            if start >= sample_count:
                continue
            signal = _effect(str(kind), sample_rate, 12000 + shot_index * 31 + event_index).copy()
            intensity = float(event.get("intensity", 0.25))
            pan = float(event.get("pan", 0.0))
            pan_gain = np.array([
                math.sqrt((1.0 - pan) / 2.0) * math.sqrt(2.0),
                math.sqrt((1.0 + pan) / 2.0) * math.sqrt(2.0),
            ], dtype=np.float32)
            signal *= pan_gain[None, :] * intensity
            end = min(sample_count, start + len(signal))
            mix[start:end] += signal[:end - start]
            rendered_cues.append({
                "sceneId": shot["sceneId"],
                "shotId": shot["id"],
                "event": event["name"],
                "type": kind,
                "frame": absolute_frame,
                "intensity": intensity,
                "pan": pan,
            })

    # 只保留短音效；不加氛围、音乐或持续噪声。
    mix *= 3.0
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.26:
        mix *= 0.26 / peak
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm.tobytes())

    return {
        "hasAnimationSfx": True,
        "animationSfxFile": output_path.name,
        "animationSfxVolume": 0.9,
        "hasSoundscape": False,
        "soundEffectCount": len(rendered_cues),
        "soundCues": rendered_cues,
    }
