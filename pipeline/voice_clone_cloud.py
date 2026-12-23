"""云端声纹克隆 Provider：FishAudio 与 MiniMax。

本模块是 T3a 基座（:mod:`pipeline.voice_clone`）之上的具体 Provider 实现：

* :class:`FishAudioProvider` —— 读取 ``FISH_AUDIO_API_KEY``，克隆走 ``/v1/model``，
  合成走 ``api.fish.audio/v1/tts``；
* :class:`MiniMaxProvider` —— 读取 ``MINIMAX_API_KEY``，克隆走
  ``api.minimaxi.com/v1/voice_clone``，合成走 ``/v1/t2a_v2``。

共同约定：

1. 未配置 Key 时 :meth:`is_configured` 返回 ``False``，且 ``clone_voice`` /
   ``synthesize`` 首行即抛 ``MISSING_API_KEY``；
2. ``clone_voice`` 必须在任何网络调用之前先执行 T3a 的
   :func:`validate_voice_sample`（干声时长 / 信噪比校验）；
3. 401 / 403 → ``AUTH_FAILED``，5xx / 超时 / 网络异常 → ``PROVIDER_ERROR``，
   由 :func:`pipeline.voice_clone._http_request` 统一归一；
4. **不存在任何静默回退路径**：克隆失败一律抛出 :class:`VoiceCloneError`，
   绝不返回伪造的 ``voice_id``，也绝不悄悄改用假音频。
"""
from __future__ import annotations

import base64
import binascii
import json
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

try:  # 作为包导入（``pipeline.voice_clone_cloud``）
    from .voice_clone import (
        DEFAULT_HTTP_TIMEOUT,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        SynthesisResult,
        VoiceCloneError,
        VoiceProvider,
        _http_request,
        validate_voice_sample,
    )
except ImportError:  # pragma: no cover - 作为脚本/顶层模块导入
    from voice_clone import (  # type: ignore
        DEFAULT_HTTP_TIMEOUT,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        SynthesisResult,
        VoiceCloneError,
        VoiceProvider,
        _http_request,
        validate_voice_sample,
    )

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
FISH_AUDIO_API_KEY_ENV = "FISH_AUDIO_API_KEY"
FISH_AUDIO_BASE_URL = "https://api.fish.audio"
FISH_AUDIO_MODEL_URL = f"{FISH_AUDIO_BASE_URL}/v1/model"
FISH_AUDIO_TTS_URL = f"{FISH_AUDIO_BASE_URL}/v1/tts"

MINIMAX_API_KEY_ENV = "MINIMAX_API_KEY"
MINIMAX_BASE_URL = "https://api.minimaxi.com"
MINIMAX_VOICE_CLONE_URL = f"{MINIMAX_BASE_URL}/v1/voice_clone"
MINIMAX_T2A_URL = f"{MINIMAX_BASE_URL}/v1/t2a_v2"
#: MiniMax 建议的默认合成模型（与 t2a_v2 接口配套）。
MINIMAX_DEFAULT_MODEL = "speech-02-hd"

#: 上传干声时使用的表单字段名。
CLONE_UPLOAD_FIELD = "audio"

#: 合成音频候选字段名（不同 Provider / 版本字段名不完全统一，按优先级提取）。
_AUDIO_PAYLOAD_KEYS = (
    "audio",
    "audio_base64",
    "audio_file",
    "audio_content",
    "audio_url",
    "url",
    "file",
)

#: 缺少必填参数（如 ``voice_id`` 为空）时的错误码。
#:
#: 语义上与 ``MISSING_API_KEY`` 严格区分：后者表示 .env 里没配 Key（用户需去补
#: 配置），本码表示调用方少传了参数（需要先克隆音色 / 补传参），前端可据此给出
#: 可执行提示。
INVALID_ARGUMENT = "INVALID_ARGUMENT"

