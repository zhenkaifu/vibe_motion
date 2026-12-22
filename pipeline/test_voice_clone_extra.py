#!/usr/bin/env python3
"""声纹 Provider 扩展（ElevenLabs / Edge-TTS 回退 / 本地占位 + 工厂）单元测试。

全部用例都在本地运行，不触达真实网络：

* ``urllib.request.urlopen`` 被 ``unittest.mock`` 替换（不发真实 HTTP 请求）；
* ``subprocess.run`` 被替换（不真的调用 ``edge-tts`` CLI）。

覆盖点：

* ``ElevenLabsProvider``：未配 Key → ``MISSING_API_KEY``（缺 Key 优先于素材校验）、
  401 / 403 → ``AUTH_FAILED``、成功克隆返回 ``voice_id``、请求 URL 与 multipart
  字段（``name`` + ``files``）正确、合成带 ``output_format=wav_44100_128``；
* ``EdgeTTSProvider``：``is_configured()`` 恒为 ``True``、``clone_voice`` 抛
  ``FALLBACK_REQUIRED``、``subprocess`` 成功 / 失败路径、静音能量切分的
  ``word_timestamps`` 近似；
* ``LocalCloneProvider``：占位实现的 ``clone_voice`` / ``synthesize`` 抛
  ``NotImplementedError``，且 docstring 写明本地 HTTP / CLI 桥接契约；
* ``get_provider``：五种名字映射到正确类、未知名抛 ``ValueError``、
  不存在任何静默回退分支。
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
import shutil
import subprocess
import tempfile
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest import mock

from pipeline.voice_clone import (
    AUDIO_TOO_SHORT,
    AUTH_FAILED,
    FALLBACK_REQUIRED,
    MISSING_API_KEY,
    PROVIDER_ERROR,
    SynthesisResult,
    VoiceCloneError,
    VoiceProvider,
)
from pipeline.voice_clone_cloud import FishAudioProvider, MiniMaxProvider
from pipeline.voice_clone_extra import (
    EDGE_TTS_DEFAULT_VOICE,
    ELEVENLABS_API_KEY_ENV,
    ELEVENLABS_OUTPUT_FORMAT,
    ELEVENLABS_VOICES_ADD_URL,
    INVALID_ARGUMENT,
    PROVIDERS,
    EdgeTTSProvider,
    ElevenLabsProvider,
    LocalCloneProvider,
    get_provider,
)


# --------------------------------------------------------------------------- #
# 测试夹具
# --------------------------------------------------------------------------- #
def _write_dynamic_wav(path: Path, seconds: float = 20.0, sample_rate: int = 16000) -> None:
    """生成带明显能量起伏的 WAV 干声（可通过 validate_voice_sample）。"""
    total = int(round(seconds * sample_rate))
    frames = bytearray()
    block = 2 * sample_rate
    for index in range(total):
        envelope = 0.9 if (index // block) % 2 == 0 else 0.08
        value = envelope * math.sin(math.tau * 220.0 * index / sample_rate)
        pcm = max(-32768, min(32767, int(round(value * 32767))))
        frames.extend(pcm.to_bytes(2, "little", signed=True))
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))


def _make_wav_bytes(seconds: float = 1.0, sample_rate: int = 16000,
                    silence_gaps: bool = False) -> bytes:
    """在内存里生成合法 WAV 字节（充当 Provider 返回的合成音频）。

    ``silence_gaps=True`` 时在语音段之间插入真实的零能量静音，
    用于验证「静音能量切分」的 ``word_timestamps`` 近似。
    """
    buffer = io.BytesIO()
    total = int(round(seconds * sample_rate))
    frames = bytearray()
    block = max(1, total // 3)
    for index in range(total):
        group = index // block
        loud = (0.45 if group % 2 == 0 else 0.05)
        envelope = loud if not silence_gaps else (0.5 if group % 2 == 0 else 0.0)
        value = envelope * math.sin(math.tau * 220.0 * index / sample_rate)
        pcm = max(-32768, min(32767, int(round(value * 32767))))
        frames.extend(pcm.to_bytes(2, "little", signed=True))
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))
    return buffer.getvalue()


def _fake_response(body: bytes) -> mock.MagicMock:
    """伪造 urlopen 的上下文管理器返回值。"""
    response = mock.MagicMock()
    response.read.return_value = body
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def _http_error(code: int, body: bytes = b'{"detail":"bad"}') -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://provider.test/api",
        code=code,
        msg="error",
        hdrs=None,  # type: ignore[arg-type]
        fp=mock.MagicMock(read=lambda: body),
    )


class _TempCase(unittest.TestCase):
    """公共夹具：临时目录 + 合法 / 过短干声 + 环境变量隔离。"""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="voice-clone-extra-"))
        self.valid_audio = self.tmp / "voice.wav"
        _write_dynamic_wav(self.valid_audio, seconds=20.0)
        self.short_audio = self.tmp / "short.wav"
        _write_dynamic_wav(self.short_audio, seconds=5.0)

        self._env_patch = mock.patch.dict(os.environ, {}, clear=False)
        self._env_patch.start()
        os.environ.pop(ELEVENLABS_API_KEY_ENV, None)

    def tearDown(self) -> None:
        self._env_patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _configured(self, key: str = "el-key-123") -> None:
        os.environ[ELEVENLABS_API_KEY_ENV] = key


# --------------------------------------------------------------------------- #
# ElevenLabs
# --------------------------------------------------------------------------- #
class ElevenLabsProviderTests(_TempCase):
    """ElevenLabs：克隆 /v1/voices/add + 合成 /v1/text-to-speech/{id}。"""

    def _provider(self) -> ElevenLabsProvider:
        return ElevenLabsProvider()

    # -- 基本契约 ------------------------------------------------------ #
    def test_name_declared(self) -> None:
        self.assertEqual(ElevenLabsProvider.name, "elevenlabs")
        self.assertIsInstance(self._provider(), VoiceProvider)

    def test_is_configured_reads_env(self) -> None:
        self.assertFalse(self._provider().is_configured())
        self._configured()
        self.assertTrue(self._provider().is_configured())

    def test_signature_accepts_three_args(self) -> None:
        """基类契约：clone_voice(audio_path, display_name) / synthesize(text, voice_id, out_path)。"""
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=1.0)
        out_path = self.tmp / "sig.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(json.dumps(
                            {"voice_id": "el-voice-1"}).encode())):
            voice_id = self._provider().clone_voice(str(self.valid_audio), "我的音色")
        self.assertEqual(voice_id, "el-voice-1")
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(wav_bytes)):
            result = self._provider().synthesize("你好", "el-voice-1", str(out_path))
        self.assertIsInstance(result, SynthesisResult)

    # -- 缺 Key：MISSING_API_KEY 优先于素材校验 ------------------------ #
    def test_clone_without_key_raises_missing_api_key(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertIn(ELEVENLABS_API_KEY_ENV, ctx.exception.message)
        self.assertFalse(urlopen.called)

    def test_synthesize_without_key_raises_missing_api_key(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "el-voice-1", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertFalse(urlopen.called)

    def test_missing_key_wins_over_bad_audio(self) -> None:
        """缺 Key 时即便干声过短也必须报 MISSING_API_KEY（缺 Key 优先于素材校验）。"""
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.short_audio), "音色")
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertNotEqual(ctx.exception.code, AUDIO_TOO_SHORT)
        self.assertFalse(urlopen.called)

    # -- 克隆成功路径 --------------------------------------------------- #
    def test_clone_success_returns_voice_id(self) -> None:
        self._configured()
        body = json.dumps({"voice_id": "el-voice-abc"}).encode("utf-8")
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(body)) as urlopen:
            voice_id = self._provider().clone_voice(str(self.valid_audio), "我的音色")
        self.assertEqual(voice_id, "el-voice-abc")

        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, ELEVENLABS_VOICES_ADD_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.headers.get("Xi-api-key"), "el-key-123")
        content_type = request.headers.get("Content-type", "")
        self.assertTrue(content_type.startswith("multipart/form-data; boundary="))
        # multipart 必须同时带 name 与 files 两个字段。
        self.assertIn(b'name="name"', request.data)
        self.assertIn(b'name="files"', request.data)
        self.assertIn("我的音色".encode("utf-8"), request.data)

    def test_clone_accepts_nested_voice_id(self) -> None:
        self._configured()
        body = json.dumps({"data": {"voice_id": "nested-id"}}).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            self.assertEqual(self._provider().clone_voice(str(self.valid_audio), "x"),
                             "nested-id")

    def test_clone_response_without_voice_id_raises_provider_error(self) -> None:
        """克隆失败绝不返回伪造 voice_id（无静默回退路径）。"""
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(b'{"status":"ok"}')):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    def test_clone_non_json_response_raises_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(b"<html>gateway</html>")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    def test_clone_business_error_detail_raises_provider_error(self) -> None:
        """HTTP 200 但响应体内嵌业务错误 → 必须显式抛错。"""
        self._configured()
        body = json.dumps({"detail": {"status": "quota_exceeded",
                                      "message": "quota exhausted"}}).encode()
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("quota_exceeded", ctx.exception.message)

    def test_clone_list_detail_business_error_raises_provider_error(self) -> None:
        """FastAPI 风格 ``detail`` 为列表时同样必须显式抛错（绝不静默忽略）。"""
        self._configured()
        body = json.dumps({"detail": [{"loc": ["body", "name"],
                                       "msg": "field required"}]}).encode()
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("field required", ctx.exception.message)

    # -- 鉴权 / 服务端错误 ---------------------------------------------- #
    def test_clone_401_maps_to_auth_failed(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(401)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, AUTH_FAILED)

    def test_clone_403_maps_to_auth_failed(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(403)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, AUTH_FAILED)

    def test_clone_500_maps_to_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        side_effect=_http_error(500, b"boom")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    # -- 干声校验仍然生效 ------------------------------------------------ #
    def test_short_audio_blocked_before_http_call(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.short_audio), "音色")
        self.assertEqual(ctx.exception.code, AUDIO_TOO_SHORT)
        self.assertFalse(urlopen.called)

    def test_clone_missing_file_raises_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.tmp / "nope.wav"), "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(urlopen.called)

    def test_clone_non_wav_validated_on_transcoded_wav(self) -> None:
        """MP3 干声必须先转码，再对**转码后的 WAV** 调用 validate_voice_sample。

        validate_voice_sample 底层只用标准库 wave 解析 WAV：若在原始 MP3 上校验，
        合规干声会被误判成 PROVIDER_ERROR（提示文案还写「上传 WAV/MP3/M4A 干声」），
        用户按提示重传也仍然失败。
        """
        self._configured()
        mp3_path = self.tmp / "voice.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        wav_bytes = _make_wav_bytes(seconds=0.5)
        targets: list[Path] = []

        def _fake_run(cmd, **kwargs):
            self.assertEqual(cmd[0], "/usr/bin/ffmpeg")
            target = Path(cmd[-1])
            targets.append(target)
            target.write_bytes(wav_bytes)
            result = mock.MagicMock()
            result.returncode = 0
            result.stdout = b""
            result.stderr = b""
            return result

        with mock.patch("pipeline.voice_clone_extra.validate_voice_sample") as validate,                 mock.patch("pipeline.voice_clone_cloud.shutil.which",
                           return_value="/usr/bin/ffmpeg"),                 mock.patch("subprocess.run", side_effect=_fake_run),                 mock.patch("urllib.request.urlopen",
                           return_value=_fake_response(
                               b'{"voice_id":"mp3-voice"}')) as urlopen:
            voice_id = self._provider().clone_voice(str(mp3_path), "我的声音")

        self.assertEqual(voice_id, "mp3-voice")
        # 校验用的是转码产物（临时目录下的 .wav），不是用户上传的 .mp3。
        self.assertEqual(len(targets), 1)
        validated = validate.call_args[0][0]
        self.assertEqual(validated, str(targets[0]))
        self.assertTrue(str(validated).endswith(".wav"))
        self.assertNotEqual(validated, str(mp3_path))
        # 上传的也是转码后的 WAV 字节（绝不把 MP3 字节直接提交云端）。
        self.assertIn(wav_bytes[:64], urlopen.call_args[0][0].data)
        self.assertFalse((self.tmp / "converted.wav").exists())

    def test_clone_mp3_real_validation_uses_wave_not_mp3(self) -> None:
        """不打桩 validate_voice_sample：真实 MP3 干声经转码后可通过校验并克隆。

        这正是报错指出的缺陷路径 —— 修复前该调用必然以 PROVIDER_ERROR 失败。
        """
        self._configured()
        mp3_path = self.tmp / "real.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        wav_bytes = _make_wav_bytes(seconds=0.5, sample_rate=16000)
        # 用「能量起伏明显」的 WAV 充当转码产物，才能通过 validate_voice_sample。
        dynamic_wav = self.tmp / "src.wav"
        _write_dynamic_wav(dynamic_wav, seconds=20.0)
        dynamic_bytes = dynamic_wav.read_bytes()

        def _fake_run(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(dynamic_bytes)
            result = mock.MagicMock()
            result.returncode = 0
            result.stdout = b""
            result.stderr = b""
            return result

        with mock.patch("pipeline.voice_clone_cloud.shutil.which",
                        return_value="/usr/bin/ffmpeg"),                 mock.patch("subprocess.run", side_effect=_fake_run),                 mock.patch("urllib.request.urlopen",
                           return_value=_fake_response(
                               b'{"voice_id":"real-mp3-voice"}')):
            voice_id = self._provider().clone_voice(str(mp3_path), "我的声音")
        self.assertEqual(voice_id, "real-mp3-voice")
        self.assertNotEqual(wav_bytes, b"")

    def test_clone_path_traversal_rejected(self) -> None:
        """含 ``..`` 的路径必须按 Path.parts 精确拒绝（防目录穿越）。"""
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(
                    f"{self.tmp}/../{self.tmp.name}/{self.valid_audio.name}", "音色")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("非法", ctx.exception.message)
        self.assertFalse(urlopen.called)

    # -- 合成 ------------------------------------------------------------ #
    def test_synthesize_writes_audio_and_uses_wav_44100_128(self) -> None:
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=1.0, sample_rate=44100)
        out_path = self.tmp / "out" / "speech.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(wav_bytes)) as urlopen:
            result = self._provider().synthesize("你好世界", "el-voice-1", str(out_path))

        self.assertIsInstance(result, SynthesisResult)
        self.assertEqual(Path(result.audio_file), out_path)
        self.assertEqual(out_path.read_bytes(), wav_bytes)
        self.assertAlmostEqual(result.duration_seconds, 1.0, places=2)
        self.assertEqual(len(result.word_timestamps), 1)
        self.assertEqual(result.word_timestamps[0]["word"], "你好世界")

        request = urlopen.call_args[0][0]
        self.assertEqual(
            request.full_url,
            f"https://api.elevenlabs.io/v1/text-to-speech/el-voice-1"
            f"?output_format={ELEVENLABS_OUTPUT_FORMAT}",
        )
        self.assertEqual(ELEVENLABS_OUTPUT_FORMAT, "wav_44100_128")
        self.assertIn("output_format=" + ELEVENLABS_OUTPUT_FORMAT, request.full_url)
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["text"], "你好世界")
        self.assertTrue(sent["model_id"])
        self.assertEqual(request.headers.get("Xi-api-key"), "el-key-123")

    def test_synthesize_401_maps_to_auth_failed(self) -> None:
        self._configured()
        out_path = self.tmp / "nope.wav"
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(401)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "el-voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, AUTH_FAILED)
        self.assertFalse(out_path.exists(), "失败时不得写出空音频文件")

    def test_synthesize_403_maps_to_auth_failed(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(403)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "el-voice-1", str(self.tmp / "a.wav"))
        self.assertEqual(ctx.exception.code, AUTH_FAILED)

    def test_synthesize_5xx_maps_to_provider_error(self) -> None:
        self._configured()
        out_path = self.tmp / "nope.wav"
        with mock.patch("urllib.request.urlopen",
                        side_effect=_http_error(502, b"bad gateway")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "el-voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists())

    def test_synthesize_empty_voice_id_rejected(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "  ", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, INVALID_ARGUMENT)
        self.assertNotEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertFalse(urlopen.called)

    def test_synthesize_empty_text_rejected(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("  ", "el-voice-1", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(urlopen.called)

    def test_synthesize_non_audio_bare_body_rejected(self) -> None:
        """HTTP 200 但响应体是 HTML / 纯文本错误页 → PROVIDER_ERROR（绝不落盘）。"""
        self._configured()
        for body in (b"<html>502 Bad Gateway</html>",
                     b"internal error, please retry",
                     b'{"detail":"not found"}'):
            out_path = self.tmp / "bare.wav"
            with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
                with self.assertRaises(VoiceCloneError) as ctx:
                    self._provider().synthesize("你好", "el-voice-1", str(out_path))
            self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
            self.assertFalse(out_path.exists(),
                             f"错误响应体不得被当成音频落盘：{body!r}")

    def test_synthesize_base64_audio_payload_supported(self) -> None:
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=0.5)
        body = json.dumps({"audio_base64": base64.b64encode(wav_bytes).decode()}).encode()
        out_path = self.tmp / "b64.wav"
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            result = self._provider().synthesize("你好", "el-voice-1", str(out_path))
        self.assertEqual(out_path.read_bytes(), wav_bytes)
        self.assertAlmostEqual(result.duration_seconds, 0.5, places=2)

    def test_synthesize_empty_body_raises_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(b"")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "el-voice-1", str(self.tmp / "e.wav"))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)


# --------------------------------------------------------------------------- #
# Edge-TTS（显式回退）
# --------------------------------------------------------------------------- #
class EdgeTTSProviderTests(_TempCase):
    """Edge-TTS：无需 Key、clone_voice 抛 FALLBACK_REQUIRED、subprocess 合成。"""

    def _provider(self, **kwargs) -> EdgeTTSProvider:
        return EdgeTTSProvider(**kwargs)

    def _fake_run(self, target: Path, wav_bytes: bytes | None = None,
                  returncode: int = 0, stderr: bytes = b""):
        """构造一个会「写出音频文件」的 subprocess.run 替身。"""
        payload = wav_bytes if wav_bytes is not None else _make_wav_bytes(
            seconds=1.0, sample_rate=44100)

        def _runner(command, **kwargs):
            completed = mock.MagicMock()
            completed.returncode = returncode
            completed.stdout = b""
            completed.stderr = stderr
            if returncode == 0:
                # 只有成功时才落盘（模拟 edge-tts 的真实行为）。
                media_index = command.index("--write-media") + 1
                Path(command[media_index]).write_bytes(payload)
            return completed

        return _runner

    # -- 基本契约 ------------------------------------------------------ #
    def test_name_declared(self) -> None:
        self.assertEqual(EdgeTTSProvider.name, "edge_tts")
        self.assertIsInstance(self._provider(), VoiceProvider)

    def test_is_configured_is_always_true(self) -> None:
        """Edge-TTS 为系统音色，无需任何 Key —— is_configured() 恒为 True。"""
        os.environ.pop(ELEVENLABS_API_KEY_ENV, None)
        os.environ.pop("FISH_AUDIO_API_KEY", None)
        os.environ.pop("MINIMAX_API_KEY", None)
        self.assertTrue(self._provider().is_configured())
        self.assertIs(self._provider().is_configured(), True)

    # -- clone_voice 必须抛 FALLBACK_REQUIRED --------------------------- #
    def test_clone_voice_raises_fallback_required(self) -> None:
        with self.assertRaises(VoiceCloneError) as ctx:
            self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertEqual(ctx.exception.code, FALLBACK_REQUIRED)
        self.assertEqual(ctx.exception.message,
                         "Edge-TTS 为系统音色，请显式指定 fallback=True 使用")

    def test_clone_voice_never_returns_voice_id(self) -> None:
        """clone_voice 绝不返回伪造 voice_id（无静默回退）。"""
        try:
            result = self._provider().clone_voice(str(self.valid_audio), "音色")
        except VoiceCloneError as exc:
            self.assertEqual(exc.code, FALLBACK_REQUIRED)
        else:
            self.fail(f"Edge-TTS clone_voice 不该返回任何值：{result!r}")

    def test_fallback_flag_defaults_false_and_is_configurable(self) -> None:
        self.assertFalse(self._provider().fallback)
        self.assertTrue(self._provider(fallback=True).fallback)

    # -- synthesize 成功路径 -------------------------------------------- #
    def test_synthesize_runs_edge_tts_cli_and_writes_audio(self) -> None:
        out_path = self.tmp / "edge" / "speech.wav"
        wav_bytes = _make_wav_bytes(seconds=1.0, sample_rate=44100)
        runner = self._fake_run(out_path, wav_bytes)
        with mock.patch("subprocess.run", side_effect=runner) as run:
            result = self._provider().synthesize("你好世界", "", str(out_path))

        self.assertTrue(run.called)
        command = run.call_args[0][0]
        self.assertIn("--voice", command)
        self.assertEqual(command[command.index("--voice") + 1], EDGE_TTS_DEFAULT_VOICE)
        self.assertEqual(command[command.index("--voice") + 1], "zh-CN-XiaoxiaoNeural")
        self.assertEqual(command[command.index("--text") + 1], "你好世界")
        self.assertEqual(command[command.index("--write-media") + 1], str(out_path))

        self.assertIsInstance(result, SynthesisResult)
        self.assertEqual(Path(result.audio_file), out_path)
        self.assertTrue(out_path.exists())
        self.assertAlmostEqual(result.duration_seconds, 1.0, places=2)
        self.assertTrue(result.word_timestamps)

    def test_synthesize_forwards_explicit_voice_id_as_voice(self) -> None:
        out_path = self.tmp / "edge" / "v.wav"
        runner = self._fake_run(out_path)
        with mock.patch("subprocess.run", side_effect=runner) as run:
            self._provider().synthesize("你好", "zh-CN-YunxiNeural", str(out_path))
        command = run.call_args[0][0]
        self.assertEqual(command[command.index("--voice") + 1], "zh-CN-YunxiNeural")

    # -- synthesize 失败路径 -------------------------------------------- #
    def test_synthesize_nonzero_returncode_raises_provider_error(self) -> None:
        out_path = self.tmp / "edge" / "fail.wav"
        runner = self._fake_run(out_path, returncode=1, stderr=b"No audio was received")
        with mock.patch("subprocess.run", side_effect=runner):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("返回码 1", ctx.exception.message)
        self.assertIn("No audio was received", ctx.exception.message)
        self.assertFalse(out_path.exists(), "失败时不得留下音频文件")

    def test_synthesize_missing_binary_raises_provider_error(self) -> None:
        out_path = self.tmp / "edge" / "nobin.wav"
        with mock.patch("subprocess.run", side_effect=FileNotFoundError("edge-tts")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("edge-tts", ctx.exception.message)

    def test_synthesize_no_output_file_raises_provider_error(self) -> None:
        """返回码 0 但没产出文件 → PROVIDER_ERROR（绝不返回空白视频 / 空白音频）。"""
        out_path = self.tmp / "edge" / "empty.wav"
        completed = mock.MagicMock(returncode=0, stdout=b"", stderr=b"")
        with mock.patch("subprocess.run", return_value=completed):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("未产出有效音频文件", ctx.exception.message)

    def test_synthesize_empty_file_raises_provider_error(self) -> None:
        """落盘了 0 字节文件 → PROVIDER_ERROR，并指明「未产出有效音频文件」分支。"""
        out_path = self.tmp / "edge" / "zero.wav"
        runner = self._fake_run(out_path, b"")
        with mock.patch("subprocess.run", side_effect=runner):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("未产出有效音频文件", ctx.exception.message)

    def test_synthesize_empty_text_rejected(self) -> None:
        with mock.patch("subprocess.run") as run:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("   ", "", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(run.called)

    def test_synthesize_timeout_maps_to_provider_error(self) -> None:
        out_path = self.tmp / "edge" / "to.wav"
        with mock.patch("subprocess.run",
                        side_effect=subprocess.TimeoutExpired(cmd="edge-tts", timeout=1)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    # -- 静音能量切分近似 ------------------------------------------------ #
    def test_word_timestamps_split_by_silence_energy(self) -> None:
        out_path = self.tmp / "edge" / "gapped.wav"
        wav_bytes = _make_wav_bytes(seconds=3.0, sample_rate=16000, silence_gaps=True)
        runner = self._fake_run(out_path, wav_bytes)
        text = "春夏秋冬风花雪月山水云天"
        with mock.patch("subprocess.run", side_effect=runner):
            result = self._provider().synthesize(text, "", str(out_path))

        stamps = result.word_timestamps
        self.assertGreater(len(stamps), 1, "有静音间隔时应切出多段词级时间戳")
        # 结构契约：{word, start, end}，按时间递增且落在音频时长内。
        previous_end = -1.0
        for item in stamps:
            self.assertEqual(set(item), {"word", "start", "end"})
            self.assertTrue(item["word"])
            self.assertGreaterEqual(item["start"], previous_end - 1e-6)
            self.assertLessEqual(item["start"], item["end"])
            previous_end = item["end"]
        self.assertLessEqual(previous_end, result.duration_seconds + 0.05)
        # 字符不丢不重。
        self.assertEqual("".join(item["word"] for item in stamps), text)

    def test_word_timestamps_fall_back_to_single_segment_for_non_wav(self) -> None:
        """音频不是 WAV（无法用 wave 解析）时退化为整句级时间戳，结构仍合法。"""
        out_path = self.tmp / "edge" / "mp3ish.wav"
        runner = self._fake_run(out_path, b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64)
        with mock.patch("subprocess.run", side_effect=runner):
            result = self._provider().synthesize("你好世界", "", str(out_path))
        self.assertEqual(len(result.word_timestamps), 1)
        self.assertEqual(result.word_timestamps[0]["word"], "你好世界")
        self.assertEqual(result.word_timestamps[0]["start"], 0.0)
        self.assertGreater(result.duration_seconds, 0.0)

    def test_word_timestamps_present_for_silence_only_audio(self) -> None:
        out_path = self.tmp / "edge" / "silence.wav"
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(b"\x00\x00" * 16000)
        runner = self._fake_run(out_path, buffer.getvalue())
        with mock.patch("subprocess.run", side_effect=runner):
            result = self._provider().synthesize("你好", "", str(out_path))
        self.assertEqual(len(result.word_timestamps), 1)
        self.assertEqual(result.word_timestamps[0]["word"], "你好")


# --------------------------------------------------------------------------- #
# LocalCloneProvider 占位
# --------------------------------------------------------------------------- #
class LocalCloneProviderTests(_TempCase):
    """本地桥接占位：仅接口契约 + NotImplementedError + 文档化的桥接约定。"""

    def _provider(self) -> LocalCloneProvider:
        return LocalCloneProvider()

    def test_name_declared(self) -> None:
        self.assertEqual(LocalCloneProvider.name, "local")
        self.assertIsInstance(self._provider(), VoiceProvider)

    def test_clone_voice_raises_not_implemented(self) -> None:
        with self.assertRaises(NotImplementedError) as ctx:
            self._provider().clone_voice(str(self.valid_audio), "音色")
        self.assertIn("LocalCloneProvider", str(ctx.exception))

    def test_synthesize_raises_not_implemented(self) -> None:
        with self.assertRaises(NotImplementedError) as ctx:
            self._provider().synthesize("你好", "v-1", str(self.tmp / "o.wav"))
        self.assertIn("LocalCloneProvider", str(ctx.exception))

    def test_no_audio_file_written_on_failure(self) -> None:
        out_path = self.tmp / "local" / "o.wav"
        with self.assertRaises(NotImplementedError):
            self._provider().synthesize("你好", "v-1", str(out_path))
        self.assertFalse(out_path.exists())

    def test_docstring_documents_http_and_cli_contract(self) -> None:
        """docstring 必须写明本地 HTTP / CLI 桥接契约（输入输出参数约定）。"""
        doc = LocalCloneProvider.__doc__ or ""
        for keyword in ("POST", "/clone", "/synthesize", "voice_id", "text",
                        "out_path", "word_timestamps", "local-voice-clone",
                        "--file", "--text", "--out", "LOCAL_CLONE_BASE_URL",
                        "LOCAL_CLONE_BIN"):
            self.assertIn(keyword, doc, f"桥接契约 docstring 缺少关键字：{keyword}")

    def test_is_configured_reflects_bridge_env(self) -> None:
        os.environ.pop(LocalCloneProvider.BASE_URL_ENV, None)
        os.environ.pop(LocalCloneProvider.BIN_ENV, None)
        self.assertFalse(self._provider().is_configured())
        os.environ[LocalCloneProvider.BASE_URL_ENV] = "http://127.0.0.1:9009"
        try:
            self.assertTrue(self._provider().is_configured())
        finally:
            os.environ.pop(LocalCloneProvider.BASE_URL_ENV, None)


# --------------------------------------------------------------------------- #
# 工厂 get_provider
# --------------------------------------------------------------------------- #
class GetProviderFactoryTests(unittest.TestCase):
    """get_provider：五种名字映射正确、未知名抛 ValueError、无静默回退。"""

    def test_maps_all_five_names_to_expected_classes(self) -> None:
        expected = {
            "fish_audio": FishAudioProvider,
            "minimax": MiniMaxProvider,
            "elevenlabs": ElevenLabsProvider,
            "edge_tts": EdgeTTSProvider,
            "local": LocalCloneProvider,
        }
        for name, cls in expected.items():
            provider = get_provider(name)
            self.assertIsInstance(provider, cls, f"{name} 应映射到 {cls.__name__}")
            self.assertIsInstance(provider, VoiceProvider)
            self.assertEqual(provider.name, name)

    def test_registry_covers_all_five_names(self) -> None:
        self.assertEqual(
            set(PROVIDERS),
            {"fish_audio", "minimax", "elevenlabs", "edge_tts", "local"},
        )
        for name, cls in PROVIDERS.items():
            self.assertTrue(issubclass(cls, VoiceProvider))
            self.assertEqual(cls.name, name)

    def test_unknown_name_raises_value_error(self) -> None:
        """未知名一律抛 ValueError（含空串 / 纯空白），且异常消息可直接排错。"""
        for name in ("unknown", "azure", "openai_tts", "", " "):
            with self.assertRaises(ValueError) as ctx:
                get_provider(name)
            # 每个未知名只断言一次：消息必须点明该入参并给出可用取值，便于排错。
            message = str(ctx.exception)
            self.assertIn("未知", message)
            self.assertIn("fish_audio", message)

    def test_unknown_name_never_falls_back_silently(self) -> None:
        """未知名必须抛 ValueError —— 绝不静默回退成 Edge-TTS / 返回 None。

        断言只依赖「异常消息点名了那个未知名称」这一稳定语义，不对错误文案的
        分隔符 / 排版做硬编码，文案调整后本用例仍然有效。
        """
        unknown = "not_a_provider"
        try:
            result = get_provider(unknown)
        except ValueError as exc:
            message = str(exc)
            self.assertIn(unknown, message)
            # 未知名称不得被悄悄改写成某个真实 Provider（即不能静默回退）。
            self.assertNotEqual(message.strip(), unknown)
        else:
            self.fail(f"未知名不该返回任何 Provider（疑似静默回退）：{result!r}")

    def test_unknown_name_error_lists_supported_names(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            get_provider("nope")
        message = str(ctx.exception)
        for name in ("fish_audio", "minimax", "elevenlabs", "edge_tts", "local"):
            self.assertIn(name, message)

    def test_name_is_trimmed_and_case_insensitive(self) -> None:
        self.assertIsInstance(get_provider("  ElevenLabs  "), ElevenLabsProvider)
        self.assertIsInstance(get_provider("EDGE_TTS"), EdgeTTSProvider)

    def test_kwargs_forwarded_to_provider(self) -> None:
        edge = get_provider("edge_tts", fallback=True)
        self.assertIsInstance(edge, EdgeTTSProvider)
        self.assertTrue(edge.fallback)
        el = get_provider("elevenlabs", timeout=3.5)
        self.assertIsInstance(el, ElevenLabsProvider)
        self.assertEqual(el.timeout, 3.5)

    def test_factory_does_not_need_api_key(self) -> None:
        """工厂只负责构造实例；缺 Key 由 is_configured() / require_configured() 显式报错。"""
        with mock.patch.dict(os.environ, {}, clear=False):
            for env_name in (ELEVENLABS_API_KEY_ENV, "FISH_AUDIO_API_KEY",
                             "MINIMAX_API_KEY"):
                os.environ.pop(env_name, None)
            for name in ("elevenlabs", "fish_audio", "minimax"):
                provider = get_provider(name)
                self.assertFalse(provider.is_configured())
                with self.assertRaises(VoiceCloneError) as ctx:
                    provider.require_configured()
                self.assertEqual(ctx.exception.code, MISSING_API_KEY)


if __name__ == "__main__":
    unittest.main()
