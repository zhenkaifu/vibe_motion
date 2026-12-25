#!/usr/bin/env python3
"""管理内置多风格预设 BGM 与用户上传音频库，并提供快速合成预设音轨的能力。"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import tempfile
import time
import uuid
import wave
from typing import Any

import numpy as np

try:
    from .music_analysis import analyze_audio_file
    from .vocal_separator import extract_raw_stereo_wav, separate_accompaniment
except ImportError:
    from music_analysis import analyze_audio_file
    from vocal_separator import extract_raw_stereo_wav, separate_accompaniment

AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_ROOT = ROOT / "templates"
BGM_PRESETS_DIR = TEMPLATES_ROOT / "bgm" / "presets"
BGM_UPLOADS_DIR = TEMPLATES_ROOT / "bgm" / "uploads"
BGM_INDEX_PATH = TEMPLATES_ROOT / "bgm" / "index.json"
PRESET_SR = 44100


PRESET_SPECS: list[dict[str, Any]] = [
    {
        "id": "preset-tech-pulse",
        "title": "深空脉冲 · 科技节奏",
        "subtitle": "驱动感电子琶音 + 清晰四拍底鼓，适合 AI / 科技 / 工程原理拆解",
        "genre": "科技电子",
        "mood": "focused",
        "bpm": 116.0,
        "bars": 24,  # ~49.6s
        "domain": "technology",
        "color": "#4ECDC4",
        "style": "tech_pulse",
    },
    {
        "id": "preset-cinematic-gold",
        "title": "黑金史诗 · 哲学沉思",
        "subtitle": "深沉低音弦乐铺底 + 钟声点缀与宏大推进，适合历史 / 哲学 / 人文叙事",
        "genre": "史诗人文",
        "mood": "warm",
        "bpm": 86.0,
        "bars": 18,  # ~50.2s
        "domain": "humanities",
        "color": "#E3B35A",
        "style": "cinematic_gold",
    },
    {
        "id": "preset-bright-pluck",
        "title": "轻快律动 · 科普解惑",
        "subtitle": "清脆马林巴弹拨 + 轻盈切分节奏，适合生活科普 / 心理 / 商业洞察",
        "genre": "轻快科普",
        "mood": "bright",
        "bpm": 122.0,
        "bars": 24,  # ~47.2s
        "domain": "science",
        "color": "#F48C56",
        "style": "bright_pluck",
    },
    {
        "id": "preset-minimal-math",
        "title": "极简几何 · 数理精密",
        "subtitle": "水晶合成音 + 精密脉冲节拍与四小节变奏，适合数学 / 物理 / 逻辑推导",
        "genre": "数理极简",
        "mood": "curious",
        "bpm": 104.0,
        "bars": 20,  # ~46.1s
        "domain": "math",
        "color": "#8E9BFF",
        "style": "minimal_math",
    },
]


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _add_note(
    left: np.ndarray,
    right: np.ndarray,
    start_sec: float,
    dur_sec: float,
    freq: float,
    amp: float,
    pan: float = 0.0,
    timbre: str = "pluck",
    sr: int = PRESET_SR,
) -> None:
    i0 = max(0, int(round(start_sec * sr)))
    n = int(round(dur_sec * sr))
    if i0 >= len(left) or n <= 8:
        return
    i1 = min(len(left), i0 + n)
    m = i1 - i0
    t = np.arange(m, dtype=np.float32) / sr

    if timbre == "pad":
        wave_sig = (
            0.55 * np.sin(2 * np.pi * freq * t)
            + 0.28 * np.sin(2 * np.pi * freq * 2.0 * t + 0.3)
            + 0.14 * np.sin(2 * np.pi * freq * 1.5 * t)
            + 0.08 * np.sin(2 * np.pi * freq * 0.5 * t)
        )
        attack = np.minimum(1.0, t / max(0.25, dur_sec * 0.32))
        release = np.minimum(1.0, np.maximum(0.0, (dur_sec - t) / max(0.3, dur_sec * 0.35)))
        env = attack * release
    elif timbre == "bass":
        wave_sig = (
            0.72 * np.sin(2 * np.pi * freq * t)
            + 0.22 * np.tanh(1.8 * np.sin(2 * np.pi * freq * 2.0 * t))
        )
        env = np.minimum(1.0, t / 0.02) * np.exp(-t / max(0.18, dur_sec * 0.65))
    elif timbre == "bell":
        wave_sig = (
            0.65 * np.sin(2 * np.pi * freq * t)
            + 0.25 * np.sin(2 * np.pi * freq * 2.756 * t)
            + 0.12 * np.sin(2 * np.pi * freq * 5.404 * t)
        )
        env = np.minimum(1.0, t / 0.008) * np.exp(-t / max(0.25, dur_sec * 0.55))
    elif timbre == "marimba":
        wave_sig = (
            0.78 * np.sin(2 * np.pi * freq * t)
            + 0.22 * np.sin(2 * np.pi * freq * 4.0 * t) * np.exp(-t * 14.0)
        )
        env = np.minimum(1.0, t / 0.006) * np.exp(-t / max(0.14, dur_sec * 0.45))
    else:  # pluck / crystal
        wave_sig = (
            0.65 * np.sin(2 * np.pi * freq * t)
            + 0.25 * np.sin(2 * np.pi * freq * 2.0 * t)
            + 0.10 * np.sin(2 * np.pi * freq * 3.0 * t)
        )
        env = np.minimum(1.0, t / 0.008) * np.exp(-t / max(0.12, dur_sec * 0.42))

    sig = (wave_sig * env * amp).astype(np.float32)
    gain_l = math.cos((pan + 1.0) * math.pi * 0.25)
    gain_r = math.sin((pan + 1.0) * math.pi * 0.25)
    left[i0:i1] += sig * gain_l
    right[i0:i1] += sig * gain_r


def _add_kick(left: np.ndarray, right: np.ndarray, start_sec: float, amp: float = 0.45, sr: int = PRESET_SR) -> None:
    i0 = max(0, int(round(start_sec * sr)))
    dur = 0.24
    n = int(round(dur * sr))
    if i0 >= len(left):
        return
    i1 = min(len(left), i0 + n)
    t = np.arange(i1 - i0, dtype=np.float32) / sr
    freq = 48.0 + 115.0 * np.exp(-t * 28.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = np.minimum(1.0, t / 0.004) * np.exp(-t * 13.5)
    sig = (np.sin(phase) * env * amp).astype(np.float32)
    left[i0:i1] += sig
    right[i0:i1] += sig


def _add_hat(
    left: np.ndarray,
    right: np.ndarray,
    start_sec: float,
    amp: float = 0.12,
    rng: np.random.Generator | None = None,
    pan: float = 0.0,
    sr: int = PRESET_SR,
) -> None:
    i0 = max(0, int(round(start_sec * sr)))
    dur = 0.065
    n = int(round(dur * sr))
    if i0 >= len(left):
        return
    i1 = min(len(left), i0 + n)
    m = i1 - i0
    t = np.arange(m, dtype=np.float32) / sr
    gen = rng or np.random.default_rng(42)
    noise = gen.standard_normal(m).astype(np.float32)
    # 简单高通差分
    hp = np.diff(noise, prepend=0.0)
    env = np.minimum(1.0, t / 0.002) * np.exp(-t * 52.0)
    sig = hp * env * amp
    gain_l = math.cos((pan + 1.0) * math.pi * 0.25)
    gain_r = math.sin((pan + 1.0) * math.pi * 0.25)
    left[i0:i1] += sig * gain_l
    right[i0:i1] += sig * gain_r


def _add_snare_clap(
    left: np.ndarray, right: np.ndarray, start_sec: float, amp: float = 0.2, rng: np.random.Generator | None = None, sr: int = PRESET_SR
) -> None:
    i0 = max(0, int(round(start_sec * sr)))
    dur = 0.14
    n = int(round(dur * sr))
    if i0 >= len(left):
        return
    i1 = min(len(left), i0 + n)
    m = i1 - i0
    t = np.arange(m, dtype=np.float32) / sr
    gen = rng or np.random.default_rng(7)
    noise = gen.standard_normal(m).astype(np.float32)
    body = np.sin(2.0 * np.pi * 195.0 * t) * np.exp(-t * 28.0)
    snap = noise * np.exp(-t * 24.0)
    sig = ((0.55 * snap + 0.45 * body) * amp).astype(np.float32)
    left[i0:i1] += sig
    right[i0:i1] += sig


def synthesize_preset_wav(spec: dict[str, Any], output_path: Path) -> Path:
    """合成一首结构完整（引入→推进→高潮→收束）、节拍精确的预设 BGM。"""
    bpm = float(spec["bpm"])
    bars = int(spec["bars"])
    style = spec["style"]
    beat = 60.0 / bpm
    bar_sec = beat * 4.0
    duration = bars * bar_sec + 1.2
    total_samples = int(round(duration * PRESET_SR))
    left = np.zeros(total_samples, dtype=np.float32)
    right = np.zeros(total_samples, dtype=np.float32)
    rng = np.random.default_rng(abs(hash(spec["id"])) % (2**31))

    if style == "tech_pulse":
        chords = [
            [57, 60, 64, 67],  # Am7
            [53, 57, 60, 64],  # Fmaj7
            [48, 52, 55, 60],  # C
            [55, 59, 62, 67],  # G
        ]
        for bar in range(bars):
            t_bar = bar * bar_sec
            chord = chords[bar % len(chords)]
            phase = bar / bars
            energy = 0.45 if phase < 0.18 else (0.72 if phase < 0.48 else (1.0 if phase < 0.82 else 0.52))
            # Warm pad on bar start
            for note in chord[:3]:
                _add_note(left, right, t_bar, bar_sec * 1.05, _midi_to_hz(note), 0.085 * energy, pan=-0.15, timbre="pad")
            # Driving bass on 8th notes
            bass_root = chord[0] - 12
            for step in range(8):
                accent = 1.0 if step % 2 == 0 else 0.65
                _add_note(left, right, t_bar + step * beat * 0.5, beat * 0.45, _midi_to_hz(bass_root), 0.16 * energy * accent, pan=0.0, timbre="bass")
            # Crisp kick & hats
            for b in range(4):
                if phase >= 0.12 and phase < 0.92:
                    _add_kick(left, right, t_bar + b * beat, 0.38 * energy)
                if b in (1, 3) and phase >= 0.25 and phase < 0.88:
                    _add_snare_clap(left, right, t_bar + b * beat, 0.16 * energy, rng)
                if phase >= 0.16:
                    _add_hat(left, right, t_bar + (b + 0.5) * beat, 0.095 * energy, rng, pan=0.22 if b % 2 == 0 else -0.22)
            # 16th/8th arpeggio in build & climax
            arp_notes = [n + 12 for n in chord] + [chord[1] + 12, chord[2] + 12]
            if phase >= 0.22 and phase < 0.90:
                for step in range(8):
                    n_midi = arp_notes[(bar * 2 + step) % len(arp_notes)]
                    pan = -0.35 + 0.7 * ((step % 4) / 3.0)
                    _add_note(left, right, t_bar + step * beat * 0.5, beat * 0.42, _midi_to_hz(n_midi), 0.11 * energy, pan=pan, timbre="pluck")

    elif style == "cinematic_gold":
        chords = [
            [50, 57, 62, 65],  # Dm
            [46, 53, 58, 62],  # Bb
            [48, 55, 60, 64],  # C
            [45, 52, 57, 60],  # Am
        ]
        for bar in range(bars):
            t_bar = bar * bar_sec
            chord = chords[bar % len(chords)]
            phase = bar / bars
            energy = 0.42 if phase < 0.22 else (0.75 if phase < 0.52 else (1.0 if phase < 0.83 else 0.48))
            # Lush orchestral pad
            for idx, note in enumerate(chord):
                _add_note(left, right, t_bar, bar_sec * 1.12, _midi_to_hz(note), 0.105 * energy, pan=-0.3 + 0.2 * idx, timbre="pad")
            # Deep cinematic pulse
            _add_kick(left, right, t_bar, 0.34 * energy)
            if phase >= 0.35 and phase < 0.85:
                _add_kick(left, right, t_bar + 2.0 * beat, 0.24 * energy)
                _add_kick(left, right, t_bar + 3.5 * beat, 0.20 * energy)
            # Cello bass
            _add_note(left, right, t_bar, bar_sec * 0.95, _midi_to_hz(chord[0] - 12), 0.20 * energy, pan=0.0, timbre="bass")
            # Golden bell motif on downbeats & phrasing
            bell_seq = [chord[3] + 12, chord[2] + 12, chord[1] + 12]
            _add_note(left, right, t_bar, beat * 2.2, _midi_to_hz(bell_seq[0]), 0.13 * energy, pan=0.28, timbre="bell")
            if phase >= 0.28:
                _add_note(left, right, t_bar + 1.5 * beat, beat * 1.6, _midi_to_hz(bell_seq[1]), 0.10 * energy, pan=-0.28, timbre="bell")
            if phase >= 0.50 and phase < 0.86:
                _add_note(left, right, t_bar + 3.0 * beat, beat * 1.4, _midi_to_hz(bell_seq[2]), 0.11 * energy, pan=0.18, timbre="bell")

    elif style == "bright_pluck":
        chords = [
            [60, 64, 67, 71],  # Cmaj7
            [57, 60, 64, 67],  # Am7
            [53, 57, 60, 64],  # Fmaj7
            [55, 59, 62, 67],  # G
        ]
        for bar in range(bars):
            t_bar = bar * bar_sec
            chord = chords[bar % len(chords)]
            phase = bar / bars
            energy = 0.52 if phase < 0.17 else (0.78 if phase < 0.48 else (1.0 if phase < 0.84 else 0.55))
            # Light pad
            for note in chord[:3]:
                _add_note(left, right, t_bar, bar_sec, _midi_to_hz(note), 0.065 * energy, pan=0.0, timbre="pad")
            # Bouncy bass
            for b, mult in [(0.0, 1.0), (1.5, 0.78), (2.0, 0.9), (3.5, 0.72)]:
                _add_note(left, right, t_bar + b * beat, beat * 0.45, _midi_to_hz(chord[0] - 12), 0.17 * energy * mult, timbre="bass")
            # Upbeat groove drums
            for b in range(4):
                _add_kick(left, right, t_bar + b * beat, 0.34 * energy)
                if b in (1, 3) and phase >= 0.16 and phase < 0.90:
                    _add_snare_clap(left, right, t_bar + b * beat, 0.18 * energy, rng)
                _add_hat(left, right, t_bar + (b + 0.5) * beat, 0.10 * energy, rng, pan=-0.25 if b % 2 == 0 else 0.25)
            # Syncopated marimba melody
            pattern = [0.0, 0.75, 1.5, 2.0, 2.5, 3.25]
            for idx, offset in enumerate(pattern):
                if phase < 0.15 and idx % 2 == 1:
                    continue
                midi = chord[(idx + bar) % len(chord)] + 12
                _add_note(left, right, t_bar + offset * beat, beat * 0.48, _midi_to_hz(midi), 0.15 * energy, pan=-0.3 + 0.6 * (idx % 2), timbre="marimba")

    else:  # minimal_math
        chords = [
            [55, 59, 62, 66],  # Gmaj7
            [52, 55, 59, 62],  # Em7
            [48, 52, 55, 59],  # Cmaj7
            [50, 54, 57, 62],  # D
        ]
        for bar in range(bars):
            t_bar = bar * bar_sec
            chord = chords[bar % len(chords)]
            phase = bar / bars
            energy = 0.48 if phase < 0.20 else (0.76 if phase < 0.52 else (0.98 if phase < 0.85 else 0.50))
            for note in chord[:3]:
                _add_note(left, right, t_bar, bar_sec * 1.05, _midi_to_hz(note), 0.072 * energy, pan=0.1, timbre="pad")
            # Geometric pulse kick on 1 & 3 (+ 2.5 in climax)
            _add_kick(left, right, t_bar, 0.33 * energy)
            _add_kick(left, right, t_bar + 2.0 * beat, 0.28 * energy)
            if phase >= 0.45 and phase < 0.85:
                _add_kick(left, right, t_bar + 3.0 * beat, 0.24 * energy)
            # Crisp precision ticks
            for step in range(8):
                amp = 0.095 if step % 2 == 0 else 0.055
                _add_hat(left, right, t_bar + step * beat * 0.5, amp * energy, rng, pan=-0.3 + 0.6 * (step % 2))
            # Crystalline 3-over-4 mathematical arpeggio
            for step in range(8):
                n_midi = chord[(step * 3 + bar) % len(chord)] + (12 if step % 3 != 0 else 24)
                _add_note(left, right, t_bar + step * beat * 0.5, beat * 0.36, _midi_to_hz(n_midi), 0.115 * energy, pan=-0.4 + 0.8 * ((step % 3) / 2.0), timbre="bell")
            _add_note(left, right, t_bar, beat * 1.9, _midi_to_hz(chord[0] - 12), 0.16 * energy, timbre="bass")
            _add_note(left, right, t_bar + 2.0 * beat, beat * 1.8, _midi_to_hz(chord[0] - 12), 0.14 * energy, timbre="bass")

    # 柔和淡入淡出与峰值归一化（-2 dB 安全余量，不盖住人声）
    fade_in = int(0.8 * PRESET_SR)
    fade_out = int(1.6 * PRESET_SR)
    left[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    right[:fade_in] *= np.linspace(0.0, 1.0, fade_in, dtype=np.float32)
    left[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)
    right[-fade_out:] *= np.linspace(1.0, 0.0, fade_out, dtype=np.float32)

    peak = max(float(np.max(np.abs(left))), float(np.max(np.abs(right))), 1e-6)
    scale = 0.78 / peak
    stereo = np.stack([left * scale, right * scale], axis=1)
    pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(PRESET_SR)
        wf.writeframes(pcm.tobytes())
    return output_path


def _load_index() -> dict[str, dict[str, Any]]:
    if not BGM_INDEX_PATH.exists():
        return {}
    try:
        data = json.loads(BGM_INDEX_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def _save_index(index: dict[str, dict[str, Any]]) -> None:
    BGM_INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    BGM_INDEX_PATH.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _bgm_search_dirs() -> list[Path]:
    """BGM 文件的候选搜索目录（预设 → 上传 → BGM 根目录）。"""
    return [BGM_PRESETS_DIR, BGM_UPLOADS_DIR, TEMPLATES_ROOT / "bgm"]


def resolve_bgm_path(entry: dict[str, Any] | None, *, prefer_original: bool = False) -> Path | None:
    """把 BGM 条目（音乐库索引项或模版内嵌的 ``bgm``）解析成一个**真实存在**的文件路径。

    索引项与 ``templates/library/*.json`` 里写的都是入库当时的**绝对路径**。工程目录
    改名或整体搬迁后，这些绝对路径会集体悬空，模版渲染随即在 ffmpeg 处报
    ``No such file or directory``。这里按顺序自愈解析：

    1. 条目里记录的绝对路径仍然有效 → 原样返回（正常安装零行为变化）；
    2. 否则在 ``templates/bgm``（presets / uploads / 根目录）下按**同名文件**重新定位；
    3. 仍找不到 → 返回 ``None``，由调用方抛出显式错误（绝不返回不存在的路径）。

    ``prefer_original=True`` 时**只**解析 ``originalPath``（用于「含人声原音」的读取与
    分离入口）：不得回退到 ``path``，否则会把纯伴奏当成原音静默返回。

    本函数**纯只读**：不写索引、不改条目、不创建文件，可安全用于只读接口。
    """
    if not isinstance(entry, dict):
        return None
    keys = ("originalPath",) if prefer_original else ("path", "originalPath")
    for key in keys:
        raw = entry.get(key)
        if not raw:
            continue
        candidate = Path(str(raw))
        if candidate.exists():
            return candidate

    name_keys = keys if prefer_original else ("filename",) + keys
    names: list[str] = []
    for key in name_keys:
        raw = entry.get(key)
        if not raw:
            continue
        name = Path(str(raw)).name
        if name and name not in names:
            names.append(name)
    for directory in _bgm_search_dirs():
        for name in names:
            candidate = directory / name
            if candidate.exists():
                return candidate
    return None


def ensure_preset_bgms() -> list[dict[str, Any]]:
    """确保 4 首多风格预设 BGM 均已合成并完成真实音频分析。"""
    BGM_PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    index = _load_index()
    changed = False

    for spec in PRESET_SPECS:
        bgm_id = spec["id"]
        wav_path = BGM_PRESETS_DIR / f"{bgm_id}.wav"
        if not wav_path.exists():
            synthesize_preset_wav(spec, wav_path)
            changed = True
        existing = index.get(bgm_id)
        if not existing or not existing.get("analysis") or not Path(existing.get("path", "")).exists():
            analysis = analyze_audio_file(wav_path)
            index[bgm_id] = {
                "id": bgm_id,
                "title": spec["title"],
                "subtitle": spec["subtitle"],
                "genre": spec["genre"],
                "mood": spec["mood"],
                "domain": spec["domain"],
                "color": spec["color"],
                "isPreset": True,
                "filename": wav_path.name,
                "path": str(wav_path),
                "createdAt": existing.get("createdAt") if existing else int(time.time()),
                "analysis": analysis,
            }
            changed = True

    # 清理已失效的上传记录（解析器能在 templates/bgm 下按同名文件找回的不算失效，
    # 避免工程目录改名/搬迁后把仍然可用的上传音频从索引里误删）
    stale = [
        k for k, v in index.items()
        if not v.get("isPreset") and resolve_bgm_path(v) is None
    ]
    for k in stale:
        del index[k]
        changed = True

    # 自动扫描 uploads/ 中已存在但未登记到 index.json 的本地音频/分离伴奏（如目录迁移后找回历史分离音乐）
    indexed_files = {
        Path(str(v.get("path") or "")).name
        for v in index.values()
        if v.get("path")
    } | {
        Path(str(v.get("originalPath") or "")).name
        for v in index.values()
        if v.get("originalPath")
    }
    for fpath in sorted(BGM_UPLOADS_DIR.iterdir()):
        if not fpath.is_file() or fpath.suffix.lower() not in AUDIO_EXTS:
            continue
        if fpath.name in indexed_files or fpath.stem.endswith("_orig"):
            continue
        m = re.match(r"^((?:upload|acc)-[a-zA-Z0-9]+)_(.+?)(?:_acc)?$", fpath.stem)
        rec_id = m.group(1) if m else f"upload-{uuid.uuid4().hex[:10]}"
        if rec_id in index:
            continue
        is_acc = fpath.stem.endswith("_acc")
        raw_title = (m.group(2) if m else fpath.stem).replace("_", " ").strip()[:36] or fpath.stem[:36]
        orig_candidate = BGM_UPLOADS_DIR / f"{fpath.stem[:-4]}_orig.wav" if is_acc else None
        has_orig = bool(orig_candidate and orig_candidate.is_file())
        try:
            analysis = analyze_audio_file(fpath)
        except Exception:
            continue
        index[rec_id] = {
            "id": rec_id,
            "title": f"{raw_title}（纯伴奏）" if is_acc and "伴奏" not in raw_title else raw_title,
            "subtitle": f"{'已分离纯伴奏' if is_acc else '用户上传音频'} · {analysis['bpm']} BPM · {analysis['duration']}s",
            "genre": "伴奏分离" if is_acc else "自定义上传",
            "mood": "focused",
            "domain": "general",
            "color": "#4ECDC4" if is_acc else "#E3B35A",
            "isPreset": False,
            "isAccompaniment": is_acc,
            "sourceType": "video" if has_orig else "audio",
            "filename": fpath.name,
            "path": str(fpath),
            "originalPath": str(orig_candidate) if has_orig else None,
            "createdAt": int(fpath.stat().st_mtime),
            "analysis": analysis,
        }
        indexed_files.add(fpath.name)
        changed = True

    if changed:
        _save_index(index)

    return list_bgms()


def list_bgms() -> list[dict[str, Any]]:
    index = _load_index()
    items = list(index.values())
    items.sort(key=lambda x: (0 if x.get("isPreset") else 1, -int(x.get("createdAt", 0))))
    return items


def get_bgm(bgm_id: str) -> dict[str, Any] | None:
    index = _load_index()
    return index.get(bgm_id)


def save_uploaded_bgm(
    filename: str,
    data: bytes,
    title: str = "",
    genre: str = "",
    *,
    separate_vocals: bool | None = None,
    engine: str = "auto",
) -> dict[str, Any]:
    """保存用户上传的音频或视频（支持自动剥离人声提取纯伴奏）并立即做真实 BPM / 节拍 / 能量段落分析。"""
    BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower()
    is_video = ext in VIDEO_EXTS
    if ext not in AUDIO_EXTS and not is_video:
        raise ValueError(
            f"不支持的文件格式：{ext or '未知'}（请上传音频 MP3/WAV/M4A/OGG 或视频 MP4/MOV/WebM/MKV）"
        )
    if len(data) < 1024:
        raise ValueError("上传的文件过小或为空")
    max_bytes = 160 * 1024 * 1024 if is_video else 50 * 1024 * 1024
    if len(data) > max_bytes:
        raise ValueError(f"文件大小超过限制（上限 {max_bytes // (1024 * 1024)}MB）")

    # 视频默认开启伴奏分离；音频按用户勾选决定
    do_separate = is_video if separate_vocals is None else bool(separate_vocals)

    bgm_id = f"upload-{uuid.uuid4().hex[:10]}"
    safe_stem = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff_-]+", "_", Path(filename).stem).strip("_")[:40] or "bgm"
    sep_info: dict[str, Any] | None = None
    orig_wav: Path | None = None

    if do_separate or is_video:
        dest = BGM_UPLOADS_DIR / f"{bgm_id}_{safe_stem}{'_acc' if do_separate else ''}.wav"
        with tempfile.TemporaryDirectory(prefix="bgm_upload_") as tmp_dir:
            src_tmp = Path(tmp_dir) / f"input{ext}"
            src_tmp.write_bytes(data)
            try:
                if do_separate:
                    orig_wav = BGM_UPLOADS_DIR / f"{bgm_id}_{safe_stem}_orig.wav"
                    sep_info = separate_accompaniment(
                        src_tmp, dest, engine=engine, keep_original_wav=orig_wav
                    )
                else:
                    extract_raw_stereo_wav(src_tmp, dest)
            except Exception:
                if dest.exists():
                    dest.unlink()
                if orig_wav and orig_wav.exists():
                    orig_wav.unlink()
                raise
    else:
        dest = BGM_UPLOADS_DIR / f"{bgm_id}_{safe_stem}{ext}"
        dest.write_bytes(data)

    try:
        analysis = analyze_audio_file(dest)
    except Exception:
        if dest.exists():
            dest.unlink()
        if orig_wav and orig_wav.exists():
            orig_wav.unlink()
        raise

    base_title = title.strip() or Path(filename).stem[:34]
    final_title = f"{base_title}（纯伴奏）" if do_separate and "伴奏" not in base_title else base_title
    default_genre = "视频提取伴奏" if (is_video and do_separate) else ("伴奏分离" if do_separate else ("视频原音" if is_video else "自定义上传"))

    entry: dict[str, Any] = {
        "id": bgm_id,
        "title": final_title,
        "subtitle": (
            f"{sep_info['engineLabel']} · 人声衰减 {sep_info['vocalReductionDb']} dB · {analysis['bpm']} BPM"
            if sep_info
            else f"{'视频提取音轨' if is_video else '用户上传音频'} · {analysis['bpm']} BPM · {analysis['duration']}s"
        ),
        "genre": genre.strip() or default_genre,
        "mood": "focused",
        "domain": "general",
        "color": "#4ECDC4" if do_separate else "#E3B35A",
        "isPreset": False,
        "isAccompaniment": do_separate,
        "sourceType": "video" if is_video else "audio",
        "separation": sep_info,
        "filename": dest.name,
        "path": str(dest),
        "originalPath": str(orig_wav) if orig_wav and orig_wav.exists() else None,
        "createdAt": int(time.time()),
        "analysis": analysis,
    }
    index = _load_index()
    index[bgm_id] = entry
    _save_index(index)
    return entry


def separate_existing_bgm(bgm_id: str, engine: str = "auto") -> dict[str, Any]:
    """对音乐库中已有的带人声音轨执行伴奏分割，生成新的纯净伴奏条目并重新分析节拍。"""
    source = get_bgm(bgm_id)
    if not source:
        raise ValueError(f"找不到背景音乐：{bgm_id}")
    if source.get("originalPath"):
        # 条目明确声明了「含人声原音」就只认原音：解析不到必须显式报错，
        # 绝不静默改用纯伴奏（那会把已经分离过的音轨再分离一次，属于静默降级）
        src_path = resolve_bgm_path(source, prefer_original=True)
    else:
        src_path = resolve_bgm_path(source)
    if src_path is None:
        raise FileNotFoundError(
            f"音频文件不存在：{source.get('originalPath') or source.get('path')}"
            "（工程目录搬迁后请重新上传该音频）"
        )

    BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    new_id = f"acc-{uuid.uuid4().hex[:10]}"
    safe_stem = re.sub(r"[^A-Za-z0-9\u4e00-\u9fff_-]+", "_", Path(source["filename"]).stem).strip("_")[:34] or "bgm"
    dest = BGM_UPLOADS_DIR / f"{new_id}_{safe_stem}_acc.wav"
    orig_wav = BGM_UPLOADS_DIR / f"{new_id}_{safe_stem}_orig.wav"

    try:
        sep_info = separate_accompaniment(src_path, dest, engine=engine, keep_original_wav=orig_wav)
        analysis = analyze_audio_file(dest)
    except Exception:
        if dest.exists():
            dest.unlink()
        if orig_wav.exists():
            orig_wav.unlink()
        raise

    clean_name = re.sub(r"（(提取音轨|纯伴奏)）$", "", source["title"]).strip()
    entry: dict[str, Any] = {
        "id": new_id,
        "title": f"{clean_name[:30]}（纯伴奏）",
        "subtitle": f"{sep_info['engineLabel']} · 人声衰减 {sep_info['vocalReductionDb']} dB · {analysis['bpm']} BPM",
        "genre": "伴奏分离",
        "mood": source.get("mood", "focused"),
        "domain": source.get("domain", "general"),
        "color": "#4ECDC4",
        "isPreset": False,
        "isAccompaniment": True,
        "sourceType": source.get("sourceType", "audio"),
        "separation": sep_info,
        "filename": dest.name,
        "path": str(dest),
        "originalPath": str(orig_wav) if orig_wav.exists() else None,
        "createdAt": int(time.time()),
        "analysis": analysis,
    }
    index = _load_index()
    index[new_id] = entry
    _save_index(index)
    return entry