#: 音频容器魔数（裸流分支用于区分「真音频」与「纯文本 / HTML 错误页」）。
_AUDIO_MAGIC_PREFIXES: tuple[bytes, ...] = (
    b"RIFF",       # WAV / AVI
    b"ID3",        # MP3（带 ID3 标签）
    b"OggS",       # Ogg
    b"fLaC",       # FLAC
    b"\x1a\x45\xdf\xa3",  # WebM / Matroska
    b"\xff\xfb",   # MP3 帧同步
    b"\xff\xf3",
    b"\xff\xf2",
    b"\xff\xfa",
)


# --------------------------------------------------------------------------- #
# 通用小工具
# --------------------------------------------------------------------------- #
def _api_key(env_name: str) -> str:
    """读取环境变量中的 API Key（去空白；缺失返回空串）。"""
    return str(os.environ.get(env_name, "") or "").strip()


#: 干声扩展名 → MIME 白名单（不依赖系统 mimetypes 数据库，避免 x-wav 之类的差异）。
_AUDIO_MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".wave": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
    ".pcm": "audio/pcm",
}


def _mime_type(audio_path: Path) -> str:
    """按扩展名推断上传干声的 MIME 类型（未知扩展名回退 audio/wav）。"""
    suffix = audio_path.suffix.lower()
    if suffix in _AUDIO_MIME_BY_SUFFIX:
        return _AUDIO_MIME_BY_SUFFIX[suffix]
    guessed, _ = mimetypes.guess_type(str(audio_path))
    if guessed and guessed.startswith("audio/"):
        return guessed
    return "audio/wav"


