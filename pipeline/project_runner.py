#!/usr/bin/env python3
"""Project IP 渲染编排器：配音 → 音效 → 渲染 → 封包 四阶段一站式编排。

本模块是 T9 交付物，把「5 幕 ProjectLaunchPlan」变成一支可真播放的 MP4：

1. **素材拷贝** —— ``plan`` 中各场景引用的素材（``ui_showcase.payload.asset``、
   ``architecture`` / ``code_demo`` 的 ``payload.asset`` 等）拷进
   ``workdir/public/project_assets/``，文件名保持 basename（冲突时追加短 hash），
   并把 plan 里的引用改写成可直接交给 Remotion ``staticFile`` 的相对路径；
2. **配音** —— 用 :func:`pipeline.voice_clone_extra.get_provider` 拿到的 Provider
   逐幕合成 ``scene.narration``，拼接为整段 ``public/project_voiceover.wav``，
   同时把 ``word_timestamps`` 按幕偏移汇总成 scene 级时间戳；
3. **事件 SFX** —— 遍历 ``scenes[].events``，用 :mod:`pipeline.sound_design`
   的单音合成函数产出 ``public/project_sfx/{sfx}.wav``（whoosh / typing / click /
   pop / spark / rise 六类各一次），再按绝对帧混成整轨
   ``public/project_sfx_track.wav``；
4. **写 plan** —— 把 ``audio.voiceoverFile`` / ``sfxFile`` / ``bgmFile`` 写回
   ``public/project_plan.json``（BGM 开启时从 ``templates/bgm`` 复制为
   ``project_bgm.wav``，关闭时为 ``null``）；
5. **渲染** —— ``npx remotion render src/index.ts ProjectLaunchVideo
   out/project-ip-{job_id}.mp4 --props=public/project_plan.json``，非零返回码一律抛
   :class:`RenderError`（携带阶段与日志尾部）；
6. **封包** —— 校验 MP4 落盘并返回 ``{mp4, duration, plan_file}``。

**绝不静默降级**：缺 API Key / Provider 报错（``VoiceCloneError``）、素材路径非法、
Remotion 渲染失败都原样上抛，由 web 层写入 ``_JOBS`` 的错误字段（阶段 + 中文提示 +
日志尾部）。配音失败时**不会**偷偷回退成 Edge-TTS —— 前端要回退必须让用户把
``plan["audio"]["voice_provider"]`` 改成 ``edge_tts`` 后重新提交任务。
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import uuid
import wave
from typing import Any, Callable

import numpy as np

try:  # 作为包导入（``pipeline.project_runner``）
    from .sound_design import _effect
    from .voice_clone import SynthesisResult, VoiceCloneError
    from .voice_clone_extra import get_provider
except ImportError:  # pragma: no cover - 作为脚本/顶层模块导入
    from sound_design import _effect  # type: ignore
    from voice_clone import SynthesisResult, VoiceCloneError  # type: ignore
    from voice_clone_extra import get_provider  # type: ignore


# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[1]
#: 默认工作目录（Remotion 工程根）。
DEFAULT_WORKDIR = ROOT / "remotion"
#: 内置 BGM 素材目录（``templates/bgm``，下含 presets / uploads）。
BGM_TEMPLATES_DIR = ROOT / "templates" / "bgm"

#: 四阶段进度刻度：配音(0.1) → 音效(0.35) → 渲染(0.6) → 封包(0.95) → done(1.0)。
STAGE_VOICE = "配音"
STAGE_SFX = "音效"
STAGE_RENDER = "渲染"
STAGE_PACKAGE = "封包"
STAGE_DONE = "done"

PROGRESS_VOICE = 0.1
PROGRESS_SFX = 0.35
PROGRESS_RENDER = 0.6
PROGRESS_PACKAGE = 0.95
PROGRESS_DONE = 1.0

#: 事件 SFX 白名单：与 ``remotion/src/project/types.ts::SfxName`` 严格同源。
SFX_NAMES: tuple[str, ...] = ("whoosh", "typing", "click", "pop", "spark", "rise")

#: public/ 下的固定产物名（与 ``AudioMixer.tsx`` 读取的字段一一对应）。
VOICEOVER_FILENAME = "project_voiceover.wav"
SFX_TRACK_FILENAME = "project_sfx_track.wav"
BGM_FILENAME = "project_bgm.wav"
PLAN_FILENAME = "project_plan.json"
ASSETS_DIRNAME = "project_assets"
SFX_DIRNAME = "project_sfx"

#: 事件音效混音的峰值上限（低音量衬底，自动压在人声之下）。
SFX_TRACK_PEAK = 0.26
#: 事件音效混音增益（单音本身很轻，混音后统一提升再按峰值归一）。
SFX_TRACK_GAIN = 3.0
#: SFX 整轨采样率（与 ``sfx_design.create_animation_sfx`` 一致）。
SFX_SAMPLE_RATE = 48000
#: SFX 整轨缺省时长（秒）：plan 缺少 metadata.totalFrames 时的安全兜底。
DEFAULT_SFX_SECONDS = 30.0

#: Remotion 渲染失败时保留的日志尾部长度。
LOG_TAIL_CHARS = 2000
#: Remotion 子进程默认超时（秒）。
RENDER_TIMEOUT = 1800.0

#: 拷贝素材时严格跳过的敏感文件名 / 后缀（防止把密钥与私钥拷进 public/）。
SENSITIVE_NAMES = frozenset({".env", ".env.local", ".env.production", "id_rsa", "id_ed25519"})
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx")

#: 场景载荷里表示「素材路径」的字段名。
ASSET_FIELD_NAMES = ("asset", "image", "imageFile", "screenshot", "poster", "thumbnail")
#: 场景载荷里表示「文件名而非路径」的字段：仅在源文件确实存在时才改写。
FILENAME_FIELD_NAMES = ("avatarFile",)


# --------------------------------------------------------------------------- #
# 异常
# --------------------------------------------------------------------------- #
class RenderError(Exception):
    """渲染编排失败：``stage`` 定位阶段，``log_tail`` 保留原始日志尾部。

    渲染编排是长链路，前端只拿到「失败了」毫无排查价值，因此所有失败路径都强制
    带上阶段名 + 面向用户的中文提示 + 原始日志尾部（最多 :data:`LOG_TAIL_CHARS`）。
    缺 Key / 云端报错这类业务错误不在这里改写，而是原样让
    :class:`~pipeline.voice_clone.VoiceCloneError` 抛出。
    """

    def __init__(self, message: str, *, stage: str, log_tail: str = "") -> None:
        self.message = str(message)
        self.stage = str(stage or "")
        self.log_tail = str(log_tail or "")[-LOG_TAIL_CHARS:]
        super().__init__(self.message)

    def __str__(self) -> str:  # pragma: no cover - 仅用于可读日志
        return f"[{self.stage}] {self.message}"

    def to_dict(self) -> dict[str, str]:
        """前端可直接序列化的错误结构。"""
        return {"stage": self.stage, "message": self.message, "logTail": self.log_tail}


# --------------------------------------------------------------------------- #
# 小工具
# --------------------------------------------------------------------------- #
ProgressCallback = Callable[[str, float], None]


def _emit(progress_cb: ProgressCallback | None, stage: str, progress: float) -> None:
    """进度回调（允许调用方传 ``None``）。"""
    if progress_cb is None:
        return
    progress_cb(stage, float(progress))


def _text(value: Any) -> str:
    return str(value).strip() if isinstance(value, str) else ""


def _safe_filename(value: Any) -> str | None:
    """把运行时 JSON 里的素材字段归一化成单个安全的 basename。

    防御点（素材来源可能是脏值）：
    - 非字符串 / 空串 / 含空字节 → ``None``；
    - 含目录穿越段（``..``）→ ``None``（绝对路径允许，但只取 basename：
      落盘目标永远只在 ``public/project_assets/`` 内，不会越出目录边界）；
    - 隐藏文件、``.env``、私钥（``*.pem`` / ``*.key``）→ ``None``（绝不拷进 public）；
    - 其余取 basename。
    """
    raw = _text(value).replace("\\", "/")
    if not raw or "\x00" in raw:
        return None
    if any(segment == ".." for segment in raw.split("/")):
        return None
    name = raw.split("/")[-1].strip()
    if not name or name.startswith("."):
        return None
    if name.lower() in SENSITIVE_NAMES:
        return None
    if name.lower().endswith(SENSITIVE_SUFFIXES):
        return None
    return name


def _short_hash(value: str) -> str:
    return hashlib.sha1(value.encode("utf-8")).hexdigest()[:8]


def _unique_target(target_dir: Path, name: str, source: Path, taken: dict[str, Path]) -> Path:
    """分配不冲突的目标文件名：同名但来源不同 → 追加短 hash。"""
    stem, dot, suffix = name.partition(".")
    candidate = name
    existing = taken.get(name)
    if existing is not None and existing != source:
        candidate = f"{stem}-{_short_hash(str(source))}{dot}{suffix}"
    else:
        target = target_dir / name
        if target.exists() and target.resolve() != source.resolve():
            # 目标目录里已有同名文件（上一次任务残留）且内容不同 → 追加短 hash。
            try:
                same = target.read_bytes() == source.read_bytes()
            except OSError:  # pragma: no cover - 极端 IO 异常
                same = False
            if not same:
                candidate = f"{stem}-{_short_hash(str(source))}{dot}{suffix}"
    return target_dir / candidate


def _read_wav(path: Path) -> tuple[np.ndarray, int, int]:
    """读 WAV 成 ``(frames, sample_rate, channels)``，float32 归一化到 [-1, 1]。"""
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        sample_width = handle.getsampwidth()
        sample_rate = handle.getframerate()
        raw = handle.readframes(handle.getnframes())
    if sample_width != 2:
        raise RenderError(
            f"仅支持 16bit PCM WAV，{path.name} 的位深为 {sample_width * 8}bit；"
            "请用 ffmpeg 转成 16bit PCM 后重试",
            stage=STAGE_VOICE,
        )
    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    column_count = channels if channels > 0 else 1
    frames = data.reshape(-1, column_count)
    return frames, sample_rate, column_count


def _write_wav(path: Path, frames: np.ndarray, sample_rate: int) -> None:
    """把 float32 ``frames``（shape=(n, channels)）写成 16bit PCM WAV。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(frames, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    channels = int(frames.shape[1]) if frames.ndim == 2 else 1
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())


