#!/usr/bin/env python3
"""voice_clone 基座单元测试。

覆盖：VoiceCloneError 错误码、SynthesisResult 结构、VoiceProvider 抽象约束、
validate_voice_sample 的 AUDIO_TOO_SHORT / LOW_SNR / PROVIDER_ERROR 分支、
以及 _http_request 对 401 / 5xx / 超时的错误码归一。
"""
from __future__ import annotations

import json
import math
import shutil
import socket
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
    LOW_SNR,
    MISSING_API_KEY,
    PROVIDER_ERROR,
    SynthesisResult,
    VoiceCloneError,
    VoiceProvider,
    _http_request,
    _relative_variance,
    validate_voice_sample,
)


def _write_wav(path: Path, seconds: float, amplitude: float, frequency: float | None = None,
               sample_rate: int = 16000, channels: int = 1, sample_width: int = 2) -> None:
    """生成 16-bit PCM WAV：frequency=None 表示静音，否则为等幅正弦波。"""
    total = int(round(seconds * sample_rate))
    frames = bytearray()
    for index in range(total):
        if frequency is None:
            value = 0.0
        else:
            value = amplitude * math.sin(math.tau * frequency * index / sample_rate)
        pcm = max(-32768, min(32767, int(round(value * 32767))))
        frames.extend(pcm.to_bytes(2, "little", signed=True) * channels)

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(sample_width)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))