def _build_multipart(
    fields: dict[str, str],
    file_field: str,
    file_name: str,
    file_bytes: bytes,
    content_type: str,
) -> tuple[bytes, str]:
    """构造 ``multipart/form-data`` 请求体，返回 ``(body, content_type_header)``。"""
    boundary = f"----VoiceCloneBoundary{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for key, value in fields.items():
        chunks.append(f"--{boundary}\r\n".encode("utf-8"))
        chunks.append(
            f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8")
        )
        chunks.append(str(value).encode("utf-8"))
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}\r\n".encode("utf-8"))
    chunks.append(
        f'Content-Disposition: form-data; name="{file_field}"; '
        f'filename="{file_name}"\r\n'.encode("utf-8")
    )
    chunks.append(f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"))
    chunks.append(file_bytes)
    chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(chunks)
    return body, f"multipart/form-data; boundary={boundary}"


def _resolved_path(audio_path: str) -> Path:
    """按 ``Path.parts`` 精确拒绝含 ``..`` 的路径（防绝对路径穿越绕过边界校验）。"""
    raw = str(audio_path or "").strip()
    if not raw:
        raise VoiceCloneError(
            "未提供干声文件路径，请上传 WAV 格式干声（时长≥15 秒、安静环境录制）后重试",
            code=PROVIDER_ERROR,
        )
    parts = Path(raw).expanduser().parts
    if ".." in parts:
        raise VoiceCloneError(
            f"干声文件路径非法（含上级目录引用）：{raw}，请改用工作目录内的干声文件后重试",
            code=PROVIDER_ERROR,
        )
    return Path(raw).expanduser().resolve()


def _read_audio_file(audio_path: str) -> tuple[Path, bytes]:
    """读取干声文件内容（缺失 / 越界 / 不可读一律抛 ``PROVIDER_ERROR``，不做静默兜底）。"""
    path = _resolved_path(audio_path)
    if not path.exists():
        raise VoiceCloneError(
            f"找不到干声文件：{path}，请确认文件未被移动或删除后重试",
            code=PROVIDER_ERROR,
        )
    if path.is_dir():
        raise VoiceCloneError(
            f"干声路径指向的是目录而非音频文件：{path}，请改用 WAV 干声文件后重试",
            code=PROVIDER_ERROR,
        )
    try:
        return path, path.read_bytes()
    except OSError as exc:
        raise VoiceCloneError(
            f"无法读取干声文件（{exc}），请确认文件存在且有读取权限后重试",
            code=PROVIDER_ERROR,
        ) from exc


def _to_wav_path(audio_path: str, tmpdir: str) -> Path:
    """把干声统一成 WAV 路径：仅 WAV 可提交给云端 Provider。

    T3a 的 :func:`validate_voice_sample` 只解析 WAV，因此对 MP3 / M4A 等格式
    此处用 ffmpeg 转成 16bit 单声道 WAV；缺 ffmpeg 或转码失败时**显式报错**
    （绝不把非 WAV 字节当干声上传，也绝不静默降级）。

    产物生命周期：干声本就是 WAV 时直接返回**源路径**（调用方只读、不清理）；
    需要转码时产物一律落在调用方传入的临时目录 ``tmpdir`` 下，文件名由 ``uuid``
    保证唯一，其生命周期由 ``tmpdir`` 的上下文管理器兜底（失败路径由
    :func:`_remove_quietly` 立即清理）。**绝不在用户素材目录落盘**，因此并发的
    多次克隆既不会互相覆盖，也不会在用户目录留下或覆盖同名的 ``converted.wav``。
    """
    source = _resolved_path(audio_path)
    if source.suffix.lower() in (".wav", ".wave"):
        return source
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise VoiceCloneError(
            f"干声为 {source.suffix or '未知'} 格式，需要先转成 WAV 后上传；"
            "当前环境未找到 ffmpeg，请安装 ffmpeg 或改用 WAV 干声后重试",
            code=PROVIDER_ERROR,
        )
    # 转码产物**一律**落在调用方传入的临时目录 ``tmpdir`` 下，文件名由 ``uuid`` 保证
    # 唯一：真实 ffmpeg 与任何替身（stub）都从输出参数拿到同一个路径并写在同一处，
    # 不会出现「ffmpeg 成功写了别处、我们却判它没产出文件」的误判；同时彻底避免并发
    # 克隆互相覆盖，以及往用户素材目录写入固定文件名的副作用文件。
    target = _transcode_target(source, tmpdir)
    try:
        completed = subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-i", str(source),
                "-ac", "1", "-ar", "16000", "-sample_fmt", "s16",
                str(target),
            ],
            capture_output=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        _remove_quietly(target)
        raise VoiceCloneError(
            f"干声转码为 WAV 失败（{exc}），请改用 WAV 干声或检查 ffmpeg 安装后重试",
            code=PROVIDER_ERROR,
        ) from exc
    if completed.returncode != 0 or not target.exists() or target.stat().st_size == 0:
        detail = (completed.stderr or b"").decode("utf-8", errors="replace").strip()[:120]
        _remove_quietly(target)
        raise VoiceCloneError(
            f"干声转码为 WAV 失败（{detail or 'ffmpeg 未产出文件'}），"
            "请改用 WAV 干声后重试",
            code=PROVIDER_ERROR,
        )
    return target


def _transcode_target(source: Path, tmpdir: str) -> Path:
    """为 ``source`` 选定的转码产物路径：``tmpdir`` 下由 ``uuid`` 保证的唯一名。

    路径只由 ``tmpdir`` 决定，**不再探测或写入源文件所在目录**：既不会在用户素材目录
    留下（或覆盖）名为 ``converted.wav`` 的副作用文件，也不会让并发的两次克隆落到同一
    个文件上产生脏写 / 读到对方产物的竞态。若 ffmpeg 未按输出参数落盘，
    :func:`_to_wav_path` 仍会显式报错，绝不静默兜底。
    """
    directory = Path(tmpdir)
    directory.mkdir(parents=True, exist_ok=True)
    return directory / f"sample-{Path(source).stem}-{uuid.uuid4().hex}.wav"


def _remove_quietly(path: Path) -> None:
    """清理转码中间产物（失败路径上也不留下隐藏 WAV 文件）。"""
    try:
        path.unlink()
    except OSError:
        pass


