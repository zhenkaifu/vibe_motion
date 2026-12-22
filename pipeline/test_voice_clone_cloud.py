#!/usr/bin/env python3
"""云端声纹 Provider（FishAudio / MiniMax）单元测试。

使用 ``unittest.mock`` 替换 ``urllib.request.urlopen``，不触达真实网络。
覆盖：

* 未配置 Key 时 ``is_configured()`` 为 ``False`` 且 ``clone_voice`` 抛 ``MISSING_API_KEY``；
* 401 / 403 → ``AUTH_FAILED``，500 / 超时 → ``PROVIDER_ERROR``；
* 请求 URL、Authorization 头与请求体字段正确；
* 克隆失败绝不返回任何 ``voice_id``（无静默回退路径）；
* 5 秒短音频在 HTTP 调用之前即被 ``validate_voice_sample`` 拦截（urlopen 未被调用）。
"""
from __future__ import annotations

import base64
import io
import json
import math
import os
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
    MISSING_API_KEY,
    PROVIDER_ERROR,
    SynthesisResult,
    VoiceCloneError,
    VoiceProvider,
)
from pipeline.voice_clone_cloud import (
    CLOUD_PROVIDERS,
    FISH_AUDIO_API_KEY_ENV,
    FISH_AUDIO_MODEL_URL,
    FISH_AUDIO_TTS_URL,
    INVALID_ARGUMENT,
    MINIMAX_API_KEY_ENV,
    MINIMAX_T2A_URL,
    MINIMAX_VOICE_CLONE_URL,
    FishAudioProvider,
    MiniMaxProvider,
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


def _make_wav_bytes(seconds: float = 1.0, sample_rate: int = 16000) -> bytes:
    """在内存里生成合法 WAV 字节（充当 Provider 返回的合成音频）。"""
    buffer = io.BytesIO()
    total = int(round(seconds * sample_rate))
    frames = bytearray()
    for index in range(total):
        pcm = int(round(0.4 * math.sin(math.tau * 220.0 * index / sample_rate) * 32767))
        frames.extend(max(-32768, min(32767, pcm)).to_bytes(2, "little", signed=True))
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


def _http_error(code: int, body: bytes = b'{"error":"bad"}') -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url="https://provider.test/api",
        code=code,
        msg="error",
        hdrs=None,  # type: ignore[arg-type]
        fp=mock.MagicMock(read=lambda: body),
    )


