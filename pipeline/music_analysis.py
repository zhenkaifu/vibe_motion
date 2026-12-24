#!/usr/bin/env python3
"""真实音频信号分析：提取时长、波形包络、BPM、节拍网格、能量曲线与音乐段落。"""
from __future__ import annotations

import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave
from typing import Any

import numpy as np

ANALYSIS_SR = 22050
HOP_LENGTH = 512
FRAME_SIZE = 1024


def ensure_ffmpeg() -> None:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("未找到 ffmpeg，无法解码或分析音频文件")


def decode_audio_mono(audio_path: Path, sample_rate: int = ANALYSIS_SR) -> np.ndarray:
    """用 ffmpeg 将任意常见音频格式解码为单声道 float32 数组 [-1, 1]。"""
    ensure_ffmpeg()
    if not audio_path.exists():
        raise FileNotFoundError(f"找不到音频文件：{audio_path}")
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_wav = Path(tmp.name)
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(audio_path),
                "-ar", str(sample_rate),
                "-ac", "1",
                "-c:a", "pcm_s16le",
                str(tmp_wav),
            ],
            check=True,
        )
        with wave.open(str(tmp_wav), "rb") as wf:
            raw = wf.readframes(wf.getnframes())
    finally:
        if tmp_wav.exists():
            tmp_wav.unlink()
    if not raw:
        raise RuntimeError(f"音频解码后为空：{audio_path}")
    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return samples


def convert_to_render_bgm(audio_path: Path, output_wav: Path, sample_rate: int = 48000) -> Path:
    """将任意音频转换为 Remotion 渲染使用的 48kHz 立体声 WAV。

    源文件不存在时必须抛**可读的中文错误**：ffmpeg 在这种情况下的退出码是
    254（``-2``，即 ENOENT）且 stderr 为空，直接 ``check=True`` 只会冒出
    ``Command [...] returned non-zero exit status 254``，完全看不出是「BGM 源文件
    失联」——这正是「模版/工程目录搬迁后无法出片」最典型的报错形态。

    除直接校验 ``audio_path`` 外，这里还会按**文件名**在 ``templates/bgm`` 下把悬空
    的旧绝对路径自愈回本仓库内的同名音频：``templates/library/*.json`` 里存的是入库
    当时的绝对路径，工程目录改名/搬迁后它们会集体悬空。这样即便模版数据早于仓库
    搬迁，也能落在真实文件上，而不是在 ffmpeg 处炸出一个只有退出码 254 的哑错误。
    """
    audio_path = Path(audio_path)
    output_wav = Path(output_wav)
    ensure_ffmpeg()
    if not audio_path.is_file():
        healed = _heal_bgm_source(audio_path)
        if healed is None:
            raise FileNotFoundError(
                f"背景音乐源文件不存在：{audio_path}"
                "（模版/工程目录搬迁后绝对路径会悬空，请在音乐库重新上传该音频或为模版替换 BGM）"
            )
        audio_path = healed
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(audio_path),
                "-ar", str(sample_rate),
                "-ac", "2",
                "-c:a", "pcm_s16le",
                str(output_wav),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except subprocess.CalledProcessError as exc:
        detail = ((exc.stderr or "") + (exc.stdout or "")).strip()[-400:]
        raise RuntimeError(
            f"BGM 转码失败（ffmpeg 返回码 {exc.returncode}）：{audio_path}"
            + (f"；ffmpeg 输出：{detail}" if detail else "")
        ) from exc
    return output_wav


def _heal_bgm_source(audio_path: Path) -> Path | None:
    """把悬空的 BGM 绝对路径按**同名文件**在 ``templates/bgm`` 下找回真实路径。

    纯只读：不创建文件、不改写条目；定位不到时返回 ``None``（由调用方显式报错）。
    ``music_library`` 属可选依赖，导入失败时静默降级为「无法自愈」。
    """
    try:
        try:
            from .music_library import resolve_bgm_path
        except ImportError:
            from music_library import resolve_bgm_path
    except ImportError:
        return None
    try:
        candidate = resolve_bgm_path({"path": str(audio_path), "filename": audio_path.name})
    except Exception:
        # 自愈只是兜底增强：任何异常都不得掩盖调用方那句可读的中文报错。
        return None
    return Path(candidate) if candidate else None


def _frame_signal(samples: np.ndarray, frame_size: int = FRAME_SIZE, hop: int = HOP_LENGTH) -> np.ndarray:
    if len(samples) < frame_size:
        padded = np.pad(samples, (0, frame_size - len(samples)))
        return padded[None, :]
    num_frames = 1 + (len(samples) - frame_size) // hop
    strides = (samples.strides[0] * hop, samples.strides[0])
    return np.lib.stride_tricks.as_strided(samples, shape=(num_frames, frame_size), strides=strides).copy()