def _write_dynamic_wav(path: Path, seconds: float = 20.0, sample_rate: int = 16000) -> None:
    """生成带明显能量起伏的干声（模拟自然说话的响/弱交替）。"""
    total = int(round(seconds * sample_rate))
    frames = bytearray()
    block = 2 * sample_rate
    for index in range(total):
        envelope = 0.9 if (index // block) % 2 == 0 else 0.08
        value = envelope * math.sin(math.tau * 220.0 * index / sample_rate)
        pcm = max(-32768, min(32767, int(round(value * 32767))))
        frames.extend(pcm.to_bytes(2, "little", signed=True))
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(bytes(frames))


class VoiceCloneErrorTests(unittest.TestCase):
    def test_error_codes_complete(self) -> None:
        self.assertEqual(
            {MISSING_API_KEY, AUTH_FAILED, AUDIO_TOO_SHORT, LOW_SNR, PROVIDER_ERROR, FALLBACK_REQUIRED},
            {"MISSING_API_KEY", "AUTH_FAILED", "AUDIO_TOO_SHORT",
             "LOW_SNR", "PROVIDER_ERROR", "FALLBACK_REQUIRED"},
        )

    def test_error_carries_message_and_code(self) -> None:
        error = VoiceCloneError("请检查 Key 是否有效", code=AUTH_FAILED)
        self.assertEqual(error.code, AUTH_FAILED)
        self.assertEqual(error.message, "请检查 Key 是否有效")
        self.assertIsInstance(error, Exception)
        self.assertEqual(str(error), f"[{AUTH_FAILED}] 请检查 Key 是否有效")
        self.assertEqual(error.to_dict(), {"code": AUTH_FAILED, "message": "请检查 Key 是否有效"})

    def test_error_defaults_to_provider_error(self) -> None:
        self.assertEqual(VoiceCloneError("boom").code, PROVIDER_ERROR)


class SynthesisResultTests(unittest.TestCase):
    def test_fields_and_word_timestamps(self) -> None:
        stamps = [{"word": "你好", "start": 0.0, "end": 0.4}]
        result = SynthesisResult(audio_file="/tmp/a.wav", duration_seconds=1.5,
                                 word_timestamps=stamps)
        self.assertEqual(result.audio_file, "/tmp/a.wav")
        self.assertEqual(result.duration_seconds, 1.5)
        self.assertEqual(result.word_timestamps, stamps)
        self.assertEqual(
            result.to_dict(),
            {"audioFile": "/tmp/a.wav", "durationSeconds": 1.5, "wordTimestamps": stamps},
        )

    def test_word_timestamps_default_not_shared(self) -> None:
        result = SynthesisResult(audio_file="/tmp/a.wav", duration_seconds=0.0)
        self.assertEqual(result.word_timestamps, [])
        result.word_timestamps.append({"word": "x", "start": 0.0, "end": 0.1})
        other = SynthesisResult(audio_file="/tmp/b.wav", duration_seconds=1.0)
        self.assertEqual(other.word_timestamps, [])


class VoiceProviderContractTests(unittest.TestCase):
    def test_cannot_instantiate_abstract_base(self) -> None:
        with self.assertRaises(TypeError):
            VoiceProvider()  # type: ignore[abstract]

    def test_abstract_methods_declared(self) -> None:
        self.assertEqual(
            set(getattr(VoiceProvider, "__abstractmethods__", set())),
            {"is_configured", "clone_voice", "synthesize"},
        )
        self.assertTrue(hasattr(VoiceProvider, "name"))

    def test_partial_subclass_still_abstract(self) -> None:
        class Partial(VoiceProvider):
            name = "partial"

            def is_configured(self) -> bool:
                return True

        with self.assertRaises(TypeError):
            Partial()  # type: ignore[abstract]

    def test_concrete_subclass_and_require_configured(self) -> None:
        class Unconfigured(VoiceProvider):
            name = "unconfigured"

            def is_configured(self) -> bool:
                return False

            def clone_voice(self, audio_path: str, display_name: str) -> str:
                raise NotImplementedError

            def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
                raise NotImplementedError

        provider = Unconfigured()
        self.assertEqual(provider.name, "unconfigured")
        with self.assertRaises(VoiceCloneError) as ctx:
            provider.require_configured()
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertIn("API Key", ctx.exception.message)

        class Ready(Unconfigured):
            def is_configured(self) -> bool:
                return True

        self.assertIsNone(Ready().require_configured())


class ValidateVoiceSampleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="voice-clone-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_too_short_5s_raises_audio_too_short(self) -> None:
        path = self.tmp / "short.wav"
        _write_wav(path, seconds=5, amplitude=0.5, frequency=440.0)
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(path))
        self.assertEqual(ctx.exception.code, AUDIO_TOO_SHORT)
        self.assertIn("干声需≥15 秒，请重新录制", ctx.exception.message)

    def test_silent_20s_raises_low_snr(self) -> None:
        path = self.tmp / "silence.wav"
        _write_wav(path, seconds=20, amplitude=0.0, frequency=None)
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(path))
        self.assertEqual(ctx.exception.code, LOW_SNR)

    def test_constant_sine_20s_raises_low_snr(self) -> None:
        """等幅 20 秒正弦波能量几乎无起伏 → LOW_SNR。"""
        path = self.tmp / "tone.wav"
        _write_wav(path, seconds=20, amplitude=0.6, frequency=440.0)
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(path))
        self.assertEqual(ctx.exception.code, LOW_SNR)

    def test_dynamic_voice_like_sample_passes(self) -> None:
        """带明显能量起伏的 20 秒干声应通过校验。"""
        path = self.tmp / "voice.wav"
        _write_dynamic_wav(path)
        self.assertIsNone(validate_voice_sample(str(path)))

    def test_stereo_steady_tone_raises_low_snr(self) -> None:
        """等幅立体声干声同样是恒定能量 → LOW_SNR。"""
        path = self.tmp / "stereo.wav"
        _write_wav(path, seconds=20, amplitude=0.7, frequency=440.0, channels=2)
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(path))
        self.assertEqual(ctx.exception.code, LOW_SNR)

    def test_unparseable_file_raises_provider_error_with_format_hint(self) -> None:
        path = self.tmp / "broken.wav"
        path.write_bytes(b"not a real wav file at all")
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("请上传 WAV/MP3/M4A 干声", ctx.exception.message)

    def test_missing_file_raises_provider_error(self) -> None:
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample(str(self.tmp / "nope.wav"))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("请上传 WAV/MP3/M4A 干声", ctx.exception.message)

    def test_empty_path_raises_provider_error(self) -> None:
        with self.assertRaises(VoiceCloneError) as ctx:
            validate_voice_sample("")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    def test_relative_variance_metric(self) -> None:
        self.assertEqual(_relative_variance([]), 0.0)
        self.assertAlmostEqual(_relative_variance([0.5, 0.5, 0.5]), 0.0)
        self.assertEqual(_relative_variance([0.0, 0.0]), 0.0)
        self.assertGreater(_relative_variance([0.05, 0.9, 0.05, 0.9]), 0.01)


