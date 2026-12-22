#!/usr/bin/env python3
"""web/server.py 接口回归测试（IP 档案 CRUD / 头像上传 / health 扩展）。

覆盖点
------
* ``GET /api/ip-profiles``、``POST /api/ip-profiles``、``PUT /api/ip-profiles/{id}``、
  ``DELETE /api/ip-profiles/{id}`` 的完整往返与 ``assets`` 目录连带删除；
* 非法 handle / 缺 ``display_name`` → 422 ``VALIDATION_FAILED`` 且带字段级中文错误；
* 更新 / 删除不存在的档案 → 404 ``PROFILE_NOT_FOUND``；
* ``POST /api/ip-profiles/{id}/avatar``：成功、exe 改名伪装（魔数不符）、超 5MB、
  非图片扩展名一律 422 ``INVALID_ASSET``；
* ``GET /api/health`` 的 ``voice_providers`` 只含 ``configured`` 布尔值，
  响应文本中绝不出现 API Key 明文。
* ``POST /api/ip-profiles/{id}/clone-voice`` / ``POST /api/ip-profiles/{id}/preview-voice``：
  接入 ``_JOBS`` 异步任务（202 + job_id），mock Provider 成功路径断言 ``voice_id``
  写回档案、试听音频落盘 ``previews/``；失败路径覆盖 404 / 422 / ``MISSING_API_KEY``
  / ``AUTH_FAILED``，并断言响应与任务结果里绝不出现伪造 ``voice_id``。
"""
from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
WEB_DIR = ROOT / "web"
for entry in (str(WEB_DIR), str(ROOT), str(PIPELINE_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import ip_profile  # noqa: E402
# 错误码 / 异常类一律取自 server 模块：保证与 route 层 ``except VoiceCloneError``
# 捕获的是同一个类对象（顶层模块与 pipeline.* 包是两份不同的类对象）。
import server as web_server  # noqa: E402

try:  # aiohttp 测试工具（TestServer / TestClient）
    from aiohttp.test_utils import TestClient, TestServer  # type: ignore
except Exception as exc:  # pragma: no cover - 依赖缺失时明确失败而非静默跳过
    raise RuntimeError(f"web/test_server.py 需要 aiohttp.test_utils：{exc}") from exc


PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPG_MAGIC = b"\xff\xd8\xff"
WEBP_MAGIC = b"RIFF\x00\x00\x00\x00WEBP"


def _png_bytes(size: int = 64) -> bytes:
    """构造一个带合法 PNG 魔数的小载荷。"""
    return PNG_MAGIC + b"\x00" * max(0, size - len(PNG_MAGIC))


class ServerHarness(unittest.IsolatedAsyncioTestCase):
    """公共测试夹具：启动 aiohttp 应用 + 把档案根目录指向临时目录。

    本身不定义任何用例，供 :class:`ServerTestCase` 与 :class:`ServerEdgeCaseTest` 复用。
    """

    async def asyncSetUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.profiles_root = Path(self._tmpdir.name) / "ip_profiles"
        self.profiles_root.mkdir(parents=True, exist_ok=True)

        # 把 ip_profile 的存储根指向临时目录，避免污染仓库 templates/
        self._orig_ip_profiles_dir = ip_profile.IP_PROFILES_DIR
        ip_profile.IP_PROFILES_DIR = self.profiles_root

        # 异步任务持久化文件同样指向临时目录：否则每跑一次测试都会把
        # voice_clone / voice_preview 任务写进仓库的 templates/jobs.json
        self._orig_jobs_file = web_server.JOBS_FILE
        self._orig_jobs = dict(web_server._JOBS)
        web_server.JOBS_FILE = Path(self._tmpdir.name) / "jobs.json"
        with web_server._JOBS_LOCK:
            web_server._JOBS.clear()

        self.app = web_server.create_app()
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        ip_profile.IP_PROFILES_DIR = self._orig_ip_profiles_dir
        web_server.JOBS_FILE = self._orig_jobs_file
        with web_server._JOBS_LOCK:
            web_server._JOBS.clear()
            web_server._JOBS.update(self._orig_jobs)
        self._tmpdir.cleanup()

    # ------------------------------------------------------------------ #
    # 小工具
    # ------------------------------------------------------------------ #
    async def _create_profile(self, **overrides: object) -> dict:
        payload = {"display_name": "张三", "handle": "@ai_zhangsan"}
        payload.update(overrides)
        resp = await self.client.post("/api/ip-profiles", json=payload)
        body = await resp.json()
        self.assertEqual(resp.status, 201, f"创建档案失败：{body}")
        return body["profile"]

    async def _upload_avatar(self, profile_id: str, filename: str, payload: bytes):
        """以 multipart 的 ``file`` 字段上传头像。"""
        form = _multipart_form("file", filename, payload)
        return await self.client.post(
            f"/api/ip-profiles/{profile_id}/avatar",
            data=form[0],
            headers={"Content-Type": form[1]},
        )


class ServerTestCase(ServerHarness):
    """IP 档案 CRUD / 校验 / 头像上传 / health 的接口回归用例。"""

    async def test_list_ip_profiles_empty(self) -> None:
        resp = await self.client.get("/api/ip-profiles")
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        self.assertEqual(body, {"profiles": []})

    async def test_create_list_update_delete_roundtrip(self) -> None:
        created = await self._create_profile(tagline="AI 短视频创作者")
        profile_id = created["id"]
        self.assertTrue(profile_id)
        self.assertEqual(created["display_name"], "张三")
        self.assertEqual(created["handle"], "@ai_zhangsan")
        self.assertEqual(created["tagline"], "AI 短视频创作者")
        self.assertIsNone(created["avatar_file"])

        # GET 列表
        resp = await self.client.get("/api/ip-profiles")
        self.assertEqual(resp.status, 200)
        listing = (await resp.json())["profiles"]
        self.assertEqual([item["id"] for item in listing], [profile_id])

        # PUT 更新
        resp = await self.client.put(
            f"/api/ip-profiles/{profile_id}",
            json={"catchphrase": "大家好，我是张三", "accent_color": "#FF6B6B"},
        )
        self.assertEqual(resp.status, 200)
        updated = (await resp.json())["profile"]
        self.assertEqual(updated["catchphrase"], "大家好，我是张三")
        self.assertEqual(updated["accent_color"], "#FF6B6B")
        self.assertEqual(updated["display_name"], "张三")
        self.assertEqual(updated["created_at"], created["created_at"])
        # 落盘校验
        persisted = json.loads((self.profiles_root / f"{profile_id}.json").read_text("utf-8"))
        self.assertEqual(persisted["catchphrase"], "大家好，我是张三")

        # DELETE → 204 空响应
        resp = await self.client.delete(f"/api/ip-profiles/{profile_id}")
        self.assertEqual(resp.status, 204)
        self.assertEqual(await resp.text(), "")
        self.assertFalse((self.profiles_root / f"{profile_id}.json").exists())

        # 列表已空
        resp = await self.client.get("/api/ip-profiles")
        self.assertEqual((await resp.json())["profiles"], [])

    async def test_delete_profile_removes_assets_dir(self) -> None:
        created = await self._create_profile()
        profile_id = created["id"]
        assets_dir = self.profiles_root / profile_id / "assets"
        assets_dir.mkdir(parents=True, exist_ok=True)
        (assets_dir / "avatar.png").write_bytes(_png_bytes())
        self.assertTrue(assets_dir.is_dir())

        resp = await self.client.delete(f"/api/ip-profiles/{profile_id}")
        self.assertEqual(resp.status, 204)
        self.assertFalse(assets_dir.exists(), "删除档案时必须连带删除 assets 目录")
        self.assertFalse((self.profiles_root / profile_id).exists())

    # ------------------------------------------------------------------ #
    # 校验错误
    # ------------------------------------------------------------------ #
    async def test_create_invalid_handle_returns_422_with_field_error(self) -> None:
        resp = await self.client.post(
            "/api/ip-profiles",
            json={"display_name": "张三", "handle": "ai_zhangsan"},  # 缺少 @
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "VALIDATION_FAILED")
        self.assertIn("handle", body["fields"])
        self.assertIn("@", body["fields"]["handle"])
        self.assertTrue(body["message"])

    async def test_create_missing_display_name_returns_422_with_field_error(self) -> None:
        resp = await self.client.post("/api/ip-profiles", json={"handle": "@ai_zhangsan"})
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "VALIDATION_FAILED")
        self.assertIn("display_name", body["fields"])
        self.assertIn("创作者名", body["fields"]["display_name"])
        self.assertTrue(body["message"])

    async def test_create_invalid_accent_color_returns_422(self) -> None:
        resp = await self.client.post(
            "/api/ip-profiles",
            json={"display_name": "张三", "handle": "@ai_zhangsan", "accent_color": "red"},
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "VALIDATION_FAILED")
        self.assertIn("accent_color", body["fields"])

    async def test_create_non_json_body_returns_400(self) -> None:
        resp = await self.client.post(
            "/api/ip-profiles",
            data="not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status, 400)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_JSON")
        self.assertTrue(body["message"])

    # ------------------------------------------------------------------ #
    # 404
    # ------------------------------------------------------------------ #
    async def test_update_missing_profile_returns_404(self) -> None:
        resp = await self.client.put(
            "/api/ip-profiles/does_not_exist", json={"display_name": "李四"}
        )
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertIn("does_not_exist", body["message"])

    async def test_delete_missing_profile_returns_404(self) -> None:
        resp = await self.client.delete("/api/ip-profiles/does_not_exist")
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertTrue(body["message"])

    async def test_update_profile_on_missing_returns_404_for_default_id(self) -> None:
        resp = await self.client.put("/api/ip-profiles/0123456789ab", json={"tagline": "x"})
        self.assertEqual(resp.status, 404)
        self.assertEqual((await resp.json())["error"], "PROFILE_NOT_FOUND")

    # ------------------------------------------------------------------ #
    # 头像上传
    # ------------------------------------------------------------------ #
    async def test_avatar_upload_png_success(self) -> None:
        created = await self._create_profile()
        profile_id = created["id"]
        payload = _png_bytes(128)

        resp = await self._upload_avatar(profile_id, "my avatar.png", payload)
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        avatar_file = body["avatar_file"]
        self.assertTrue(avatar_file.endswith(".png"), body)
        # 文件名已规范化（空格转下划线，不含目录分量）
        self.assertNotIn("/", avatar_file)
        self.assertEqual(body["profile"]["avatar_file"], avatar_file)
        # 资产确实落盘
        stored = self.profiles_root / profile_id / "assets" / avatar_file
        self.assertTrue(stored.is_file())
        self.assertEqual(stored.read_bytes(), payload)

    async def test_avatar_upload_jpg_and_webp_success(self) -> None:
        profile_id = (await self._create_profile())["id"]

        resp = await self._upload_avatar(profile_id, "portrait.jpeg", JPG_MAGIC + b"jpegdata")
        self.assertEqual(resp.status, 200)
        self.assertTrue((await resp.json())["avatar_file"].endswith(".jpeg"))

        resp = await self._upload_avatar(profile_id, "cover.webp", WEBP_MAGIC + b"webpdata")
        self.assertEqual(resp.status, 200)
        self.assertTrue((await resp.json())["avatar_file"].endswith(".webp"))

    async def test_avatar_rejects_exe_disguised_as_png(self) -> None:
        profile_id = (await self._create_profile())["id"]
        # Windows PE 头（MZ…）改名成 .png 的伪装文件
        exe_payload = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 512

        resp = await self._upload_avatar(profile_id, "virus.png", exe_payload)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertTrue(body["message"])
        # 不得落盘
        assets_dir = self.profiles_root / profile_id / "assets"
        if assets_dir.is_dir():
            self.assertEqual(list(assets_dir.iterdir()), [])

    async def test_avatar_rejects_disallowed_extension(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._upload_avatar(profile_id, "evil.exe", b"MZ\x90\x00" + b"\x00" * 64)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertTrue(body["message"])

        resp = await self._upload_avatar(profile_id, "vector.svg", b"<svg></svg>")
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_avatar_rejects_extension_content_mismatch(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._upload_avatar(profile_id, "fake.png", JPG_MAGIC + b"jpegdata")
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_avatar_rejects_oversize_file(self) -> None:
        profile_id = (await self._create_profile())["id"]
        oversize = PNG_MAGIC + b"\x00" * (5 * 1024 * 1024)  # > 5MB
        resp = await self._upload_avatar(profile_id, "huge.png", oversize)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertIn("5MB", body["message"])

    async def test_avatar_rejects_empty_file(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._upload_avatar(profile_id, "empty.png", b"")
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_avatar_missing_file_field_returns_422(self) -> None:
        profile_id = (await self._create_profile())["id"]
        form = _multipart_form("not_file", "x.png", _png_bytes())
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/avatar",
            data=form[0],
            headers={"Content-Type": form[1]},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_avatar_missing_profile_returns_404(self) -> None:
        resp = await self._upload_avatar("nope_not_here", "a.png", _png_bytes())
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertTrue(body["message"])

    # ------------------------------------------------------------------ #
    # health 扩展
    # ------------------------------------------------------------------ #
    async def test_health_exposes_voice_provider_configured_flags_only(self) -> None:
        keys = {
            "fish_audio": "FISH_AUDIO_API_KEY",
            "minimax": "MINIMAX_API_KEY",
            "elevenlabs": "ELEVENLABS_API_KEY",
        }
        env_backup = {name: os.environ.get(name) for name in keys.values()}
        sentinels = {
            "fish_audio": "sk-fish-super-secret-value",
            "minimax": "sk-minimax-super-secret-value",
            "elevenlabs": "sk-elevenlabs-super-secret-value",
        }
        try:
            os.environ[keys["fish_audio"]] = sentinels["fish_audio"]
            os.environ[keys["minimax"]] = sentinels["minimax"]
            os.environ.pop(keys["elevenlabs"], None)

            resp = await self.client.get("/api/health")
            self.assertEqual(resp.status, 200)
            raw_text = await resp.text()
            body = json.loads(raw_text)

            providers = body["voice_providers"]
            self.assertEqual(set(providers), set(keys))
            for name, entry in providers.items():
                self.assertEqual(set(entry), {"configured"}, f"{name} 只允许 configured 字段")
                self.assertIsInstance(entry["configured"], bool)
            self.assertTrue(providers["fish_audio"]["configured"])
            self.assertTrue(providers["minimax"]["configured"])
            self.assertFalse(providers["elevenlabs"]["configured"])

            # 绝不回传明文 Key
            for sentinel in sentinels.values():
                self.assertNotIn(sentinel, raw_text)
            for env_name in keys.values():
                self.assertNotIn(env_name, raw_text)
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


def _multipart_form(field: str, filename: str, payload: bytes) -> tuple[bytes, str]:
    """构造 multipart/form-data 请求体，返回 (body, content_type)。"""
    boundary = "----TestServerBoundary7MA4YWxkTrZu0gW"
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8")
    tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
    return head + payload + tail, f"multipart/form-data; boundary={boundary}"


class VoiceProviderStatusUnitTest(unittest.TestCase):
    """health 的 voice_providers 组装逻辑单测（不经 HTTP）。"""

    def test_flags_reflect_env_presence_only(self) -> None:
        env_backup = {name: os.environ.get(name) for name in
                      ("FISH_AUDIO_API_KEY", "MINIMAX_API_KEY", "ELEVENLABS_API_KEY")}
        try:
            for name in env_backup:
                os.environ.pop(name, None)
            status = web_server._voice_provider_status()
            self.assertEqual(
                status,
                {
                    "fish_audio": {"configured": False},
                    "minimax": {"configured": False},
                    "elevenlabs": {"configured": False},
                },
            )
            os.environ["MINIMAX_API_KEY"] = "sk-xxx"
            status = web_server._voice_provider_status()
            self.assertTrue(status["minimax"]["configured"])
            self.assertFalse(status["fish_audio"]["configured"])
            # 空白 Key 不算配置
            os.environ["FISH_AUDIO_API_KEY"] = "   "
            self.assertFalse(web_server._voice_provider_status()["fish_audio"]["configured"])
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value


class ServerEdgeCaseTest(ServerHarness):
    """边界与安全：路径穿越 id、文件名归一化、404 优先于格式校验。"""

    async def test_update_and_delete_reject_traversal_id(self) -> None:
        resp = await self.client.put("/api/ip-profiles/..%2F..%2Fetc", json={"tagline": "x"})
        self.assertEqual(resp.status, 400)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_PROFILE_ID")
        self.assertTrue(body["message"])

        resp = await self.client.delete("/api/ip-profiles/..%2F..%2Fetc")
        self.assertEqual(resp.status, 400)
        self.assertEqual((await resp.json())["error"], "INVALID_PROFILE_ID")

    async def test_avatar_filename_traversal_is_normalized(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._upload_avatar(profile_id, "../../evil.png", _png_bytes())
        self.assertEqual(resp.status, 200)
        avatar_file = (await resp.json())["avatar_file"]
        self.assertEqual(avatar_file, "evil.png")
        self.assertNotIn("..", avatar_file)
        self.assertNotIn("/", avatar_file)
        stored = self.profiles_root / profile_id / "assets" / avatar_file
        self.assertTrue(stored.is_file())
        # 绝不写到档案目录之外
        self.assertFalse((self.profiles_root.parent / "evil.png").exists())

    async def test_avatar_unknown_profile_with_valid_png_returns_404(self) -> None:
        resp = await self._upload_avatar("ghost_profile", "a.png", _png_bytes())
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertIn("ghost_profile", body["message"])

    async def test_avatar_invalid_file_reports_before_profile_lookup(self) -> None:
        """缺 Key / 非法素材这类输入错误优先于档案存在性校验。"""
        resp = await self._upload_avatar("ghost_profile", "a.exe", b"MZ\x90\x00" + b"\x00" * 64)
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")


# ── 声音克隆 / 试听合成：假 Provider + 辅助构造 ────────────────────────────────

WAV_MAGIC = b"RIFF\x24\x00\x00\x00WAVEfmt "
MP3_MAGIC = b"ID3\x03\x00\x00\x00\x00\x00\x00"
M4A_MAGIC = b"\x00\x00\x00\x18ftypM4A "


def _voice_sample_bytes(kind: str = "wav", size: int = 256) -> bytes:
    """构造带合法音频魔数的小载荷（不参与真实解码，Provider 会被 mock）。"""
    magic = {"wav": WAV_MAGIC, "mp3": MP3_MAGIC, "m4a": M4A_MAGIC}[kind]
    return magic + b"\x00" * max(0, size - len(magic))


def _preview_multipart(
    filename: str,
    payload: bytes,
    provider: str | None = None,
    field: str = "file",
) -> tuple[bytes, str]:
    """构造 clone-voice 的 multipart/form-data：``file`` + ``provider`` 两个字段。"""
    boundary = "----VoiceCloneBoundary7MA4YWxkTrZu0gW"
    chunks: list[bytes] = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + payload + b"\r\n"
    ]
    if provider is not None:
        chunks.append(
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="provider"\r\n\r\n'
                f"{provider}\r\n"
            ).encode("utf-8")
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _wav_bytes(seconds: float = 1.0, rate: int = 8000) -> bytes:
    """生成一段真实可解析的 WAV（用于假 synthesize 落盘）。"""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x01\x00" * int(rate * seconds))
    return buffer.getvalue()


class _FakeProvider:
    """可控的假 Provider：记录调用参数，按需成功 / 抛 ``VoiceCloneError``。"""

    def __init__(
        self,
        voice_id: str = "vc_abc123",
        clone_error: web_server.VoiceCloneError | None = None,
        synth_error: web_server.VoiceCloneError | None = None,
        synth_payload: bytes | None = None,
        write_nothing: bool = False,
    ) -> None:
        self.voice_id = voice_id
        self.clone_error = clone_error
        self.synth_error = synth_error
        self.synth_payload = synth_payload if synth_payload is not None else _wav_bytes()
        self.write_nothing = write_nothing
        self.clone_calls: list[tuple[str, str]] = []
        self.synth_calls: list[tuple[str, str, str]] = []

    def clone_voice(self, audio_path: str, display_name: str = "") -> str:
        self.clone_calls.append((str(audio_path), str(display_name)))
        if self.clone_error is not None:
            raise self.clone_error
        return self.voice_id

    def synthesize(self, text: str, voice_id: str, out_path: str):
        self.synth_calls.append((str(text), str(voice_id), str(out_path)))
        if self.synth_error is not None:
            raise self.synth_error
        if not self.write_nothing:
            Path(out_path).write_bytes(self.synth_payload)
        return None


class VoiceCloneApiTest(ServerHarness):
    """``clone-voice`` / ``preview-voice`` 的异步任务契约与失败分支。"""

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self._voice_patch = mock.patch.object(web_server, "get_voice_provider")
        self.get_provider = self._voice_patch.start()
        self.addCleanup(self._voice_patch.stop)
        self.fake = _FakeProvider()
        self.get_provider.return_value = self.fake

    # ------------------------------------------------------------------ #
    # 小工具
    # ------------------------------------------------------------------ #
    async def _wait_job(self, job_id: str, timeout: float = 10.0) -> dict:
        """轮询 ``GET /api/jobs/{job_id}`` 直到任务终态。"""
        deadline = time.time() + timeout
        last: dict = {}
        while time.time() < deadline:
            resp = await self.client.get(f"/api/jobs/{job_id}")
            self.assertEqual(resp.status, 200)
            last = (await resp.json())["job"]
            if last["status"] in {"completed", "failed"}:
                return last
            await asyncio.sleep(0.02)
        self.fail(f"任务超时未结束：{last}")

    async def _clone(
        self,
        profile_id: str,
        filename: str = "sample.wav",
        payload: bytes | None = None,
        provider: str | None = "fish_audio",
    ):
        body, content_type = _preview_multipart(
            filename,
            _voice_sample_bytes("wav") if payload is None else payload,
            provider,
        )
        if len(body) > 1024 * 1024:
            return await self.client.post(
                f"/api/ip-profiles/{profile_id}/clone-voice",
                data=io.BytesIO(body),
                headers={"Content-Type": content_type},
            )
        return await self.client.post(
            f"/api/ip-profiles/{profile_id}/clone-voice",
            data=body,
            headers={"Content-Type": content_type},
        )

    # ------------------------------------------------------------------ #
    # clone-voice 成功路径
    # ------------------------------------------------------------------ #
    async def test_clone_voice_success_writes_voice_id_to_profile(self) -> None:
        profile = await self._create_profile(display_name="李四")
        profile_id = profile["id"]

        resp = await self._clone(profile_id)
        self.assertEqual(resp.status, 202)
        body = await resp.json()
        job_id = body["job_id"]
        self.assertTrue(job_id)

        job = await self._wait_job(job_id)
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["result"], {"voice_id": "vc_abc123", "provider": "fish_audio"})

        # Provider 收到临时落盘文件 + display_name
        self.assertEqual(len(self.fake.clone_calls), 1)
        sample_path, display_name = self.fake.clone_calls[0]
        self.assertEqual(display_name, "李四")
        self.assertTrue(sample_path.endswith(".wav"))
        # 临时干声文件在任务结束后被清理
        self.assertFalse(Path(sample_path).exists())

        # voice_id 已写回档案并落盘
        resp = await self.client.get("/api/ip-profiles")
        profiles = (await resp.json())["profiles"]
        self.assertEqual(profiles[0]["voice_id"], "vc_abc123")
        persisted = json.loads((self.profiles_root / f"{profile_id}.json").read_text("utf-8"))
        self.assertEqual(persisted["voice_id"], "vc_abc123")

    async def test_clone_voice_accepts_mp3_and_m4a(self) -> None:
        profile_id = (await self._create_profile())["id"]
        for filename, kind in (("a.mp3", "mp3"), ("b.m4a", "m4a")):
            resp = await self._clone(profile_id, filename, _voice_sample_bytes(kind))
            self.assertEqual(resp.status, 202, await resp.text())
            job = await self._wait_job((await resp.json())["job_id"])
            self.assertEqual(job["status"], "completed", job)
            self.assertIn(job["result"]["voice_id"], {"vc_abc123"})

    async def test_clone_voice_profile_not_found_returns_404(self) -> None:
        resp = await self._clone("ghost_profile")
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertIn("ghost_profile", body["message"])
        self.assertNotIn("voice_id", body)
        # 校验发生在创建任务之前：Provider 未被调用
        self.assertEqual(self.fake.clone_calls, [])

    async def test_clone_voice_rejects_disguised_extension(self) -> None:
        profile_id = (await self._create_profile())["id"]
        # exe 改名成 .wav → 魔数不符
        resp = await self._clone(profile_id, "evil.wav", b"MZ\x90\x00" + b"\x00" * 128)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_AUDIO")
        self.assertIn("伪装", body["message"])
        self.assertNotIn("voice_id", body)

        # 不支持的扩展名
        resp = await self._clone(profile_id, "note.txt", _voice_sample_bytes("wav"))
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_AUDIO")
        self.assertEqual(self.fake.clone_calls, [])

    async def test_clone_voice_rejects_mixed_extension_and_content(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._clone(profile_id, "wrong.wav", _voice_sample_bytes("mp3"))
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_AUDIO")
        self.assertIn("不一致", body["message"])

    async def test_clone_voice_rejects_oversized_sample(self) -> None:
        profile_id = (await self._create_profile())["id"]
        # 用 BytesIO 承载 20MB+ 超限载荷，避免 aiohttp 对 raw bytes 的阻塞告警
        oversized = WAV_MAGIC + b"\x00" * (web_server.VOICE_SAMPLE_MAX_BYTES + 16)
        resp = await self._clone(profile_id, "huge.wav", oversized)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_AUDIO")
        self.assertIn("20MB", body["message"])
        self.assertEqual(self.fake.clone_calls, [])

    async def test_clone_voice_rejects_missing_and_unknown_provider(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self._clone(profile_id, provider=None)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_PROVIDER")
        self.assertIn("fish_audio", body["message"])

        resp = await self._clone(profile_id, provider="azure_magic")
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_PROVIDER")
        self.assertEqual(self.fake.clone_calls, [])

    async def test_clone_voice_rejects_non_multipart_body(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/clone-voice", json={"provider": "fish_audio"}
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_AUDIO")
        self.assertTrue(body["message"])

    # ------------------------------------------------------------------ #
    # clone-voice 失败路径：绝不伪造 voice_id
    # ------------------------------------------------------------------ #
    async def test_clone_voice_missing_api_key_fails_with_chinese_hint(self) -> None:
        self.fake.clone_error = web_server.VoiceCloneError(
            "fish_audio 声音克隆服务未配置 API Key", code=web_server.MISSING_API_KEY
        )
        profile_id = (await self._create_profile())["id"]
        resp = await self._clone(profile_id)
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])

        self.assertEqual(job["status"], "failed", job)
        self.assertEqual(job["errorCode"], "MISSING_API_KEY")
        self.assertIn(".env", job["error"])
        self.assertIn("API Key", job["error"])
        # 失败时 result 为空，绝不出现伪造 / 空 voice_id
        self.assertIsNone(job["result"])
        self.assertNotIn("vc_", json.dumps(job, ensure_ascii=False))

        # 档案里不含 voice_id
        persisted = json.loads((self.profiles_root / f"{profile_id}.json").read_text("utf-8"))
        self.assertIsNone(persisted["voice_id"])

    async def test_clone_voice_auth_failed_and_low_quality_codes(self) -> None:
        profile_id = (await self._create_profile())["id"]
        for code, expect in (
            (web_server.AUTH_FAILED, "Key"),
            (web_server.AUDIO_TOO_SHORT, "15 秒"),
            (web_server.LOW_SNR, "信噪比"),
        ):
            self.fake.clone_error = web_server.VoiceCloneError("raw provider error", code=code)
            resp = await self._clone(profile_id)
            self.assertEqual(resp.status, 202)
            job = await self._wait_job((await resp.json())["job_id"])
            self.assertEqual(job["status"], "failed", job)
            self.assertEqual(job["errorCode"], code)
            self.assertIn(expect, job["error"])
            self.assertIsNone(job["result"])

    async def test_clone_voice_empty_voice_id_marks_job_failed(self) -> None:
        """Provider 返回空 voice_id 时必须失败，绝不写回空值或伪造值。"""
        self.fake.voice_id = "   "
        profile_id = (await self._create_profile())["id"]
        resp = await self._clone(profile_id)
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "failed", job)
        self.assertEqual(job["errorCode"], "PROVIDER_ERROR")
        self.assertIsNone(job["result"])
        persisted = json.loads((self.profiles_root / f"{profile_id}.json").read_text("utf-8"))
        self.assertIsNone(persisted["voice_id"])

    # ------------------------------------------------------------------ #
    # preview-voice 成功路径
    # ------------------------------------------------------------------ #
    async def test_preview_voice_success_writes_file_and_returns_url(self) -> None:
        profile_id = (await self._create_profile(voice_id="vc_abc123"))["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "大家好，我是李四", "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 202, await resp.text())
        job_id = (await resp.json())["job_id"]
        job = await self._wait_job(job_id)
        self.assertEqual(job["status"], "completed", job)

        audio_url = job["result"]["audio_url"]
        self.assertTrue(
            audio_url.startswith(f"/api/ip-profiles/{profile_id}/previews/"), audio_url
        )
        self.assertTrue(audio_url.endswith(".wav"), audio_url)
        filename = audio_url.rsplit("/", 1)[-1]
        stored = self.profiles_root / profile_id / "previews" / filename
        self.assertTrue(stored.is_file(), f"试听音频未落盘：{stored}")
        self.assertGreater(stored.stat().st_size, 0)

        # voice_id 回落：未显式传时使用档案里已克隆的声纹
        self.assertEqual(self.fake.synth_calls[0][1], "vc_abc123")
        self.assertEqual(self.fake.synth_calls[0][0], "大家好，我是李四")

        # 返回的 audio_url 可直接回放
        resp = await self.client.get(audio_url)
        self.assertEqual(resp.status, 200)
        self.assertGreater(len(await resp.read()), 0)

    async def test_preview_voice_explicit_voice_id_overrides_profile(self) -> None:
        profile_id = (await self._create_profile(voice_id="vc_old"))["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "试听台词", "provider": "elevenlabs", "voice_id": "vc_new"},
        )
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(self.fake.synth_calls[0][1], "vc_new")

    async def test_preview_voice_profile_not_found_returns_404(self) -> None:
        resp = await self.client.post(
            "/api/ip-profiles/ghost_profile/preview-voice",
            json={"text": "试听台词", "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertEqual(self.fake.synth_calls, [])

    async def test_preview_voice_text_too_long_returns_422(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "字" * 501, "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_TEXT")
        self.assertIn("500", body["message"])
        self.assertEqual(self.fake.synth_calls, [])

        # 正好 500 字通过校验
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "字" * 500, "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 202, await resp.text())
        await self._wait_job((await resp.json())["job_id"])

    async def test_preview_voice_rejects_empty_text_bad_json_and_provider(self) -> None:
        profile_id = (await self._create_profile())["id"]

        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "   ", "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_TEXT")

        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice", data="not json"
        )
        self.assertEqual(resp.status, 400)
        self.assertEqual((await resp.json())["error"], "INVALID_JSON")

        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "试听台词", "provider": "nope"},
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_PROVIDER")
        self.assertIn("fish_audio", body["message"])

        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "试听台词"},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_PROVIDER")
        self.assertEqual(self.fake.synth_calls, [])

    async def test_preview_voice_missing_api_key_maps_to_error_job(self) -> None:
        self.fake.synth_error = web_server.VoiceCloneError(
            "elevenlabs 未配置 API Key", code=web_server.MISSING_API_KEY
        )
        profile_id = (await self._create_profile(voice_id="vc_abc123"))["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "试听台词", "provider": "elevenlabs"},
        )
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "failed", job)
        self.assertEqual(job["errorCode"], "MISSING_API_KEY")
        self.assertIn(".env", job["error"])
        self.assertIsNone(job["result"])

    async def test_preview_voice_empty_output_marks_job_failed(self) -> None:
        self.fake.write_nothing = True
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            f"/api/ip-profiles/{profile_id}/preview-voice",
            json={"text": "试听台词", "provider": "fish_audio"},
        )
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "failed", job)
        self.assertEqual(job["errorCode"], "PROVIDER_ERROR")
        self.assertIsNone(job["result"])

    async def test_preview_audio_route_rejects_traversal(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.get(
            f"/api/ip-profiles/{profile_id}/previews/..%2F..%2F{profile_id}.json"
        )
        self.assertIn(resp.status, {400, 404})

    # ------------------------------------------------------------------ #
    # 真实 Provider 接入：缺 Key 时错误码可执行（不伪造 voice_id）
    # ------------------------------------------------------------------ #
    async def test_clone_voice_real_provider_missing_key_fails(self) -> None:
        self._voice_patch.stop()
        self.addCleanup(self._voice_patch.start)
        env_backup = os.environ.pop("FISH_AUDIO_API_KEY", None)
        try:
            profile_id = (await self._create_profile())["id"]
            resp = await self._clone(profile_id, provider="fish_audio")
            self.assertEqual(resp.status, 202)
            job = await self._wait_job((await resp.json())["job_id"])
            self.assertEqual(job["status"], "failed", job)
            self.assertEqual(job["errorCode"], "MISSING_API_KEY")
            self.assertIn("API Key", job["error"])
            self.assertIsNone(job["result"])
            persisted = json.loads(
                (self.profiles_root / f"{profile_id}.json").read_text("utf-8")
            )
            self.assertIsNone(persisted["voice_id"])
        finally:
            if env_backup is not None:
                os.environ["FISH_AUDIO_API_KEY"] = env_backup


class VoiceErrorMappingUnitTest(unittest.TestCase):
    """``_voice_error_payload`` 的错误码映射单测（不经 HTTP）。"""

    def test_every_code_maps_to_chinese_guidance(self) -> None:
        for code in (
            web_server.MISSING_API_KEY,
            web_server.AUTH_FAILED,
            web_server.AUDIO_TOO_SHORT,
            web_server.LOW_SNR,
            web_server.FALLBACK_REQUIRED,
            web_server.PROVIDER_ERROR,
        ):
            payload = web_server._voice_error_payload(code, "raw detail")
            self.assertEqual(payload["error"], code)
            self.assertIn("raw detail", payload["message"])
            # 中文修复指引：含中文字符
            self.assertTrue(
                any("\u4e00" <= ch <= "\u9fff" for ch in payload["message"]),
                payload["message"],
            )
            self.assertNotIn("voice_id", payload)

    def test_unknown_code_falls_back_to_provider_error(self) -> None:
        payload = web_server._voice_error_payload("SOMETHING_WEIRD", "")
        self.assertEqual(payload["error"], web_server.PROVIDER_ERROR)
        self.assertTrue(payload["message"])

    def test_sample_payload_validation_matrix(self) -> None:
        validate = web_server._validate_voice_sample_payload

        def check(filename: str, payload: bytes) -> str | None:
            # 流式路由只把文件头交给校验函数，总长度单独传入
            return validate(filename, len(payload), payload[:64])

        self.assertIsNone(check("a.wav", _voice_sample_bytes("wav")))
        self.assertIsNone(check("a.mp3", _voice_sample_bytes("mp3")))
        self.assertIsNone(check("a.m4a", _voice_sample_bytes("m4a")))
        self.assertIn("仅支持", check("a.ogg", _voice_sample_bytes("wav")) or "")
        self.assertIn("伪装", check("a.wav", b"MZ\x90\x00") or "")
        self.assertIn("不一致", check("a.wav", _voice_sample_bytes("m4a")) or "")
        self.assertIn("为空", check("a.wav", b"") or "")
        self.assertTrue(check("", _voice_sample_bytes("wav")))
        # 超限：只按总长度判定，不需要把整块载荷读进内存
        self.assertIn(
            "20MB",
            validate("a.wav", web_server.VOICE_SAMPLE_MAX_BYTES + 1, WAV_MAGIC) or "",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