def _compute_stft_features(samples: np.ndarray, sr: int = ANALYSIS_SR) -> tuple[np.ndarray, np.ndarray, float]:
    """计算频谱通量（onset envelope）、逐帧 RMS 能量和平均频谱质心（明亮度 0-1）。"""
    frames = _frame_signal(samples, FRAME_SIZE, HOP_LENGTH)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    window = np.hanning(FRAME_SIZE).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(frames * window, axis=1))
    # 压缩幅值增强打击乐瞬态
    log_spec = np.log1p(10.0 * spectrum)
    diff = np.diff(log_spec, axis=0, prepend=log_spec[:1])
    onset = np.maximum(0.0, diff).mean(axis=1)
    # 局部均值归一化
    if len(onset) > 15:
        kernel = np.ones(15, dtype=np.float32) / 15.0
        local_mean = np.convolve(onset, kernel, mode="same")
        onset = np.maximum(0.0, onset - local_mean * 0.75)
    max_onset = float(np.max(onset)) if len(onset) else 0.0
    if max_onset > 1e-6:
        onset = onset / max_onset

    freqs = np.fft.rfftfreq(FRAME_SIZE, d=1.0 / sr)
    spec_sum = np.sum(spectrum, axis=1) + 1e-9
    centroid = np.sum(spectrum * freqs[None, :], axis=1) / spec_sum
    brightness = float(np.clip(np.mean(centroid) / (sr * 0.28), 0.0, 1.0))
    return onset, rms, brightness


def _estimate_bpm_and_beats(
    onset: np.ndarray, duration: float, sr: int = ANALYSIS_SR, hop: int = HOP_LENGTH
) -> tuple[float, list[float], list[float]]:
    """通过自相关 + 节拍相位对齐估计 BPM、全曲节拍点与 4/4 小节强拍。"""
    fps_env = sr / hop
    if len(onset) < 32 or duration < 3.0:
        bpm = 100.0
        period = 60.0 / bpm
        beats = [round(t, 3) for t in np.arange(0.0, duration, period)]
        return bpm, beats, beats[::4]

    centered = onset - float(np.mean(onset))
    n = len(centered)
    fft_size = 1 << (2 * n - 1).bit_length()
    spec = np.fft.rfft(centered, n=fft_size)
    ac = np.fft.irfft(spec * np.conj(spec), n=fft_size)[:n]

    min_bpm, max_bpm = 72.0, 156.0
    min_lag = max(1, int(round(fps_env * 60.0 / max_bpm)))
    max_lag = min(n - 1, int(round(fps_env * 60.0 / min_bpm)))
    if max_lag <= min_lag:
        bpm = 108.0
    else:
        lags = np.arange(min_lag, max_lag + 1)
        bpms = 60.0 * fps_env / lags
        # 温和的听觉先验（偏向 108 BPM 附近），避免倍速/半速误判
        prior = np.exp(-0.5 * ((np.log2(bpms / 112.0)) / 0.55) ** 2)
        # 结合谐波加权（基频 + 2倍周期）
        scores = np.zeros(len(lags), dtype=np.float64)
        for idx, lag in enumerate(lags):
            score = max(0.0, float(ac[lag]))
            if lag * 2 < n:
                score += 0.45 * max(0.0, float(ac[lag * 2]))
            if lag * 4 < n:
                score += 0.2 * max(0.0, float(ac[lag * 4]))
            scores[idx] = score * prior[idx]
        best_idx = int(np.argmax(scores))
        best_lag = int(lags[best_idx])
        # 抛物线插值提高 BPM 精度
        if 0 < best_idx < len(scores) - 1:
            y0, y1, y2 = scores[best_idx - 1], scores[best_idx], scores[best_idx + 1]
            denom = y0 - 2.0 * y1 + y2
            delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-9 else 0.0
            refined_lag = best_lag + float(np.clip(delta, -0.5, 0.5))
        else:
            refined_lag = float(best_lag)
        bpm = round(float(np.clip(60.0 * fps_env / refined_lag, min_bpm, max_bpm)), 1)

    beat_period = 60.0 / bpm
    # 寻找最贴合 onset 峰值的起始相位
    phase_steps = 24
    best_phase = 0.0
    best_phase_score = -1.0
    for step in range(phase_steps):
        phase = beat_period * (step / phase_steps)
        times = np.arange(phase, duration, beat_period)
        indices = np.clip(np.round(times * fps_env).astype(int), 0, len(onset) - 1)
        score = float(np.sum(onset[indices]))
        if score > best_phase_score:
            best_phase_score = score
            best_phase = phase

    beats_arr = np.arange(best_phase, max(beat_period, duration - 0.05), beat_period)
    beats = [round(float(t), 3) for t in beats_arr]

    # 选择 4 拍中最强的一拍作为小节第一拍（downbeat）
    if len(beats) >= 8:
        downbeat_offset = 0
        best_bar_score = -1.0
        for offset in range(4):
            bar_times = beats_arr[offset::4]
            indices = np.clip(np.round(bar_times * fps_env).astype(int), 0, len(onset) - 1)
            score = float(np.mean(onset[indices])) if len(indices) else 0.0
            if score > best_bar_score:
                best_bar_score = score
                downbeat_offset = offset
        downbeats = [round(float(t), 3) for t in beats_arr[downbeat_offset::4]]
    else:
        downbeats = beats[::4] if beats else [0.0]

    if not downbeats or downbeats[0] > 0.4:
        downbeats = [0.0] + downbeats

    return bpm, beats, downbeats