class HttpRequestTests(unittest.TestCase):
    def _http_error(self, code: int, body: bytes = b'{"error":"bad"}') -> urllib.error.HTTPError:
        return urllib.error.HTTPError(
            url="https://example.test/api",
            code=code,
            msg="error",
            hdrs=None,  # type: ignore[arg-type]
            fp=mock.MagicMock(read=lambda: body),
        )

    def _fake_response(self, body: bytes) -> mock.MagicMock:
        response = mock.MagicMock()
        response.read.return_value = body
        response.__enter__.return_value = response
        response.__exit__.return_value = False
        return response

    def test_success_returns_bytes(self) -> None:
        with mock.patch("urllib.request.urlopen",
                        return_value=self._fake_response(b'{"ok":true}')) as urlopen:
            raw = _http_request(
                "https://example.test/api",
                {"text": "你好"},
                {"Authorization": "Bearer k"},
                timeout=5,
            )
        self.assertEqual(raw, b'{"ok":true}')
        request = urlopen.call_args[0][0]
        self.assertEqual(urlopen.call_args[1]["timeout"], 5)
        self.assertEqual(request.method, "POST")
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"text": "你好"})
        self.assertEqual(request.headers["Authorization"], "Bearer k")
        self.assertEqual(request.get_header("Content-type"), "application/json")

    def test_get_when_no_payload(self) -> None:
        with mock.patch("urllib.request.urlopen",
                        return_value=self._fake_response(b"[]")) as urlopen:
            self.assertEqual(_http_request("https://example.test/api", None, {}), b"[]")
        self.assertEqual(urlopen.call_args[0][0].method, "GET")

    def test_401_maps_to_auth_failed(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=self._http_error(401)):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {"Authorization": "Bearer x"})
        self.assertEqual(ctx.exception.code, AUTH_FAILED)
        self.assertIn("请检查 Key 是否有效", ctx.exception.message)

    def test_403_maps_to_auth_failed(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=self._http_error(403, b"")):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {})
        self.assertEqual(ctx.exception.code, AUTH_FAILED)
        self.assertIn("请检查 Key 是否有效", ctx.exception.message)

    def test_5xx_maps_to_provider_error(self) -> None:
        with mock.patch("urllib.request.urlopen",
                        side_effect=self._http_error(503, b"overloaded")):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {})
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("503", ctx.exception.message)

    def test_4xx_other_maps_to_provider_error(self) -> None:
        with mock.patch("urllib.request.urlopen",
                        side_effect=self._http_error(429, b"slow down")):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {})
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("429", ctx.exception.message)

    def test_timeout_url_error_maps_to_provider_error(self) -> None:
        side_effect = urllib.error.URLError(socket.timeout("timed out"))
        with mock.patch("urllib.request.urlopen", side_effect=side_effect):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {}, timeout=1)
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("超时", ctx.exception.message)

    def test_raw_timeout_exception_maps_to_provider_error(self) -> None:
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError("read timed out")):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", None, {}, timeout=1)
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("超时", ctx.exception.message)

    def test_connection_error_maps_to_provider_error(self) -> None:
        side_effect = urllib.error.URLError(ConnectionRefusedError("refused"))
        with mock.patch("urllib.request.urlopen", side_effect=side_effect):
            with self.assertRaises(VoiceCloneError) as ctx:
                _http_request("https://example.test/api", {"a": 1}, {})
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    def test_empty_url_rejected(self) -> None:
        with self.assertRaises(VoiceCloneError) as ctx:
            _http_request("", {"a": 1}, {})
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)

    def test_bytes_payload_passthrough(self) -> None:
        with mock.patch("urllib.request.urlopen",
                        return_value=self._fake_response(b"ok")) as urlopen:
            self.assertEqual(_http_request("https://example.test/u", b"raw-bytes", {}), b"ok")
        self.assertEqual(urlopen.call_args[0][0].data, b"raw-bytes")


if __name__ == "__main__":
    unittest.main()
