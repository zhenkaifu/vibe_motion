"""声音克隆的核心抽象与音频质量校验基座。

本模块只提供 *契约* 与 *共用工具*，不包含任何具体 Provider 实现：

* :class:`VoiceCloneError` —— 带错误码与中文修复指引的统一异常；
* :class:`SynthesisResult` —— 合成结果（音频文件 / 时长 / 词级时间戳）；
* :class:`VoiceProvider` —— 抽象基类，``name`` / ``is_configured`` / ``clone_voice`` / ``synthesize``；
* :func:`validate_voice_sample` —— 干声时长与信噪比的共用前置校验纯函数；
* :func:`_http_request` —— 供各 Provider 复用的 urllib 封装（错误码归一）。

后续的 Provider 实现（T3b / T3c）与 runner（T9）统一复用这里的错误码，
因此调用方只需捕获 :class:`VoiceCloneError` 即可拿到稳定的 ``code`` 与可读指引。
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
import json
import socket
import urllib.error
import urllib.request
import wave
from pathlib import Path
from typing import Any, Iterable


# --------------------------------------------------------------------------- #
# 错误码
# --------------------------------------------------------------------------- #
MISSING_API_KEY = "MISSING_API_KEY"
AUTH_FAILED = "AUTH_FAILED"
AUDIO_TOO_SHORT = "AUDIO_TOO_SHORT"
LOW_SNR = "LOW_SNR"
PROVIDER_ERROR = "PROVIDER_ERROR"
FALLBACK_REQUIRED = "FALLBACK_REQUIRED"

ERROR_CODES = frozenset({
    MISSING_API_KEY,
    AUTH_FAILED,
    AUDIO_TOO_SHORT,
    LOW_SNR,
    PROVIDER_ERROR,
    FALLBACK_REQUIRED,
})

# 干声最短时长（秒）：低于此值视为素材不足。
MIN_SAMPLE_SECONDS = 10.0
# 面向用户的录制要求提示（短于 10 秒直接拒绝）。
SHORT_SAMPLE_HINT = "干声需≥15 秒，请重新录制"

# 帧 RMS 相对方差阈值（方差 / 均值²，即变异系数平方）。
# 低于该值说明整段音频能量几乎没有起伏：近似静音、恒定底噪或恒定纯音均判定为低信噪比。
RMS_VARIANCE_THRESHOLD = 0.01
# 单帧 RMS 的绝对静音阈值（满刻度为 1.0 的归一化幅度）。
SILENCE_RMS_THRESHOLD = 1e-4
# 分帧长度（秒），用于计算能量方差。
FRAME_SECONDS = 0.05
# 默认 HTTP 超时（秒）。
DEFAULT_HTTP_TIMEOUT = 10.0


class VoiceCloneError(Exception):
    """声音克隆链路统一异常：``message`` 面向用户，``code`` 面向程序。"""

    def __init__(self, message: str, code: str = PROVIDER_ERROR) -> None:
        self.message = str(message)
        self.code = code or PROVIDER_ERROR
        super().__init__(self.message)

    def __str__(self) -> str:  # pragma: no cover - 仅用于可读日志
        return f"[{self.code}] {self.message}"

    def to_dict(self) -> dict[str, str]:
        """前端可直接序列化的错误结构。"""
        return {"code": self.code, "message": self.message}


@dataclass
class SynthesisResult:
    """一次语音合成的结果。

    ``word_timestamps`` 为 ``[{word, start, end}, ...]``，用于动态字幕对齐；
    无法提供词级时间戳时保持为空列表。
    """

    audio_file: str
    duration_seconds: float
    word_timestamps: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "audioFile": self.audio_file,
            "durationSeconds": self.duration_seconds,
            "wordTimestamps": list(self.word_timestamps),
        }


class VoiceProvider(abc.ABC):
    """声音克隆 Provider 抽象基类（不提供任何默认实现）。"""

    #: Provider 名称，子类必须覆盖。
    name: str = ""

    @abc.abstractmethod
    def is_configured(self) -> bool:
        """凭据是否齐备（缺少 Key 时返回 ``False``，由调用方抛 MISSING_API_KEY）。"""

    @abc.abstractmethod
    def clone_voice(self, audio_path: str, display_name: str) -> str:
        """上传干声并返回 ``voice_id``。"""

    @abc.abstractmethod
    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        """把 ``text`` 用 ``voice_id`` 合成到 ``out_path``。"""

    # ------------------------------------------------------------------ #
    # 共用小工具（非抽象，子类可直接使用）
    # ------------------------------------------------------------------ #
    def require_configured(self) -> None:
        """统一的前置检查：未配置凭据时抛出 MISSING_API_KEY。"""
        if not self.is_configured():
            raise VoiceCloneError(
                f"{self.name or '该'}声音克隆服务未配置 API Key，"
                "请先在 .env 中填写对应的声音克隆 Key 后重试",
                code=MISSING_API_KEY,
            )

    def fail(self, message: str, code: str = PROVIDER_ERROR) -> VoiceCloneError:
        """构造带 Provider 上下文的异常（不抛出，便于 ``raise provider.fail(...)``）。"""
        return VoiceCloneError(message, code=code)


# --------------------------------------------------------------------------- #
# 干声校验
# --------------------------------------------------------------------------- #
def validate_voice_sample(audio_path: str) -> None:
    """校验克隆用干声素材（纯函数，只读文件不改动）。

    规则：
    1. 文件缺失 / 无法用标准库 ``wave`` 解析 → ``PROVIDER_ERROR``（提示上传 WAV/MP3/M4A 干声）；
    2. 时长 < 10 秒 → ``AUDIO_TOO_SHORT``（提示 ``干声需≥15 秒，请重新录制``）；
    3. 分帧 RMS 能量几乎没有起伏（近似静音 / 恒定底噪）或整体能量过低 → ``LOW_SNR``。

    校验通过则静默返回 ``None``。
    """
    raw_path = str(audio_path or "").strip()
    if not raw_path:
        raise VoiceCloneError(
            "未提供干声文件路径，请上传 WAV/MP3/M4A 干声（录音时长≥15 秒、安静环境录制）后重试",
            code=PROVIDER_ERROR,
        )
    path = Path(raw_path).expanduser()
    if not path.exists():
        raise VoiceCloneError(
            "找不到干声文件，请上传 WAV/MP3/M4A 干声（录音时长≥15 秒、安静环境录制）后重试",
            code=PROVIDER_ERROR,
        )

    try:
        with wave.open(str(path), "rb") as handle:
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            frame_rate = handle.getframerate()
            total_frames = handle.getnframes()
            raw = handle.readframes(total_frames)
    except (wave.Error, EOFError, OSError) as exc:
        raise VoiceCloneError(
            f"无法解析干声文件（{exc}），请上传 WAV/MP3/M4A 干声；"
            "推荐导出未压缩 WAV 以减少解码问题",
            code=PROVIDER_ERROR,
        ) from exc

    if channels <= 0 or frame_rate <= 0:
        raise VoiceCloneError(
            "干声文件头部信息不完整，请上传 WAV/MP3/M4A 干声后重试",
            code=PROVIDER_ERROR,
        )

    samples = _decode_pcm(raw, sample_width)
    frame_count = len(samples) // channels
    duration = frame_count / float(frame_rate)

    if frame_count == 0:
        raise VoiceCloneError(
            f"干声没有可用的音频内容，{SHORT_SAMPLE_HINT}",
            code=AUDIO_TOO_SHORT,
        )

    if duration < MIN_SAMPLE_SECONDS:
        raise VoiceCloneError(
            f"干声时长仅 {duration:.1f} 秒，{SHORT_SAMPLE_HINT}",
            code=AUDIO_TOO_SHORT,
        )

    rms_values = _frame_rms(samples, channels, frame_rate)
    peak_rms = max(rms_values) if rms_values else 0.0
    if peak_rms < SILENCE_RMS_THRESHOLD or _relative_variance(rms_values) < RMS_VARIANCE_THRESHOLD:
        raise VoiceCloneError(
            "干声音量过低或信噪比不足（能量几乎无起伏，近似静音 / 恒定底噪），"
            "请在安静环境用更高音量重新录制，并确认麦克风输入正常",
            code=LOW_SNR,
        )


def _decode_pcm(raw: bytes, sample_width: int) -> list[float]:
    """把 PCM 字节归一化为 [-1.0, 1.0] 的浮点样本列表（支持 8/16/24/32 位）。"""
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
    raise VoiceCloneError(
        f"不支持的干声位深（{sample_width * 8} bit），请上传标准 WAV/MP3/M4A 干声后重试",
        code=PROVIDER_ERROR,
    )


def _frame_rms(samples: list[float], channels: int, frame_rate: int) -> list[float]:
    """按帧计算 RMS 能量序列。"""
    frame_len = max(1, int(round(frame_rate * FRAME_SECONDS)))
    total = len(samples) // channels
    values: list[float] = []
    for start in range(0, total, frame_len):
        end = min(total, start + frame_len)
        energy = 0.0
        count = 0
        for index in range(start, end):
            base = index * channels
            for channel in range(channels):
                sample = samples[base + channel]
                energy += sample * sample
                count += 1
        if count:
            values.append((energy / count) ** 0.5)
    return values


def _variance(values: Iterable[float]) -> float:
    """绝对方差（保留供外部诊断使用）。"""
    series = list(values)
    if not series:
        return 0.0
    mean = sum(series) / len(series)
    return sum((value - mean) ** 2 for value in series) / len(series)


def _relative_variance(values: Iterable[float]) -> float:
    """归一化能量方差（方差 / 均值²）：与录音音量无关，只反映能量起伏幅度。"""
    series = list(values)
    if not series:
        return 0.0
    mean = sum(series) / len(series)
    if mean <= 0.0:
        return 0.0
    return _variance(series) / (mean * mean)


# --------------------------------------------------------------------------- #
# 共用 HTTP 封装
# --------------------------------------------------------------------------- #
def _http_request(
    url: str,
    payload: Any = None,
    headers: dict[str, str] | None = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    method: str | None = None,
) -> bytes:
    """最小可用的 urllib JSON 请求封装，统一错误码映射。

    * ``payload`` 为 ``bytes`` 时原样发送；为 ``dict`` / ``list`` 时按 JSON 序列化；
    * 401 / 403 → ``AUTH_FAILED``（提示检查 Key 是否有效）；
    * 其他 4xx / 5xx / 网络异常 / 超时 → ``PROVIDER_ERROR``；
    * 成功返回响应体 ``bytes``（调用方自行解析 JSON）。
    """
    if not url or not str(url).strip():
        raise VoiceCloneError("声音克隆服务地址为空，请检查配置", code=PROVIDER_ERROR)

    body: bytes | None = None
    request_headers: dict[str, str] = {"Accept": "application/json"}
    if headers:
        request_headers.update({str(key): str(value) for key, value in headers.items()})

    if isinstance(payload, (bytes, bytearray)):
        body = bytes(payload)
    elif payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers.setdefault("Content-Type", "application/json")

    verb = (method or ("POST" if body is not None else "GET")).upper()
    request = urllib.request.Request(str(url), data=body, headers=request_headers, method=verb)

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = _read_error_body(exc)
        if exc.code in (401, 403):
            raise VoiceCloneError(
                f"声音克隆服务鉴权失败（HTTP {exc.code}）：请检查 Key 是否有效、"
                f"是否已开通对应服务并正确写入 .env{detail}",
                code=AUTH_FAILED,
            ) from exc
        raise VoiceCloneError(
            f"声音克隆服务返回错误（HTTP {exc.code}），请检查请求参数与账户配额后重试{detail}",
            code=PROVIDER_ERROR,
        ) from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason):
            raise VoiceCloneError(
                f"请求声音克隆服务超时（>{timeout} 秒），请检查网络或稍后重试",
                code=PROVIDER_ERROR,
            ) from exc
        raise VoiceCloneError(
            f"无法连接声音克隆服务：{reason}，请检查网络与接口地址后重试",
            code=PROVIDER_ERROR,
        ) from exc
    except (socket.timeout, TimeoutError) as exc:
        raise VoiceCloneError(
            f"请求声音克隆服务超时（>{timeout} 秒），请检查网络或稍后重试",
            code=PROVIDER_ERROR,
        ) from exc
    except ValueError as exc:  # 非法 URL
        raise VoiceCloneError(
            f"声音克隆服务地址无效：{exc}，请检查配置中的接口地址",
            code=PROVIDER_ERROR,
        ) from exc


def _read_error_body(exc: urllib.error.HTTPError) -> str:
    """尽力提取错误响应体摘要附加在错误消息末尾（读取失败时静默忽略）。"""
    try:
        raw = exc.read()
    except Exception:  # pragma: no cover - 读取失败不应掩盖原始错误
        return ""
    if not raw:
        return ""
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return ""
    return f"；返回内容：{text[:200]}"


__all__ = [
    "AUDIO_TOO_SHORT",
    "AUTH_FAILED",
    "DEFAULT_HTTP_TIMEOUT",
    "ERROR_CODES",
    "FALLBACK_REQUIRED",
    "LOW_SNR",
    "MISSING_API_KEY",
    "MIN_SAMPLE_SECONDS",
    "PROVIDER_ERROR",
    "SynthesisResult",
    "VoiceCloneError",
    "VoiceProvider",
    "validate_voice_sample",
    "_http_request",
    "_relative_variance",
]