def _downsample_curve(values: np.ndarray, points: int = 160) -> list[float]:
    if len(values) == 0:
        return [0.0] * points
    max_val = float(np.max(values))
    norm = values / max_val if max_val > 1e-6 else values
    if len(norm) <= points:
        x_old = np.linspace(0.0, 1.0, len(norm))
        x_new = np.linspace(0.0, 1.0, points)
        interp = np.interp(x_new, x_old, norm)
        return [round(float(v), 4) for v in interp]
    chunks = np.array_split(norm, points)
    return [round(float(np.max(c)), 4) for c in chunks]


def _detect_sections(
    rms: np.ndarray,
    duration: float,
    downbeats: list[float],
    target_sections: int | None = None,
) -> list[dict[str, Any]]:
    """根据能量变化与小节强拍边界，将音乐切分为 4–6 个对齐节拍的叙事段落。"""
    if target_sections is None:
        # 让每幕平均保持在 9–14 秒的紧凑短视频节奏（2-3 分钟长曲自动拆成 10-12 幕，不再拖成 30 秒一幕）
        target_sections = max(4, min(12, int(round(duration / 12.0))))
    target_sections = max(3, min(12, target_sections))

    fps_env = ANALYSIS_SR / HOP_LENGTH
    max_rms = float(np.max(rms)) if len(rms) else 1.0
    norm_rms = rms / max_rms if max_rms > 1e-6 else rms

    # 候选切点为小节强拍（排除太靠近开头或结尾的点）
    min_gap = max(4.5, duration / (target_sections * 1.55))
    candidates = [t for t in downbeats if min_gap * 0.7 <= t <= duration - min_gap * 0.7]

    # 对每个候选强拍计算前后能量跳变幅度作为结构边界得分
    scored: list[tuple[float, float]] = []
    win = max(1, int(round(2.5 * fps_env)))
    for t in candidates:
        idx = int(np.clip(round(t * fps_env), 0, len(norm_rms) - 1))
        before = float(np.mean(norm_rms[max(0, idx - win):max(1, idx)]))
        after = float(np.mean(norm_rms[idx:min(len(norm_rms), idx + win)]))
        contrast = abs(after - before)
        scored.append((t, contrast))

    # 结合理想均匀分布 + 能量变化峰值选取 target_sections - 1 个切点
    cuts: list[float] = [0.0]
    needed = target_sections - 1
    for i in range(1, needed + 1):
        ideal = duration * (i / target_sections)
        prev_cut = cuts[-1]
        best_t = ideal
        best_score = -1e9
        for t, contrast in scored:
            if t <= prev_cut + min_gap * 0.72:
                continue
            remaining_needed = needed - i
            if duration - t < min_gap * 0.72 * (remaining_needed + 1):
                continue
            dist_penalty = abs(t - ideal) / max(1.0, duration / target_sections)
            score = contrast * 1.8 - dist_penalty * 0.9
            if score > best_score:
                best_score = score
                best_t = t
        # 若没有合适候选，回退到最接近理想点的强拍
        if best_score < -1e8 and downbeats:
            valid = [t for t in downbeats if prev_cut + 3.0 <= t <= duration - 3.0]
            if valid:
                best_t = min(valid, key=lambda x: abs(x - ideal))
        cuts.append(round(float(best_t), 3))
    cuts.append(round(float(duration), 3))

    # 计算每段平均能量并分配音乐角色
    raw_sections: list[dict[str, Any]] = []
    for idx in range(len(cuts) - 1):
        start_s = cuts[idx]
        end_s = cuts[idx + 1]
        i0 = int(np.clip(round(start_s * fps_env), 0, max(0, len(norm_rms) - 1)))
        i1 = int(np.clip(round(end_s * fps_env), i0 + 1, len(norm_rms)))
        energy = float(np.mean(norm_rms[i0:i1])) if i1 > i0 else 0.5
        raw_sections.append({
            "index": idx,
            "startSec": round(start_s, 2),
            "endSec": round(end_s, 2),
            "durationSec": round(end_s - start_s, 2),
            "energy": round(energy, 3),
        })

    # 识别高潮段（中间能量最高的段落）
    mid_indices = list(range(1, max(2, len(raw_sections) - 1)))
    climax_idx = max(mid_indices, key=lambda i: raw_sections[i]["energy"]) if mid_indices else 0

    for idx, sec in enumerate(raw_sections):
        if idx == 0:
            role = "intro"
            label = "引入 / 破题"
        elif idx == len(raw_sections) - 1:
            role = "outro"
            label = "收束 / 总结"
        elif idx == climax_idx:
            role = "climax"
            label = "高潮 / 核心揭示"
        elif idx < climax_idx:
            role = "build"
            label = "推进 / 铺垫"
        else:
            role = "explain"
            label = "展开 / 深化"
        sec["role"] = role
        sec["label"] = label
    return raw_sections


