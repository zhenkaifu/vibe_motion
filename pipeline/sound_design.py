"""将分镜中的声音设计参数合成为轻量、可复现的立体声音轨。"""
from __future__ import annotations

import math
from pathlib import Path
import wave

import numpy as np


AMBIENCE_SETTINGS = {
    "calm": (130.81, 196.00, 261.63),
    "curious": (146.83, 220.00, 293.66),
    "focused": (110.00, 164.81, 220.00),
    "warm": (130.81, 164.81, 196.00),
    "tense": (103.83, 155.56, 207.65),
    "bright": (164.81, 246.94, 329.63),
}


def _fade_edges(signal: np.ndarray, sample_rate: int, fade_in: float = 0.025,
                fade_out: float = 0.12) -> np.ndarray:
    result = signal.copy()
    attack = min(len(result), round(fade_in * sample_rate))
    release = min(len(result), round(fade_out * sample_rate))
    if attack:
        result[:attack] *= np.linspace(0.0, 1.0, attack, dtype=np.float32)[:, None]
    if release:
        result[-release:] *= np.linspace(1.0, 0.0, release, dtype=np.float32)[:, None]
    return result


def _stereo(mono: np.ndarray, pan: float = 0.0) -> np.ndarray:
    pan = float(np.clip(pan, -1.0, 1.0))
    left = math.sqrt((1.0 - pan) / 2.0)
    right = math.sqrt((1.0 + pan) / 2.0)
    return np.column_stack((mono * left, mono * right)).astype(np.float32)


def _ambient(duration: float, mood: str, sample_rate: int, seed: int) -> np.ndarray:
    count = max(1, round(duration * sample_rate))
    t = np.arange(count, dtype=np.float64) / sample_rate
    frequencies = AMBIENCE_SETTINGS.get(mood, AMBIENCE_SETTINGS["calm"])
    rng = np.random.default_rng(seed)
    left = np.zeros(count, dtype=np.float64)
    right = np.zeros(count, dtype=np.float64)
    for index, frequency in enumerate(frequencies):
        phase = rng.uniform(0.0, math.tau)
        movement = 0.78 + 0.22 * np.sin(math.tau * (0.035 + index * 0.011) * t + phase)
        left += movement * (
            np.sin(math.tau * frequency * t + phase)
            + 0.20 * np.sin(math.tau * frequency * 2.003 * t + phase * 0.7)
        )
        right += movement * (
            np.sin(math.tau * frequency * 1.0012 * t + phase + 0.16)
            + 0.20 * np.sin(math.tau * frequency * 1.997 * t + phase)
        )
    # 很轻的平滑噪声提供空气感，避免持续纯音听起来像测试信号。
    noise = rng.standard_normal((count, 2))
    kernel = np.ones(160, dtype=np.float64) / 160.0
    airy = np.column_stack([
        np.convolve(noise[:, channel], kernel, mode="same") for channel in range(2)
    ])
    stereo = np.column_stack((left, right)) * 0.009 + airy * 0.018
    fade_in = np.clip(t / 1.1, 0.0, 1.0)
    fade_out = np.clip((duration - t) / 1.3, 0.0, 1.0)
    stereo *= np.minimum(fade_in, fade_out)[:, None]
    return stereo.astype(np.float32)


