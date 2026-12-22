#!/usr/bin/env python3
"""参考视频拆解器：支持本地上传与链接下载，提取真实切镜点、配色板、关键帧与音轨节拍分析。"""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from typing import Any

import numpy as np

try:
    from .generate import ROOT
    from .music_analysis import analyze_audio_file, ensure_ffmpeg
    from .music_library import BGM_UPLOADS_DIR, _load_index, _save_index
    from .vocal_separator import extract_raw_stereo_wav, separate_accompaniment
except ImportError:
    from generate import ROOT
    from music_analysis import analyze_audio_file, ensure_ffmpeg
    from music_library import BGM_UPLOADS_DIR, _load_index, _save_index
    from vocal_separator import extract_raw_stereo_wav, separate_accompaniment

REFERENCES_DIR = ROOT / "templates" / "references"
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


def has_yt_dlp() -> bool:
    if shutil.which("yt-dlp"):
        return True
    try:
        res = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return res.returncode == 0
    except Exception:
        return False


def _yt_dlp_cmd() -> list[str]:
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    return [sys.executable, "-m", "yt_dlp"]


def probe_video(video_path: Path) -> dict[str, Any]:
    """用 ffprobe 获取视频分辨率、帧率、时长与音轨信息。"""
    ensure_ffmpeg()
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise RuntimeError("未找到 ffprobe，请确认已完整安装 ffmpeg")
    res = subprocess.run(
        [
            ffprobe, "-v", "error",
            "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
            "-of", "json",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(res.stdout or "{}")
    duration = float(info.get("format", {}).get("duration") or 0.0)
    width, height, fps = 1920, 1080, 30.0
    has_audio = False
    has_video = False
    for st in info.get("streams", []):
        ctype = st.get("codec_type")
        if ctype == "video" and not has_video:
            has_video = True
            width = int(st.get("width") or 1920)
            height = int(st.get("height") or 1080)
            rate_str = str(st.get("r_frame_rate") or "30/1")
            if "/" in rate_str:
                num, den = rate_str.split("/", 1)
                fps = float(num) / max(1.0, float(den))
            else:
                fps = float(rate_str)
        elif ctype == "audio":
            has_audio = True
    if not has_video or duration <= 0.5:
        raise ValueError("无法识别有效的视频流，请上传正常的 MP4/MOV/WebM 视频")
    return {
        "duration": round(duration, 2),
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "orientation": "landscape" if width >= height else "portrait",
        "hasAudio": has_audio,
    }


def detect_scene_cuts(video_path: Path, duration: float, threshold: float = 0.28) -> list[float]:
    """用 ffmpeg 画面变化检测提取真实镜头切换时间点（秒）。"""
    def _run(th: float) -> list[float]:
        cmd = [
            "ffmpeg", "-v", "info",
            "-i", str(video_path),
            "-vf", f"select='gt(scene,{th})',showinfo",
            "-f", "null", "-",
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        pts = [float(m) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", res.stderr)]
        # 过滤过于接近（<0.8s）的连续抖动切点
        cleaned: list[float] = []
        for t in sorted(pts):
            if t < 0.8 or t > duration - 0.8:
                continue
            if not cleaned or t - cleaned[-1] >= 0.85:
                cleaned.append(round(t, 2))
        return cleaned

    cuts = _run(threshold)
    if len(cuts) < 2 and duration >= 8.0:
        cuts = _run(0.16)
    return cuts


def _rgb_to_hex(rgb: np.ndarray) -> str:
    r, g, b = [int(np.clip(round(float(x)), 0, 255)) for x in rgb]
    return f"#{r:02X}{g:02X}{b:02X}"


def _compute_drawing_metrics(frames_rgb: list[np.ndarray], motion_deltas: list[float]) -> dict[str, Any]:
    """用纯 numpy 对关键帧做 CV 绘画技法分析：线条密度、留白率、构图重心、上色平坦度与动效特征。"""
    if not frames_rgb:
        return {
            "lineDensity": 0.25,
            "negativeSpaceRatio": 0.48,
            "colorFlatness": 0.55,
            "edgeSharpness": 0.5,
            "motionIntensity": 0.25,
            "focalLayout": "center",
            "drawingStyle": "黑金线条与半透明色块层次",
            "layeringStyle": "背景大面积留白 + 中景半透明色块(wash) + 前景细腻描边(stroke)",
            "animationStyle": "渐进描边绘制(draw) + 轻柔镜头推拉",
            "recommendedMedium": "diagram",
        }

    edge_densities: list[float] = []
    neg_spaces: list[float] = []
    flatnesses: list[float] = []
    sharpnesses: list[float] = []
    grid_energy = np.zeros((3, 3), dtype=np.float64)

    for img in frames_rgb:
        # img shape: (H, W, 3) float32 in [0, 255]
        gray = (0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]) / 255.0
        # Sobel 近似梯度检测线条与边缘
        gx = np.abs(gray[:, 2:] - gray[:, :-2])[1:-1, :]
        gy = np.abs(gray[2:, :] - gray[:-2, :])[:, 1:-1]
        grad = np.sqrt(gx * gx + gy * gy)

        edge_mask = grad > 0.12
        strong_edge = grad > 0.28
        edge_densities.append(float(np.mean(edge_mask)))
        neg_spaces.append(float(np.mean(grad < 0.045)))
        sharpnesses.append(float(np.mean(strong_edge) / max(1e-4, np.mean(edge_mask) + 0.02)))

        # 色彩平坦度（量化到 12 档后的前 5 主色覆盖率：越高越偏扁平矢量/手绘极简，越低越偏写实/厚涂）
        q = (img // 32).astype(np.int32)
        codes = q[:, :, 0] * 64 + q[:, :, 1] * 8 + q[:, :, 2]
        _, counts = np.unique(codes, return_counts=True)
        top5 = np.sort(counts)[-5:].sum() / max(1, codes.size)
        flatnesses.append(float(top5))

        # 3x3 空间构图能量分布
        h, w = grad.shape
        for r in range(3):
            for c in range(3):
                patch = grad[r * h // 3 : (r + 1) * h // 3, c * w // 3 : (c + 1) * w // 3]
                grid_energy[r, c] += float(np.mean(patch))

    line_density = round(float(np.mean(edge_densities)), 3)
    neg_space = round(float(np.mean(neg_spaces)), 3)
    flatness = round(float(np.mean(flatnesses)), 3)
    sharpness = round(float(np.mean(sharpnesses)), 3)
    motion_intensity = round(float(np.mean(motion_deltas)) if motion_deltas else 0.18, 3)

    # 判断构图重心偏好
    left_e = float(grid_energy[:, 0].sum())
    mid_e = float(grid_energy[:, 1].sum())
    right_e = float(grid_energy[:, 2].sum())
    total_e = max(1e-6, left_e + mid_e + right_e)
    if mid_e / total_e > 0.42:
        focal_layout = "center"
        layout_desc = "视觉重心居中聚焦，四周留白呼吸感强"
    elif abs(left_e - right_e) / total_e > 0.16:
        focal_layout = "left" if left_e > right_e else "right"
        layout_desc = "非对称单侧主体构图，另一侧预留文字与留白空间"
    elif neg_space < 0.35:
        focal_layout = "full"
        layout_desc = "满幅叙事构图，前中后景信息饱满"
    else:
        focal_layout = "split"
        layout_desc = "均衡分屏或对角呼应构图，适合对比与关系拆解"

    # 归纳绘画技法与推荐媒介
    if flatness >= 0.62 and line_density >= 0.12 and sharpness >= 0.30:
        drawing_style = "极简线条插画 / 白板或黑金手绘矢量风"
        layering_style = "高留白底色 + 干脆利落的纯描边路径(stroke) + 局部点缀色块"
        recommended_medium = "geometry" if neg_space > 0.52 else "diagram"
    elif flatness >= 0.58 and line_density < 0.12:
        drawing_style = "大色块扁平矢量 / 极简几何构成"
        layering_style = "几何实心块(fill) + 轻柔半透明光晕(wash) + 少量精细辅助线"
        recommended_medium = "geometry"
    elif sharpness < 0.25 or flatness < 0.45:
        drawing_style = "叙事绘画 / 渐变涂抹与光影层次感"
        layering_style = "多层半透明水彩/烟雾色块(wash)铺底 + 大轮廓剪影(path/polygon) + 局部高光描边"
        recommended_medium = "painting"
    else:
        drawing_style = "结构化动态信息图 / 科技矢量图解"
        layering_style = "清晰节点与连线(diagram) + 发光高光描边(stroke) + 层次化信息框"
        recommended_medium = "diagram"

    if motion_intensity < 0.08:
        animation_style = "克制渐进描边(draw) + 慢速推拉镜头，强调稳定阅读感"
    elif motion_intensity < 0.20:
        animation_style = "分步错峰入场(draw + fade) + 随节拍微推镜头，层次分明"
    else:
        animation_style = "强动效快节奏显现(rise + draw) + 镜头切换踩点，视觉冲击强"

    return {
        "lineDensity": line_density,
        "negativeSpaceRatio": neg_space,
        "colorFlatness": flatness,
        "edgeSharpness": sharpness,
        "motionIntensity": motion_intensity,
        "focalLayout": focal_layout,
        "layoutDescription": layout_desc,
        "drawingStyle": drawing_style,
        "layeringStyle": layering_style,
        "animationStyle": animation_style,
        "recommendedMedium": recommended_medium,
    }


def extract_visual_profile_and_keyframes(
    video_path: Path,
    duration: float,
    frames_dir: Path,
    sample_count: int = 6,
) -> dict[str, Any]:
    """抽帧提取主色板、明暗对比度、CV 绘画技法特征，并保存 4 张预览关键帧供前端展示。"""
    frames_dir.mkdir(parents=True, exist_ok=True)
    n_samples = max(4, min(8, sample_count))
    timestamps = [round(duration * (i + 0.5) / n_samples, 2) for i in range(n_samples)]

    pixels_list: list[np.ndarray] = []
    frames_2d: list[np.ndarray] = []
    motion_deltas: list[float] = []
    preview_files: list[str] = []

    def _grab_rgb(ts: float) -> np.ndarray | None:
        raw_cmd = [
            "ffmpeg", "-v", "error", "-ss", str(ts),
            "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale=96:54",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        res = subprocess.run(raw_cmd, capture_output=True, timeout=20)
        if res.returncode == 0 and len(res.stdout) >= 96 * 54 * 3:
            return np.frombuffer(res.stdout[: 96 * 54 * 3], dtype=np.uint8).reshape(54, 96, 3)
        return None

    for idx, ts in enumerate(timestamps):
        frame_img = _grab_rgb(ts)
        if frame_img is not None:
            pixels_list.append(frame_img.reshape(-1, 3))
            frames_2d.append(frame_img.astype(np.float32))
            # 采样 +0.35s 后的相邻帧，衡量画面动画活跃度
            if ts + 0.35 < duration:
                next_img = _grab_rgb(round(ts + 0.35, 2))
                if next_img is not None:
                    diff = np.mean(np.abs(next_img.astype(np.float32) - frame_img.astype(np.float32))) / 255.0
                    motion_deltas.append(float(diff))

        # 2) 保存最多 4 张缩略图给前端展示参考画面
        if idx < 4:
            thumb_name = f"frame_{idx + 1}.jpg"
            thumb_path = frames_dir / thumb_name
            subprocess.run(
                [
                    "ffmpeg", "-y", "-v", "error", "-ss", str(ts),
                    "-i", str(video_path),
                    "-frames:v", "1", "-vf", "scale=480:-2",
                    "-q:v", "4", str(thumb_path),
                ],
                capture_output=True,
                timeout=20,
            )
            if thumb_path.exists():
                preview_files.append(thumb_name)

    drawing_metrics = _compute_drawing_metrics(frames_2d, motion_deltas)

    if not pixels_list:
        return {
            "palette": ["#0B0E15", "#1F2636", "#E3B35A", "#EDF2F7"],
            "brightness": 0.35,
            "contrast": 0.45,
            "saturation": 0.35,
            "visualTone": "深色高对比",
            "drawing": drawing_metrics,
            "previewFrames": preview_files,
        }

    all_px = np.concatenate(pixels_list, axis=0).astype(np.float32)
    luma = (0.299 * all_px[:, 0] + 0.587 * all_px[:, 1] + 0.114 * all_px[:, 2]) / 255.0
    brightness = float(np.mean(luma))
    contrast = float(np.std(luma))
    max_c = np.max(all_px, axis=1)
    min_c = np.min(all_px, axis=1)
    sat = np.where(max_c > 1e-3, (max_c - min_c) / np.maximum(1.0, max_c), 0.0)
    saturation = float(np.mean(sat))

    dark_px = all_px[luma < np.percentile(luma, 25)]
    mid_px = all_px[(luma >= np.percentile(luma, 35)) & (luma <= np.percentile(luma, 65))]
    bright_px = all_px[luma > np.percentile(luma, 82)]
    vivid_px = all_px[sat > np.percentile(sat, 85)]

    palette: list[str] = []
    for group in (dark_px, mid_px, vivid_px, bright_px):
        if len(group) > 0:
            hex_c = _rgb_to_hex(np.median(group, axis=0))
            if hex_c not in palette:
                palette.append(hex_c)
    while len(palette) < 4:
        palette.append("#E3B35A")

    if brightness < 0.32:
        tone = "暗黑电影 / 高对比质感"
    elif brightness > 0.65:
        tone = "明亮极简 / 清新通透"
    elif saturation > 0.45:
        tone = "高饱和视觉冲击"
    else:
        tone = "均衡叙事 / 柔和电影感"

    return {
        "palette": palette[:5],
        "brightness": round(brightness, 3),
        "contrast": round(contrast, 3),
        "saturation": round(saturation, 3),
        "visualTone": tone,
        "drawing": drawing_metrics,
        "previewFrames": preview_files,
    }


def extract_audio_to_bgm_library(
    video_path: Path,
    title: str,
    ref_id: str,
    *,
    separate_vocals: bool = True,
    separation_engine: str = "auto",
) -> dict[str, Any]:
    """从参考视频抽取立体声 WAV（默认自动剥离人声提取纯伴奏）并登记到本地 BGM 库，同时执行完整节拍分析。"""
    ensure_ffmpeg()
    BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    bgm_id = f"refbgm-{ref_id}"
    wav_path = BGM_UPLOADS_DIR / f"{bgm_id}{'_acc' if separate_vocals else ''}.wav"
    orig_wav = BGM_UPLOADS_DIR / f"{bgm_id}_orig.wav" if separate_vocals else None
    sep_info: dict[str, Any] | None = None

    if separate_vocals:
        sep_info = separate_accompaniment(
            video_path, wav_path, engine=separation_engine, keep_original_wav=orig_wav
        )
    else:
        extract_raw_stereo_wav(video_path, wav_path)

    analysis = analyze_audio_file(wav_path)
    entry: dict[str, Any] = {
        "id": bgm_id,
        "title": f"{title[:26]}（{'纯伴奏' if separate_vocals else '原音轨'}）",
        "subtitle": (
            f"{sep_info['engineLabel']} · 人声衰减 {sep_info['vocalReductionDb']} dB · {analysis['bpm']} BPM"
            if sep_info
            else f"从参考视频提取 · {analysis['bpm']} BPM · {analysis['duration']}s"
        ),
        "genre": "视频提取伴奏" if separate_vocals else "视频原音",
        "mood": "focused",
        "domain": "general",
        "color": "#4ECDC4" if separate_vocals else "#E3B35A",
        "isPreset": False,
        "isAccompaniment": separate_vocals,
        "sourceType": "video",
        "separation": sep_info,
        "filename": wav_path.name,
        "path": str(wav_path),
        "originalPath": str(orig_wav) if orig_wav and orig_wav.exists() else None,
        "createdAt": int(time.time()),
        "analysis": analysis,
    }
    index = _load_index()
    index[bgm_id] = entry
    _save_index(index)
    return entry


def download_reference_video(url: str, dest_dir: Path) -> tuple[Path, str]:
    """从视频链接下载参考视频（支持 yt-dlp 或直链 MP4/WebM）。"""
    clean_url = url.strip()
    if not re.match(r"^https?://", clean_url, re.IGNORECASE):
        raise ValueError("请输入以 http:// 或 https:// 开头的有效视频链接")
    dest_dir.mkdir(parents=True, exist_ok=True)

    # 1) 直链视频直接下载
    lower_path = clean_url.split("?", 1)[0].lower()
    if any(lower_path.endswith(ext) for ext in VIDEO_EXTS):
        ext = Path(lower_path).suffix or ".mp4"
        out_path = dest_dir / f"source{ext}"
        req = urllib.request.Request(clean_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as resp, out_path.open("wb") as f:
            total = 0
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > 160 * 1024 * 1024:
                    raise ValueError("视频文件超过 160MB 上限")
                f.write(chunk)
        return out_path, Path(lower_path).stem[:40] or "链接参考视频"

    # 2) 平台链接（B站 / YouTube 等）使用 yt-dlp
    if not has_yt_dlp():
        raise RuntimeError(
            "当前环境未安装 yt-dlp，暂时无法直接解析平台视频链接。"
            "请先在终端运行 `brew install yt-dlp` 或 `.venv/bin/pip install yt-dlp`，"
            "或者直接上传本地 MP4/MOV 视频文件。"
        )

    out_tpl = str(dest_dir / "source.%(ext)s")
    cmd = _yt_dlp_cmd() + [
        "--no-playlist",
        "--max-filesize", "160M",
        "-f", "best[height<=1080][ext=mp4]/best[height<=1080]/best",
        "--print-json",
        "-o", out_tpl,
        clean_url,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip().splitlines()
        hint = err[-1] if err else "下载失败"
        raise RuntimeError(f"yt-dlp 下载视频失败：{hint}")

    title = "链接参考视频"
    for line in res.stdout.splitlines():
        try:
            meta = json.loads(line)
            if meta.get("title"):
                title = str(meta["title"])[:48]
                break
        except json.JSONDecodeError:
            continue

    downloaded = [p for p in dest_dir.glob("source.*") if p.suffix.lower() in VIDEO_EXTS]
    if not downloaded:
        raise RuntimeError("yt-dlp 未产出可用的视频文件")
    return downloaded[0], title


def analyze_reference_video(
    video_path: Path,
    *,
    title: str = "",
    ref_id: str | None = None,
    extract_audio: bool = True,
    separate_vocals: bool = True,
    separation_engine: str = "auto",
) -> dict[str, Any]:
    """对参考视频做全维度结构拆解：切镜节奏 + 配色关键帧 + 音轨节拍对齐度。"""
    rid = ref_id or uuid.uuid4().hex[:10]
    ref_dir = REFERENCES_DIR / rid
    frames_dir = ref_dir / "frames"
    ref_dir.mkdir(parents=True, exist_ok=True)

    meta = probe_video(video_path)
    duration = meta["duration"]
    cuts = detect_scene_cuts(video_path, duration)

    # 构造镜头时间表
    boundaries = [0.0] + cuts + [duration]
    shots: list[dict[str, Any]] = []
    for idx in range(len(boundaries) - 1):
        s0, s1 = boundaries[idx], boundaries[idx + 1]
        shots.append({
            "index": idx,
            "startSec": round(s0, 2),
            "endSec": round(s1, 2),
            "durationSec": round(s1 - s0, 2),
        })

    durations = [s["durationSec"] for s in shots] or [duration]
    avg_shot = round(sum(durations) / len(durations), 2)
    if avg_shot <= 2.6:
        pacing_label = "高频快剪（强视觉刺激）"
    elif avg_shot <= 5.5:
        pacing_label = "中快节奏（信息密度高）"
    else:
        pacing_label = "舒缓沉浸（电影叙事感）"

    visual = extract_visual_profile_and_keyframes(video_path, duration, frames_dir)

    extracted_bgm: dict[str, Any] | None = None
    beat_sync_ratio = 0.0
    if extract_audio and meta["hasAudio"]:
        extracted_bgm = extract_audio_to_bgm_library(
            video_path,
            title or video_path.stem,
            rid,
            separate_vocals=separate_vocals,
            separation_engine=separation_engine,
        )
        beats = extracted_bgm["analysis"].get("beats", [])
        if cuts and beats:
            hits = sum(1 for c in cuts if min(abs(c - b) for b in beats) <= 0.25)
            beat_sync_ratio = round(hits / len(cuts), 3)

    return {
        "refId": rid,
        "title": title or video_path.stem[:40],
        "videoMeta": meta,
        "cuts": cuts,
        "shots": shots,
        "shotCount": len(shots),
        "avgShotSec": avg_shot,
        "minShotSec": round(min(durations), 2),
        "maxShotSec": round(max(durations), 2),
        "pacingLabel": pacing_label,
        "beatSyncRatio": beat_sync_ratio,
        "visual": visual,
        "extractedBgm": extracted_bgm,
        "previewUrls": [f"/api/references/{rid}/frames/{name}" for name in visual["previewFrames"]],
    }
