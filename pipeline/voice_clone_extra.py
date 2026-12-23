"""声纹 Provider 扩展实现：ElevenLabs / Edge-TTS 回退 / 本地占位 + 工厂。

本模块是 T3c 交付物，建立在 T3a 基座（:mod:`pipeline.voice_clone`）与 T3b 云端
Provider（:mod:`pipeline.voice_clone_cloud`）之上：

* :class:`ElevenLabsProvider` —— 读取 ``ELEVENLABS_API_KEY``，克隆走
  ``POST /v1/voices/add``（multipart，``name`` + ``files``），合成走
  ``POST /v1/text-to-speech/{voice_id}``（``output_format=wav_44100_128``）；
* :class:`EdgeTTSProvider` —— **显式回退**方案：无需任何 Key，``clone_voice``
  直接抛 ``FALLBACK_REQUIRED`` 提示调用方显式指定 ``fallback=True``；合成用
  ``subprocess`` 调 ``edge-tts`` CLI，``word_timestamps`` 由 stdlib ``wave``
  读取音频后按静音能量切分近似；
* :class:`LocalCloneProvider` —— 本地 HTTP / CLI 桥接的**占位**实现，仅声明
  接口契约并抛 ``NotImplementedError``（不伪造成功）；
* :func:`get_provider` —— 工厂：``fish_audio`` / ``minimax`` / ``elevenlabs``
  / ``edge_tts`` / ``local``，未知名抛 ``ValueError``。

共同约定（与 T3b 严格一致）：

1. 未配置 Key 时 :meth:`is_configured` 返回 ``False``，且 ``clone_voice`` /
   ``synthesize`` 首行即抛 ``MISSING_API_KEY``（**缺 Key 优先于素材校验**，
   否则用户会被误导去重录干声）；
2. ``clone_voice`` 必须在任何网络调用之前先执行 T3a 的
   :func:`validate_voice_sample`（干声时长 / 信噪比校验）；
3. 401 / 403 → ``AUTH_FAILED``，5xx / 超时 / 网络异常 → ``PROVIDER_ERROR``；
4. **不存在任何静默回退路径**：克隆失败一律抛 :class:`VoiceCloneError`，
   绝不返回伪造的 ``voice_id``；``clone_voice`` 也不会偷偷改成系统音色。
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Any

try:  # 作为包导入（``pipeline.voice_clone_extra``）
    from .voice_clone import (
        AUTH_FAILED,
        DEFAULT_HTTP_TIMEOUT,
        FALLBACK_REQUIRED,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        SynthesisResult,
        VoiceCloneError,
        VoiceProvider,
        _http_request,
        validate_voice_sample,
    )
    from .voice_clone_cloud import (
        FishAudioProvider,
        MiniMaxProvider,
        _assert_audio_bytes,
        _build_multipart,
        _extract_voice_id,
        _looks_like_audio,
        _mime_type,
        _parse_json,
        _read_audio_file,
        _to_wav_path,
        _wav_header_duration,
        _write_audio,
    )
except ImportError:  # pragma: no cover - 作为脚本/顶层模块导入
    from voice_clone import (  # type: ignore
        AUTH_FAILED,
        DEFAULT_HTTP_TIMEOUT,
        FALLBACK_REQUIRED,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        SynthesisResult,
        VoiceCloneError,
        VoiceProvider,
        _http_request,
        validate_voice_sample,
    )
    from voice_clone_cloud import (  # type: ignore
        FishAudioProvider,
        MiniMaxProvider,
        _assert_audio_bytes,
        _build_multipart,
        _extract_voice_id,
        _looks_like_audio,
        _mime_type,
        _parse_json,
        _read_audio_file,
        _to_wav_path,
        _wav_header_duration,
        _write_audio,
    )

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
ELEVENLABS_API_KEY_ENV = "ELEVENLABS_API_KEY"
ELEVENLABS_BASE_URL = "https://api.elevenlabs.io"
ELEVENLABS_VOICES_ADD_URL = f"{ELEVENLABS_BASE_URL}/v1/voices/add"
#: 合成接口路径前缀；实际 URL 为 ``{prefix}/{voice_id}?output_format=...``。
ELEVENLABS_TTS_URL_PREFIX = f"{ELEVENLABS_BASE_URL}/v1/text-to-speech"
#: ElevenLabs 合成输出格式（无损 WAV，44100Hz / 128kbps）。
ELEVENLABS_OUTPUT_FORMAT = "wav_44100_128"
#: ElevenLabs 默认合成模型（多语言，适合中文台词）。
ELEVENLABS_MODEL_ID = "eleven_multilingual_v2"
#: ElevenLabs 克隆上传的表单字段名（``files`` 可重复，此处单文件）。
ELEVENLABS_CLONE_FILE_FIELD = "files"

#: 缺少必填参数（如 ``voice_id`` 为空）时的错误码，与 ``MISSING_API_KEY`` 严格区分。
INVALID_ARGUMENT = "INVALID_ARGUMENT"

#: Edge-TTS 默认系统音色（中文女声）。
EDGE_TTS_DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"
#: edge-tts CLI 可执行文件名（由 ``edge-tts`` 包提供）。
EDGE_TTS_CLI_NAME = "edge-tts"
#: edge-tts 子进程超时（秒）。
EDGE_TTS_TIMEOUT = 120.0
#: 无法提供精确词级时间戳时，按中文语速估算的每字时长（秒）。
EDGE_TTS_SECONDS_PER_CHAR = 0.22
#: 静音能量切分阈值（相对整段峰值 RMS 的比例）。
EDGE_SILENCE_RATIO = 0.12
#: 分帧长度（秒）：能量包络的帧长。
EDGE_FRAME_SECONDS = 0.02
#: 最短「有声段」时长（秒）：更短的碎片并入相邻段，避免毛刺造成碎词。
EDGE_MIN_SEGMENT_SECONDS = 0.08


def _api_key(env_name: str) -> str:
    """读取环境变量中的 API Key（去空白；缺失返回空串）。"""
    return str(os.environ.get(env_name, "") or "").strip()


# --------------------------------------------------------------------------- #
# ElevenLabs
# --------------------------------------------------------------------------- #
class ElevenLabsProvider(VoiceProvider):
    """ElevenLabs 云端声纹克隆 Provider。

    * 克隆：``POST https://api.elevenlabs.io/v1/voices/add``
      （``multipart/form-data``，字段 ``name`` + 文件字段 ``files``），
      响应取 ``voice_id``；
    * 合成：``POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}``，
      查询参数 ``output_format=wav_44100_128``，请求头 ``xi-api-key``。

    ``clone_voice`` 的校验顺序与 T3b 一致：**先查 Key（缺 Key 优先于素材校验）**，
    再把干声统一成 WAV 并对该 WAV 校验（时长 / 信噪比），最后才触达网络。
    素材校验必须落在转码后的 WAV 上 —— :func:`validate_voice_sample` 只用标准库
    ``wave`` 解析 WAV，直接在真实 MP3 / M4A 干声上校验会把它误判成
    ``PROVIDER_ERROR``。
    """

    name = "elevenlabs"

    def __init__(self, timeout: float = DEFAULT_HTTP_TIMEOUT) -> None:
        self.timeout = float(timeout)

    # ------------------------------------------------------------------ #
    def is_configured(self) -> bool:
        """``ELEVENLABS_API_KEY`` 是否存在且非空。"""
        return bool(_api_key(ELEVENLABS_API_KEY_ENV))

    def require_configured(self) -> None:
        """未配置 ``ELEVENLABS_API_KEY`` 时抛 ``MISSING_API_KEY``（指明变量名）。"""
        if not self.is_configured():
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{ELEVENLABS_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        """构造请求头：``xi-api-key`` 鉴权，可选 ``Content-Type``。"""
        key = _api_key(ELEVENLABS_API_KEY_ENV)
        if not key:
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{ELEVENLABS_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )
        headers = {"xi-api-key": key}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def tts_url(self, voice_id: str) -> str:
        """合成接口 URL（含 ``output_format`` 查询参数）。"""
        return (
            f"{ELEVENLABS_TTS_URL_PREFIX}/{str(voice_id).strip()}"
            f"?output_format={ELEVENLABS_OUTPUT_FORMAT}"
        )

    # ------------------------------------------------------------------ #
    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """上传干声创建音色，返回 ``voice_id``（失败一律抛错，绝不伪造 ID）。"""
        # 凭据优先：缺 Key 时无论干声是否合格都必须报 MISSING_API_KEY —— 唯一可
        # 执行的修复动作是去 .env 补 Key（若先校验干声，短素材会把用户误导去
        # 「重新录制 15 秒干声」，重录后仍因缺 Key 失败）。缺 Key 判定在 ffmpeg
        # 转码与素材校验之前完成，任何 HTTP 调用更在其后。
        self.require_configured()

        with tempfile.TemporaryDirectory(prefix="voice-clone-elevenlabs-") as tmpdir:
            # 空路径在进转码前拦截：空字符串会被解析成当前工作目录，进而被误报成
            # 「路径指向的是目录而非音频文件」，掩盖真正的修复动作（补上传干声）。
            if not str(audio_path or "").strip():
                raise VoiceCloneError(
                    "未提供干声文件路径，请上传 WAV/MP3/M4A 干声"
                    "（录音时长≥15 秒、安静环境录制）后重试",
                    code=PROVIDER_ERROR,
                )
            # 非 WAV 干声先经 ffmpeg 转码：validate_voice_sample 只用标准库 wave
            # 解析 WAV，若直接在原始 MP3 / M4A 上校验，合规干声会被误判为
            # 「无法解析干声文件」而报 PROVIDER_ERROR。
            path = _to_wav_path(audio_path, tmpdir)
            # 因此素材校验（时长 / 信噪比）一律作用在转码后的 WAV 上，且仍早于任何
            # HTTP 调用 —— 不合格素材绝不触达网络。
            validate_voice_sample(str(path))
            path, file_bytes = _read_audio_file(str(path))
            title = str(display_name or "").strip() or path.stem or "voice"
            body, content_type = _build_multipart(
                fields={"name": title},
                file_field=ELEVENLABS_CLONE_FILE_FIELD,
                file_name=path.name,
                file_bytes=file_bytes,
                content_type=_mime_type(path),
            )
            raw = _http_request(
                ELEVENLABS_VOICES_ADD_URL,
                payload=body,
                headers=self._headers(content_type),
                timeout=self.timeout,
            )
        data = _parse_json(raw, self.name)
        _check_elevenlabs_error(data, self.name)
        return _extract_voice_id(data)

    # ------------------------------------------------------------------ #
    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        """用 ``voice_id`` 合成语音并写入 ``out_path``。"""
        self.require_configured()
        if not str(voice_id or "").strip():
            raise VoiceCloneError(
                "缺少可用的 voice_id，无法合成语音；请先完成声音克隆后重试",
                code=INVALID_ARGUMENT,
            )
        content = str(text or "")
        if not content.strip():
            raise VoiceCloneError(
                "合成文本为空，请提供要合成的台词后重试",
                code=PROVIDER_ERROR,
            )

        raw = _http_request(
            self.tts_url(voice_id),
            payload={
                "text": content,
                "model_id": ELEVENLABS_MODEL_ID,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
            },
            headers=self._headers(),
            timeout=self.timeout,
        )

        audio_bytes = _elevenlabs_audio_bytes(raw, self.name)
        written = _write_audio(out_path, audio_bytes, self.name)
        duration = _wav_duration(audio_bytes) or _estimate_duration(audio_bytes, content)
        return SynthesisResult(
            audio_file=str(written),
            duration_seconds=round(duration, 3),
            word_timestamps=_whole_sentence_timestamps(content, duration),
        )


def _check_elevenlabs_error(data: Any, provider_label: str) -> None:
    """检查 HTTP 200 响应体内嵌的业务错误（ElevenLabs 的 ``detail`` 风格）。"""
    if not isinstance(data, dict):
        return
    detail = data.get("detail")
    if detail is None:
        return
    if isinstance(detail, dict):
        status = detail.get("status") or detail.get("code")
        message = detail.get("message") or detail.get("msg")
        if not status and not message:
            return
        code = (
            AUTH_FAILED
            if str(status).lower() in ("401", "403", "invalid_api_key", "unauthorized")
            else PROVIDER_ERROR
        )
        raise VoiceCloneError(
            f"{provider_label} 返回业务错误（{status or 'unknown'}）：{message or detail}；"
            "请检查 Key 权限、账户配额与请求参数后重试",
            code=code,
        )
    if isinstance(detail, str) and detail.strip():
        raise VoiceCloneError(
            f"{provider_label} 返回业务错误：{detail.strip()[:200]}；"
            "请检查 Key 权限、账户配额与请求参数后重试",
            code=PROVIDER_ERROR,
        )
    # FastAPI 风格的字段校验错误：detail 是列表，同样属于业务错误（绝不静默忽略）。
    if isinstance(detail, list) and detail:
        preview = str(detail)[:200]
        raise VoiceCloneError(
            f"{provider_label} 返回业务错误：{preview}；"
            "请检查 Key 权限、账户配额与请求参数后重试",
            code=PROVIDER_ERROR,
        )


def _elevenlabs_audio_bytes(raw: bytes, provider_label: str) -> bytes:
    """从 ElevenLabs 合成响应中取音频字节（裸流 / base64 JSON 都要探测）。"""
    if not raw:
        raise VoiceCloneError(
            f"{provider_label} 返回了空响应，请稍后重试并检查账户状态",
            code=PROVIDER_ERROR,
        )
    if _looks_like_audio(raw):
        return raw
    # 不是音频流时尝试按 JSON 解析：部分网关会把错误包成 200 + JSON。
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        data = None
    if isinstance(data, dict):
        _check_elevenlabs_error(data, provider_label)
        for key in ("audio", "audio_base64", "audio_content"):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                decoded = _b64decode_audio(value, provider_label)
                if _looks_like_audio(decoded):
                    return decoded
        raise VoiceCloneError(
            f"{provider_label} 返回的响应不包含音频数据，"
            "请检查接口地址与账户状态后重试",
            code=PROVIDER_ERROR,
        )
    # 既不是音频也不是 JSON：显式报错（绝不把 HTML 错误页当音频落盘）。
    return _assert_audio_bytes(raw, provider_label)


def _b64decode_audio(value: str, provider_label: str) -> bytes:
    """解码 base64 音频载荷（允许 data URI 前缀与空白）。"""
    payload = value.split(",", 1)[1] if value.startswith("data:") else value
    payload = re.sub(r"\s+", "", payload)
    try:
        return base64.b64decode(payload + "=" * ((-len(payload)) % 4), validate=False)
    except (ValueError, binascii.Error) as exc:
        raise VoiceCloneError(
            f"{provider_label} 返回的音频不是合法 base64（{exc}），"
            "请检查接口返回格式后重试",
            code=PROVIDER_ERROR,
        ) from exc


def _wav_duration(raw: bytes) -> float | None:
    """解析 WAV 字节的时长（无法解析返回 ``None``）。"""
    return _wav_header_duration(raw)


def _estimate_duration(audio_bytes: bytes, text: str) -> float:
    """估算合成音频时长：优先 WAV 头部，其次按中文语速近似。"""
    wav_duration = _wav_duration(audio_bytes)
    if wav_duration and wav_duration > 0:
        return round(wav_duration, 3)
    characters = len(re.sub(r"\s+", "", text or ""))
    return round(max(0.5, characters * EDGE_TTS_SECONDS_PER_CHAR), 3)


def _whole_sentence_timestamps(text: str, duration: float) -> list[dict[str, Any]]:
    """整句级时间戳近似（无法提供词级时间戳时的兜底对齐）。"""
    return [{"word": text or "", "start": 0.0, "end": round(float(duration), 3)}]


# --------------------------------------------------------------------------- #
# Edge-TTS（显式回退）
# --------------------------------------------------------------------------- #
class EdgeTTSProvider(VoiceProvider):
    """Edge-TTS **显式回退** Provider（系统音色，无需 API Key）。

    * :meth:`is_configured` 恒为 ``True``（不依赖任何 Key）；
    * :meth:`clone_voice` **不支持克隆**，一律抛 ``FALLBACK_REQUIRED``，并且必须
      由调用方显式传 ``fallback=True`` 才允许进入本回退分支（绝不静默切换）；
    * :meth:`synthesize` 通过 ``subprocess`` 调用 ``edge-tts`` CLI 落盘音频，
      ``word_timestamps`` 由 stdlib :mod:`wave` 读取音频后按**静音能量切分**近似。
    """

    name = "edge_tts"

    def __init__(
        self,
        voice: str = EDGE_TTS_DEFAULT_VOICE,
        timeout: float = EDGE_TTS_TIMEOUT,
        fallback: bool = False,
    ) -> None:
        self.voice = str(voice or EDGE_TTS_DEFAULT_VOICE)
        self.timeout = float(timeout)
        #: 调用方是否已**显式**声明走 Edge-TTS 回退（默认 False，不做隐式兜底）。
        self.fallback = bool(fallback)

    # ------------------------------------------------------------------ #
    def is_configured(self) -> bool:
        """Edge-TTS 为系统音色，无需任何 Key —— 恒返回 ``True``。"""
        return True

    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """不支持声音克隆：一律抛 ``FALLBACK_REQUIRED``（绝不返回伪造 voice_id）。"""
        raise VoiceCloneError(
            "Edge-TTS 为系统音色，请显式指定 fallback=True 使用",
            code=FALLBACK_REQUIRED,
        )

    # ------------------------------------------------------------------ #
    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        """用 ``edge-tts`` CLI 合成语音并落盘 ``out_path``。

        ``voice_id`` 为空时使用默认系统音色（回退场景没有克隆得到的 voice_id）。
        """
        content = str(text or "")
        if not content.strip():
            raise VoiceCloneError(
                "合成文本为空，请提供要合成的台词后重试",
                code=PROVIDER_ERROR,
            )
        if not str(out_path or "").strip():
            raise VoiceCloneError(
                "未提供合成音频输出路径，请检查调用参数后重试",
                code=PROVIDER_ERROR,
            )
        voice = str(voice_id or "").strip() or self.voice
        target = Path(str(out_path)).expanduser()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise VoiceCloneError(
                f"无法创建合成音频输出目录 {target.parent}（{exc}），"
                "请检查输出目录权限后重试",
                code=PROVIDER_ERROR,
            ) from exc

        command = [
            self._resolve_executable(),
            "--voice", voice,
            "--text", content,
            "--write-media", str(target),
        ]
        try:
            completed = subprocess.run(command, capture_output=True, timeout=self.timeout)
        except FileNotFoundError as exc:
            raise VoiceCloneError(
                f"未找到 {EDGE_TTS_CLI_NAME} 命令，请先执行 pip install edge-tts 后重试",
                code=PROVIDER_ERROR,
            ) from exc
        except (OSError, subprocess.SubprocessError) as exc:
            raise VoiceCloneError(
                f"调用 edge-tts 合成语音失败（{exc}），请检查 edge-tts 安装后重试",
                code=PROVIDER_ERROR,
            ) from exc

        if completed.returncode != 0:
            detail = _decode_output(getattr(completed, "stderr", "")) or "未返回错误详情"
            raise VoiceCloneError(
                f"edge-tts 合成失败（返回码 {completed.returncode}）：{detail[:200]}；"
                "请检查网络连通性与 edge-tts 版本后重试",
                code=PROVIDER_ERROR,
            )
        if not target.exists() or target.stat().st_size == 0:
            raise VoiceCloneError(
                f"edge-tts 未产出有效音频文件：{target}，"
                "请检查 edge-tts 输出与磁盘权限后重试",
                code=PROVIDER_ERROR,
            )

        audio_bytes = _read_generated(target)
        duration = _wav_duration(audio_bytes)
        if duration is None:
            duration = _estimate_duration(audio_bytes, content)
        return SynthesisResult(
            audio_file=str(target),
            duration_seconds=round(duration, 3),
            word_timestamps=_silence_split_timestamps(str(target), content, duration),
        )

    # ------------------------------------------------------------------ #
    def _resolve_executable(self) -> str:
        """定位 ``edge-tts`` 可执行文件（找不到时抛可执行的 ``PROVIDER_ERROR``）。"""
        found = shutil.which(EDGE_TTS_CLI_NAME)
        if found:
            return found
        # 退一步：当前解释器同目录下的脚本（venv 未激活但仍可用）。
        candidate = Path(sys.executable).parent / EDGE_TTS_CLI_NAME
        if candidate.exists():
            return str(candidate)
        raise VoiceCloneError(
            f"未找到 {EDGE_TTS_CLI_NAME} 命令，请先执行 pip install edge-tts 后重试",
            code=PROVIDER_ERROR,
        )


def _read_generated(target: Path) -> bytes:
    """读取 ``edge-tts`` 落盘的音频字节（读取失败抛 ``PROVIDER_ERROR``）。"""
    try:
        return target.read_bytes()
    except OSError as exc:  # pragma: no cover - 极少数权限场景
        raise VoiceCloneError(
            f"无法读取 edge-tts 生成的音频 {target}（{exc}），"
            "请检查输出目录权限后重试",
            code=PROVIDER_ERROR,
        ) from exc


def _decode_output(raw: Any) -> str:
    """把子进程输出（bytes / str / None）解码为可读文本。"""
    if raw is None:
        return ""
    if isinstance(raw, (bytes, bytearray)):
        return bytes(raw).decode("utf-8", errors="replace").strip()
    return str(raw).strip()


# --------------------------------------------------------------------------- #
# 静音能量切分（word_timestamps 近似）
# --------------------------------------------------------------------------- #
def _silence_split_timestamps(
    audio_path: str,
    text: str,
    duration: float,
) -> list[dict[str, Any]]:
    """用 stdlib :mod:`wave` 读取音频，按静音能量切分近似词级时间戳。

    步骤：分帧（:data:`EDGE_FRAME_SECONDS`）求 RMS 能量 → 以峰值能量的
    :data:`EDGE_SILENCE_RATIO` 为阈值把语音 / 静音分开 → 合并过短的语音碎片 →
    把 ``text`` 的字符按各语音段时长比例分配到这些时间区间。

    无法用 ``wave`` 解析（例如 MP3）或没有可用语音段时，退化为整句级时间戳，
    保证返回结构与 ``[{word, start, end}, ...]`` 契约一致。
    """
    total = round(float(duration), 3)
    characters = [char for char in str(text or "") if not char.isspace()]
    segments = _voiced_segments(audio_path)
    if not segments or not characters:
        return _whole_sentence_timestamps(text, total)

    speech_total = sum(max(0.0, end - start) for start, end in segments)
    if speech_total <= 0.0:
        return _whole_sentence_timestamps(text, total)

    timestamps: list[dict[str, Any]] = []
    char_index = 0
    remaining_speech = speech_total
    for index, (start, end) in enumerate(segments):
        span = max(0.0, end - start)
        if index == len(segments) - 1:
            chunk_size = len(characters) - char_index
        else:
            ratio = span / remaining_speech if remaining_speech > 0 else 0.0
            chunk_size = max(1, int(round(len(characters) * ratio)))
            chunk_size = min(chunk_size, len(characters) - char_index)
        chunk = "".join(characters[char_index:char_index + chunk_size])
        char_index += chunk_size
        remaining_speech = max(0.0, remaining_speech - span)
        if not chunk:
            continue
        timestamps.append({
            "word": chunk,
            "start": round(float(start), 3),
            "end": round(float(end), 3),
        })
        if char_index >= len(characters):
            break
    if not timestamps:
        return _whole_sentence_timestamps(text, total)
    return timestamps


def _voiced_segments(audio_path: str) -> list[tuple[float, float]]:
    """返回音频中「有声」的时间段 ``[(start, end), ...]``（解析失败返回空列表）。"""
    try:
        with wave.open(str(audio_path), "rb") as handle:
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            frame_rate = handle.getframerate()
            frames = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError, OSError):
        return []
    if channels <= 0 or frame_rate <= 0 or sample_width <= 0 or not frames:
        return []

    samples = _decode_pcm_frames(frames, sample_width)
    if not samples:
        return []
    frame_len = max(1, int(round(frame_rate * EDGE_FRAME_SECONDS)))
    total_frames = len(samples) // channels
    energies: list[float] = []
    for start in range(0, total_frames, frame_len):
        end = min(total_frames, start + frame_len)
        energy = 0.0
        count = 0
        for index in range(start, end):
            base = index * channels
            for channel in range(channels):
                sample = samples[base + channel]
                energy += sample * sample
                count += 1
        energies.append((energy / count) ** 0.5 if count else 0.0)
    if not energies:
        return []

    peak = max(energies)
    if peak <= 0.0:
        return []
    threshold = max(peak * EDGE_SILENCE_RATIO, 1e-4)
    frame_seconds = frame_len / float(frame_rate)

    segments: list[tuple[float, float]] = []
    cursor: int | None = None
    for index, energy in enumerate(energies):
        if energy >= threshold:
            if cursor is None:
                cursor = index
        elif cursor is not None:
            segments.append((cursor * frame_seconds, index * frame_seconds))
            cursor = None
    if cursor is not None:
        segments.append((cursor * frame_seconds, len(energies) * frame_seconds))

    # 合并过短的碎片段（避免毛刺把一句话拆成碎词）。
    merged: list[tuple[float, float]] = []
    for start, end in segments:
        if end - start < EDGE_MIN_SEGMENT_SECONDS:
            if merged:
                merged[-1] = (merged[-1][0], end)
            continue
        merged.append((start, end))
    return merged


def _decode_pcm_frames(raw: bytes, sample_width: int) -> list[float]:
    """把 PCM 字节归一化为 [-1.0, 1.0] 浮点样本（支持 8/16/24/32 位）。"""
    if sample_width == 1:
        return [(byte - 128) / 128.0 for byte in raw]
    if sample_width == 2:
        count = len(raw) // 2
        return [
            int.from_bytes(raw[i * 2:(i + 1) * 2], "little", signed=True) / 32768.0
            for i in range(count)
        ]
    if sample_width == 3:
        count = len(raw) // 3
        return [
            int.from_bytes(raw[i * 3:(i + 1) * 3], "little", signed=True) / 8388608.0
            for i in range(count)
        ]
    if sample_width == 4:
        count = len(raw) // 4
        return [
            int.from_bytes(raw[i * 4:(i + 1) * 4], "little", signed=True) / 2147483648.0
            for i in range(count)
        ]
    return []


# --------------------------------------------------------------------------- #
# 本地桥接占位
# --------------------------------------------------------------------------- #
class LocalCloneProvider(VoiceProvider):
    """本地（自建 / 离线）声音克隆桥接的**占位**实现。

    本类只声明契约与文档，**不提供任何实现**，所有能力入口一律抛
    ``NotImplementedError``（绝不伪造 ``voice_id`` 或空白音频）。

    本地 HTTP 桥接契约（由本地服务实现，接口路径与字段固定）
    ---------------------------------------------------------
    ``POST {LOCAL_CLONE_BASE_URL}/clone``，``multipart/form-data``：

    * ``file``：干声文件（WAV，16bit 以上，时长 ≥15 秒）；
    * ``name``：音色显示名（字符串，缺省用文件名）；
    * ``consent``：录制授权声明（字符串 ``true``，缺省即拒绝）。

    响应 ``200``：``{"voice_id": "<非空字符串>", "name": "..."}``；
    其余状态码按 :class:`VoiceCloneError` 语义映射（401/403 → ``AUTH_FAILED``）。

    ``POST {LOCAL_CLONE_BASE_URL}/synthesize``，``application/json``：

    * 请求：``{"text": "...", "voice_id": "...", "out_path": "/abs/out.wav"}``；
    * 响应：音频写到 ``out_path``，并返回
      ``{"audio_file": "...", "duration_seconds": 3.2,
      "word_timestamps": [{"word": "...", "start": 0.0, "end": 0.4}]}``。

    本地 CLI 桥接契约（无 HTTP 服务时）
    ----------------------------------
    ``local-voice-clone clone --file <wav> --name <name> --out-json <path>``
    → 在 ``--out-json`` 写入 ``{"voice_id": "..."}``，退出码 0 视为成功；
    ``local-voice-clone synth --voice-id <id> --text <text> --out <wav>``
    → 落盘 WAV，退出码 0 视为成功；非 0 退出码即失败（不得产出空音频）。

    环境变量：``LOCAL_CLONE_BASE_URL``（HTTP 桥接地址）、
    ``LOCAL_CLONE_BIN``（CLI 可执行文件）；二者任一存在即视为已配置。
    """

    name = "local"

    #: 本地 HTTP 桥接地址环境变量名。
    BASE_URL_ENV = "LOCAL_CLONE_BASE_URL"
    #: 本地 CLI 可执行文件环境变量名。
    BIN_ENV = "LOCAL_CLONE_BIN"

    def is_configured(self) -> bool:
        """``LOCAL_CLONE_BASE_URL`` 或 ``LOCAL_CLONE_BIN`` 任一存在即为已配置。"""
        return bool(_api_key(self.BASE_URL_ENV) or _api_key(self.BIN_ENV))

    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """占位：本地桥接未实现，一律抛 ``NotImplementedError``。"""
        raise NotImplementedError(
            "LocalCloneProvider 尚未实现：请按 docstring 中的本地 HTTP / CLI 桥接"
            "契约实现 clone_voice，或改用 elevenlabs / fish_audio / minimax，"
            "并显式指定 fallback=True 才能落到 edge_tts 系统音色"
        )

    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        """占位：本地桥接未实现，一律抛 ``NotImplementedError``。"""
        raise NotImplementedError(
            "LocalCloneProvider 尚未实现：请按 docstring 中的本地 HTTP / CLI 桥接"
            "契约实现 synthesize，或改用 elevenlabs / fish_audio / minimax，"
            "并显式指定 fallback=True 才能落到 edge_tts 系统音色"
        )


# --------------------------------------------------------------------------- #
# 工厂
# --------------------------------------------------------------------------- #
#: 已注册的 Provider 名称 → 类（``get_provider`` 的唯一映射来源）。
PROVIDERS: dict[str, type[VoiceProvider]] = {
    FishAudioProvider.name: FishAudioProvider,
    MiniMaxProvider.name: MiniMaxProvider,
    ElevenLabsProvider.name: ElevenLabsProvider,
    EdgeTTSProvider.name: EdgeTTSProvider,
    LocalCloneProvider.name: LocalCloneProvider,
}


def get_provider(name: str, **kwargs: Any) -> VoiceProvider:
    """按名称构造 Provider 实例（``name`` 必须是已注册的 Provider 名）。

    支持：``fish_audio`` / ``minimax`` / ``elevenlabs`` / ``edge_tts`` / ``local``。
    未知名一律抛 ``ValueError`` —— **不做任何静默回退**（不会偷偷退回 Edge-TTS，
    也不会返回 ``None``）：调用方若想用 Edge-TTS 回退，必须显式传
    ``name="edge_tts"`` 且 ``fallback=True``。
    """
    key = str(name or "").strip().lower()
    provider_cls = PROVIDERS.get(key)
    if provider_cls is None:
        supported = " / ".join(sorted(PROVIDERS))
        raise ValueError(f"未知的声音克隆 Provider：{name!r}；可用取值：{supported}")
    return provider_cls(**kwargs)


__all__ = [
    "EDGE_TTS_CLI_NAME",
    "EDGE_TTS_DEFAULT_VOICE",
    "EDGE_TTS_TIMEOUT",
    "ELEVENLABS_API_KEY_ENV",
    "ELEVENLABS_BASE_URL",
    "ELEVENLABS_MODEL_ID",
    "ELEVENLABS_OUTPUT_FORMAT",
    "ELEVENLABS_TTS_URL_PREFIX",
    "ELEVENLABS_VOICES_ADD_URL",
    "INVALID_ARGUMENT",
    "PROVIDERS",
    "EdgeTTSProvider",
    "ElevenLabsProvider",
    "LocalCloneProvider",
    "get_provider",
]