class CloudProviderConformanceMixin:
    """公共夹具与一致性用例：临时目录 + 合法 / 过短干声 + 环境变量隔离。

    以 mixin 形式提供，避免基类被 unittest 直接当作测试用例收集。
    """

    provider_cls: type[VoiceProvider]
    key_env: str = ""
    clone_url: str = ""
    tts_url: str = ""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="voice-clone-cloud-"))
        self.valid_audio = self.tmp / "voice.wav"
        _write_dynamic_wav(self.valid_audio, seconds=20.0)
        self.short_audio = self.tmp / "short.wav"
        _write_dynamic_wav(self.short_audio, seconds=5.0)

        self._env_patch = mock.patch.dict(os.environ, {}, clear=False)
        self._env_patch.start()
        os.environ.pop(self.key_env, None)

    def tearDown(self) -> None:
        self._env_patch.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # -- helpers ------------------------------------------------------- #
    def _configured(self, key: str = "test-key-123") -> None:
        os.environ[self.key_env] = key

    def _provider(self) -> VoiceProvider:
        return self.provider_cls()

    def _assert_no_voice_id_returned(self, callable_, *args) -> VoiceCloneError:
        """调用必须抛 ``VoiceCloneError``，绝不返回任何 voice_id。"""
        try:
            result = callable_(*args)
        except VoiceCloneError as exc:
            return exc
        self.fail(f"克隆失败却返回了结果（疑似静默回退）：{result!r}")

    # -- 通用用例 ------------------------------------------------------ #
    def test_name_declared(self) -> None:
        self.assertTrue(self._provider().name)

    def test_not_configured_returns_false(self) -> None:
        self.assertFalse(self._provider().is_configured())

    def test_configured_returns_true(self) -> None:
        self._configured()
        self.assertTrue(self._provider().is_configured())

    def test_clone_without_key_raises_missing_api_key(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.valid_audio), "我的声音")
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertIn(self.key_env, ctx.exception.message)
        self.assertFalse(urlopen.called, "缺少 Key 时不应发起任何 HTTP 调用")

    def test_synthesize_without_key_raises_missing_api_key(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好世界", "voice-1", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertFalse(urlopen.called)

    def test_clone_success_sends_expected_request_and_returns_voice_id(self) -> None:
        self._configured("secret-key")
        body = json.dumps({"id": "voice-abc-123"}).encode("utf-8")
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(body)) as urlopen:
            voice_id = self._provider().clone_voice(str(self.valid_audio), "我的声音")

        self.assertEqual(voice_id, "voice-abc-123")
        self.assertEqual(urlopen.call_count, 1)
        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, self.clone_url)
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.headers.get("Authorization"), "Bearer secret-key")
        content_type = request.get_header("Content-type") or ""
        self.assertTrue(content_type.startswith("multipart/form-data; boundary="))
        # 请求体应内嵌干声文件字节（multipart 文件部件）
        payload = request.data
        self.assertIn(b'name="audio"', payload)
        self.assertIn(self.valid_audio.read_bytes()[:64], payload)
        self.assertIn(b"audio/wav", payload)

    def test_clone_401_maps_to_auth_failed(self) -> None:
        self._configured("bad-key")
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(401)):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, AUTH_FAILED)
        self.assertIn("请检查 Key 是否有效", exc.message)

    def test_clone_403_maps_to_auth_failed(self) -> None:
        self._configured("bad-key")
        with mock.patch("urllib.request.urlopen",
                        side_effect=_http_error(403, b'{"error":"forbidden"}')):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, AUTH_FAILED)

    def test_clone_500_maps_to_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        side_effect=_http_error(500, b"server exploded")):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, PROVIDER_ERROR)
        self.assertIn("500", exc.message)

    def test_clone_timeout_maps_to_provider_error(self) -> None:
        self._configured()
        side_effect = urllib.error.URLError(socket.timeout("timed out"))
        with mock.patch("urllib.request.urlopen", side_effect=side_effect):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, PROVIDER_ERROR)
        self.assertIn("超时", exc.message)

    def test_clone_response_without_voice_id_raises_provider_error(self) -> None:
        """响应缺少 voice_id 时必须报错，绝不返回空串或伪造 ID。"""
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(b'{"ok":true}')) as urlopen:
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, PROVIDER_ERROR)
        self.assertEqual(urlopen.call_count, 1)

    def test_clone_non_json_response_raises_provider_error(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(b"<html>gateway</html>")):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "我的声音"
            )
        self.assertEqual(exc.code, PROVIDER_ERROR)

    def test_short_audio_blocked_before_http_call(self) -> None:
        """5 秒短音频必须先被 validate_voice_sample 拦截（urlopen 未被调用）。"""
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.short_audio), "我的声音")
        self.assertEqual(ctx.exception.code, AUDIO_TOO_SHORT)
        self.assertIn("干声需≥15 秒，请重新录制", ctx.exception.message)
        self.assertFalse(urlopen.called, "短音频不得触达 HTTP 接口")

    def test_missing_key_wins_over_bad_audio(self) -> None:
        """缺 Key 的报错优先级高于干声不合格：提示必须指向可执行的补 Key 动作。

        否则用户会被 ``干声需≥15 秒`` 误导去重录素材，而重录后仍因缺 Key 失败。
        """
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(self.short_audio), "我的声音")
        self.assertEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertIn(self.key_env, ctx.exception.message)
        self.assertFalse(urlopen.called, "缺 Key 时不应发起任何 HTTP 调用")

    def test_unparseable_audio_blocked_before_http_call(self) -> None:
        self._configured()
        broken = self.tmp / "broken.wav"
        broken.write_bytes(b"not a wav at all")
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(broken), "我的声音")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(urlopen.called)

    def test_synthesize_writes_audio_and_returns_result(self) -> None:
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=1.0)
        response = json.dumps({"audio": base64.b64encode(wav_bytes).decode("ascii")}).encode()
        out_path = self.tmp / "out" / "speech.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(response)) as urlopen:
            result = self._provider().synthesize("你好世界", "voice-abc", str(out_path))

        self.assertIsInstance(result, SynthesisResult)
        self.assertEqual(Path(result.audio_file), out_path)
        self.assertTrue(out_path.exists())
        self.assertEqual(out_path.read_bytes(), wav_bytes)
        self.assertAlmostEqual(result.duration_seconds, 1.0, places=2)
        self.assertEqual(len(result.word_timestamps), 1)
        self.assertEqual(result.word_timestamps[0]["word"], "你好世界")
        self.assertEqual(result.word_timestamps[0]["start"], 0.0)
        self.assertAlmostEqual(result.word_timestamps[0]["end"], 1.0, places=2)

        request = urlopen.call_args[0][0]
        self.assertEqual(request.full_url, self.tts_url)
        sent = json.loads(request.data.decode("utf-8"))
        self.assertEqual(sent["text"], "你好世界")
        self.assertEqual(request.headers.get("Authorization"), "Bearer test-key-123")

    def test_synthesize_401_maps_to_auth_failed(self) -> None:
        self._configured()
        out_path = self.tmp / "nope.wav"
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(401)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, AUTH_FAILED)
        self.assertFalse(out_path.exists(), "失败时不得写出空音频文件")

    def test_synthesize_5xx_maps_to_provider_error(self) -> None:
        self._configured()
        out_path = self.tmp / "nope.wav"
        with mock.patch("urllib.request.urlopen", side_effect=_http_error(502, b"bad gateway")):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists())

    def test_synthesize_empty_voice_id_rejected(self) -> None:
        """voice_id 为空是缺参数，必须报 INVALID_ARGUMENT（绝不复用 MISSING_API_KEY）。"""
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "  ", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, INVALID_ARGUMENT)
        self.assertNotEqual(ctx.exception.code, MISSING_API_KEY)
        self.assertIn("先完成声音克隆", ctx.exception.message)
        self.assertFalse(urlopen.called)

    def test_synthesize_none_voice_id_rejected(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", None, str(self.tmp / "o.wav"))  # type: ignore[arg-type]
        self.assertEqual(ctx.exception.code, INVALID_ARGUMENT)
        self.assertFalse(urlopen.called)

    def test_synthesize_url_payload_downloaded(self) -> None:
        """响应里给的是音频 URL 时，两家 Provider 都必须回源下载（语义统一）。"""
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=0.5)
        body = json.dumps({"audio_url": "https://cdn.example.com/a.wav"}).encode("utf-8")
        out_path = self.tmp / "from-url.wav"
        with mock.patch("urllib.request.urlopen",
                        side_effect=[_fake_response(body), _fake_response(wav_bytes)]) as urlopen:
            result = self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(urlopen.call_args_list[1][0][0].full_url,
                         "https://cdn.example.com/a.wav")
        self.assertEqual(out_path.read_bytes(), wav_bytes)
        self.assertAlmostEqual(result.duration_seconds, 0.5, places=2)

    def test_synthesize_url_payload_not_audio_rejected(self) -> None:
        """回源下载到 HTML 错误页时必须报 PROVIDER_ERROR，绝不落盘。"""
        self._configured()
        body = json.dumps({"audio_url": "https://cdn.example.com/err"}).encode("utf-8")
        out_path = self.tmp / "bad-url.wav"
        with mock.patch("urllib.request.urlopen",
                        side_effect=[_fake_response(body),
                                     _fake_response(b"<html>502 Bad Gateway</html>")]):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists())

    def test_synthesize_non_audio_bare_body_rejected(self) -> None:
        """HTTP 200 但响应体是 HTML / 纯文本错误页 → PROVIDER_ERROR（红线 3）。"""
        self._configured()
        for body in (b"<html>502 Bad Gateway</html>",
                     b'{"status":401,"message":"unauthorized"}',
                     b"internal error, please retry"):
            out_path = self.tmp / "bare.wav"
            with mock.patch("urllib.request.urlopen",
                            return_value=_fake_response(body)):
                with self.assertRaises(VoiceCloneError) as ctx:
                    self._provider().synthesize("你好", "voice-1", str(out_path))
            self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
            self.assertFalse(out_path.exists(), f"错误响应体不得被当成音频落盘：{body!r}")

    def test_synthesize_malformed_base64_rejected(self) -> None:
        """audio 字段既不是 URL 也不是合法 base64 → PROVIDER_ERROR。"""
        self._configured()
        body = json.dumps({"audio": "!!!not-base64!!!"}).encode("utf-8")
        out_path = self.tmp / "malformed.wav"
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists())

    def test_clone_missing_file_raises_provider_error(self) -> None:
        self._configured()
        missing = self.tmp / "does-not-exist.wav"
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(missing), "我的声音")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(urlopen.called)

    def test_clone_path_traversal_rejected(self) -> None:
        """含 ``..`` 的路径按 Path.parts 精确拒绝（不触达网络）。"""
        self._configured()
        traversal = self.tmp / ".." / self.tmp.name / "voice.wav"
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(traversal), "我的声音")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("上级目录", ctx.exception.message)
        self.assertFalse(urlopen.called)

    def test_clone_non_wav_converted_via_ffmpeg(self) -> None:
        """MP3 干声先经 ffmpeg 转成 WAV 再上传（不把 MP3 字节直接提交云端）。"""
        self._configured()
        mp3_path = self.tmp / "voice.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        wav_bytes = _make_wav_bytes(seconds=0.5)
        targets: list[Path] = []

        def _fake_run(cmd, **kwargs):
            # 校验确实是 ffmpeg 调用且产物是 WAV
            self.assertEqual(cmd[0], "/usr/bin/ffmpeg")
            self.assertIn("-ac", cmd)
            # ffmpeg 的输出路径就是命令的最后一个参数：必须落在 tmpdir 下、
            # 且文件名唯一（绝不写进用户素材目录的 converted.wav）
            target = Path(cmd[-1])
            targets.append(target)
            self.assertNotEqual(target.parent, self.tmp)
            self.assertNotIn(str(self.tmp), str(target))
            target.write_bytes(wav_bytes)
            result = mock.MagicMock()
            result.returncode = 0
            result.stdout = b""
            result.stderr = b""
            return result

        with mock.patch("pipeline.voice_clone_cloud.validate_voice_sample") as validate, \
                mock.patch("pipeline.voice_clone_cloud.shutil.which",
                           return_value="/usr/bin/ffmpeg"), \
                mock.patch("pipeline.voice_clone_cloud.subprocess.run",
                           side_effect=_fake_run), \
                mock.patch("urllib.request.urlopen",
                           return_value=_fake_response(b'{"id":"mp3-voice"}')) as urlopen:
            voice_id = self._provider().clone_voice(str(mp3_path), "我的声音")
        self.assertEqual(voice_id, "mp3-voice")
        validate.assert_called_once_with(str(mp3_path))
        payload = urlopen.call_args[0][0].data
        self.assertIn(wav_bytes[:64], payload)
        # 成功路径上也绝不在用户素材目录留下任何转码副作用文件
        self.assertEqual(len(targets), 1)
        self.assertFalse((self.tmp / "converted.wav").exists())
        self.assertEqual(
            sorted(p.name for p in self.tmp.iterdir()),
            ["short.wav", "voice.mp3", "voice.wav"],
        )

    def test_clone_non_wav_transcode_target_is_unique_per_call(self) -> None:
        """两次克隆的转码产物路径互不相同（并发时不互相覆盖）。"""
        self._configured()
        mp3_path = self.tmp / "voice.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        wav_bytes = _make_wav_bytes(seconds=0.5)
        targets: list[Path] = []

        def _fake_run(cmd, **kwargs):
            target = Path(cmd[-1])
            targets.append(target)
            target.write_bytes(wav_bytes)
            result = mock.MagicMock()
            result.returncode = 0
            result.stdout = b""
            result.stderr = b""
            return result

        with mock.patch("pipeline.voice_clone_cloud.validate_voice_sample"), \
                mock.patch("pipeline.voice_clone_cloud.shutil.which",
                           return_value="/usr/bin/ffmpeg"), \
                mock.patch("pipeline.voice_clone_cloud.subprocess.run",
                           side_effect=_fake_run), \
                mock.patch("urllib.request.urlopen",
                           return_value=_fake_response(b'{"id":"mp3-voice"}')) as urlopen:
            self._provider().clone_voice(str(mp3_path), "我的声音")
            self._provider().clone_voice(str(mp3_path), "我的声音")
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(len(targets), 2)
        self.assertNotEqual(targets[0], targets[1],
                            "并发克隆的转码产物不得共用同一路径")
        self.assertFalse((self.tmp / "converted.wav").exists())

    def test_clone_non_wav_does_not_overwrite_existing_converted_wav(self) -> None:
        """用户目录里已存在 converted.wav 时，成功克隆后该文件必须保持原样。"""
        self._configured()
        mp3_path = self.tmp / "voice.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        user_file = self.tmp / "converted.wav"
        user_bytes = b"user owned bytes, must survive"
        user_file.write_bytes(user_bytes)
        wav_bytes = _make_wav_bytes(seconds=0.5)

        def _fake_run(cmd, **kwargs):
            Path(cmd[-1]).write_bytes(wav_bytes)
            result = mock.MagicMock()
            result.returncode = 0
            result.stdout = b""
            result.stderr = b""
            return result

        with mock.patch("pipeline.voice_clone_cloud.validate_voice_sample"), \
                mock.patch("pipeline.voice_clone_cloud.shutil.which",
                           return_value="/usr/bin/ffmpeg"), \
                mock.patch("pipeline.voice_clone_cloud.subprocess.run",
                           side_effect=_fake_run), \
                mock.patch("urllib.request.urlopen",
                           return_value=_fake_response(b'{"id":"mp3-voice"}')):
            self.assertEqual(self._provider().clone_voice(str(mp3_path), "我的声音"),
                             "mp3-voice")
        self.assertTrue(user_file.exists(), "用户目录里的 converted.wav 被清理/删除了")
        self.assertEqual(user_file.read_bytes(), user_bytes,
                         "用户目录里的 converted.wav 被静默覆盖了")

    def test_clone_non_wav_without_ffmpeg_raises_provider_error(self) -> None:
        """非 WAV 干声且缺 ffmpeg → 显式 PROVIDER_ERROR（绝不把 MP3 当 WAV 上传）。"""
        self._configured()
        mp3_path = self.tmp / "voice.mp3"
        mp3_path.write_bytes(b"ID3 fake mp3 bytes")
        with mock.patch("pipeline.voice_clone_cloud.validate_voice_sample"), \
                mock.patch("pipeline.voice_clone_cloud.shutil.which", return_value=None), \
                mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().clone_voice(str(mp3_path), "我的声音")
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertIn("ffmpeg", ctx.exception.message)
        self.assertFalse(urlopen.called)

    def test_clone_validate_voice_sample_called_before_http(self) -> None:
        """clone_voice 必须先调 T3a 的 validate_voice_sample（且在 HTTP 之前）。"""
        self._configured()
        calls: list[str] = []
        import pipeline.voice_clone_cloud as cloud_module

        with mock.patch("pipeline.voice_clone_cloud.validate_voice_sample",
                        side_effect=lambda path: calls.append("validate")), \
                mock.patch("urllib.request.urlopen",
                           side_effect=lambda *a, **k: (
                               calls.append("http"),
                               _fake_response(b'{"id":"v-1"}'),
                           )[1]):
            self._provider().clone_voice(str(self.valid_audio), "我的声音")
        self.assertTrue(cloud_module.__dict__.get("validate_voice_sample"))
        self.assertEqual(calls, ["validate", "http"])

    def test_synthesize_empty_text_rejected(self) -> None:
        self._configured()
        with mock.patch("urllib.request.urlopen") as urlopen:
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("   ", "voice-1", str(self.tmp / "o.wav"))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(urlopen.called)

    def test_synthesize_response_without_audio_raises_provider_error(self) -> None:
        self._configured()
        out_path = self.tmp / "empty.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(b'{"base_resp":{"status_code":0}}')):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists(), "无音频数据时不得写出空白音频文件")