def _infer_mood_tags(bpm: float, brightness: float, rhythmic_density: float, avg_energy: float) -> list[str]:
    tags: list[str] = []
    if bpm >= 116:
        tags.append("快节奏")
    elif bpm <= 92:
        tags.append("舒缓沉浸")
    else:
        tags.append("中速律动")

    if brightness >= 0.42:
        tags.append("清澈明亮")
    elif brightness <= 0.24:
        tags.append("深沉史诗")
    else:
        tags.append("温暖均衡")

    if rhythmic_density >= 0.22:
        tags.append("强卡点鼓点")
    else:
        tags.append("柔和氛围推进")

    if avg_energy >= 0.52:
        tags.append("高能量")
    return tags


def analyze_audio_file(audio_path: Path, target_sections: int | None = None) -> dict[str, Any]:
    """完整分析一首背景音乐，返回供前端可视化与 AI 模版设计使用的结构化数据。"""
    samples = decode_audio_mono(audio_path, ANALYSIS_SR)
    duration = round(len(samples) / ANALYSIS_SR, 2)
    onset, rms, brightness = _compute_stft_features(samples, ANALYSIS_SR)
    bpm, beats, downbeats = _estimate_bpm_and_beats(onset, duration, ANALYSIS_SR, HOP_LENGTH)
    waveform = _downsample_curve(np.abs(samples), points=180)
    energy_curve = _downsample_curve(rms, points=90)
    sections = _detect_sections(rms, duration, downbeats, target_sections=target_sections)

    rhythmic_density = round(float(np.mean(onset > 0.28)), 3) if len(onset) else 0.15
    avg_energy = round(float(np.mean(energy_curve)), 3) if energy_curve else 0.5
    mood_tags = _infer_mood_tags(bpm, brightness, rhythmic_density, avg_energy)

    return {
        "duration": duration,
        "bpm": bpm,
        "beatIntervalSec": round(60.0 / bpm, 3),
        "barIntervalSec": round(240.0 / bpm, 3),
        "beatCount": len(beats),
        "beats": beats,
        "downbeats": downbeats,
        "waveform": waveform,
        "energyCurve": energy_curve,
        "sections": sections,
        "brightness": round(brightness, 3),
        "rhythmicDensity": rhythmic_density,
        "avgEnergy": avg_energy,
        "moodTags": mood_tags,
    }


def snap_to_nearest_beat(target_sec: float, beats: list[float], max_shift: float = 0.85) -> float:
    """将目标时间点吸附到最近的音乐节拍（如果距离在容差内）。"""
    if not beats:
        return round(target_sec, 3)
    nearest = min(beats, key=lambda b: abs(b - target_sec))
    if abs(nearest - target_sec) <= max_shift:
        return round(nearest, 3)
    return round(target_sec, 3)


def next_downbeat_after(min_sec: float, downbeats: list[float], beat_interval: float) -> float:
    """找到不早于 min_sec 的下一个音乐强拍；若超出曲长则按小节周期自然延展。"""
    for db in downbeats:
        if db >= min_sec - 0.08:
            return round(db, 3)
    bar = max(1.0, beat_interval * 4.0)
    last = downbeats[-1] if downbeats else 0.0
    steps = math.ceil(max(0.0, min_sec - last) / bar)
    return round(last + steps * bar, 3)


def next_beat_after(min_sec: float, beats: list[float], beat_interval: float, max_extra: float = 0.68) -> float:
    """找到不早于 min_sec 的下一个单拍（最多延展 max_extra 秒），兼顾踩拍切镜与零无声冷场。"""
    step = max(0.35, beat_interval)
    for b in beats:
        if b >= min_sec - 0.05:
            if b - min_sec <= max_extra:
                return round(b, 3)
            break
    if beats and min_sec > beats[-1]:
        steps = math.ceil((min_sec - beats[-1]) / step)
        cand = beats[-1] + steps * step
        if cand - min_sec <= max_extra:
            return round(cand, 3)
    return round(min_sec, 3)