def _effect(kind: str, sample_rate: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    durations = {
        "whoosh": 0.72, "rise": 1.05, "chime": 1.25,
        "pulse": 0.48, "click": 0.16, "success": 1.55,
        "swipe": 0.28, "pop": 0.16, "spark": 0.78,
        "tick": 0.46, "shatter": 0.58, "radar": 0.88,
        "gear": 0.46, "typing": 0.42, "heartbeat": 0.62,
        "bell": 0.64, "switch_off": 0.22, "page_turn": 0.48,
        "tension": 0.96,
    }
    duration = durations.get(kind, 0.5)
    count = round(duration * sample_rate)
    t = np.arange(count, dtype=np.float64) / sample_rate
    position = t / duration

    if kind == "whoosh":
        noise = rng.standard_normal(count)
        smooth = np.convolve(noise, np.ones(22) / 22.0, mode="same")
        phase = math.tau * (170.0 * t + 310.0 * t * t)
        mono = (smooth * 0.26 + np.sin(phase) * 0.035) * np.sin(math.pi * position) ** 1.6
        pan = np.linspace(-0.7, 0.7, count)
        signal = np.column_stack((
            mono * np.sqrt((1.0 - pan) / 2.0),
            mono * np.sqrt((1.0 + pan) / 2.0),
        ))
    elif kind == "rise":
        phase = math.tau * (150.0 * t + 300.0 * t * t)
        mono = (np.sin(phase) + 0.32 * np.sin(phase * 2.01)) * 0.065
        mono *= np.sin(math.pi * position) ** 1.25
        signal = _stereo(mono)
    elif kind == "chime":
        mono = np.zeros(count, dtype=np.float64)
        for frequency, gain, decay in [(523.25, 0.10, 3.4), (783.99, 0.065, 4.1), (1046.50, 0.035, 4.8)]:
            mono += gain * np.sin(math.tau * frequency * t) * np.exp(-decay * t)
        mono *= 1.0 - np.exp(-70.0 * t)
        signal = _stereo(mono, 0.12)
    elif kind == "pulse":
        phase = math.tau * (48.0 * t + 48.0 * (1.0 - np.exp(-8.0 * t)) / 8.0)
        mono = np.sin(phase) * np.exp(-10.0 * t) * 0.24
        mono += rng.standard_normal(count) * np.exp(-65.0 * t) * 0.025
        signal = _stereo(mono)
    elif kind == "click":
        mono = (np.sin(math.tau * 1480.0 * t) + 0.45 * np.sin(math.tau * 2310.0 * t))
        mono *= np.exp(-38.0 * t) * 0.085 * (1.0 - np.exp(-180.0 * t))
        signal = _stereo(mono)
    elif kind == "success":
        left = np.zeros(count, dtype=np.float64)
        right = np.zeros(count, dtype=np.float64)
        for index, frequency in enumerate([523.25, 659.25, 783.99]):
            local = np.maximum(0.0, t - index * 0.15)
            active = (t >= index * 0.15).astype(np.float64)
            tone = np.sin(math.tau * frequency * local) * np.exp(-3.0 * local) * active
            tone *= 1.0 - np.exp(-65.0 * local)
            left += tone * (0.082 - index * 0.008)
            right += tone * (0.068 + index * 0.008)
        signal = np.column_stack((left, right))
    elif kind == "swipe":
        # 刷屏/划动空气声：短促高频扫频 + 立体声由左向右轻划
        noise = rng.standard_normal(count)
        smooth = np.convolve(noise, np.ones(10) / 10.0, mode="same")
        hp = smooth - np.convolve(smooth, np.ones(36) / 36.0, mode="same")
        freq_sweep = math.tau * (420.0 * t + 1450.0 * t * t)
        env = (np.sin(math.pi * position) ** 1.35) * np.exp(-3.2 * t)
        mono = (hp * 0.42 + np.sin(freq_sweep) * 0.045) * env
        pan = np.linspace(-0.55, 0.55, count)
        signal = np.column_stack((mono * np.sqrt((1.0 - pan) / 2.0), mono * np.sqrt((1.0 + pan) / 2.0)))
    elif kind == "pop":
        # 气泡/卡片弹入：短促有机上扬音高
        freq = 190.0 + 460.0 * (1.0 - np.exp(-26.0 * t))
        phase = math.tau * np.cumsum(freq) / sample_rate
        mono = np.sin(phase) * np.exp(-28.0 * t) * (1.0 - np.exp(-220.0 * t)) * 0.22
        signal = _stereo(mono, rng.uniform(-0.25, 0.25))
    elif kind == "spark":
        # 多巴胺/灵感星火：5 颗错落高频水晶微闪，立体声扩散
        left = np.zeros(count, dtype=np.float64)
        right = np.zeros(count, dtype=np.float64)
        notes = [(1174.66, 0.0, -0.4), (1567.98, 0.07, 0.35), (1760.0, 0.14, -0.25), (2093.0, 0.21, 0.45), (2637.02, 0.29, 0.0)]
        for freq, offset, pan_v in notes:
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            tone = (np.sin(math.tau * freq * local) + 0.3 * np.sin(math.tau * freq * 2.0 * local)) * np.exp(-9.5 * local) * active
            tone *= 1.0 - np.exp(-160.0 * local)
            left += tone * 0.055 * math.sqrt((1.0 - pan_v) / 2.0)
            right += tone * 0.055 * math.sqrt((1.0 + pan_v) / 2.0)
        signal = np.column_stack((left, right))
    elif kind == "tick":
        # 精密时钟双拍滴答（Tick-Tock）
        mono = np.zeros(count, dtype=np.float64)
        for offset, freq, gain in [(0.01, 2150.0, 0.14), (0.22, 1620.0, 0.11)]:
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            wood = (np.sin(math.tau * freq * local) + 0.5 * np.sin(math.tau * freq * 1.48 * local)) * np.exp(-62.0 * local) * active
            snap = rng.standard_normal(count) * np.exp(-120.0 * local) * active * 0.06
            mono += wood * gain + snap
        signal = _stereo(mono, -0.1)
    elif kind == "shatter":
        # 碎片散落/打破迷思：多声道清脆晶格高频散点
        left = np.zeros(count, dtype=np.float64)
        right = np.zeros(count, dtype=np.float64)
        for i in range(9):
            offset = i * 0.038 + rng.uniform(0.0, 0.015)
            freq = rng.uniform(1600.0, 4200.0)
            pan_v = rng.uniform(-0.75, 0.75)
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            ping = np.sin(math.tau * freq * local) * np.exp(-26.0 * local) * active * 0.055
            left += ping * math.sqrt((1.0 - pan_v) / 2.0)
            right += ping * math.sqrt((1.0 + pan_v) / 2.0)
        burst = rng.standard_normal(count) * np.exp(-28.0 * t) * 0.07
        left += burst
        right += burst
        signal = np.column_stack((left, right))
    elif kind == "radar":
        # 算法雷达/扫描探测：清澈声纳 Ping + 柔和回声
        mono = np.zeros(count, dtype=np.float64)
        for offset, gain, decay in [(0.01, 0.11, 5.2), (0.26, 0.048, 6.2)]:
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            ping = (np.sin(math.tau * 987.77 * local) + 0.25 * np.sin(math.tau * 1975.5 * local)) * np.exp(-decay * local) * active
            ping *= 1.0 - np.exp(-110.0 * local)
            mono += ping * gain
        signal = _stereo(mono, 0.18)
    elif kind == "gear":
        # 机械齿轮/系统运转：4 声轻柔木质棘轮节奏
        mono = np.zeros(count, dtype=np.float64)
        for i in range(4):
            offset = 0.02 + i * 0.095
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            body = np.sin(math.tau * (340.0 + i * 35.0) * local) * np.exp(-42.0 * local) * active * 0.12
            click_n = rng.standard_normal(count) * np.exp(-95.0 * local) * active * 0.045
            mono += body + click_n
        signal = _stereo(mono, -0.15)
    elif kind == "typing":
        # 数据输入/代码敲击：5 声轻快机械键盘微点
        left = np.zeros(count, dtype=np.float64)
        right = np.zeros(count, dtype=np.float64)
        offsets = [0.01, 0.075, 0.145, 0.22, 0.30]
        for idx, offset in enumerate(offsets):
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            freq = 1250.0 + (idx % 3) * 280.0
            key = (np.sin(math.tau * freq * local) * 0.07 + rng.standard_normal(count) * 0.055) * np.exp(-75.0 * local) * active
            pan_v = -0.35 + 0.18 * idx
            left += key * math.sqrt((1.0 - pan_v) / 2.0)
            right += key * math.sqrt((1.0 + pan_v) / 2.0)
        signal = np.column_stack((left, right))
    elif kind == "heartbeat":
        # 温暖低频双心跳（Lub-Dub）：情绪/大脑/专注
        mono = np.zeros(count, dtype=np.float64)
        for offset, f0, gain in [(0.02, 64.0, 0.28), (0.24, 52.0, 0.21)]:
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            freq = f0 * np.exp(-2.8 * local) + 32.0
            phase = math.tau * np.cumsum(freq) / sample_rate
            mono += np.sin(phase) * np.exp(-12.0 * local) * (1.0 - np.exp(-85.0 * local)) * active * gain
        signal = _stereo(mono, 0.0)
    elif kind == "bell":
        # 清脆消息通知双音铃
        mono = np.zeros(count, dtype=np.float64)
        for offset, freq, gain in [(0.0, 880.0, 0.09), (0.11, 1318.51, 0.10)]:
            local = np.maximum(0.0, t - offset)
            active = (t >= offset).astype(np.float64)
            mono += (np.sin(math.tau * freq * local) + 0.22 * np.sin(math.tau * freq * 2.0 * local)) * np.exp(-7.2 * local) * active * gain
        signal = _stereo(mono, 0.25)
    elif kind == "switch_off":
        # 干脆的开关关闭咔嗒声（高频回落到低频阻尼）
        freq = 580.0 * np.exp(-16.0 * t) + 190.0
        phase = math.tau * np.cumsum(freq) / sample_rate
        mono = np.sin(phase) * np.exp(-32.0 * t) * 0.18 + rng.standard_normal(count) * np.exp(-110.0 * t) * 0.04
        signal = _stereo(mono, 0.0)
    elif kind == "page_turn":
        # 柔和翻书/纸张沙沙声
        noise = rng.standard_normal(count)
        smooth = np.convolve(noise, np.ones(14) / 14.0, mode="same")
        band = smooth - np.convolve(smooth, np.ones(48) / 48.0, mode="same")
        env = (np.sin(math.pi * position) ** 1.2) * (0.7 + 0.3 * np.sin(math.tau * 3.0 * position))
        mono = band * env * 0.28
        pan = np.linspace(-0.45, 0.45, count)
        signal = np.column_stack((mono * np.sqrt((1.0 - pan) / 2.0), mono * np.sqrt((1.0 + pan) / 2.0)))
    elif kind == "tension":
        # 低沉电影悬念低音涌起
        freq = 68.0 + 18.0 * position
        phase = math.tau * np.cumsum(freq) / sample_rate
        fifth = math.tau * np.cumsum(freq * 1.498) / sample_rate
        env = (np.sin(math.pi * position) ** 1.4)
        mono = (np.sin(phase) * 0.16 + np.sin(fifth) * 0.055) * env
        signal = _stereo(mono, 0.0)
    else:
        signal = np.zeros((count, 2), dtype=np.float64)

    return _fade_edges(signal.astype(np.float32), sample_rate)


def _voice_ducking(timeline: dict, sample_count: int, sample_rate: int, fps: int) -> np.ndarray:
    gain = np.ones(sample_count, dtype=np.float32)

    def ramp(start: int, end: int, start_gain: float, end_gain: float) -> None:
        start = max(0, min(sample_count, start))
        end = max(start, min(sample_count, end))
        if end > start:
            gain[start:end] = np.minimum(
                gain[start:end], np.linspace(start_gain, end_gain, end - start, dtype=np.float32)
            )

    for scene in timeline["scenes"]:
        speech_start = round((scene["audioStartFrame"] / fps - 0.18) * sample_rate)
        speech_end = round((scene["audioEndFrame"] / fps + 0.16) * sample_rate)
        ramp(speech_start - round(0.22 * sample_rate), speech_start, 1.0, 0.52)
        ramp(speech_start, speech_end, 0.52, 0.52)
        ramp(speech_end, speech_end + round(0.28 * sample_rate), 0.52, 1.0)
    return gain


def create_soundscape(timeline: dict, output_path: Path, sample_rate: int = 48000) -> dict:
    """按 timeline 的绝对帧位置合成氛围与音效，返回可写入 metadata 的配置。"""
    fps = int(timeline["metadata"]["fps"])
    duration = timeline["metadata"]["totalFrames"] / fps
    sample_count = max(1, round(duration * sample_rate))
    ambience = np.zeros((sample_count, 2), dtype=np.float32)
    effects = np.zeros((sample_count, 2), dtype=np.float32)
    rendered_cues = []

    for scene_index, scene in enumerate(timeline["scenes"]):
        scene_start = scene["startFrame"] / fps
        scene_duration = scene["durationInFrames"] / fps
        start_sample = round(scene_start * sample_rate)
        end_sample = min(sample_count, start_sample + round(scene_duration * sample_rate))
        if end_sample <= start_sample:
            continue
        sound = scene.get("sound", {})
        mood = sound.get("ambience", "calm")
        segment = _ambient((end_sample - start_sample) / sample_rate, mood, sample_rate, 7100 + scene_index)
        ambience[start_sample:end_sample] += segment

        for effect_index, cue in enumerate(sound.get("effects", [])[:3]):
            at = float(cue.get("at", 0.05))
            cue_frame = scene["startFrame"] + at * max(0, scene["durationInFrames"] - 1)
            cue_start = round(cue_frame / fps * sample_rate)
            if cue_start >= sample_count:
                continue
            signal = _effect(str(cue.get("type", "chime")), sample_rate,
                             9100 + scene_index * 17 + effect_index)
            intensity = float(cue.get("intensity", 0.75))
            pan = float(cue.get("pan", 0.0))
            pan_gain = np.array([
                math.sqrt((1.0 - pan) / 2.0) * math.sqrt(2.0),
                math.sqrt((1.0 + pan) / 2.0) * math.sqrt(2.0),
            ], dtype=np.float32)
            signal *= pan_gain[None, :] * intensity
            signal_end = min(sample_count, cue_start + len(signal))
            effects[cue_start:signal_end] += signal[:signal_end - cue_start]
            rendered_cues.append({
                "sceneId": scene["id"], "type": cue.get("type", "chime"),
                "frame": round(cue_frame), "intensity": intensity, "pan": pan,
            })

    ambience *= _voice_ducking(timeline, sample_count, sample_rate, fps)[:, None]
    effect_peak = float(np.max(np.abs(effects))) if effects.size else 0.0
    if effect_peak > 0.24:
        effects *= 0.24 / effect_peak
    # 保留约 14 dB 的旁白峰值余量，同时让轻量音效在普通设备上也可辨认。
    mix = (ambience + effects) * 3.0
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.32:
        mix *= 0.32 / peak
    pcm = (np.clip(mix, -1.0, 1.0) * 32767.0).astype("<i2")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm.tobytes())

    return {
        "hasSoundscape": True,
        "soundscapeFile": output_path.name,
        "soundscapeVolume": 0.8,
        "soundEffectCount": len(rendered_cues),
        "soundCues": rendered_cues,
    }