# --------------------------------------------------------------------------- #
# FishAudio
# --------------------------------------------------------------------------- #
class FishAudioProviderTests(CloudProviderConformanceMixin, unittest.TestCase):
    provider_cls = FishAudioProvider
    key_env = FISH_AUDIO_API_KEY_ENV
    clone_url = FISH_AUDIO_MODEL_URL
    tts_url = FISH_AUDIO_TTS_URL

    def test_name_is_fish_audio(self) -> None:
        self.assertEqual(FishAudioProvider.name, "fish_audio")
        self.assertEqual(FishAudioProvider().name, "fish_audio")

    def test_endpoints_match_spec(self) -> None:
        self.assertEqual(FISH_AUDIO_MODEL_URL, "https://api.fish.audio/v1/model")
        self.assertEqual(FISH_AUDIO_TTS_URL, "https://api.fish.audio/v1/tts")

    def test_tts_payload_uses_reference_id_and_wav_format(self) -> None:
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=0.5)
        response = json.dumps({"audio": base64.b64encode(wav_bytes).decode("ascii")}).encode()
        out_path = self.tmp / "fish.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(response)) as urlopen:
            self._provider().synthesize("第一句台词", "fish-voice-1", str(out_path))
        sent = json.loads(urlopen.call_args[0][0].data.decode("utf-8"))
        self.assertEqual(sent["reference_id"], "fish-voice-1")
        self.assertEqual(sent["format"], "wav")
        self.assertEqual(sent["text"], "第一句台词")

    def test_clone_accepts_nested_data_id(self) -> None:
        self._configured()
        body = json.dumps({"data": {"id": "nested-voice-id"}}).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            voice_id = self._provider().clone_voice(str(self.valid_audio), "旁白")
        self.assertEqual(voice_id, "nested-voice-id")

    def test_synthesize_raw_audio_stream_supported(self) -> None:
        """FishAudio 部分部署直接返回裸音频流时应可落盘。"""
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=0.5)
        out_path = self.tmp / "raw.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(wav_bytes)):
            result = self._provider().synthesize("你好", "voice-1", str(out_path))
        self.assertTrue(out_path.exists())
        self.assertEqual(out_path.read_bytes(), wav_bytes)
        self.assertAlmostEqual(result.duration_seconds, 0.5, places=2)