def _parse_json(raw: bytes, provider_label: str) -> Any:
    """解析服务端 JSON 响应；非 JSON / 空响应一律 ``PROVIDER_ERROR``。"""
    text = raw.decode("utf-8", errors="replace").strip() if raw else ""
    if not text:
        raise VoiceCloneError(
            f"{provider_label} 返回了空响应，请稍后重试并检查账户状态",
            code=PROVIDER_ERROR,
        )
    try:
        return json.loads(text)
    except ValueError as exc:
        raise VoiceCloneError(
            f"{provider_label} 返回内容不是合法 JSON（{text[:120]}），请检查接口地址与账户状态",
            code=PROVIDER_ERROR,
        ) from exc


def _extract_voice_id(data: Any) -> str:
    """从克隆响应中提取 ``voice_id``（兼容顶层 ``id`` 与 ``data.*`` 嵌套）。"""
    candidates: list[Any] = []

    def collect(node: Any, depth: int = 0) -> None:
        if depth > 4 or not isinstance(node, dict):
            return
        for key in ("voice_id", "voiceId", "id", "model_id", "model"):
            if key in node:
                candidates.append(node[key])
        for nested in ("data", "result", "voice", "model"):
            if isinstance(node.get(nested), dict):
                collect(node[nested], depth + 1)

    collect(data)
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate.strip()
    raise VoiceCloneError(
        "云端声纹克隆响应中缺少 voice_id，无法继续合成；请检查 Provider 返回内容或稍后重试",
        code=PROVIDER_ERROR,
    )


def _check_business_error(data: Any, provider_label: str) -> None:
    """检查 200 响应体内嵌的业务错误（MiniMax 的 ``base_resp`` 风格）。"""
    if not isinstance(data, dict):
        return
    base_resp = data.get("base_resp")
    if isinstance(base_resp, dict):
        status = base_resp.get("status_code", 0)
        try:
            status_int = int(status)
        except (TypeError, ValueError):
            status_int = 0
        if status_int != 0:
            reason = str(base_resp.get("status_msg") or "未知错误")
            raise VoiceCloneError(
                f"{provider_label} 返回业务错误（status_code={status_int}）：{reason}；"
                "请检查 Key 权限、账户余额与请求参数后重试",
                code=PROVIDER_ERROR,
            )


#: 远端音频地址判定（仅 http/https，避免 ``file:`` 之类的协议被当成下载源）。
_URL_PATTERN = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)

#: 服务端在 HTTP 200 响应体里返回业务错误时常见的字段。
_ERROR_MESSAGE_KEYS = ("message", "msg", "error", "detail", "err_msg")


def _looks_like_url(value: str) -> bool:
    return bool(_URL_PATTERN.match(str(value or "").strip()))


def _strip_code_fence(value: str) -> str:
    """去掉 markdown 代码围栏（部分部署会把 base64 包在 ```...``` 里）。"""
    text = str(value or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _as_audio_bytes(payload: Any, provider_label: str) -> bytes:
    """把响应体载荷（base64 字符串 / bytes）解码成音频字节。

    ``bytes`` 原样返回；``str`` 先去围栏再按 base64 解码；解码失败或类型不受
    支持时显式报 ``PROVIDER_ERROR``（绝不返回空字节伪装成功）。
    """
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload)
    if isinstance(payload, str):
        return _b64decode(payload, provider_label)
    raise VoiceCloneError(
        f"{provider_label} 合成响应中的音频字段类型不受支持（{type(payload).__name__}），"
        "请检查接口版本与返回格式后重试",
        code=PROVIDER_ERROR,
    )


def _download_audio(url: str, headers: dict[str, str], timeout: float,
                    provider_label: str) -> bytes:
    """回源下载音频 URL（统一错误码映射），并校验下载内容确实是音频。"""
    audio_bytes = _http_request(url, payload=None, headers=headers, timeout=timeout)
    _assert_audio_bytes(audio_bytes, provider_label)
    return audio_bytes