def _to_stereo(frames: np.ndarray) -> np.ndarray:
    """单声道 → 双声道（拷贝一列），双声道原样返回前两列。"""
    if frames.ndim == 2 and frames.shape[1] >= 2:
        return frames[:, :2]
    mono = frames.reshape(-1, 1)
    return np.repeat(mono, 2, axis=1)


def _resample(frames: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
    """线性插值重采样（把不同采样率的片段对齐到整轨采样率）。"""
    if src_rate == dst_rate or frames.size == 0:
        return frames
    count = max(1, round(frames.shape[0] * dst_rate / src_rate))
    src_idx = np.linspace(0.0, frames.shape[0] - 1, num=count)
    lo = np.floor(src_idx).astype(np.int64)
    hi = np.minimum(lo + 1, frames.shape[0] - 1)
    weight = (src_idx - lo).reshape(-1, 1)
    return (frames[lo] * (1.0 - weight) + frames[hi] * weight).astype(np.float32)


# --------------------------------------------------------------------------- #
# 1) 素材拷贝
# --------------------------------------------------------------------------- #
def _asset_candidates(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """收集需要拷贝的素材：``(字段说明, 原始值)``。"""
    found: list[tuple[str, str]] = []
    scenes = plan.get("scenes")
    if isinstance(scenes, list):
        for index, scene in enumerate(scenes):
            payload = scene.get("payload") if isinstance(scene, dict) else None
            if not isinstance(payload, dict):
                continue
            for field in (*ASSET_FIELD_NAMES, *FILENAME_FIELD_NAMES):
                value = payload.get(field)
                if isinstance(value, str) and value.strip():
                    found.append((f"scenes[{index}].payload.{field}", value))
    profile = plan.get("ipProfile")
    if isinstance(profile, dict):
        avatar = profile.get("avatarFile")
        if isinstance(avatar, str) and avatar.strip():
            found.append(("ipProfile.avatarFile", avatar))
    return found


def _resolve_source(value: str, search_dirs: list[Path]) -> Path | None:
    """按「原始绝对路径 → 各搜索目录下的同名文件」顺序定位真实存在的素材文件。"""
    raw = Path(value).expanduser()
    if raw.is_absolute():
        return raw if raw.is_file() else None
    for directory in search_dirs:
        candidate = (directory / raw).resolve()
        if candidate.is_file():
            return candidate
    return None


def _copy_assets(plan: dict[str, Any], workdir: Path, search_dirs: list[Path]) -> dict[str, str]:
    """把 plan 引用的素材拷入 ``public/project_assets/``，返回 ``{原值: public 相对路径}``。"""
    target_dir = workdir / "public" / ASSETS_DIRNAME
    target_dir.mkdir(parents=True, exist_ok=True)
    copied: dict[str, str] = {}
    taken: dict[str, Path] = {}

    for where, value in _asset_candidates(plan):
        safe_name = _safe_filename(value)
        if not safe_name:
            # 脏值（目录穿越 / 绝对路径 / 敏感文件）丢弃引用，交由渲染层走占位分支。
            continue
        source = _resolve_source(value, search_dirs)
        if source is None:
            # 素材缺失不是致命错误：渲染层对缺失素材已有 onError 占位回退；
            # 这里保留原值不改写，方便前端提示「截图待补充」。
            continue
        target = _unique_target(target_dir, safe_name, source, taken)
        try:
            if not target.exists() or target.stat().st_size != source.stat().st_size:
                shutil.copy2(source, target)
        except OSError as exc:
            raise RenderError(
                f"拷贝素材 {where} 失败（源文件 {source}）：{exc}；请检查文件权限后重试",
                stage=STAGE_VOICE,
            ) from exc
        try:
            relative = target.relative_to(workdir).as_posix()
        except ValueError:  # pragma: no cover - 目标必然在 workdir 内
            relative = f"public/{ASSETS_DIRNAME}/{target.name}"
        copied[value] = relative
        taken[target.name] = source

    return copied


def _apply_asset_rewrite(plan: dict[str, Any], copied: dict[str, str]) -> None:
    """把 plan 里的素材引用改写为 ``public/project_assets/<name>`` 形式。"""
    if not copied:
        return
    scenes = plan.get("scenes")
    if isinstance(scenes, list):
        for scene in scenes:
            payload = scene.get("payload") if isinstance(scene, dict) else None
            if not isinstance(payload, dict):
                continue
            for field in (*ASSET_FIELD_NAMES, *FILENAME_FIELD_NAMES):
                value = payload.get(field)
                if isinstance(value, str) and value in copied:
                    payload[field] = copied[value]
    profile = plan.get("ipProfile")
    if isinstance(profile, dict):
        avatar = profile.get("avatarFile")
        if isinstance(avatar, str) and avatar in copied:
            profile["avatarFile"] = copied[avatar]


# --------------------------------------------------------------------------- #
# 2) 配音
# --------------------------------------------------------------------------- #
def _scene_narrations(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """返回 ``[(scene_id, narration)]``（保持 5 幕顺序）。"""
    items: list[tuple[str, str]] = []
    scenes = plan.get("scenes")
    if not isinstance(scenes, list):
        return items
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        narration = _text(scene.get("narration"))
        if not narration:
            continue
        items.append((_text(scene.get("id")) or f"s{index + 1}", narration))
    return items


def _voice_id(plan: dict[str, Any]) -> str:
    """取配音用的 voice_id：``audio.voiceId`` → ``audio.voice_id`` → ``ipProfile.voiceId``。"""
    audio = plan.get("audio") if isinstance(plan.get("audio"), dict) else {}
    for key in ("voiceId", "voice_id"):
        value = _text(audio.get(key))
        if value:
            return value
    profile = plan.get("ipProfile")
    if isinstance(profile, dict):
        for key in ("voiceId", "voice_id"):
            value = _text(profile.get(key))
            if value:
                return value
    return ""


def _provider_name(plan: dict[str, Any]) -> str:
    audio = plan.get("audio") if isinstance(plan.get("audio"), dict) else {}
    return _text(audio.get("voiceProvider")) or _text(audio.get("voice_provider"))




def _normalize_word_timestamps(raw_words: Any) -> list[dict[str, Any]]:
    """归一化单幕的词级时间戳（脏值一律丢弃，返回相对本幕起点的时间轴）。"""
    words: list[dict[str, Any]] = []
    if not isinstance(raw_words, list):
        return words
    for word in raw_words:
        if not isinstance(word, dict):
            continue
        try:
            start = float(word.get("start", 0.0) or 0.0)
            end = float(word.get("end", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end < 0:
            continue
        words.append({"word": _text(word.get("word")), "start": start, "end": max(end, start)})
    return words


def _synth_scene_audio(
    provider: Any,
    provider_name: str,
    narration: str,
    voice_id: str,
    out_path: Path,
) -> tuple[Path, list[dict[str, Any]]]:
    """调用 Provider 合成单幕音频，并把每个失败路径都显式化。

    返回 ``(音频文件路径, 词级时间戳)``：``VoiceCloneError`` 原样上抛（前端据
    ``code`` 决定是否询问用户显式回退 ``edge_tts``），其他异常与空产物一律转成
    带阶段与修复指引的 :class:`RenderError`，绝不静默返回假成功。
    """
    try:
        result = provider.synthesize(narration, voice_id, str(out_path))
    except VoiceCloneError:
        raise
    except Exception as exc:
        raise RenderError(
            f"配音 Provider（{provider_name}）合成失败：{exc}；请检查 Provider 配置与网络后重试",
            stage=STAGE_VOICE,
        ) from exc

    if not isinstance(result, SynthesisResult):  # pragma: no cover - 契约兜底
        raise RenderError(
            f"配音 Provider（{provider_name}）返回了非法结果，无法读取合成音频；请检查 Provider 实现",
            stage=STAGE_VOICE,
        )

    audio_file = Path(str(result.audio_file or out_path))
    if not audio_file.is_file() or audio_file.stat().st_size == 0:
        raise RenderError(
            f"配音未产出有效音频文件：{audio_file}；请检查配音 Provider 输出后重试",
            stage=STAGE_VOICE,
        )
    return audio_file, _normalize_word_timestamps(result.word_timestamps)


def _synthesize_voiceover(
    plan: dict[str, Any],
    workdir: Path,
    *,
    provider_override: Any | None = None,
) -> tuple[Path, float, list[dict[str, Any]]]:
    """逐幕合成旁白并拼接整段 WAV，返回 ``(wav 路径, 时长秒, scene 级时间戳)``。

    Provider 抛出的 :class:`VoiceCloneError` **原样上抛**（绝不静默回退 Edge-TTS）：
    前端据 ``code`` 显式询问用户是否改用 ``edge_tts``，用户改
    ``plan['audio']['voice_provider']`` 后重新提交任务即可。
    """
    public_dir = workdir / "public"
    public_dir.mkdir(parents=True, exist_ok=True)
    target = public_dir / VOICEOVER_FILENAME
    items = _scene_narrations(plan)

    if not items:
        raise RenderError(
            "plan.scenes 里没有任何 narration 文案，无法合成配音；请先补全每幕口播词后重试",
            stage=STAGE_VOICE,
        )

    provider_name = _provider_name(plan)
    if not provider_name:
        raise RenderError(
            "plan.audio.voiceProvider 缺失，无法确定配音 Provider；"
            "请在 plan 中指定 voice_provider（如 elevenlabs / edge_tts）后重试",
            stage=STAGE_VOICE,
        )

    if provider_override is not None:
        provider = provider_override
    else:
        try:
            provider = get_provider(provider_name)
        except ValueError as exc:
            raise RenderError(
                f"未知的声音克隆 Provider：{provider_name}；{exc}",
                stage=STAGE_VOICE,
            ) from exc

    voice_id = _voice_id(plan)
    # 每幕各自合成到唯一临时目录，避免并发 / 重试时互相覆盖（用后整目录清理）。
    tmp_dir = public_dir / f".voiceover-{uuid.uuid4().hex[:8]}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    pieces: list[np.ndarray] = []
    offsets: list[dict[str, Any]] = []
    sample_rate: int | None = None
    cursor = 0.0
    try:
        for index, (scene_id, narration) in enumerate(items):
            out_path = tmp_dir / f"{index:02d}-{scene_id}.wav"
            audio_file, words = _synth_scene_audio(
                provider, provider_name, narration, voice_id, out_path
            )
            frames, rate, _channels = _read_wav(audio_file)
            if sample_rate is None:
                sample_rate = rate
            elif rate != sample_rate:
                frames = _resample(frames, rate, sample_rate)
            stereo = _to_stereo(frames)
            duration = stereo.shape[0] / float(sample_rate)
            offsets.append({
                "sceneId": scene_id,
                "start": round(cursor, 3),
                "end": round(cursor + duration, 3),
                "duration": round(duration, 3),
                # 词级时间戳整体平移到整段音轨的绝对时间轴。
                "wordTimestamps": [
                    {
                        "word": item["word"],
                        "start": round(cursor + item["start"], 3),
                        "end": round(cursor + item["end"], 3),
                    }
                    for item in words
                ],
            })
            pieces.append(stereo)
            cursor += duration
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    if not pieces or sample_rate is None:  # pragma: no cover - 上面已逐幕校验
        raise RenderError("配音合成未产出任何音频片段；请检查配音 Provider 后重试", stage=STAGE_VOICE)

    merged = np.concatenate(pieces, axis=0)
    _write_wav(target, merged, sample_rate)
    duration = round(merged.shape[0] / float(sample_rate), 3)
    return target, duration, offsets


# --------------------------------------------------------------------------- #
# 3) 事件 SFX
# --------------------------------------------------------------------------- #
_FPS_FALLBACK = 30.0


def _metadata_timing(plan: dict[str, Any]) -> tuple[float, float]:
    """从 ``plan.metadata`` 取 ``(fps, totalFrames)``，脏值一律落回安全默认值。"""
    metadata = plan.get("metadata") if isinstance(plan.get("metadata"), dict) else {}
    try:
        fps = float(metadata.get("fps"))
    except (TypeError, ValueError):
        fps = 0.0
    if not math.isfinite(fps) or fps <= 0:
        fps = _FPS_FALLBACK
    try:
        total_frames = float(metadata.get("totalFrames"))
    except (TypeError, ValueError):
        total_frames = 0.0
    if not math.isfinite(total_frames) or total_frames <= 0:
        total_frames = 0.0
    return fps, total_frames


def _int_field(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_events(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """把 ``scenes[].events`` 展开成绝对帧音效条目（与 ``AudioMixer`` 同规则防御）。

    防御点（events 来自运行时 JSON，脏值会在渲染期才爆雷）：

    - ``events`` 非数组 → 视为空；
    - ``frame`` 非有限数 / 负数 → 丢弃；
    - ``sfx`` 不在白名单内 → 丢弃（避免拼出 ``project_sfx/undefined.wav``）；
    - 相对帧越出本幕 → 夹到幕内，保证混音起点与画面同步。
    """
    scenes = plan.get("scenes")
    if not isinstance(scenes, list):
        return []
    fps, _total_frames = _metadata_timing(plan)

    resolved: list[dict[str, Any]] = []
    for scene_index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            continue
        events = scene.get("events")
        if not isinstance(events, list):
            continue
        start_frame = max(0, _int_field(scene.get("startFrame"), 0))
        duration = max(0, _int_field(scene.get("durationInFrames"), 0))
        scene_id = _text(scene.get("id")) or f"s{scene_index + 1}"
        for event_index, event in enumerate(events):
            if not isinstance(event, dict):
                continue
            sfx = _text(event.get("sfx"))
            if sfx not in SFX_NAMES:
                continue
            frame = event.get("frame")
            if isinstance(frame, bool) or not isinstance(frame, (int, float)):
                continue
            if not math.isfinite(float(frame)) or float(frame) < 0:
                continue
            relative = int(frame)
            if duration > 0:
                relative = min(relative, duration - 1)
            resolved.append({
                "sceneId": scene_id,
                "sceneIndex": scene_index,
                "eventIndex": event_index,
                "sfx": sfx,
                "frame": relative,
                "absoluteFrame": start_frame + relative,
                "fps": fps,
            })
    return resolved


def _render_sfx_clips(workdir: Path) -> dict[str, Path]:
    """为六类事件 SFX 各合成一个单音 wav 到 ``public/project_sfx/{sfx}.wav``。"""
    sfx_dir = workdir / "public" / SFX_DIRNAME
    sfx_dir.mkdir(parents=True, exist_ok=True)
    clips: dict[str, Path] = {}
    for index, name in enumerate(SFX_NAMES):
        signal = _effect(name, SFX_SAMPLE_RATE, 9091 + index * 17)
        path = sfx_dir / f"{name}.wav"
        _write_wav(path, _to_stereo(np.asarray(signal, dtype=np.float32)), SFX_SAMPLE_RATE)
        clips[name] = path
    return clips


def _mix_sfx_track(
    plan: dict[str, Any],
    workdir: Path,
    clips: dict[str, Path],
) -> tuple[Path, float, int]:
    """按绝对帧把事件 SFX 混成整轨 ``public/project_sfx_track.wav``。

    返回 ``(整轨路径, 时长秒, 事件条数)``。整轨峰值压到 :data:`SFX_TRACK_PEAK`
    以下，配合 AudioMixer 的 ``volume=0.8`` 自动低于人声（人声 volume=1）。
    """
    fps, total_frames = _metadata_timing(plan)
    seconds = total_frames / fps if total_frames > 0 else DEFAULT_SFX_SECONDS

    events = _normalize_events(plan)
    sample_count = max(1, round(seconds * SFX_SAMPLE_RATE))
    mix = np.zeros((sample_count, 2), dtype=np.float32)

    for event in events:
        clip_path = clips.get(event["sfx"])
        if clip_path is None:  # pragma: no cover - 六类已全部合成
            continue
        frames, rate, _channels = _read_wav(clip_path)
        signal = _resample(_to_stereo(frames), rate, SFX_SAMPLE_RATE)
        start = round(event["absoluteFrame"] / event["fps"] * SFX_SAMPLE_RATE)
        if start < 0:  # pragma: no cover - 已在 _normalize_events 保证非负
            start = 0
        if start >= sample_count:
            continue
        end = min(sample_count, start + signal.shape[0])
        mix[start:end] += signal[: end - start]

    mix *= SFX_TRACK_GAIN
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > SFX_TRACK_PEAK:
        mix *= SFX_TRACK_PEAK / peak

    target = workdir / "public" / SFX_TRACK_FILENAME
    _write_wav(target, mix, SFX_SAMPLE_RATE)
    return target, round(sample_count / float(SFX_SAMPLE_RATE), 3), len(events)


# --------------------------------------------------------------------------- #
# 4) BGM 与 plan 落盘
# --------------------------------------------------------------------------- #
def _bgm_candidates() -> list[Path]:
    """按 presets → uploads → templates/bgm 根目录顺序列出可用 BGM 文件。"""
    candidates: list[Path] = []
    for base in (
        BGM_TEMPLATES_DIR / "presets",
        BGM_TEMPLATES_DIR / "uploads",
        BGM_TEMPLATES_DIR,
    ):
        if base.is_dir():
            candidates.extend(sorted(path for path in base.glob("*.wav") if path.is_file()))
    return candidates


def _resolve_bgm_source(options: dict[str, Any]) -> Path:
    """定位 BGM 源文件：显式路径 → 指定 id → 预设里第一个可用 wav。"""
    explicit = _text(options.get("bgmPath")) or _text(options.get("bgm_path"))
    if explicit:
        path = Path(explicit).expanduser()
        if not path.is_file():
            raise RenderError(
                f"指定的 BGM 文件不存在：{path}；请重新选择背景乐或关闭 BGM 后重试",
                stage=STAGE_SFX,
            )
        return path

    candidates = _bgm_candidates()
    if not candidates:
        raise RenderError(
            f"未找到任何可用 BGM 素材（{BGM_TEMPLATES_DIR} 下 presets / uploads 均为空）；"
            "请先上传或生成背景乐，或关闭 BGM 后重试",
            stage=STAGE_SFX,
        )

    bgm_id = _text(options.get("bgmId")) or _text(options.get("bgm_id"))
    if bgm_id:
        for candidate in candidates:
            if candidate.stem == bgm_id or candidate.name == bgm_id:
                return candidate
        raise RenderError(
            f"指定的 BGM（{bgm_id}）不存在；可用素材："
            + "、".join(path.stem for path in candidates[:10]),
            stage=STAGE_SFX,
        )
    return candidates[0]


def _prepare_bgm(plan: dict[str, Any], workdir: Path, options: dict[str, Any]) -> str | None:
    """BGM 分支：开启时复制为 ``public/project_bgm.wav`` 并返回文件名，关闭时返回 ``None``。

    关闭时**必须**把 plan.audio.bgmFile 置空，否则渲染层会去加载上一次任务残留的
    ``project_bgm.wav``，出现「关了 BGM 却还在响」。
    """
    if not bool(options.get("bgm", False)):
        return None
    source = _resolve_bgm_source(options)
    target = workdir / "public" / BGM_FILENAME
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    except OSError as exc:
        raise RenderError(
            f"复制 BGM 失败（{source} → {target}）：{exc}；请检查文件权限后重试",
            stage=STAGE_SFX,
        ) from exc
    return BGM_FILENAME


def _write_plan(plan: dict[str, Any], workdir: Path) -> Path:
    """把更新后的 plan 写进 ``public/project_plan.json``（原子替换，避免半截文件）。"""
    target = workdir / "public" / PLAN_FILENAME
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.part")
    try:
        tmp.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(target)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        raise RenderError(
            f"写入 project_plan.json 失败（{target}）：{exc}；请检查磁盘与目录权限后重试",
            stage=STAGE_SFX,
        ) from exc
    return target


# --------------------------------------------------------------------------- #
# 5) 渲染
# --------------------------------------------------------------------------- #
def _tail(value: Any, limit: int = LOG_TAIL_CHARS) -> str:
    if isinstance(value, bytes):
        text = value.decode("utf-8", errors="replace")
    else:
        text = str(value or "")
    return text[-limit:]


def render_project_video(
    job_id: str,
    workdir: Path,
    *,
    timeout: float = RENDER_TIMEOUT,
    concurrency: int = 4,
) -> Path:
    """调用 ``npx remotion render`` 渲染 ProjectLaunchVideo，返回 MP4 路径。

    非零返回码 / 超时 / 未找到 npx / 启动失败 / 未产出 MP4 全部抛
    :class:`RenderError`（``stage='渲染'``，``log_tail`` 保留 stderr 尾部）。
    """
    out_dir = workdir / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = out_dir / f"project-ip-{job_id}.mp4"
    command = [
        "npx", "remotion", "render", "src/index.ts", "ProjectLaunchVideo",
        str(output_path), "--props=public/project_plan.json",
        "--codec=h264", "--crf=18", "--pixel-format=yuv420p",
        f"--concurrency={max(1, int(concurrency))}",
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=str(workdir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise RenderError(
            "未找到 npx 命令，无法调用 Remotion 渲染；请安装 Node.js 24 并在 remotion/ 下执行 "
            "npm install 后重试",
            stage=STAGE_RENDER,
            log_tail=str(exc),
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise RenderError(
            f"Remotion 渲染超时（>{timeout:.0f} 秒）：请降低并发或缩短成片时长后重试",
            stage=STAGE_RENDER,
            log_tail=_tail(getattr(exc, "stderr", "")) or _tail(getattr(exc, "stdout", "")),
        ) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise RenderError(
            f"调用 Remotion 渲染失败：{exc}；请检查 remotion/ 依赖是否安装完整后重试",
            stage=STAGE_RENDER,
            log_tail=str(exc),
        ) from exc

    returncode = int(getattr(completed, "returncode", 0) or 0)
    if returncode != 0:
        stderr = _tail(getattr(completed, "stderr", ""))
        stdout = _tail(getattr(completed, "stdout", ""))
        detail = stderr or stdout or "Remotion 未返回任何日志"
        raise RenderError(
            f"Remotion 渲染失败（返回码 {returncode}）；请检查 plan 校验报错与素材是否齐全后重试",
            stage=STAGE_RENDER,
            log_tail=detail,
        )

    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RenderError(
            f"Remotion 返回成功但未产出有效 MP4：{output_path}；"
            "请检查 disk 空间与 remotion/out 目录权限后重试",
            stage=STAGE_RENDER,
            log_tail=_tail(getattr(completed, "stderr", "")) or "（stderr 为空）",
        )
    return output_path


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def _copy_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """深拷贝 plan（只走 JSON 往返，避免就地改动调用方的 dict）。"""
    try:
        return json.loads(json.dumps(plan, ensure_ascii=False))
    except (TypeError, ValueError) as exc:
        raise RenderError(
            f"plan 无法序列化为 JSON：{exc}；请检查 plan 中是否混入 Path / 自定义对象后重试",
            stage=STAGE_VOICE,
        ) from exc


def _materialize_assets(plan: dict[str, Any], workdir: Path) -> None:
    """阶段 0：把 plan 引用的素材拷进 ``public/project_assets/`` 并改写引用。"""
    asset_root = workdir / "public" / ASSETS_DIRNAME
    search_dirs = [
        asset_root,
        workdir / "public",
        ROOT / "assets",
        ROOT / "remotion" / "public" / ASSETS_DIRNAME,
        ROOT,
    ]
    copied = _copy_assets(plan, workdir, search_dirs)
    _apply_asset_rewrite(plan, copied)


def run_project_render(
    job_id: str,
    plan: dict,
    workdir: Path | None = None,
    progress_cb: ProgressCallback | None = None,
    *,
    options: dict[str, Any] | None = None,
    provider_override: Any | None = None,
    skip_render: bool = False,
    render_timeout: float = RENDER_TIMEOUT,
) -> dict:
    """编排 ProjectLaunchVideo 的完整渲染任务（配音 → 音效 → 渲染 → 封包）。

    参数
    ----
    job_id
        任务 ID（用于产出 ``out/project-ip-{job_id}.mp4``，web 层 ``_JOBS`` 同一 ID）。
    plan
        ``pipeline.project_director.build_launch_plan`` 产出的 ProjectLaunchPlan。
    workdir
        Remotion 工程根（缺省 ``remotion/``）；产物落在其 ``public/`` 与 ``out/`` 下。
    progress_cb
        ``(stage, progress)`` 回调，依次收到 ``配音(0.1)`` → ``音效(0.35)`` →
        ``渲染(0.6)`` → ``封包(0.95)`` → ``done(1.0)``。
    options
        可选开关：``bgm``（布尔，是否混入低音量 BGM 衬底）、``bgmId`` / ``bgmPath``、
        ``concurrency``（Remotion 并发数）。
    provider_override
        可选：注入已构造好的 Provider（测试 / 上层复用已克隆好的 voice_id）。
    skip_render
        可选：只产出音频与 plan（用于联调），不调用 Remotion。

    返回
    ----
    ``{"mp4": 绝对路径, "duration": 成片时长秒, "plan_file": plan 绝对路径,
    "voiceover": 旁白 wav 绝对路径, "sfx_track": 事件音效整轨绝对路径,
    "bgm": BGM 文件名或 None, "sceneTimeline": scene 级时间戳}``。

    任何阶段失败都抛 :class:`RenderError` 或原样透传
    :class:`~pipeline.voice_clone.VoiceCloneError`（**无静默降级**）。
    """
    workdir_path = Path(workdir).expanduser() if workdir is not None else DEFAULT_WORKDIR
    workdir_path = workdir_path.resolve()
    opts: dict[str, Any] = dict(options or {})
    resolved_plan = _copy_plan(plan if isinstance(plan, dict) else {})

    # 0) 素材拷贝（不占进度刻度，属于「配音」阶段的准备）。
    _materialize_assets(resolved_plan, workdir_path)
    _emit(progress_cb, STAGE_VOICE, PROGRESS_VOICE)

    # 1) 配音：逐幕合成 + 拼接整段；VoiceCloneError 原样上抛（不回退 edge_tts）。
    voiceover_path, voice_duration, scene_timeline = _synthesize_voiceover(
        resolved_plan, workdir_path, provider_override=provider_override
    )

    # 2) 事件 SFX：六类单音 → 按绝对帧混成整轨。
    _emit(progress_cb, STAGE_SFX, PROGRESS_SFX)
    clips = _render_sfx_clips(workdir_path)
    sfx_track_path, _sfx_duration, _event_count = _mix_sfx_track(
        resolved_plan, workdir_path, clips
    )

    # 3) plan 落盘：audio 三轨文件名 + BGM 分支。
    bgm_file = _prepare_bgm(resolved_plan, workdir_path, opts)
    audio = resolved_plan.get("audio")
    if not isinstance(audio, dict):
        audio = {}
        resolved_plan["audio"] = audio
    audio["voiceoverFile"] = VOICEOVER_FILENAME
    audio["sfxFile"] = SFX_TRACK_FILENAME
    audio["bgmFile"] = bgm_file
    plan_file = _write_plan(resolved_plan, workdir_path)

    # 4) 渲染：npx remotion render（非零返回码 → RenderError）。
    _emit(progress_cb, STAGE_RENDER, PROGRESS_RENDER)
    if skip_render:
        mp4_path: Path | None = None
    else:
        mp4_path = render_project_video(
            job_id,
            workdir_path,
            timeout=render_timeout,
            concurrency=_int_field(opts.get("concurrency"), 4) or 4,
        )

    # 5) 封包：校验产出并汇总元数据。
    _emit(progress_cb, STAGE_PACKAGE, PROGRESS_PACKAGE)
    duration = round(max(voice_duration, 0.0), 3)
    _emit(progress_cb, STAGE_DONE, PROGRESS_DONE)

    return {
        "mp4": str(mp4_path) if mp4_path is not None else None,
        "duration": duration,
        "plan_file": str(plan_file),
        "voiceover": str(voiceover_path),
        "sfx_track": str(sfx_track_path),
        "bgm": bgm_file,
        "sceneTimeline": scene_timeline,
    }


__all__ = [
    "ASSETS_DIRNAME",
    "BGM_FILENAME",
    "LOG_TAIL_CHARS",
    "PLAN_FILENAME",
    "PROGRESS_DONE",
    "PROGRESS_PACKAGE",
    "PROGRESS_RENDER",
    "PROGRESS_SFX",
    "PROGRESS_VOICE",
    "RenderError",
    "SFX_DIRNAME",
    "SFX_NAMES",
    "SFX_TRACK_FILENAME",
    "STAGE_DONE",
    "STAGE_PACKAGE",
    "STAGE_RENDER",
    "STAGE_SFX",
    "STAGE_VOICE",
    "VOICEOVER_FILENAME",
    "VoiceCloneError",
    "render_project_video",
    "run_project_render",
]