# --------------------------------------------------------------------------- #
# MiniMax
# --------------------------------------------------------------------------- #
class MiniMaxProviderTests(CloudProviderConformanceMixin, unittest.TestCase):
    provider_cls = MiniMaxProvider
    key_env = MINIMAX_API_KEY_ENV
    clone_url = MINIMAX_VOICE_CLONE_URL
    tts_url = MINIMAX_T2A_URL

    def test_name_is_minimax(self) -> None:
        self.assertEqual(MiniMaxProvider.name, "minimax")
        self.assertEqual(MiniMaxProvider().name, "minimax")

    def test_endpoints_match_spec(self) -> None:
        self.assertEqual(MINIMAX_VOICE_CLONE_URL, "https://api.minimaxi.com/v1/voice_clone")
        self.assertEqual(MINIMAX_T2A_URL, "https://api.minimaxi.com/v1/t2a_v2")

    def test_t2a_payload_carries_voice_setting(self) -> None:
        self._configured()
        wav_bytes = _make_wav_bytes(seconds=0.5)
        body = json.dumps({
            "data": {"audio": base64.b64encode(wav_bytes).decode("ascii")},
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }).encode("utf-8")
        out_path = self.tmp / "mm.wav"
        with mock.patch("urllib.request.urlopen",
                        return_value=_fake_response(body)) as urlopen:
            result = self._provider().synthesize("台词", "mm-voice-1", str(out_path))
        sent = json.loads(urlopen.call_args[0][0].data.decode("utf-8"))
        self.assertEqual(sent["voice_setting"]["voice_id"], "mm-voice-1")
        self.assertEqual(sent["audio_setting"]["format"], "wav")
        self.assertEqual(sent["text"], "台词")
        self.assertFalse(sent["stream"])
        self.assertTrue(out_path.exists())
        self.assertAlmostEqual(result.duration_seconds, 0.5, places=2)

    def test_business_error_status_maps_to_provider_error(self) -> None:
        """HTTP 200 但 base_resp.status_code≠0 时必须报错（不得静默成功）。"""
        self._configured()
        body = json.dumps({
            "base_resp": {"status_code": 1004, "status_msg": "invalid api key"},
        }).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            exc = self._assert_no_voice_id_returned(
                self._provider().clone_voice, str(self.valid_audio), "旁白"
            )
        self.assertEqual(exc.code, PROVIDER_ERROR)
        self.assertIn("1004", exc.message)

    def test_t2a_business_error_maps_to_provider_error(self) -> None:
        self._configured()
        body = json.dumps({
            "base_resp": {"status_code": 1003, "status_msg": "insufficient balance"},
        }).encode("utf-8")
        out_path = self.tmp / "mm-fail.wav"
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            with self.assertRaises(VoiceCloneError) as ctx:
                self._provider().synthesize("台词", "mm-voice-1", str(out_path))
        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        self.assertFalse(out_path.exists())

    def test_clone_response_nested_voice_id(self) -> None:
        self._configured()
        body = json.dumps({
            "voice_id": "mm-voice-xyz",
            "base_resp": {"status_code": 0, "status_msg": "success"},
        }).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_fake_response(body)):
            voice_id = self._provider().clone_voice(str(self.valid_audio), "我的音色")
        self.assertEqual(voice_id, "mm-voice-xyz")