def _b64decode(value: str, provider_label: str = "声音克隆服务") -> bytes:
    """宽容地解码 base64（允许 data URI 前缀、代码围栏与缺失填充）。"""
    text = _strip_code_fence(str(value or ""))
    payload = text.split(",", 1)[1] if text.startswith("data:") else text
    payload = re.sub(r"\s+", "", payload)
    if not payload:
        raise VoiceCloneError(
            f"{provider_label} 返回的音频内容为空，请稍后重试",
            code=PROVIDER_ERROR,
        )
    padding = (-len(payload)) % 4
    try:
        return base64.b64decode(payload + "=" * padding, validate=False)
    except (ValueError, binascii.Error) as exc:
        raise VoiceCloneError(
            f"{provider_label} 返回的音频不是合法 base64（{exc}），"
            "请检查接口返回格式后重试",
            code=PROVIDER_ERROR,
        ) from exc


def _looks_like_audio(raw: bytes) -> bool:
    """按容器魔数判断字节流是否为音频（用于拦截 HTML / 纯文本错误页）。"""
    if not raw:
        return False
    if raw.startswith(_AUDIO_MAGIC_PREFIXES):
        return True
    # MP4 / M4A：``\x00\x00\x00\x??ftyp``。
    if len(raw) >= 8 and raw[4:8] == b"ftyp":
        return True
    # 无 ID3 标签的裸 MP3 帧：``\xff\xe?`` / ``\xff\xf?``。
    return len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0


def _assert_audio_bytes(raw: bytes, provider_label: str) -> bytes:
    """裸流分支的内容探测：不是音频就显式报 ``PROVIDER_ERROR``（红线 3）。"""
    if not raw:
        raise VoiceCloneError(
            f"{provider_label} 返回了空响应，请稍后重试并检查账户状态",
            code=PROVIDER_ERROR,
        )
    if _looks_like_audio(raw):
        return raw
    preview = raw[:120].decode("utf-8", errors="replace").replace("\n", " ").strip()
    try:
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError):
        parsed = None
    if isinstance(parsed, dict):
        _check_business_error(parsed, provider_label)
        detail = next(
            (
                str(parsed[key])
                for key in _ERROR_MESSAGE_KEYS
                if isinstance(parsed.get(key), str) and str(parsed[key]).strip()
            ),
            preview,
        )
        raise VoiceCloneError(
            f"{provider_label} 返回的响应不包含音频数据（{detail}），"
            "请检查接口地址与账户状态后重试",
            code=PROVIDER_ERROR,
        )
    raise VoiceCloneError(
        f"{provider_label} 返回的响应不是音频内容（{preview}），"
        "请检查接口地址、网关配置与账户状态后重试",
        code=PROVIDER_ERROR,
    )


def _collect_audio_payload(data: Any) -> Any:
    """在响应体内按优先级寻找音频载荷（base64 / 二进制 / URL）。"""
    if not isinstance(data, dict):
        return None
    for key in _AUDIO_PAYLOAD_KEYS:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, (bytes, bytearray)) and value:
            return bytes(value)
    for nested in ("data", "result", "audio_file"):
        node = data.get(nested)
        if isinstance(node, dict):
            found = _collect_audio_payload(node)
            if found is not None:
                return found
    return None


def _wav_header_duration(raw: bytes) -> float | None:
    """解析 WAV 头部推算时长（失败返回 ``None``）。"""
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        return None
    channels = frame_rate = bits = 0
    offset = 12
    data_size = 0
    while offset + 8 <= len(raw):
        chunk_id = raw[offset:offset + 4]
        chunk_size = struct.unpack("<I", raw[offset + 4:offset + 8])[0]
        body_start = offset + 8
        if chunk_id == b"fmt " and body_start + 16 <= len(raw):
            _, channels, frame_rate = struct.unpack(
                "<HHI", raw[body_start:body_start + 8]
            )
            bits = struct.unpack("<H", raw[body_start + 14:body_start + 16])[0]
        elif chunk_id == b"data":
            data_size = min(chunk_size, max(0, len(raw) - body_start))
            break
        offset = body_start + chunk_size + (chunk_size % 2)
    bytes_per_frame = channels * max(1, bits // 8)
    if channels <= 0 or frame_rate <= 0 or bytes_per_frame <= 0:
        return None
    frames = data_size // bytes_per_frame
    if frames <= 0:
        return None
    return frames / float(frame_rate)


def _estimate_duration(audio_bytes: bytes, text: str) -> float:
    """估算合成音频时长：优先 WAV 头部，其次按中文语速近似。"""
    wav_duration = _wav_header_duration(audio_bytes)
    if wav_duration and wav_duration > 0:
        return round(wav_duration, 3)
    characters = len(re.sub(r"\s+", "", text or ""))
    return round(max(0.5, characters * 0.22), 3)


def _write_audio(out_path: str, audio_bytes: bytes, provider_label: str) -> Path:
    """把合成音频写入 ``out_path``（失败时抛 ``PROVIDER_ERROR``）。"""
    if not audio_bytes:
        raise VoiceCloneError(
            f"{provider_label} 返回的音频内容为空，未生成有效音频文件，请稍后重试",
            code=PROVIDER_ERROR,
        )
    target = Path(str(out_path)).expanduser()
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(audio_bytes)
    except OSError as exc:
        raise VoiceCloneError(
            f"无法写入合成音频到 {target}（{exc}），请检查输出目录权限后重试",
            code=PROVIDER_ERROR,
        ) from exc
    return target


def _whole_sentence_timestamps(text: str, duration: float) -> list[dict[str, Any]]:
    """整句级时间戳近似（后续由 T3c 增强为词级）。"""
    return [{"word": text or "", "start": 0.0, "end": round(float(duration), 3)}]


# --------------------------------------------------------------------------- #
# FishAudio
# --------------------------------------------------------------------------- #
class FishAudioProvider(VoiceProvider):
    """FishAudio 云端声纹克隆 Provider。

    * 克隆：``POST https://api.fish.audio/v1/model``（multipart 上传干声）；
    * 合成：``POST https://api.fish.audio/v1/tts``（``reference_id`` 指定音色）。
    """

    name = "fish_audio"

    def __init__(self, timeout: float = DEFAULT_HTTP_TIMEOUT) -> None:
        self.timeout = float(timeout)

    # ------------------------------------------------------------------ #
    def is_configured(self) -> bool:
        """``FISH_AUDIO_API_KEY`` 是否存在且非空。"""
        return bool(_api_key(FISH_AUDIO_API_KEY_ENV))

    def require_configured(self) -> None:
        """未配置 ``FISH_AUDIO_API_KEY`` 时抛 ``MISSING_API_KEY``（指明变量名）。"""
        if not self.is_configured():
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{FISH_AUDIO_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        key = _api_key(FISH_AUDIO_API_KEY_ENV)
        if not key:
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{FISH_AUDIO_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )
        headers = {"Authorization": f"Bearer {key}"}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    # ------------------------------------------------------------------ #
    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """上传干声创建音色模型，返回 ``voice_id``。"""
        # 凭据优先：缺 Key 时无论干声是否合格都必须报 MISSING_API_KEY —— 唯一可
        # 执行的修复动作是去 .env 补 Key（若先校验干声，短素材会把用户误导去
        # 「重新录制 15 秒干声」，重录后仍因缺 Key 失败）。两项检查都在任何 HTTP
        # 调用与 ffmpeg 转码之前完成，不合格素材绝不触达网络。
        self.require_configured()
        validate_voice_sample(audio_path)

        with tempfile.TemporaryDirectory(prefix="voice-clone-fish-") as tmpdir:
            # 非 WAV 干声先经 ffmpeg 转码（validate_voice_sample 只解析 WAV）。
            path = _to_wav_path(audio_path, tmpdir)
            path, file_bytes = _read_audio_file(str(path))
            title = str(display_name or "").strip() or path.stem or "voice"
            body, content_type = _build_multipart(
                fields={"title": title, "type": "tts", "train_mode": "fast"},
                file_field=CLONE_UPLOAD_FIELD,
                file_name=path.name,
                file_bytes=file_bytes,
                content_type=_mime_type(path),
            )
            raw = _http_request(
                FISH_AUDIO_MODEL_URL,
                payload=body,
                headers=self._headers(content_type),
                timeout=self.timeout,
            )
        data = _parse_json(raw, self.name)
        _check_business_error(data, self.name)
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
            FISH_AUDIO_TTS_URL,
            payload={
                "text": content,
                "reference_id": str(voice_id).strip(),
                "format": "wav",
            },
            headers=self._headers(),
            timeout=self.timeout,
        )

        audio_bytes: bytes | None = None
        duration = 0.0
        try:
            data = json.loads(raw.decode("utf-8", errors="replace")) if raw else None
        except ValueError:
            data = None
        if isinstance(data, dict):
            _check_business_error(data, self.name)
            payload = _collect_audio_payload(data)
            if isinstance(payload, (bytes, bytearray)):
                audio_bytes = bytes(payload)
            elif isinstance(payload, str):
                if _looks_like_url(payload):
                    audio_bytes = _download_audio(
                        payload.strip(), self._headers(), self.timeout, self.name
                    )
                else:
                    audio_bytes = _as_audio_bytes(payload, self.name)
        elif raw:
            # 部分部署直接返回裸音频流：必须做内容探测，绝不把 HTML / 纯文本
            # 错误页当成音频落盘（否则会把失败静默伪装成成功）。
            audio_bytes = _assert_audio_bytes(raw, self.name)

        if audio_bytes is None:
            raise VoiceCloneError(
                f"{self.name} 合成响应中未包含音频数据，请检查接口版本与返回格式后重试",
                code=PROVIDER_ERROR,
            )

        written = _write_audio(out_path, audio_bytes, self.name)
        duration = _estimate_duration(audio_bytes, content)
        return SynthesisResult(
            audio_file=str(written),
            duration_seconds=duration,
            word_timestamps=_whole_sentence_timestamps(content, duration),
        )


# --------------------------------------------------------------------------- #
# MiniMax
# --------------------------------------------------------------------------- #
class MiniMaxProvider(VoiceProvider):
    """MiniMax 云端声纹克隆 Provider。

    * 克隆：``POST https://api.minimaxi.com/v1/voice_clone``（multipart 上传干声）；
    * 合成：``POST https://api.minimaxi.com/v1/t2a_v2``。
    """

    name = "minimax"

    def __init__(self, timeout: float = DEFAULT_HTTP_TIMEOUT,
                 model: str = MINIMAX_DEFAULT_MODEL) -> None:
        self.timeout = float(timeout)
        self.model = str(model or MINIMAX_DEFAULT_MODEL)

    # ------------------------------------------------------------------ #
    def is_configured(self) -> bool:
        """``MINIMAX_API_KEY`` 是否存在且非空。"""
        return bool(_api_key(MINIMAX_API_KEY_ENV))

    def require_configured(self) -> None:
        """未配置 ``MINIMAX_API_KEY`` 时抛 ``MISSING_API_KEY``（指明变量名）。"""
        if not self.is_configured():
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{MINIMAX_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )

    def _headers(self, content_type: str | None = None) -> dict[str, str]:
        key = _api_key(MINIMAX_API_KEY_ENV)
        if not key:
            raise VoiceCloneError(
                f"{self.name} 声音克隆服务未配置 API Key，请先在 .env 中填写 "
                f"{MINIMAX_API_KEY_ENV} 后重试",
                code=MISSING_API_KEY,
            )
        headers = {"Authorization": f"Bearer {key}"}
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    # ------------------------------------------------------------------ #
    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """上传干声创建音色，返回 ``voice_id``。"""
        # 凭据优先：缺 Key 时无论干声是否合格都必须报 MISSING_API_KEY —— 唯一可
        # 执行的修复动作是去 .env 补 Key（若先校验干声，短素材会把用户误导去
        # 「重新录制 15 秒干声」，重录后仍因缺 Key 失败）。两项检查都在任何 HTTP
        # 调用与 ffmpeg 转码之前完成，不合格素材绝不触达网络。
        self.require_configured()
        validate_voice_sample(audio_path)

        with tempfile.TemporaryDirectory(prefix="voice-clone-minimax-") as tmpdir:
            # 非 WAV 干声先经 ffmpeg 转码（validate_voice_sample 只解析 WAV）。
            path = _to_wav_path(audio_path, tmpdir)
            path, file_bytes = _read_audio_file(str(path))
            voice_id_hint = str(display_name or "").strip() or path.stem or "voice"
            body, content_type = _build_multipart(
                fields={"voice_id": voice_id_hint},
                file_field=CLONE_UPLOAD_FIELD,
                file_name=path.name,
                file_bytes=file_bytes,
                content_type=_mime_type(path),
            )
            raw = _http_request(
                MINIMAX_VOICE_CLONE_URL,
                payload=body,
                headers=self._headers(content_type),
                timeout=self.timeout,
            )
        data = _parse_json(raw, self.name)
        _check_business_error(data, self.name)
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
            MINIMAX_T2A_URL,
            payload={
                "model": self.model,
                "text": content,
                "stream": False,
                "voice_setting": {
                    "voice_id": str(voice_id).strip(),
                    "speed": 1.0,
                    "vol": 1.0,
                    "pitch": 0,
                },
                "audio_setting": {
                    "sample_rate": 32000,
                    "bitrate": 128000,
                    "format": "wav",
                    "channel": 1,
                },
            },
            headers=self._headers(),
            timeout=self.timeout,
        )
        data = _parse_json(raw, self.name)
        if not isinstance(data, dict):
            raise VoiceCloneError(
                f"{self.name} 返回了非对象响应，请检查接口地址与账户状态后重试",
                code=PROVIDER_ERROR,
            )
        _check_business_error(data, self.name)
        payload = _collect_audio_payload(data)
        if isinstance(payload, (bytes, bytearray)):
            audio_bytes = bytes(payload)
        elif isinstance(payload, str):
            # 与 FishAudio 统一：URL 载荷回源下载，base64 载荷解码，二者都不是
            # 时显式报 PROVIDER_ERROR（绝不把 URL 当 base64 硬解）。
            if _looks_like_url(payload):
                audio_bytes = _download_audio(
                    payload.strip(), self._headers(), self.timeout, self.name
                )
            else:
                audio_bytes = _as_audio_bytes(payload, self.name)
        else:
            raise VoiceCloneError(
                f"{self.name} 合成响应中未包含音频数据，请检查接口版本与返回格式后重试",
                code=PROVIDER_ERROR,
            )

        written = _write_audio(out_path, audio_bytes, self.name)
        duration = _estimate_duration(audio_bytes, content)
        return SynthesisResult(
            audio_file=str(written),
            duration_seconds=duration,
            word_timestamps=_whole_sentence_timestamps(content, duration),
        )


#: 已注册的云端 Provider 名称 → 类（供 runner 按名称选择实现）。
CLOUD_PROVIDERS: dict[str, type[VoiceProvider]] = {
    FishAudioProvider.name: FishAudioProvider,
    MiniMaxProvider.name: MiniMaxProvider,
}


__all__ = [
    "CLONE_UPLOAD_FIELD",
    "INVALID_ARGUMENT",
    "CLOUD_PROVIDERS",
    "FISH_AUDIO_API_KEY_ENV",
    "FISH_AUDIO_BASE_URL",
    "FISH_AUDIO_MODEL_URL",
    "FISH_AUDIO_TTS_URL",
    "FishAudioProvider",
    "MINIMAX_API_KEY_ENV",
    "MINIMAX_BASE_URL",
    "MINIMAX_DEFAULT_MODEL",
    "MINIMAX_T2A_URL",
    "MINIMAX_VOICE_CLONE_URL",
    "MiniMaxProvider",
]