# --------------------------------------------------------------------------- #
# 注册表与通用约束
# --------------------------------------------------------------------------- #
class CloudProviderRegistryTests(unittest.TestCase):
    def test_registry_contains_both_providers(self) -> None:
        self.assertEqual(CLOUD_PROVIDERS.get("fish_audio"), FishAudioProvider)
        self.assertEqual(CLOUD_PROVIDERS.get("minimax"), MiniMaxProvider)

    def test_both_are_voice_provider_subclasses(self) -> None:
        for cls in (FishAudioProvider, MiniMaxProvider):
            self.assertTrue(issubclass(cls, VoiceProvider))
            self.assertEqual(set(), set(getattr(cls, "__abstractmethods__", set())))
            cls(timeout=3.0)  # 可实例化（无抽象方法残留）

    def test_timeout_forwarded_to_urlopen(self) -> None:
        tmp = Path(tempfile.mkdtemp(prefix="voice-clone-timeout-"))
        try:
            audio = tmp / "voice.wav"
            _write_dynamic_wav(audio, seconds=20.0)
            with mock.patch.dict(os.environ, {FISH_AUDIO_API_KEY_ENV: "k"}, clear=False):
                provider = FishAudioProvider(timeout=7.5)
                with mock.patch("urllib.request.urlopen",
                                return_value=_fake_response(b'{"id":"v1"}')) as urlopen:
                    provider.clone_voice(str(audio), "旁白")
            self.assertEqual(urlopen.call_args[1]["timeout"], 7.5)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
