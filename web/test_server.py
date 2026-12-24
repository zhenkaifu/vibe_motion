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
import shutil
import subprocess
import sys
import tempfile
import threading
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
    # health 扩展（T14a：页面 init 探活入口）
    # ------------------------------------------------------------------ #
    async def test_health_returns_200_and_never_leaks_plaintext_keys(self) -> None:
        """GET /api/health 探活：200 + 关键布尔字段，响应体绝不含明文 Key。

        这里不读仓库 ``.env``（用 mock 屏蔽 ``server.load_env``），
        只通过临时环境变量注入哨兵值，断言响应文本里不出现明文。
        """
        env_names = (
            "DEEPSEEK_API_KEY",
            "FISH_AUDIO_API_KEY",
            "MINIMAX_API_KEY",
            "ELEVENLABS_API_KEY",
        )
        sentinels = {
            "DEEPSEEK_API_KEY": "sk-deepseek-plaintext-sentinel-9f2b",
            "FISH_AUDIO_API_KEY": "sk-fish-plaintext-sentinel-4c71",
            "MINIMAX_API_KEY": "sk-minimax-plaintext-sentinel-a83d",
            "ELEVENLABS_API_KEY": "sk-elevenlabs-plaintext-sentinel-70e5",
        }
        env_backup = {name: os.environ.get(name) for name in env_names}
        try:
            os.environ.update(sentinels)
            # 屏蔽 .env 加载：断言只看进程环境里的哨兵值，不受仓库 .env 影响。
            with mock.patch.object(web_server, "load_env", lambda *a, **kw: None):
                resp = await self.client.get("/api/health")
            self.assertEqual(resp.status, 200)

            raw_text = await resp.text()
            body = json.loads(raw_text)

            # 探活必需的布尔字段（前端 loadHealth 直接消费）
            self.assertIs(body.get("ok"), True)
            for flag in ("hasDeepSeekKey", "hasFfmpeg", "hasRemotion", "hasYtDlp", "hasDemucs"):
                self.assertIn(flag, body, f"health 缺少字段 {flag}")
                self.assertIsInstance(body[flag], bool, f"{flag} 必须是布尔值")
            for counter in ("templateCount", "bgmCount", "skillCount"):
                self.assertIn(counter, body)
                self.assertIsInstance(body[counter], int)

            # voice_providers 只暴露 configured 布尔值
            providers = body.get("voice_providers")
            self.assertIsInstance(providers, dict)
            self.assertEqual(set(providers), {"fish_audio", "minimax", "elevenlabs"})
            for name, entry in providers.items():
                self.assertEqual(set(entry), {"configured"}, f"{name} 只允许 configured 字段")
                self.assertIsInstance(entry["configured"], bool)
                self.assertTrue(entry["configured"], f"{name} 已配哨兵值，configured 应为 True")

            # 响应文本里绝不出现明文 Key / 环境变量名
            for name, sentinel in sentinels.items():
                self.assertNotIn(sentinel, raw_text, f"{name} 明文泄漏到 health 响应体")
            for name in env_names:
                self.assertNotIn(name, raw_text, f"{name} 变量名不应出现在 health 响应体")
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    async def test_health_ok_false_when_all_providers_unconfigured(self) -> None:
        """未配置任何云端声纹 Key 时 health 仍返回 200，configured 全为 False。"""
        env_names = (
            "FISH_AUDIO_API_KEY",
            "MINIMAX_API_KEY",
            "ELEVENLABS_API_KEY",
        )
        env_backup = {name: os.environ.get(name) for name in env_names}
        try:
            for name in env_names:
                os.environ.pop(name, None)
            with mock.patch.object(web_server, "load_env", lambda *a, **kw: None):
                resp = await self.client.get("/api/health")
            self.assertEqual(resp.status, 200)
            providers = (await resp.json())["voice_providers"]
            for name, entry in providers.items():
                self.assertEqual(set(entry), {"configured"})
                self.assertFalse(entry["configured"], f"{name} 未配置时应为 False")
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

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

    async def test_clone_voice_success_records_voice_provider(self) -> None:
        """克隆成功必须同时写回 voice_provider（前端提交门禁靠它判断「已克隆」）。

        只写 voice_id 时前端永远认定「未克隆」，Project IP 的 /plan 与 /render
        会被提交门禁全部拦死 —— 这正是曾经的断链点。
        """
        profile = await self._create_profile(display_name="李四")
        profile_id = profile["id"]

        resp = await self._clone(profile_id, provider="fish_audio")
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "completed", job)

        resp = await self.client.get("/api/ip-profiles")
        profiles = (await resp.json())["profiles"]
        self.assertEqual(profiles[0]["voice_id"], "vc_abc123")
        self.assertEqual(
            profiles[0]["voice_provider"], "fish_audio",
            "克隆成功必须把 provider 记进档案，否则前端会认定「未克隆」并拦死提交",
        )
        persisted = json.loads((self.profiles_root / f"{profile_id}.json").read_text("utf-8"))
        self.assertEqual(persisted["voice_provider"], "fish_audio")

    async def test_clone_voice_failure_never_writes_provider_or_voice_id(self) -> None:
        """克隆失败时 voice_id 与 voice_provider 都不许被写回（绝不伪造已克隆）。"""
        profile = await self._create_profile(display_name="王五")
        profile_id = profile["id"]
        self.fake.clone_error = web_server.VoiceCloneError(
            "上游鉴权失败：请检查 API Key", code=web_server.AUTH_FAILED
        )

        resp = await self._clone(profile_id, provider="fish_audio")
        self.assertEqual(resp.status, 202)
        job = await self._wait_job((await resp.json())["job_id"])
        self.assertEqual(job["status"], "failed", job)

        resp = await self.client.get("/api/ip-profiles")
        profiles = (await resp.json())["profiles"]
        self.assertIsNone(profiles[0]["voice_id"], "克隆失败不得写回 voice_id")
        self.assertIsNone(
            profiles[0]["voice_provider"], "克隆失败不得写回 voice_provider"
        )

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


# ── 项目启动视频 API（T11）测试夹具 ────────────────────────────────────────────

MP4_MAGIC = b"\x00\x00\x00\x18ftypmp42"
MOV_MAGIC = b"\x00\x00\x00\x14ftypqt  "


def _multipart_files(parts: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    """构造多文件 multipart/form-data 请求体（同一字段可重复出现）。"""
    boundary = "----ProjectsBoundary9Zx1Qk"
    chunks: list[bytes] = []
    for field, filename, payload in parts:
        chunks.append(
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode("utf-8")
        )
        chunks.append(payload)
        chunks.append(b"\r\n")
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _asset_png(size: int = 128) -> bytes:
    return PNG_MAGIC + b"\x00" * max(0, size - len(PNG_MAGIC))


def _fake_success_render(job_id, plan, workdir=None, progress_cb=None, **kwargs):
    """模拟 project_runner.run_project_render 的成功路径（含四阶段进度）。"""
    out_dir = Path(workdir) / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    mp4 = out_dir / f"project-ip-{job_id}.mp4"
    mp4.write_bytes(b"\x00" * 64)
    for stage, value in (("配音", 0.1), ("音效", 0.35), ("渲染", 0.6), ("封包", 0.95), ("done", 1.0)):
        if progress_cb is not None:
            progress_cb(stage, value)
    return {
        "mp4": str(mp4),
        "duration": 12.5,
        "plan_file": str(Path(workdir) / "public" / "project_plan.json"),
        "voiceover": str(Path(workdir) / "public" / "voiceover.wav"),
        "sfx_track": str(Path(workdir) / "public" / "sfx_track.wav"),
        "bgm": None,
        "sceneTimeline": [{"sceneId": "s1", "startFrame": 0}],
    }


class ProjectHarness(ServerHarness):
    """项目接口测试夹具：素材根与渲染 workdir 都指向临时目录。"""

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.projects_root = Path(self._tmpdir.name) / "projects"
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self.render_workdir = Path(self._tmpdir.name) / "remotion"
        self.render_workdir.mkdir(parents=True, exist_ok=True)
        self._orig_projects_dir = web_server.PROJECTS_DIR
        self._orig_render_workdir = web_server.PROJECT_RENDER_WORKDIR
        web_server.PROJECTS_DIR = self.projects_root
        web_server.PROJECT_RENDER_WORKDIR = self.render_workdir

        self.repo_dir = Path(self._tmpdir.name) / "demo-repo"
        (self.repo_dir / "src").mkdir(parents=True, exist_ok=True)
        (self.repo_dir / "README.md").write_text(
            "# Demo Repo\n\n一个用于验证仓库分析的演示项目。\n", encoding="utf-8"
        )
        (self.repo_dir / "requirements.txt").write_text(
            "fastapi==0.110.0\naiohttp\n", encoding="utf-8"
        )
        (self.repo_dir / "src" / "main.py").write_text(
            "def main():\n    return 'hello'\n\n\nif __name__ == '__main__':\n    main()\n",
            encoding="utf-8",
        )

    async def asyncTearDown(self) -> None:
        web_server.PROJECTS_DIR = self._orig_projects_dir
        web_server.PROJECT_RENDER_WORKDIR = self._orig_render_workdir
        await super().asyncTearDown()

    # ------------------------------------------------------------------ #
    async def _analyze(self) -> dict:
        resp = await self.client.post("/api/projects/analyze", json={"path": str(self.repo_dir)})
        body = await resp.json()
        self.assertEqual(resp.status, 200, body)
        return body["brief"]

    async def _upload_assets(self, files: list[tuple[str, bytes]]):
        body, content_type = _multipart_files([("files", name, data) for name, data in files])
        return await self.client.post(
            "/api/projects/assets", data=body, headers={"Content-Type": content_type}
        )

    async def _plan(self, **overrides: object) -> dict:
        brief = await self._analyze()
        payload = {
            "brief": brief,
            "asset_ids": [],
            "ip_profile_id": (await self._create_profile())["id"],
            "options": {"aspect_ratio": "9:16", "duration": 30, "voice_provider": "edge_tts"},
        }
        payload.update(overrides)
        resp = await self.client.post("/api/projects/plan", json=payload)
        body = await resp.json()
        self.assertEqual(resp.status, 200, body)
        return body["plan"]

    async def _wait_job(self, job_id: str, timeout: float = 10.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            resp = await self.client.get(f"/api/jobs/{job_id}")
            self.assertEqual(resp.status, 200)
            job = (await resp.json())["job"]
            if job.get("status") in {"completed", "failed"}:
                return job
            await asyncio.sleep(0.02)
        self.fail(f"等待 job {job_id} 超时")


class ProjectAnalyzeTest(ProjectHarness):
    """POST /api/projects/analyze 的正常与异常分支。"""

    async def test_analyze_valid_repo_returns_brief(self) -> None:
        brief = await self._analyze()
        self.assertTrue(brief["name"])
        self.assertTrue(brief["tagline"])
        self.assertTrue(brief["tech_stack"])
        self.assertEqual(Path(brief["root"]).name, self.repo_dir.name)
        self.assertTrue(brief["directory_tree"])
        self.assertTrue(brief["stats"]["has_readme"])

    async def test_analyze_missing_path_returns_422_with_chinese_diagnosis(self) -> None:
        resp = await self.client.post(
            "/api/projects/analyze", json={"path": str(self.repo_dir / "not-exist")}
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "PATH_NOT_FOUND")
        self.assertTrue(body["message"])
        self.assertTrue(any("\u4e00" <= ch <= "\u9fff" for ch in body["message"]), body)

    async def test_analyze_file_path_returns_422(self) -> None:
        resp = await self.client.post(
            "/api/projects/analyze", json={"path": str(self.repo_dir / "README.md")}
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "NOT_A_DIRECTORY")

    async def test_analyze_traversal_and_empty_path_rejected(self) -> None:
        resp = await self.client.post(
            "/api/projects/analyze", json={"path": f"{self.repo_dir}/../../etc"}
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "PATH_TRAVERSAL")

        resp = await self.client.post("/api/projects/analyze", json={"path": "   "})
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_PATH")

    async def test_analyze_unc_double_slash_path_rejected(self) -> None:
        # UNC 前缀（//host/share）在入口就判为穿越，不依赖 repo_analyzer 兜底
        for raw in ("//etc/passwd", "\\\\server\\share", "//"):
            resp = await self.client.post("/api/projects/analyze", json={"path": raw})
            self.assertEqual(resp.status, 422, f"{raw} → {resp.status}")
            self.assertEqual((await resp.json())["error"], "PATH_TRAVERSAL", raw)

    async def test_analyze_non_json_body_rejected(self) -> None:
        resp = await self.client.post(
            "/api/projects/analyze",
            data="not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_BODY")
        self.assertTrue(body["message"])

    async def test_analyze_unexpected_error_maps_to_internal(self) -> None:
        def boom(_path: str):
            raise RuntimeError("disk on fire")

        with mock.patch.object(web_server, "analyze_repo", side_effect=boom):
            resp = await self.client.post(
                "/api/projects/analyze", json={"path": str(self.repo_dir)}
            )
        self.assertEqual(resp.status, 500)
        body = await resp.json()
        self.assertEqual(body["error"], "INTERNAL")
        self.assertIn("disk on fire", body["message"])


class ProjectAssetsTest(ProjectHarness):
    """POST /api/projects/assets 与 GET /api/projects/assets/{asset_id}。"""

    async def test_upload_mixed_image_and_video(self) -> None:
        resp = await self._upload_assets([
            ("shot.png", _asset_png()),
            ("demo.mp4", MP4_MAGIC + b"\x00" * 64),
            ("clip.mov", MOV_MAGIC + b"\x00" * 64),
        ])
        self.assertEqual(resp.status, 200, await resp.text())
        body = await resp.json()
        assets = body["assets"]
        self.assertEqual([item["filename"] for item in assets],
                         ["shot.png", "demo.mp4", "clip.mov"])
        self.assertEqual(assets[0]["kind"], "image")
        self.assertEqual(assets[1]["kind"], "video")
        session = body["session"]
        for item in assets:
            self.assertEqual(item["url"], f"/api/projects/assets/{item['asset_id']}")
            # asset_id 形如 "{会话目录}/{文件名}"，落盘位置为 projects/{会话}/assets/{文件}
            session_id, filename = item["asset_id"].split("/")
            self.assertEqual(session_id, session)
            self.assertTrue(
                (self.projects_root / session / "assets" / filename).is_file()
            )
            self.assertTrue(
                web_server._project_asset_path(item["asset_id"]).is_file()
            )
        self.assertEqual(body["asset_ids"], [item["asset_id"] for item in assets])
        self.assertEqual(len(set(body["asset_ids"])), 3)

    async def test_upload_zero_files_returns_empty_list(self) -> None:
        resp = await self._upload_assets([])
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        self.assertEqual(body["assets"], [])
        self.assertEqual(body["asset_ids"], [])

    async def test_upload_more_than_five_assets_returns_422(self) -> None:
        files = [(f"shot{index}.png", _asset_png()) for index in range(6)]
        resp = await self._upload_assets(files)
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "TOO_MANY_ASSETS")
        self.assertIn("5", body["message"])
        # 超限请求不得把任何素材落盘
        self.assertEqual(list(self.projects_root.glob("**/assets/*")), [])

    async def test_upload_forged_extension_returns_422(self) -> None:
        # 内容为 MP4，扩展名却是 PNG：类型不符必须显式拒绝
        resp = await self._upload_assets([("shot.png", MP4_MAGIC + b"\x00" * 32)])
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertTrue(body["message"])

        # 扩展名不在白名单（如 .txt）同样拒绝
        resp = await self._upload_assets([("notes.txt", b"hello world")])
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

        # 伪装的 exe 改名成 .png
        resp = await self._upload_assets([("evil.png", b"MZ\x90\x00\x03\x00\x00\x00")])
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")
        self.assertEqual(list(self.projects_root.glob("**/assets/*")), [])

    async def test_upload_empty_and_oversize_payloads_rejected(self) -> None:
        resp = await self._upload_assets([("empty.png", b"")])
        self.assertEqual(resp.status, 422)
        self.assertIn("为空", (await resp.json())["message"])

        oversize = PNG_MAGIC + b"\x00" * web_server.PROJECT_ASSET_MAX_BYTES
        resp = await self._upload_assets([("huge.png", oversize)])
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertIn("20MB", body["message"])
        self.assertEqual(list(self.projects_root.glob("**/assets/*")), [])

    async def test_upload_traversal_filename_rejected(self) -> None:
        resp = await self._upload_assets([("../../evil.png", _asset_png())])
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertIn("路径穿越", body["message"])

    async def test_upload_sensitive_filename_rejected(self) -> None:
        resp = await self._upload_assets([("id_rsa.png", _asset_png())])
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_upload_duplicate_names_are_deduped(self) -> None:
        resp = await self._upload_assets([
            ("shot.png", _asset_png(64)),
            ("shot.png", _asset_png(96)),
        ])
        self.assertEqual(resp.status, 200, await resp.text())
        body = await resp.json()
        names = [item["asset_id"].split("/")[-1] for item in body["assets"]]
        self.assertEqual(names[0], "shot.png")
        self.assertEqual(names[1], "shot-2.png")
        self.assertEqual(len(set(body["asset_ids"])), 2)

    async def test_upload_duplicate_multi_dot_names_keep_extension(self) -> None:
        # shot.v2.png 必须去重成 shot.v2-2.png（按最后一个点切分），
        # 否则扩展名漂移会让 _project_asset_path 的白名单校验失效、素材无法回读
        resp = await self._upload_assets([
            ("shot.v2.png", _asset_png(64)),
            ("shot.v2.png", _asset_png(96)),
        ])
        self.assertEqual(resp.status, 200, await resp.text())
        body = await resp.json()
        names = [item["asset_id"].split("/")[-1] for item in body["assets"]]
        self.assertEqual(names, ["shot.v2.png", "shot.v2-2.png"])
        for asset_id in body["asset_ids"]:
            # 落盘名与 _project_asset_path 的 basename+扩展名白名单校验必须一致
            self.assertTrue(Path(asset_id.split("/")[-1]).suffix == ".png", asset_id)
            self.assertIsNotNone(web_server._project_asset_path(asset_id), asset_id)
        # 去重后的素材可正常回读
        second = body["assets"][1]
        readback = await self.client.get(f"/api/projects/assets/{second['asset_id']}")
        self.assertEqual(readback.status, 200)
        self.assertEqual(await readback.read(), _asset_png(96))

    async def test_upload_non_multipart_body_rejected(self) -> None:
        resp = await self.client.post("/api/projects/assets", json={"files": []})
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_ASSET")
        self.assertTrue(body["message"])

    async def test_asset_readback_roundtrip(self) -> None:
        payload = _asset_png(256)
        resp = await self._upload_assets([("shot.png", payload)])
        asset_id = (await resp.json())["assets"][0]["asset_id"]

        resp = await self.client.get(f"/api/projects/assets/{asset_id}")
        self.assertEqual(resp.status, 200)
        self.assertEqual(await resp.read(), payload)
        self.assertIn("image/png", resp.headers.get("Content-Type", ""))

    async def test_asset_readback_traversal_returns_404(self) -> None:
        await self._upload_assets([("shot.png", _asset_png())])
        for path in (
            "/api/projects/assets/..%2F..%2Fetc%2Fpasswd.png",
            "/api/projects/assets/p-xxx%2F..%2F..%2Fshot.png",
            "/api/projects/assets/shot.png",
            "/api/projects/assets/p-xxx%2Fshot.png",
            "/api/projects/assets/..%2Fshot.png",
            "/api/projects/assets/..%2Fx",
        ):
            resp = await self.client.get(path)
            self.assertEqual(resp.status, 404, f"{path} → {resp.status}")
            body = await resp.json()
            self.assertEqual(body["error"], "ASSET_NOT_FOUND")
            self.assertTrue(body["message"])

    async def test_asset_path_helper_rejects_dirty_ids(self) -> None:
        helper = web_server._project_asset_path
        self.assertIsNone(helper(""))
        self.assertIsNone(helper("../../etc/passwd.png"))
        self.assertIsNone(helper("p-1/../../evil.png"))
        self.assertIsNone(helper("/abs/path/shot.png"))
        self.assertIsNone(helper("C:\\tmp\\shot.png"))
        self.assertIsNone(helper("p-1/.hidden.png"))
        self.assertIsNone(helper("p-1/shot.txt"))
        self.assertIsNone(helper("a/b/shot.png"))
        self.assertIsNone(helper(None))
        # 会话目录段必须收敛到 _new_project_dir() 的 "p-" 前缀
        self.assertIsNone(helper("sess/shot.png"))
        self.assertIsNone(helper("P-1/shot.png"))
        self.assertIsNone(helper("p/shot.png"))
        self.assertIsNotNone(helper("p-1/shot.png"))


class ProjectPlanTest(ProjectHarness):
    """POST /api/projects/plan：整片编排 + 单幕重生成。"""

    async def test_plan_returns_five_scenes_and_binds_asset(self) -> None:
        uploaded = await self._upload_assets([("shot.png", _asset_png())])
        asset_id = (await uploaded.json())["assets"][0]["asset_id"]

        plan = await self._plan(asset_ids=[asset_id])
        self.assertEqual(len(plan["scenes"]), 5)
        self.assertEqual(
            [scene["kind"] for scene in plan["scenes"]],
            ["hook", "code_demo", "architecture", "ui_showcase", "ip_outro"],
        )
        ui = next(scene for scene in plan["scenes"] if scene["kind"] == "ui_showcase")
        self.assertEqual(ui["payload"]["asset"], f"/api/projects/assets/{asset_id}")
        self.assertEqual(plan["metadata"]["aspectRatio"], "9:16")
        self.assertEqual(plan["metadata"]["durationSeconds"], 30)

    async def test_plan_carries_cloned_voice_id_from_profile(self) -> None:
        """档案克隆过声纹时，/api/projects/plan 的 plan 必须带上 voiceId。

        否则 /api/projects/render 之后配音阶段读不到 voice_id，克隆型 Provider
        会抛「缺少可用的 voice_id」，克隆等于白做（这也是曾经的断链点之一）。
        """
        brief = await self._analyze()
        profile = await self._create_profile(
            display_name="李四", voice_id="vc_from_clone", voice_provider="fish_audio"
        )
        resp = await self.client.post(
            "/api/projects/plan",
            json={
                "brief": brief,
                "asset_ids": [],
                "ip_profile_id": profile["id"],
                "options": {"aspect_ratio": "9:16", "duration": 30, "voice_provider": "fish_audio"},
            },
        )
        body = await resp.json()
        self.assertEqual(resp.status, 200, body)
        plan = body["plan"]
        self.assertEqual(plan["ipProfile"]["voiceId"], "vc_from_clone")
        self.assertEqual(plan["audio"]["voiceId"], "vc_from_clone")
        self.assertEqual(plan["ipProfile"]["voiceProvider"], "fish_audio")

    async def test_plan_without_clone_keeps_voice_id_null(self) -> None:
        """没克隆过声纹的档案，plan 的两处 voiceId 必须为 null（绝不伪造）。"""
        plan = await self._plan()
        self.assertIsNone(plan["ipProfile"]["voiceId"])
        self.assertIsNone(plan["audio"]["voiceId"])

    async def test_plan_skips_video_assets_for_ui_showcase(self) -> None:
        uploaded = await self._upload_assets([("demo.mp4", MP4_MAGIC + b"\x00" * 32)])
        asset_id = (await uploaded.json())["assets"][0]["asset_id"]
        plan = await self._plan(asset_ids=[asset_id])
        ui = next(scene for scene in plan["scenes"] if scene["kind"] == "ui_showcase")
        # 录屏不上屏：没有截图素材时保持 None，由渲染层走占位分支
        self.assertIsNone(ui["payload"]["asset"])

    async def test_plan_missing_profile_returns_404(self) -> None:
        brief = await self._analyze()
        resp = await self.client.post(
            "/api/projects/plan",
            json={"brief": brief, "asset_ids": [], "ip_profile_id": "nonexistent-id"},
        )
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")
        self.assertTrue(body["message"])

    async def test_plan_without_profile_id_returns_404(self) -> None:
        brief = await self._analyze()
        resp = await self.client.post("/api/projects/plan", json={"brief": brief})
        self.assertEqual(resp.status, 404)
        self.assertEqual((await resp.json())["error"], "PROFILE_NOT_FOUND")

    async def test_plan_empty_brief_returns_422(self) -> None:
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            "/api/projects/plan", json={"brief": {}, "ip_profile_id": profile_id}
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_BRIEF")

    async def test_plan_unknown_asset_id_returns_422(self) -> None:
        brief = await self._analyze()
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            "/api/projects/plan",
            json={
                "brief": brief,
                "asset_ids": ["p-ghost/missing.png"],
                "ip_profile_id": profile_id,
            },
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "ASSET_NOT_FOUND")
        self.assertIn("p-ghost/missing.png", body["message"])

    async def test_plan_too_many_asset_ids_returns_422(self) -> None:
        brief = await self._analyze()
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            "/api/projects/plan",
            json={
                "brief": brief,
                "asset_ids": [f"p-1/shot{index}.png" for index in range(6)],
                "ip_profile_id": profile_id,
            },
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "TOO_MANY_ASSETS")

    async def test_plan_non_list_asset_ids_returns_422(self) -> None:
        brief = await self._analyze()
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            "/api/projects/plan",
            json={"brief": brief, "asset_ids": "shot.png", "ip_profile_id": profile_id},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_ASSET")

    async def test_plan_non_dict_options_returns_422(self) -> None:
        brief = await self._analyze()
        profile_id = (await self._create_profile())["id"]
        resp = await self.client.post(
            "/api/projects/plan",
            json={"brief": brief, "ip_profile_id": profile_id, "options": ["9:16"]},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_OPTIONS")

    async def test_single_scene_patch_only_changes_narration(self) -> None:
        plan = await self._plan()
        before = json.loads(json.dumps(plan))
        target_id = "s2"
        new_narration = "这一句旁白被单幕重生成替换掉了"

        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": plan, "scene_id": target_id, "patch": {"narration": new_narration}},
        )
        self.assertEqual(resp.status, 200, await resp.text())
        body = await resp.json()
        rebuilt = body["plan"]
        self.assertEqual(body["scene_id"], target_id)

        original_map = {item["id"]: item for item in before["scenes"]}
        changed = [
            scene["id"]
            for scene in rebuilt["scenes"]
            if scene["narration"] != original_map[scene["id"]]["narration"]
        ]
        self.assertEqual(changed, [target_id])

        target = next(scene for scene in rebuilt["scenes"] if scene["id"] == target_id)
        original = original_map[target_id]
        self.assertEqual(target["narration"], new_narration)
        # 帧布局与事件必须逐字段保持不变
        self.assertEqual(target["startFrame"], original["startFrame"])
        self.assertEqual(target["durationInFrames"], original["durationInFrames"])
        self.assertEqual(target["events"], original["events"])
        self.assertEqual(
            [s["durationInFrames"] for s in rebuilt["scenes"]],
            [s["durationInFrames"] for s in before["scenes"]],
        )
        self.assertEqual(
            [s["startFrame"] for s in rebuilt["scenes"]],
            [s["startFrame"] for s in before["scenes"]],
        )
        # 入参 plan 不被原地修改
        self.assertEqual(
            next(s["narration"] for s in plan["scenes"] if s["id"] == target_id),
            original["narration"],
        )
        # 快照字段可供前端校对时间轴
        self.assertEqual(body["scene"]["startFrame"], original["startFrame"])
        self.assertEqual(body["scene"]["id"], target_id)

    async def test_single_scene_patch_unknown_scene_returns_422(self) -> None:
        plan = await self._plan()
        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": plan, "scene_id": "s99", "patch": {"narration": "x"}},
        )
        self.assertEqual(resp.status, 422)
        body = await resp.json()
        self.assertEqual(body["error"], "INVALID_PATCH")
        self.assertIn("s99", body["message"])

    async def test_single_scene_patch_rejects_unknown_field_and_bad_types(self) -> None:
        plan = await self._plan()
        for patch in ({"durationInFrames": 999}, {"narration": "x", "whatever": 1}):
            resp = await self.client.post(
                "/api/projects/plan",
                json={"plan": plan, "scene_id": "s1", "patch": patch},
            )
            self.assertEqual(resp.status, 422, patch)
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_PATCH")
            # 帧布局字段不可经 patch 篡改，且错误提示是中文
            bad_key = next(iter(patch))
            self.assertIn(bad_key, body["message"], body)
            self.assertTrue(
                any("\u4e00" <= ch <= "\u9fff" for ch in body["message"]), body
            )

        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": plan, "scene_id": "s1", "patch": ["not", "a", "dict"]},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_PATCH")

        resp = await self.client.post(
            "/api/projects/plan",
            json={"scene_id": "s1", "patch": {"narration": "x"}},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_BODY")

    async def test_single_scene_code_snippet_patch_is_validated(self) -> None:
        plan = await self._plan()
        code_scene = next(scene for scene in plan["scenes"] if scene["kind"] == "code_demo")
        scene_id = code_scene["id"]

        resp = await self.client.post(
            "/api/projects/plan",
            json={
                "plan": plan,
                "scene_id": scene_id,
                "patch": {"code_snippet": {"index": 0, "language": "python"}},
            },
        )
        self.assertEqual(resp.status, 200, await resp.text())
        rebuilt = (await resp.json())["plan"]
        patched = next(scene for scene in rebuilt["scenes"] if scene["id"] == scene_id)
        self.assertEqual(patched["payload"]["code_snippet"]["language"], "python")
        self.assertEqual(patched["durationInFrames"], code_scene["durationInFrames"])

        # 越界索引必须显式 422，绝不静默保留旧值
        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": plan, "scene_id": scene_id, "patch": {"code_snippet": {"index": 99}}},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_PATCH")

    async def test_single_scene_regen_rejects_unknown_profile(self) -> None:
        plan = await self._plan()
        resp = await self.client.post(
            "/api/projects/plan",
            json={
                "plan": plan,
                "scene_id": "s1",
                "patch": {"narration": "x"},
                "ip_profile_id": "nonexistent-id",
            },
        )
        self.assertEqual(resp.status, 404)
        body = await resp.json()
        self.assertEqual(body["error"], "PROFILE_NOT_FOUND")

    async def test_single_scene_regen_rejects_injected_assets(self) -> None:
        uploaded = await self._upload_assets([("shot.png", _asset_png())])
        asset_id = (await uploaded.json())["assets"][0]["asset_id"]
        plan = await self._plan(asset_ids=[asset_id])

        ui = next(scene for scene in plan["scenes"] if scene["kind"] == "ui_showcase")
        original_asset = ui["payload"]["asset"]
        self.assertEqual(original_asset, f"/api/projects/assets/{asset_id}")

        injected = ["https://evil.example/x.png", "../.env", "/etc/passwd", "p-1/../../etc"]
        for dirty in injected:
            polluted = json.loads(json.dumps(plan))
            target = next(
                scene for scene in polluted["scenes"] if scene["kind"] == "ui_showcase"
            )
            target["payload"]["asset"] = dirty
            resp = await self.client.post(
                "/api/projects/plan",
                json={"plan": polluted, "scene_id": "s1", "patch": {"narration": "x"}},
            )
            self.assertEqual(resp.status, 422, dirty)
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_ASSET", dirty)
            self.assertIn("回读 url", body["message"])

        # 引用已删除（不存在）的素材同样 422，绝不静默放行
        stale = json.loads(json.dumps(plan))
        target = next(scene for scene in stale["scenes"] if scene["kind"] == "ui_showcase")
        target["payload"]["asset"] = "/api/projects/assets/p-ghost/gone.png"
        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": stale, "scene_id": "s1", "patch": {"narration": "x"}},
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "ASSET_NOT_FOUND")

        # 合法素材引用 + 合法 patch 照常 200（回归保护）
        resp = await self.client.post(
            "/api/projects/plan",
            json={"plan": plan, "scene_id": "s1", "patch": {"narration": "x"}},
        )
        self.assertEqual(resp.status, 200, await resp.text())
        rebuilt = (await resp.json())["plan"]
        ui_after = next(
            scene for scene in rebuilt["scenes"] if scene["kind"] == "ui_showcase"
        )
        self.assertEqual(ui_after["payload"]["asset"], original_asset)


class ProjectRenderTest(ProjectHarness):
    """POST /api/projects/render：成功路径、失败映射与并发互斥。"""

    async def test_render_rejects_invalid_plan(self) -> None:
        for payload in (
            {},
            {"plan": "not-a-dict"},
            {"plan": {"scenes": [], "metadata": {}}},
            {"plan": {"scenes": [{"id": "s1"}], "metadata": {}}},
            {
                "plan": {
                    "scenes": [{"id": "s1", "narration": "x", "durationInFrames": "12"}],
                    "metadata": {},
                }
            },
            {"plan": {"scenes": [{"id": "s1", "narration": "x", "durationInFrames": 12}]}},
            {"plan": {"scenes": [{"id": "", "narration": "x", "durationInFrames": 12}],
                      "metadata": {}}},
            {"plan": {"scenes": [{"id": "s1", "narration": 3, "durationInFrames": 12}],
                      "metadata": {}}},
        ):
            resp = await self.client.post("/api/projects/render", json=payload)
            self.assertEqual(resp.status, 422, payload)
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_PLAN")
            self.assertTrue(body["message"])

    async def test_render_unknown_profile_returns_404(self) -> None:
        plan = await self._plan()
        resp = await self.client.post(
            "/api/projects/render", json={"plan": plan, "ip_profile_id": "ghost"}
        )
        self.assertEqual(resp.status, 404)
        self.assertEqual((await resp.json())["error"], "PROFILE_NOT_FOUND")

    async def test_render_non_dict_options_returns_422(self) -> None:
        plan = await self._plan()
        resp = await self.client.post(
            "/api/projects/render", json={"plan": plan, "options": "bgm=true"}
        )
        self.assertEqual(resp.status, 422)
        self.assertEqual((await resp.json())["error"], "INVALID_OPTIONS")

    async def test_render_rejects_out_of_bounds_workdir(self) -> None:
        plan = await self._plan()
        for workdir in ("/tmp", "../..", "../../etc", "/etc/passwd", "..", 123, ["/tmp"]):
            resp = await self.client.post(
                "/api/projects/render", json={"plan": plan, "workdir": workdir}
            )
            self.assertEqual(resp.status, 422, f"workdir={workdir!r} → {resp.status}")
            # 与其他校验一致走 _project_error 结构化错误码，前端可按错误码判定
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_WORKDIR")
            self.assertIn("渲染输出目录非法", body["message"])

    async def test_render_accepts_subdir_of_render_workdir(self) -> None:
        plan = await self._plan()
        subdir = self.render_workdir / "nested"
        subdir.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(web_server, "run_project_render", _fake_success_render):
            resp = await self.client.post(
                "/api/projects/render",
                json={"plan": plan, "workdir": str(subdir), "options": {"skipRender": True}},
            )
            self.assertEqual(resp.status, 202, await resp.text())
            body = await resp.json()
            job = await self._wait_job(body["job_id"])
        self.assertEqual(job["status"], "completed", job)

    async def test_render_rejects_bad_option_types(self) -> None:
        plan = await self._plan()
        bad_options = (
            {"concurrency": "3"},
            {"concurrency": 0},
            {"concurrency": -1},
            {"concurrency": True},
            {"concurrency": 3.5},
            {"concurrency": 9},
            {"skipRender": "true"},
            {"bgm": "yes"},
            {"bgm": 1},
            {"bgmPath": ""},
            {"bgmPath": 42},
            {"unknownField": 1},
            {"bgmId": "x"},
        )
        for options in bad_options:
            resp = await self.client.post(
                "/api/projects/render", json={"plan": plan, "options": options}
            )
            self.assertEqual(resp.status, 422, f"options={options!r} → {resp.status}")
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_OPTIONS")
            self.assertTrue(body["message"])

    async def test_render_rejects_bgm_path_outside_whitelist(self) -> None:
        plan = await self._plan()
        for bgm_path in ("/etc/passwd", "/etc/passwd.mp3", "../../etc/passwd", str(Path.home())):
            resp = await self.client.post(
                "/api/projects/render", json={"plan": plan, "options": {"bgmPath": bgm_path}}
            )
            self.assertEqual(resp.status, 422, f"bgmPath={bgm_path!r} → {resp.status}")
            body = await resp.json()
            self.assertEqual(body["error"], "INVALID_OPTIONS")

    async def test_render_accepts_bgm_path_inside_projects_dir(self) -> None:
        plan = await self._plan()
        bgm_file = self.projects_root / "bgm.mp3"
        bgm_file.write_bytes(b"ID3fake")
        with mock.patch.object(web_server, "run_project_render", _fake_success_render):
            resp = await self.client.post(
                "/api/projects/render",
                json={
                    "plan": plan,
                    "options": {"bgmPath": str(bgm_file), "skipRender": True},
                },
            )
            self.assertEqual(resp.status, 202, await resp.text())
            body = await resp.json()
            job = await self._wait_job(body["job_id"])
        self.assertEqual(job["status"], "completed", job)
        self.assertTrue(job["options"]["skipRender"])
        self.assertEqual(job["options"]["bgmPath"], str(bgm_file.resolve()))

    async def test_invalid_options_does_not_create_job(self) -> None:
        plan = await self._plan()
        before = len(web_server._JOBS)
        jobs_file_before = (
            web_server.JOBS_FILE.read_text(encoding="utf-8")
            if web_server.JOBS_FILE.exists()
            else ""
        )
        for payload in (
            {"plan": plan, "options": {"concurrency": "3"}},
            {"plan": plan, "options": {"bgmPath": "/etc/passwd"}},
            {"plan": plan, "workdir": "/tmp"},
            {"plan": plan, "workdir": "../.."},
        ):
            resp = await self.client.post("/api/projects/render", json=payload)
            self.assertEqual(resp.status, 422, payload)
        self.assertEqual(len(web_server._JOBS), before)
        jobs_file_after = (
            web_server.JOBS_FILE.read_text(encoding="utf-8")
            if web_server.JOBS_FILE.exists()
            else ""
        )
        self.assertEqual(jobs_file_after, jobs_file_before)

    async def test_render_success_reports_four_stage_progress(self) -> None:
        plan = await self._plan()
        stages: list[str] = []
        original_cb = web_server._project_progress_cb

        def tracking_cb(job_id: str, stage: str, progress: float) -> None:
            stages.append(stage)
            original_cb(job_id, stage, progress)

        with mock.patch.object(web_server, "run_project_render", _fake_success_render), \
                mock.patch.object(web_server, "_project_progress_cb", tracking_cb):
            resp = await self.client.post(
                "/api/projects/render",
                json={"plan": plan, "options": {"bgm": True}},
            )
            self.assertEqual(resp.status, 202)
            body = await resp.json()
            job_id = body["job"]["id"]
            self.assertEqual(body["job_id"], job_id)
            job = await self._wait_job(job_id)

        self.assertEqual(stages, ["配音", "音效", "渲染", "封包", "done"])
        self.assertEqual(job["status"], "completed", job)
        self.assertEqual(job["progress"], 100)
        self.assertEqual(job["stage"], "done")
        self.assertEqual(job["result"]["mp4_url"], f"/api/outputs/project-ip-{job_id}.mp4")
        self.assertEqual(job["result"]["duration"], 12.5)
        self.assertIsNone(job["error"])
        self.assertFalse(job["retriable"])
        # 阶段日志按四阶段顺序落库，前端轮询可直接展示
        messages = [entry["message"] for entry in job["logs"]]
        self.assertTrue(any("配音" in item for item in messages), messages)
        self.assertTrue(any("封包" in item for item in messages), messages)
        # 渲染选项透传给 runner（bgm 开关）
        self.assertTrue(job["options"]["bgm"])

    async def test_render_error_marks_job_failed_with_log_tail(self) -> None:
        plan = await self._plan()

        def failing(*args: object, **kwargs: object):
            raise web_server.RenderError(
                "Remotion 渲染失败（返回码 1）；请检查 plan 校验报错",
                stage="渲染",
                log_tail="Error: Composition not found\n    at render",
            )

        with mock.patch.object(web_server, "run_project_render", side_effect=failing):
            resp = await self.client.post("/api/projects/render", json={"plan": plan})
            self.assertEqual(resp.status, 202)
            job_id = (await resp.json())["job"]["id"]
            job = await self._wait_job(job_id)

        self.assertEqual(job["status"], "failed", job)
        error = job["error"]
        self.assertEqual(error["stage"], "渲染")
        self.assertIn("Remotion 渲染失败", error["message"])
        self.assertIn("Composition not found", error["log_tail"])
        self.assertEqual(error["log_tail"], error["logTail"])
        self.assertTrue(error["retriable"])
        self.assertTrue(job["retriable"])
        self.assertEqual(job["errorCode"], "RENDER_ERROR")
        self.assertEqual(job["failedStage"], "渲染")
        self.assertIsNone(job["result"])
        # 失败日志回填到 logs（stage/log_tail 回归断言），前端轮询可直接展示
        error_logs = [entry for entry in job["logs"] if entry["stage"] == "error"]
        self.assertTrue(error_logs, job["logs"])
        self.assertIn("Remotion 渲染失败", error_logs[-1]["message"])

    async def test_voice_clone_error_maps_to_failed_job(self) -> None:
        plan = await self._plan()

        def failing(*args: object, **kwargs: object):
            raise web_server.VoiceCloneError(
                web_server.MISSING_API_KEY, "缺少 FISH_AUDIO_API_KEY"
            )

        with mock.patch.object(web_server, "run_project_render", side_effect=failing):
            resp = await self.client.post("/api/projects/render", json={"plan": plan})
            job_id = (await resp.json())["job"]["id"]
            job = await self._wait_job(job_id)

        self.assertEqual(job["status"], "failed", job)
        error = job["error"]
        self.assertEqual(error["stage"], "配音")
        self.assertEqual(error["code"], web_server.MISSING_API_KEY)
        self.assertIn("API Key", error["message"])
        self.assertTrue(error["retriable"])

    async def test_unexpected_render_exception_maps_to_failed_job(self) -> None:
        plan = await self._plan()

        with mock.patch.object(
            web_server, "run_project_render", side_effect=RuntimeError("ffmpeg exploded")
        ):
            resp = await self.client.post("/api/projects/render", json={"plan": plan})
            job_id = (await resp.json())["job"]["id"]
            job = await self._wait_job(job_id)

        self.assertEqual(job["status"], "failed", job)
        self.assertEqual(job["error"]["code"], "INTERNAL")
        self.assertIn("ffmpeg exploded", job["error"]["message"])
        self.assertTrue(job["error"]["retriable"])

    async def test_render_jobs_are_serialized_by_render_lock(self) -> None:
        plan = await self._plan()
        events: list[tuple[str, float]] = []
        state_lock = threading.Lock()
        active = {"count": 0, "peak": 0}

        def serialized_runner(job_id, plan_arg, workdir=None, progress_cb=None, **kwargs):
            with state_lock:
                active["count"] += 1
                active["peak"] = max(active["peak"], active["count"])
            events.append(("start", time.monotonic()))
            time.sleep(0.12)
            events.append(("end", time.monotonic()))
            with state_lock:
                active["count"] -= 1
            return _fake_success_render(job_id, plan_arg, workdir, progress_cb)

        with mock.patch.object(web_server, "run_project_render", serialized_runner):
            first = await self.client.post("/api/projects/render", json={"plan": plan})
            second = await self.client.post("/api/projects/render", json={"plan": plan})
            self.assertEqual(first.status, 202)
            self.assertEqual(second.status, 202)
            job_ids = [
                (await first.json())["job"]["id"],
                (await second.json())["job"]["id"],
            ]
            jobs = [await self._wait_job(job_id) for job_id in job_ids]

        self.assertEqual(len(set(job_ids)), 2)
        self.assertEqual(active["peak"], 1, "两个项目渲染任务必须被 _RENDER_LOCK 串行化")
        for job in jobs:
            self.assertEqual(job["status"], "completed", job)
        starts = sorted(value for kind, value in events if kind == "start")
        ends = sorted(value for kind, value in events if kind == "end")
        self.assertEqual(len(starts), 2)
        self.assertEqual(len(ends), 2)
        # 串行执行：第二个任务必须在第一个结束后才启动
        self.assertLessEqual(ends[0], starts[1] + 0.01)


class ProjectHelperUnitTest(unittest.TestCase):
    """项目接口纯函数单测（不经 HTTP）。"""

    def test_validate_asset_payload_matrix(self) -> None:
        validate = web_server._validate_project_asset
        self.assertIsNone(validate("shot.png", _asset_png()))
        self.assertIsNone(validate("shot.jpg", JPG_MAGIC + b"\x00" * 32))
        self.assertIsNone(validate("shot.webp", WEBP_MAGIC + b"\x00" * 32))
        self.assertIsNone(validate("demo.mp4", MP4_MAGIC + b"\x00" * 32))
        self.assertIsNone(validate("clip.mov", MOV_MAGIC + b"\x00" * 32))
        # 扩展名与内容必须一致，绝不做静默兜底
        self.assertIn("不一致", validate("shot.png", JPG_MAGIC + b"\x00" * 32) or "")
        self.assertIn("不一致", validate("shot.png", MP4_MAGIC + b"\x00" * 32) or "")
        self.assertIn("伪装", validate("shot.png", b"MZ\x90\x00") or "")
        self.assertIn("为空", validate("shot.png", b"") or "")
        self.assertIn("仅支持", validate("notes.txt", _asset_png()) or "")
        self.assertTrue(validate("", _asset_png()))
        self.assertIn(
            "20MB",
            validate("huge.png", PNG_MAGIC + b"\x00" * web_server.PROJECT_ASSET_MAX_BYTES) or "",
        )

    def test_safe_upload_name_matrix(self) -> None:
        safe = web_server._safe_upload_name
        self.assertEqual(safe("shot.png"), "shot.png")
        self.assertEqual(safe("dir/sub/shot.png"), "shot.png")
        self.assertIsNone(safe("../../evil.png"))
        self.assertIsNone(safe(".hidden.png"))
        self.assertIsNone(safe(".env"))
        self.assertIsNone(safe("id_rsa"))
        self.assertIsNone(safe("key.pem"))
        self.assertIsNone(safe(""))
        self.assertIsNone(safe("bad\x00.png"))

    def test_bind_ui_asset_only_touches_ui_showcase(self) -> None:
        plan = {
            "scenes": [
                {"id": "s1", "kind": "hook", "payload": {}},
                {"id": "s4", "kind": "ui_showcase", "payload": {"asset": None}},
            ]
        }
        bound = web_server._bind_ui_asset(plan, ["/api/projects/assets/p-1/shot.png"])
        self.assertIsNone(bound["scenes"][0]["payload"].get("asset"))
        self.assertEqual(
            bound["scenes"][1]["payload"]["asset"], "/api/projects/assets/p-1/shot.png"
        )
        # 本批 asset_urls 内的既有素材保留
        same = web_server._bind_ui_asset(bound, ["/api/projects/assets/p-1/shot.png"])
        self.assertEqual(
            same["scenes"][1]["payload"]["asset"], "/api/projects/assets/p-1/shot.png"
        )
        # 非本批上传的既有素材（旧会话残留）必须被本批第一张替换，绝不保留脏数据
        again = web_server._bind_ui_asset(bound, ["/api/projects/assets/p-2/other.png"])
        self.assertEqual(
            again["scenes"][1]["payload"]["asset"], "/api/projects/assets/p-2/other.png"
        )
        # 外部 URL 注入的脏 asset 同样被替换
        dirty = {
            "scenes": [
                {
                    "id": "s4",
                    "kind": "ui_showcase",
                    "payload": {"asset": "https://evil.example/x.png"},
                }
            ]
        }
        cleaned = web_server._bind_ui_asset(dirty, ["/api/projects/assets/p-3/fixed.png"])
        self.assertEqual(
            cleaned["scenes"][0]["payload"]["asset"],
            "/api/projects/assets/p-3/fixed.png",
        )
        # 无素材时保持 None，由渲染层走占位分支
        untouched = web_server._bind_ui_asset(
            {"scenes": [{"id": "s4", "kind": "ui_showcase", "payload": {"asset": None}}]}, []
        )
        self.assertIsNone(untouched["scenes"][0]["payload"]["asset"])

    def test_progress_callback_maps_stage_to_percent(self) -> None:
        job = {"id": "proj-test", "status": "running", "logs": []}
        with web_server._JOBS_LOCK:
            web_server._JOBS[job["id"]] = job
        try:
            web_server._project_progress_cb(job["id"], "配音", 0.1)
            self.assertEqual(job["stage"], "配音")
            self.assertEqual(job["progress"], 10)
            web_server._project_progress_cb(job["id"], "封包", 0.95)
            self.assertEqual(job["progress"], 95)
            web_server._project_progress_cb(job["id"], "done", 1.0)
            self.assertEqual(job["progress"], 100)
            # done 只是进度到 100 的阶段回调：终态由 _run_project_job_sync 回写，
            # 这里绝不把 status 置回 running
            self.assertEqual(job["status"], "running")
            # 进度只增不减：乱序 / 重发的阶段回调不会把进度拉回低刻度
            web_server._project_progress_cb(job["id"], "配音", 0.1)
            self.assertEqual(job["progress"], 100)
            # 未知阶段/脏进度不抛错
            web_server._project_progress_cb(job["id"], "weird", "not-a-number")
            self.assertTrue(job["logs"])
        finally:
            with web_server._JOBS_LOCK:
                web_server._JOBS.pop(job["id"], None)

    def test_validate_render_workdir_defaults_and_rejects(self) -> None:
        # 缺省 / 空串显式返回默认 PROJECT_RENDER_WORKDIR，调用方无需对 None 兜底
        workdir, error = web_server._validate_render_workdir(None)
        self.assertIsNone(error)
        self.assertEqual(workdir, web_server.PROJECT_RENDER_WORKDIR.resolve())
        workdir, error = web_server._validate_render_workdir("   ")
        self.assertIsNone(error)
        self.assertEqual(workdir, web_server.PROJECT_RENDER_WORKDIR.resolve())
        # 越界目录走 _project_error 结构化错误码（与 handler 内其他校验一致）
        for raw in ("/etc", "../..", 123, ["/tmp"]):
            workdir, error = web_server._validate_render_workdir(raw)
            self.assertIsNone(workdir)
            self.assertIsNotNone(error)
            self.assertEqual(error.status, 422)
            payload = json.loads(error.text)
            self.assertEqual(payload["error"], "INVALID_WORKDIR")
            self.assertIn("渲染输出目录非法", payload["message"])

    def test_voice_error_hints_cover_all_codes(self) -> None:
        for code in (
            web_server.MISSING_API_KEY,
            web_server.AUTH_FAILED,
            web_server.AUDIO_TOO_SHORT,
            web_server.LOW_SNR,
            web_server.FALLBACK_REQUIRED,
            web_server.PROVIDER_ERROR,
        ):
            self.assertIn(code, web_server.VOICE_ERROR_HINTS)



class RendersListTestCase(ServerHarness):
    """``GET /api/renders`` 只读回读接口回归（T14b）。

    覆盖点
    ------
    * 无渲染产物（目录为空 / 目录不存在）→ 200 且 ``items == []``，绝不是 500；
    * 目录异常（路径是普通文件 / 不可读）→ 500 ``RENDERS_UNAVAILABLE`` 语义化错误；
    * 正常产物：只回 ``*.mp4`` 的文件名 + 大小 + 回放 URL，隐藏文件与非成片一律跳过；
    * 响应中绝不出现 .env / 密钥明文（即使 out 目录里被人塞进 ``.env``）。
    """

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self.out_dir = Path(self._tmpdir.name) / "out"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self._orig_out_dir = web_server.OUT_DIR
        web_server.OUT_DIR = self.out_dir

    async def asyncTearDown(self) -> None:
        web_server.OUT_DIR = self._orig_out_dir
        await super().asyncTearDown()

    async def test_renders_empty_dir_returns_empty_array_not_500(self) -> None:
        resp = await self.client.get("/api/renders")
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        self.assertEqual(body, {"items": []})

    async def test_renders_missing_dir_returns_empty_array_not_500(self) -> None:
        # 目录尚不存在（一次渲染都没跑过）同样属于「空列表」，绝不 500
        web_server.OUT_DIR = Path(self._tmpdir.name) / "out-does-not-exist"
        resp = await self.client.get("/api/renders")
        self.assertEqual(resp.status, 200)
        self.assertEqual(await resp.json(), {"items": []})

    async def test_renders_broken_dir_returns_500_semantic_error(self) -> None:
        # 路径存在但不是目录：必须 500 + 可读错误码 / 中文提示，不得静默返回空数组
        bad = Path(self._tmpdir.name) / "not-a-dir"
        bad.write_text("i am a file", encoding="utf-8")
        web_server.OUT_DIR = bad
        resp = await self.client.get("/api/renders")
        self.assertEqual(resp.status, 500)
        body = await resp.json()
        self.assertEqual(body["error"], "RENDERS_UNAVAILABLE")
        self.assertIn("读取成片目录失败", body["message"])
        self.assertIn("remotion/out", body["message"])

    async def test_renders_lists_mp4_names_and_sizes_only(self) -> None:
        (self.out_dir / "demo.mp4").write_bytes(b"0" * 4096)
        (self.out_dir / "shot.png").write_bytes(b"0" * 128)
        (self.out_dir / ".env").write_text("OPENAI_API_KEY=sk-secret-value\n", encoding="utf-8")
        (self.out_dir / "notes.txt").write_text("hello", encoding="utf-8")

        resp = await self.client.get("/api/renders")
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        items = body["items"]
        self.assertEqual([i["filename"] for i in items], ["demo.mp4"])
        item = items[0]
        self.assertEqual(item["size"], 4096)
        self.assertEqual(item["sizeLabel"], "4 KB")
        self.assertEqual(item["url"], "/api/outputs/demo.mp4")
        self.assertIsInstance(item["mtime"], int)
        # 只读回读：绝不回传任何密钥 / .env 内容
        raw = json.dumps(body)
        self.assertNotIn("sk-secret-value", raw)
        self.assertNotIn("OPENAI_API_KEY", raw)
        self.assertNotIn(".env", raw)

    async def test_renders_helper_filters_and_raises(self) -> None:
        # 纯函数层：非常规目录抛 OSError（由 handler 映射 500）
        bad = Path(self._tmpdir.name) / "helper-not-a-dir"
        bad.write_text("x", encoding="utf-8")
        web_server.OUT_DIR = bad
        with self.assertRaises(OSError):
            web_server._scan_render_outputs()
        # 字节数格式化口径
        self.assertEqual(web_server._format_render_size(2048), "2 KB")
        self.assertEqual(web_server._format_render_size(3 * 1024 * 1024), "3.0 MB")


class VoiceKeysEndpointTest(ServerHarness):
    """``GET /api/voice-keys`` 配置状态只读回读回归（T16a）。

    覆盖点
    ------
    * 响应体是 ``{fish_audio: bool, minimax: bool, elevenlabs: bool}`` 的**扁平布尔映射**，
      键集合严格等于 ``VOICE_KEY_PROVIDERS`` 白名单（不多不少）；
    * 三个 Key 全未配置 → 全 False（200，绝不 500，也不抛异常）；
    * 空白 / 占位符（照抄 ``.env.example``）→ 视为未配置；
    * 响应文本里**绝不出现任何明文 Key**，也不出现环境变量名；
    * 只读 ``os.environ``：屏蔽 ``load_env`` 后结果只受进程环境变量影响。
    """

    ENV_KEYS = {
        "fish_audio": "FISH_AUDIO_API_KEY",
        "minimax": "MINIMAX_API_KEY",
        "elevenlabs": "ELEVENLABS_API_KEY",
    }

    def setUp(self) -> None:
        super().setUp()
        self._env_backup = {name: os.environ.get(name) for name in self.ENV_KEYS.values()}

    def tearDown(self) -> None:
        for name, value in self._env_backup.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        super().tearDown()

    def _clear_voice_keys(self) -> None:
        for name in self.ENV_KEYS.values():
            os.environ.pop(name, None)

    async def _get_voice_keys(self) -> tuple[int, str, dict]:
        # 屏蔽 .env 加载：断言只看进程环境里的哨兵值，不受仓库 .env 影响
        with mock.patch.object(web_server, "load_env", lambda *a, **kw: None):
            resp = await self.client.get("/api/voice-keys")
        raw = await resp.text()
        return resp.status, raw, json.loads(raw)

    async def test_voice_keys_returns_boolean_map_and_no_plaintext(self) -> None:
        sentinels = {
            "FISH_AUDIO_API_KEY": "sk-fish-plaintext-sentinel-11c9",
            "MINIMAX_API_KEY": "sk-minimax-plaintext-sentinel-6a04",
            "ELEVENLABS_API_KEY": "sk-elevenlabs-plaintext-sentinel-d372",
        }
        for env_name, sentinel in sentinels.items():
            os.environ[env_name] = sentinel

        status, raw, body = await self._get_voice_keys()
        self.assertEqual(status, 200)

        # 扁平布尔映射：键集合严格等于白名单，值全部是 bool 且为 True
        self.assertIsInstance(body, dict)
        self.assertEqual(set(body), set(self.ENV_KEYS))
        self.assertEqual(set(body), set(web_server.VOICE_KEY_PROVIDERS))
        for provider in self.ENV_KEYS:
            self.assertIsInstance(body[provider], bool, f"{provider} 必须是布尔值")
            self.assertTrue(body[provider], f"{provider} 已配置哨兵值应为 True")

        # 绝不回传明文 Key，也不回环境变量名（否则等于泄漏探测面）
        for env_name, sentinel in sentinels.items():
            self.assertNotIn(sentinel, raw, f"{env_name} 明文泄漏到 voice-keys 响应体")
        for env_name in sentinels:
            self.assertNotIn(env_name, raw, f"{env_name} 变量名不应出现在响应体")
        # 响应字段只允许是 provider 名本身（不存在 key/value/apiKey 之类的明细字段）
        for field in ("key", "value", "apiKey", "api_key", "secret", "configured"):
            self.assertNotIn(field, raw)

    async def test_voice_keys_all_unset_returns_all_false(self) -> None:
        self._clear_voice_keys()
        status, _raw, body = await self._get_voice_keys()
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {"fish_audio": False, "minimax": False, "elevenlabs": False},
        )

    async def test_voice_keys_blank_and_placeholder_values_are_unconfigured(self) -> None:
        self._clear_voice_keys()
        os.environ["FISH_AUDIO_API_KEY"] = "   "  # 纯空白
        os.environ["MINIMAX_API_KEY"] = "your_api_key"  # 照抄 .env.example 的占位符
        os.environ["ELEVENLABS_API_KEY"] = "CHANGEME"  # 占位符大小写不敏感

        status, _raw, body = await self._get_voice_keys()
        self.assertEqual(status, 200)
        for provider in self.ENV_KEYS:
            self.assertIs(body[provider], False, f"{provider} 占位/空白值不应算已配置")

    async def test_voice_keys_mixed_state_reflects_env_only(self) -> None:
        self._clear_voice_keys()
        os.environ["FISH_AUDIO_API_KEY"] = "sk-fish-mixed-state-4c71"
        status, _raw, body = await self._get_voice_keys()
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {"fish_audio": True, "minimax": False, "elevenlabs": False},
        )


class VoiceKeyStatusUnitTest(unittest.TestCase):
    """voice-keys 布尔判定逻辑单测（不经 HTTP，纯函数层）。"""

    ENV_KEYS = (
        "FISH_AUDIO_API_KEY",
        "MINIMAX_API_KEY",
        "ELEVENLABS_API_KEY",
    )

    def test_whitelist_constant_matches_contract(self) -> None:
        self.assertEqual(
            web_server.VOICE_KEY_PROVIDERS,
            {
                "fish_audio": "FISH_AUDIO_API_KEY",
                "minimax": "MINIMAX_API_KEY",
                "elevenlabs": "ELEVENLABS_API_KEY",
            },
        )

    def test_status_reflects_env_presence_only(self) -> None:
        env_backup = {name: os.environ.get(name) for name in self.ENV_KEYS}
        try:
            for name in self.ENV_KEYS:
                os.environ.pop(name, None)
            self.assertEqual(
                web_server._voice_key_status(),
                {"fish_audio": False, "minimax": False, "elevenlabs": False},
            )
            # 只回布尔值：不泄漏取值内容
            os.environ["MINIMAX_API_KEY"] = "sk-minimax-unit-9f2b"
            status = web_server._voice_key_status()
            self.assertIs(status["minimax"], True)
            self.assertIs(status["fish_audio"], False)
            self.assertIs(status["elevenlabs"], False)
            self.assertTrue(all(isinstance(v, bool) for v in status.values()))
            self.assertNotIn("sk-minimax-unit-9f2b", json.dumps(status))
            self.assertNotIn("MINIMAX_API_KEY", json.dumps(status))
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

    def test_blank_and_placeholder_detection(self) -> None:
        env_backup = {name: os.environ.get(name) for name in self.ENV_KEYS}
        try:
            os.environ["FISH_AUDIO_API_KEY"] = ""
            self.assertFalse(web_server._voice_key_configured("FISH_AUDIO_API_KEY"))
            os.environ["FISH_AUDIO_API_KEY"] = " \t\n "
            self.assertFalse(web_server._voice_key_configured("FISH_AUDIO_API_KEY"))
            os.environ["FISH_AUDIO_API_KEY"] = "placeholder"
            self.assertFalse(web_server._voice_key_configured("FISH_AUDIO_API_KEY"))
            os.environ["FISH_AUDIO_API_KEY"] = "sk-actually-configured-value"
            self.assertTrue(web_server._voice_key_configured("FISH_AUDIO_API_KEY"))
            # 变量根本不存在时返回 False（不 KeyError）
            os.environ.pop("ELEVENLABS_API_KEY", None)
            self.assertFalse(web_server._voice_key_configured("ELEVENLABS_API_KEY"))
        finally:
            for name, value in env_backup.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value

class VoiceKeysWriteEndpointTest(ServerHarness):
    """``PUT /api/voice-keys`` 白名单校验与安全写入回归（T16a-2）。

    覆盖点
    ------
    * 合法 provider + 合规 key → 200，``.env`` 对应键被写入、其余内容原样保留，
      ``os.environ`` 同步生效（随后的 ``GET /api/voice-keys`` 对应项变 True）；
    * provider 不在 ``VOICE_KEY_PROVIDERS`` 白名单 → 400 ``INVALID_PROVIDER``；
    * ``api_key`` strip 后为空 / 短于最小长度 / 非字符串 → 400 ``INVALID_API_KEY``；
    * 所有响应文本（成功与失败）都**不含 Key 明文**，也不含环境变量名 / ``.env`` 路径；
    * ``.env`` 路径做规范化校验：逃出项目根 / 文件名被换成别的 / 被目录占位 → 拒绝。
    """

    ENV_KEYS = {
        "fish_audio": "FISH_AUDIO_API_KEY",
        "minimax": "MINIMAX_API_KEY",
        "elevenlabs": "ELEVENLABS_API_KEY",
    }

    async def asyncSetUp(self) -> None:
        await super().asyncSetUp()
        self._env_backup = {name: os.environ.get(name) for name in self.ENV_KEYS.values()}
        for name in self.ENV_KEYS.values():
            os.environ.pop(name, None)
        # .env 指向临时目录里的一份「仓库根」内文件：不碰真实仓库 .env
        self.env_root = Path(self._tmpdir.name) / "repo_root"
        self.env_root.mkdir(parents=True, exist_ok=True)
        self.env_file = self.env_root / ".env"
        self.env_file.write_text(
            "# 注释行必须原样保留\n"
            "DEEPSEEK_API_KEY=sk-deepseek-existing-value\n"
            "\n"
            "FISH_AUDIO_API_KEY=your_api_key\n"
            "MINIMAX_API_KEY=\n",
            encoding="utf-8",
        )
        self._orig_root = web_server.ROOT
        self._orig_env_path = web_server.VOICE_ENV_PATH
        web_server.ROOT = self.env_root
        web_server.VOICE_ENV_PATH = self.env_file

    async def asyncTearDown(self) -> None:
        web_server.ROOT = self._orig_root
        web_server.VOICE_ENV_PATH = self._orig_env_path
        for name, value in self._env_backup.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        await super().asyncTearDown()

    async def _put(self, payload: object) -> tuple[int, str]:
        resp = await self.client.put("/api/voice-keys", json=payload)
        raw = await resp.text()
        return resp.status, raw

    async def _get_status(self) -> dict:
        with mock.patch.object(web_server, "load_env", lambda *a, **kw: None):
            resp = await self.client.get("/api/voice-keys")
        body = await resp.json()
        self.assertEqual(resp.status, 200, f"GET /api/voice-keys 异常：{body}")
        return body

    # ------------------------------------------------------------------ #
    # 写入成功路径
    # ------------------------------------------------------------------ #
    async def test_put_valid_provider_writes_env_and_get_turns_true(self) -> None:
        sentinel = "sk-fish-put-endpoint-sentinel-8b31"
        status, raw = await self._put({"provider": "fish_audio", "api_key": sentinel})
        self.assertEqual(status, 200, raw)

        # 响应绝不含明文 Key / 环境变量名 / 文件名
        self.assertNotIn(sentinel, raw, "成功响应泄漏了 Key 明文")
        self.assertNotIn("FISH_AUDIO_API_KEY", raw, "响应不应回传环境变量名")
        self.assertNotIn(".env", raw, "响应不应回传 .env 路径")
        body = json.loads(raw)
        self.assertEqual(body.get("provider"), "fish_audio")
        self.assertIs(body.get("configured"), True)
        self.assertEqual(set(body), {"provider", "configured"})

        # .env 对应行被替换，其余内容一字不改
        content = self.env_file.read_text(encoding="utf-8")
        self.assertIn(f"FISH_AUDIO_API_KEY={sentinel}", content)
        self.assertNotIn("your_api_key", content)
        self.assertIn("# 注释行必须原样保留", content)
        self.assertIn("DEEPSEEK_API_KEY=sk-deepseek-existing-value", content)
        self.assertIn("MINIMAX_API_KEY=\n", content)
        self.assertNotIn("FISH_AUDIO_API_KEY=your_api_key", content)
        # 注释 + 已有键的行数不被破坏（只替换，不新增行）
        self.assertEqual(len(content.splitlines()), 5)

        # os.environ 同步 → GET 回读对应项变 true
        self.assertEqual(os.environ.get("FISH_AUDIO_API_KEY"), sentinel)
        self.assertEqual(
            await self._get_status(),
            {"fish_audio": True, "minimax": False, "elevenlabs": False},
        )

    async def test_put_appends_missing_key_without_touching_others(self) -> None:
        sentinel = "sk-elevenlabs-append-sentinel-5d92"
        # .env 里原本没有 ELEVENLABS_API_KEY 行 → 应追加一行
        self.assertNotIn("ELEVENLABS_API_KEY", self.env_file.read_text(encoding="utf-8"))

        status, raw = await self._put({"provider": "elevenlabs", "api_key": sentinel})
        self.assertEqual(status, 200, raw)
        self.assertNotIn(sentinel, raw)

        lines = self.env_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[-1], f"ELEVENLABS_API_KEY={sentinel}")
        self.assertEqual(lines[0], "# 注释行必须原样保留")
        self.assertEqual(lines[1], "DEEPSEEK_API_KEY=sk-deepseek-existing-value")
        self.assertEqual(len(lines), 6)

        self.assertEqual(os.environ.get("ELEVENLABS_API_KEY"), sentinel)
        status_map = await self._get_status()
        self.assertIs(status_map["elevenlabs"], True)
        self.assertIs(status_map["fish_audio"], False)

    async def test_put_overwrites_previous_key_value(self) -> None:
        first = "sk-minimax-first-value-1a77"
        second = "sk-minimax-second-value-2f0c"
        self.assertEqual((await self._put({"provider": "minimax", "api_key": first}))[0], 200)
        self.assertEqual((await self._put({"provider": "minimax", "api_key": second}))[0], 200)

        content = self.env_file.read_text(encoding="utf-8")
        self.assertIn(f"MINIMAX_API_KEY={second}", content)
        self.assertNotIn(first, content, "旧值应被替换掉，而不是同时留两行")
        # 只保留一行 MINIMAX_API_KEY（重复写入不产生重复行）
        self.assertEqual(
            sum(1 for line in content.splitlines() if line.startswith("MINIMAX_API_KEY=")), 1
        )
        self.assertEqual(os.environ.get("MINIMAX_API_KEY"), second)

    async def test_put_strips_surrounding_whitespace(self) -> None:
        sentinel = "sk-fish-strip-sentinel-77bd"
        status, _raw = await self._put(
            {"provider": "fish_audio", "api_key": f"  {sentinel}  "}
        )
        self.assertEqual(status, 200)
        self.assertIn(f"FISH_AUDIO_API_KEY={sentinel}\n", self.env_file.read_text(encoding="utf-8"))
        self.assertEqual(os.environ.get("FISH_AUDIO_API_KEY"), sentinel)

    # ------------------------------------------------------------------ #
    # provider 白名单
    # ------------------------------------------------------------------ #
    async def test_put_rejects_non_whitelisted_provider(self) -> None:
        sentinel = "sk-should-not-be-written-cc41"
        for bad_provider in (
            "openai",
            "deepseek",
            "FISH_AUDIO",
            "",
            "   ",
            "fish_audio/../../etc",
            None,
            123,
            ["fish_audio"],
        ):
            status, raw = await self._put({"provider": bad_provider, "api_key": sentinel})
            self.assertEqual(status, 400, f"非法 provider 应 400：{bad_provider!r} → {raw}")
            body = json.loads(raw)
            self.assertEqual(body.get("error"), "INVALID_PROVIDER", raw)
            self.assertTrue(body.get("message"))
            self.assertNotIn(sentinel, raw, "失败响应泄漏了 Key 明文")

        # 被拒绝的请求不得写入 .env，也不得污染 os.environ
        self.assertEqual(
            self.env_file.read_text(encoding="utf-8"),
            "# 注释行必须原样保留\n"
            "DEEPSEEK_API_KEY=sk-deepseek-existing-value\n"
            "\n"
            "FISH_AUDIO_API_KEY=your_api_key\n"
            "MINIMAX_API_KEY=\n",
        )
        for name in self.ENV_KEYS.values():
            self.assertIsNone(os.environ.get(name))

    # ------------------------------------------------------------------ #
    # api_key 校验
    # ------------------------------------------------------------------ #
    async def test_put_rejects_empty_and_too_short_key(self) -> None:
        cases = (
            "sk-e",  # 4 字符：过短
            "short",  # 5 字符：过短
            "  short  ",  # strip 后仍过短
        )
        for bad_key in cases:
            status, raw = await self._put({"provider": "fish_audio", "api_key": bad_key})
            self.assertEqual(status, 400, f"过短 key 应 400：{bad_key!r} → {raw}")
            body = json.loads(raw)
            self.assertEqual(body.get("error"), "INVALID_API_KEY", raw)
            self.assertNotIn("short", raw.replace("api_key", ""), raw)

        # strip 后为空 / 缺失 / 类型错误
        for bad_payload in (
            {"provider": "fish_audio", "api_key": ""},
            {"provider": "fish_audio", "api_key": "   \t\n "},
            {"provider": "fish_audio"},
            {"provider": "fish_audio", "api_key": None},
            {"provider": "fish_audio", "api_key": 12345678},
        ):
            status, raw = await self._put(bad_payload)
            self.assertEqual(status, 400, f"空/非法 key 应 400：{bad_payload!r} → {raw}")
            self.assertEqual(json.loads(raw).get("error"), "INVALID_API_KEY", raw)

        # 未写入任何内容
        self.assertIn("FISH_AUDIO_API_KEY=your_api_key", self.env_file.read_text(encoding="utf-8"))
        self.assertIsNone(os.environ.get("FISH_AUDIO_API_KEY"))

    async def test_put_rejects_key_exactly_at_min_boundary_accepts_min(self) -> None:
        min_len = web_server.VOICE_KEY_MIN_LENGTH
        self.assertEqual(min_len, 8)
        too_short = "k" * (min_len - 1)
        status, _raw = await self._put({"provider": "minimax", "api_key": too_short})
        self.assertEqual(status, 400)

        exactly = "k" * min_len
        status, raw = await self._put({"provider": "minimax", "api_key": exactly})
        self.assertEqual(status, 200, raw)
        self.assertIs(json.loads(raw).get("configured"), True)

    async def test_put_rejects_key_with_newline_injection(self) -> None:
        injected = "sk-fish-ok-value-1\nevil=1"
        status, raw = await self._put({"provider": "fish_audio", "api_key": injected})
        self.assertEqual(status, 400, raw)
        self.assertEqual(json.loads(raw).get("error"), "INVALID_API_KEY")
        content = self.env_file.read_text(encoding="utf-8")
        self.assertNotIn("evil=1", content, ".env 不应被注入新变量")
        self.assertIsNone(os.environ.get("FISH_AUDIO_API_KEY"))

    async def test_put_rejects_non_json_body(self) -> None:
        resp = await self.client.put(
            "/api/voice-keys", data="not-json", headers={"Content-Type": "application/json"}
        )
        raw = await resp.text()
        self.assertEqual(resp.status, 400, raw)
        self.assertEqual(json.loads(raw).get("error"), "INVALID_JSON")

    # ------------------------------------------------------------------ #
    # .env 路径规范化 / 目录穿越
    # ------------------------------------------------------------------ #
    def test_resolve_env_path_blocks_traversal(self) -> None:
        with self.assertRaises(OSError):
            web_server._resolve_voice_env_path("../outside.env")
        with self.assertRaises(OSError):
            web_server._resolve_voice_env_path(self.env_root / "sub" / ".env")
        with self.assertRaises(OSError):
            web_server._resolve_voice_env_path(self.env_root / "other.env")
        # 合法路径返回规范化绝对路径
        self.assertEqual(
            web_server._resolve_voice_env_path(self.env_file), self.env_file.resolve()
        )
        # 默认参数走 ROOT/.env
        self.assertEqual(
            web_server._resolve_voice_env_path(), (self.env_root / ".env").resolve()
        )

    def test_resolve_env_path_rejects_directory_occupying_dot_env(self) -> None:
        bad_dir = self.env_root / ".env"
        original = self.env_file
        original.rename(self.env_root / ".env.keep")
        bad_dir.mkdir()
        try:
            with self.assertRaises(OSError):
                web_server._resolve_voice_env_path()
        finally:
            bad_dir.rmdir()
            (self.env_root / ".env.keep").rename(original)

    async def test_put_returns_semantic_error_when_env_path_invalid(self) -> None:
        web_server.VOICE_ENV_PATH = self.env_root / "sub" / ".env"
        status, raw = await self._put(
            {"provider": "fish_audio", "api_key": "sk-fish-invalid-path-9c30"}
        )
        self.assertEqual(status, 500, raw)
        body = json.loads(raw)
        self.assertEqual(body.get("error"), "ENV_PATH_INVALID")
        self.assertNotIn("sk-fish-invalid-path-9c30", raw)
        self.assertIsNone(os.environ.get("FISH_AUDIO_API_KEY"))


class FatalErrorFallbackStructureTest(unittest.TestCase):
    """``web/static/app.js`` 初始化兜底结构回归（T15a）。

    本类只读 ``app.js`` 源码做静态结构断言（不执行 JS、不依赖浏览器）：
    * localStorage 的 Studio 模式读取必须走白名单校验，非法脏值一律回退
      ``vibemotion``，且 ``piState.mode`` 不再直接吞原始 localStorage 值；
    * 全局 ``error`` / ``unhandledrejection`` 监听必须已注册，且注册调用早于
      ``boot()``，否则初始化阶段崩掉时用户只会看到静默空白；
    * 兜底渲染函数 ``renderFatalError`` 存在且会惰性创建 ``#fatalErrorBar``
      （index.html / styles.css 零改动，节点由 DOM API 现场造）。
    """

    APP_JS = WEB_DIR / "static" / "app.js"

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = cls.APP_JS.read_text(encoding="utf-8")

    def test_app_js_exists_and_is_nonempty(self) -> None:
        self.assertTrue(self.APP_JS.is_file(), f"缺少前端主脚本：{self.APP_JS}")
        self.assertGreater(len(self.source), 10_000, "app.js 内容异常偏短，疑似被截断")

    def test_studio_mode_read_goes_through_whitelist_helper(self) -> None:
        """piState.mode 不得再直接吞 localStorage 原始值，必须走 readStudioMode()。"""
        # 旧写法（无白名单）：直接 getItem(...) || 'vibemotion' —— 非法脏值会原样进入状态
        self.assertNotIn(
            "localStorage.getItem(PI_MODE_STORAGE_KEY) || 'vibemotion'",
            self.source,
            "piState.mode 仍直读 localStorage 脏值，未做白名单校验",
        )
        self.assertIn("mode: readStudioMode(),", self.source)
        # 白名单数据源仍与 switchStudioMode 共用 PI_MODES（'vibemotion'/'project-ip'）
        self.assertIn("const PI_MODES = ['vibemotion', 'project-ip'];", self.source)
        self.assertIn("function readStudioMode()", self.source)

    def test_read_studio_mode_whitelist_and_fallback_are_guarded(self) -> None:
        """白名单校验 + try 包裹 + 非法值回退 vibemotion 三件套必须齐备。"""
        body = self.source.split("function readStudioMode()", 1)[1].split("\n}", 1)[0]
        self.assertIn("PI_MODES.includes(mode)", body, "readStudioMode 缺少 PI_MODES 白名单校验")
        self.assertIn("'vibemotion'", body, "readStudioMode 缺少 vibemotion 兜底回退")
        self.assertIn("try {", body, "readStudioMode 未包裹 try：隐私模式下 localStorage 抛错会拖崩初始化")
        self.assertIn("catch (err)", body)
        self.assertIn("PI_MODE_STORAGE_KEY", body)

    def test_global_error_and_rejection_listeners_registered(self) -> None:
        for event_name in ("'error'", "'unhandledrejection'"):
            self.assertIn(
                f"window.addEventListener({event_name}",
                self.source,
                f"缺少 window 级 {event_name} 监听注册",
            )
        self.assertIn("function piInstallFatalErrorFallback()", self.source)

    def test_listener_install_runs_before_boot(self) -> None:
        """兜底注册必须在 boot() 之前执行，否则初始化异常无人接管。"""
        install_at = self.source.find("piInstallFatalErrorFallback();")
        boot_at = self.source.find("\nboot();")
        self.assertGreater(install_at, -1, "piInstallFatalErrorFallback() 未被调用")
        self.assertGreater(boot_at, -1, "未找到 boot() 调用")
        self.assertLess(install_at, boot_at, "全局兜底监听注册晚于 boot()，初始化异常会被漏掉")

    def test_render_fatal_error_lazily_creates_fatal_error_bar(self) -> None:
        self.assertIn("function renderFatalError(msg, detail)", self.source)
        self.assertIn("function ensureFatalErrorBar()", self.source)
        self.assertIn("'fatalErrorBar'", self.source, "#fatalErrorBar 节点 id 缺失")
        # 只查不建：先 getElementById，再 createElement —— 证明是“惰性创建”而非依赖 HTML 预置
        ensure_body = self.source.split("function ensureFatalErrorBar()", 1)[1].split("\n}", 1)[0]
        self.assertIn("getElementById(PI_FATAL_ERROR_BAR_ID)", ensure_body)
        self.assertIn("createElement('div')", ensure_body)
        self.assertIn("bar.id = PI_FATAL_ERROR_BAR_ID", ensure_body)
        self.assertLess(
            ensure_body.find("getElementById(PI_FATAL_ERROR_BAR_ID)"),
            ensure_body.find("createElement('div')"),
            "ensureFatalErrorBar 应先探测既有节点再创建（保证惰性且幂等）",
        )

    def test_fatal_error_bar_renders_readable_message(self) -> None:
        """兜底提示必须是人可读中文文案，且不静默吞掉（不是空白渲染）。"""
        render_body = self.source.split("function renderFatalError(msg, detail)", 1)[1].split("\n}", 1)[0]
        self.assertIn("页面脚本异常", render_body, "renderFatalError 未输出可读中文错误文案")
        self.assertIn("textContent", render_body, "renderFatalError 必须用 textContent 渲染（防 XSS）")
        self.assertIn("ensureFatalErrorBar()", render_body)
        # 兜底自身不得抛错，否则会再次触发全局 error 形成循环
        self.assertIn("try {", render_body)
        self.assertIn("catch (err)", render_body)

    def test_fatal_error_bar_does_not_break_vibemotion_views(self) -> None:
        """兜底只追加提示条：不得隐藏/移除既有视图，也不得重定向跳转。"""
        render_region = self.source.split("function renderFatalError(msg, detail)", 1)[1]
        render_region = render_region.split("piInstallFatalErrorFallback();", 1)[0]
        for forbidden in ("location.href", "location.replace", "location.reload", ".remove()\n"):
            self.assertNotIn(
                forbidden,
                render_region,
                f"兜底逻辑不得包含 {forbidden!r}：会打断 VibeMotion 工作流",
            )
        self.assertNotIn("view-project-ip", render_region, "兜底逻辑不应触碰 Project IP 视图显隐")

    def test_index_html_and_styles_carry_no_fatal_bar_prebuilt_node(self) -> None:
        """#fatalErrorBar 由 JS 惰性创建：HTML/CSS 不允许预置该节点（零改动边界）。"""
        index_html = (WEB_DIR / "static" / "index.html").read_text(encoding="utf-8")
        styles_css = (WEB_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn("fatalErrorBar", index_html, "index.html 不应预置 #fatalErrorBar（T15a 边界：零改动 HTML）")
        self.assertNotIn("fatalErrorBar", styles_css, "styles.css 不应新增 #fatalErrorBar 规则（T15a 边界：零改动 CSS）")

    def test_existing_t13_features_untouched(self) -> None:
        """T13 系列已交付入口必须仍在（防止兜底改造误删既有逻辑）。"""
        for marker in (
            "function switchStudioMode(mode)",
            "function normalizeStudioMode(mode)",
            "function bindStudioModeSwitch()",
            "function piValidateAssetFile(",
            "function piEdgeTtsApplySubmitGuard()",
        ):
            self.assertIn(marker, self.source, f"T13 既有入口被破坏：{marker}")



class ProjectIpDomGuardTest(unittest.TestCase):
    """``web/static/app.js`` Project IP 三步渲染的 DOM 存在性防御回归（T15b）。

    背景：切到 Project IP 模式时若 index.html 的某个 ``#pi-*`` 节点缺失，三步渲染
    链路里任一 ``getElementById(...)`` 直接取属性就会 throw，异常冒泡打断
    init/boot → 整个页面空白。

    两条互补的断言路径：
    1. **源码结构断言**（不依赖浏览器）：模式切换入口与三步渲染入口必须做存在性
       校验、惰性创建与 toast 降级，且不允许再出现「裸 getElementById 直接取属性」；
    2. **无头 DOM 实测**（若环境有 node）：在只有 body/#appShell 的空 DOM 里跑
       ``piRenderWorkflowShell()``，断言不抛错且三类关键容器都渲染出骨架/空态文案。
    """

    APP_JS = WEB_DIR / "static" / "app.js"
    # T15b 无头 DOM 校验脚本：内嵌在本测试文件里（本任务允许修改的文件只有
    # web/static/app.js 与 web/test_server.py，不新增仓库文件）；测试运行时把这段
    # JS 落到临时目录，再交给 node 执行，断言逻辑与浏览器无关。
    HEADLESS_JS_SOURCE = r"""'use strict';
    /**
     * T15b 无头 DOM 校验（不依赖浏览器）：
     *   用法: node <this-script>.js <app.js>
     * 从 app.js 源码里抽出 T15b 的 DOM 存在性防御原语 + 三步渲染外壳函数，
     * 在「只有 #appShell 的空 DOM」里跑 piRenderWorkflowShell()，最后把三步关键
     * 容器的存在性与骨架/空态文案以 JSON 打到 stdout 最后一行。
     */
    const fs = require('fs');
    const vm = require('vm');

    const appPath = process.argv[2];

    // ── 极简 DOM 模拟（只覆盖 T15b 三步外壳用到的 API）───────────────────────────
    class FakeNode {
      constructor(tag) {
        this.tagName = String(tag || 'div').toUpperCase();
        this.children = [];
        this.parentElement = null;
        this.attributes = {};
        this.dataset = {};
        this.style = {};
        this._text = '';
        this.hidden = false;
        this.id = '';
        this.className = '';
        const set = new Set();
        this.classList = {
          add: (c) => set.add(c),
          remove: (c) => set.delete(c),
          toggle: (c, on) => (on ? set.add(c) : set.delete(c)),
          contains: (c) => set.has(c),
        };
      }
      get childElementCount() {
        return this.children.length;
      }
      get textContent() {
        if (this.children.length === 0) return this._text;
        return this._text + this.children.map((c) => c.textContent).join('');
      }
      set textContent(v) {
        this._text = String(v == null ? '' : v);
        this.children = [];
      }
      appendChild(child) {
        child.parentElement = this;
        this.children.push(child);
        return child;
      }
      removeChild(child) {
        const i = this.children.indexOf(child);
        if (i >= 0) this.children.splice(i, 1);
        child.parentElement = null;
        return child;
      }
      setAttribute(k, v) {
        this.attributes[k] = String(v);
        if (k === 'id') this.id = String(v);
        if (k === 'class') this.className = String(v);
      }
      getAttribute(k) {
        return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null;
      }
      querySelector(sel) {
        const m = /^\[data-[\w-]+="([^"]+)"\]$/.exec(String(sel || ''));
        if (!m) return null;
        const attr = String(sel).slice(1, String(sel).lastIndexOf('='));
        const key = attr.replace(/^data-/, '').replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        const search = (n) => {
          for (const c of n.children) {
            if (c.dataset[key] === m[1]) return c;
            const deeper = search(c);
            if (deeper) return deeper;
          }
          return null;
        };
        return search(this);
      }
      querySelectorAll() {
        return [];
      }
      addEventListener() {}
      removeEventListener() {}
      closest() {
        return null;
      }
    }

    function walk(node, out) {
      out.push(node);
      node.children.forEach((c) => walk(c, out));
      return out;
    }

    class FakeDocument {
      constructor() {
        this.body = new FakeNode('body');
        this.readyState = 'complete';
      }
      createElement(tag) {
        return new FakeNode(tag);
      }
      getElementById(id) {
        return walk(this.body, []).find((n) => n.id === id) || null;
      }
      querySelector(sel) {
        if (String(sel || '').startsWith('#')) return this.getElementById(String(sel).slice(1));
        return null;
      }
      querySelectorAll() {
        return [];
      }
      addEventListener() {}
    }

    const document = new FakeDocument();
    // 空 DOM：只给 #appShell，#pi-* 容器全部缺失 —— 正是 T15b 要防的「空白页」场景
    const appShell = document.createElement('div');
    appShell.id = 'appShell';
    document.body.appendChild(appShell);

    const sandbox = {
      document,
      console: { log: () => {}, warn: () => {}, error: () => {}, info: () => {} },
      setTimeout: () => 0,
      clearTimeout: () => {},
      requestAnimationFrame: () => 0,
      cancelAnimationFrame: () => {},
      fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve({}) }),
      localStorage: { getItem: () => null, setItem: () => {}, removeItem: () => {} },
    };
    sandbox.window = sandbox;
    sandbox.globalThis = sandbox;

    const src = fs.readFileSync(appPath, 'utf8');

    /** 按花括号配平，从 signature 起抽出一个完整顶层函数源码。 */
    function extractFunction(signature) {
      const start = src.indexOf(signature);
      if (start < 0) throw new Error('未找到函数：' + signature);
      let i = src.indexOf('(', start);
      let paren = 0;
      let quote = '';
      while (i < src.length) {
        const ch = src[i];
        if (quote) {
          if (ch === quote && src[i - 1] !== '\\') quote = '';
        } else if (ch === "'" || ch === '"' || ch === '`') {
          quote = ch;
        } else if (ch === '(') {
          paren += 1;
        } else if (ch === ')') {
          paren -= 1;
          if (paren === 0) break;
        }
        i += 1;
      }
      i += 1;
      let depth = 0;
      quote = '';
      while (i < src.length) {
        const ch = src[i];
        if (quote) {
          if (ch === quote && src[i - 1] !== '\\') quote = '';
        } else if (ch === "'" || ch === '"' || ch === '`') {
          quote = ch;
        } else if (ch === '{') {
          depth += 1;
        } else if (ch === '}') {
          depth -= 1;
          if (depth === 0) return src.slice(start, i + 1);
        }
        i += 1;
      }
      throw new Error('函数花括号未配平：' + signature);
    }

    /** 抽取 const NAME = ...; 顶层声明（对象/数组字面量按括号配平）。 */
    function extractConst(name) {
      const re = new RegExp('const ' + name + ' = ');
      const m = re.exec(src);
      if (!m) throw new Error('未找到常量：' + name);
      let i = m.index + m[0].length;
      const open = src[i];
      const close = open === '{' ? '}' : open === '[' ? ']' : null;
      if (!close) return src.slice(m.index, src.indexOf(';', i) + 1);
      let depth = 0;
      let quote = '';
      while (i < src.length) {
        const ch = src[i];
        if (quote) {
          if (ch === quote && src[i - 1] !== '\\') quote = '';
        } else if (ch === "'" || ch === '"' || ch === '`') {
          quote = ch;
        } else if (ch === open) {
          depth += 1;
        } else if (ch === close) {
          depth -= 1;
          if (depth === 0) return src.slice(m.index, i + 1);
        }
        i += 1;
      }
      throw new Error('常量未配平：' + name);
    }

    const pieces = [];
    [
      'PI_MODE_STORAGE_KEY',
      'PI_MODES',
      'PI_CONTAINER_SPEC',
      'PI_REQUIRED_CONTAINER_IDS',
      'PI_RENDER_STAGE_LABELS',
      'PI_RENDER_STAGE_STEPS',
    ].forEach((name) => {
      try {
        pieces.push(extractConst(name) + ';');
      } catch (err) {
        /* 常量缺失不致命：真被依赖时渲染阶段会抛错，payload.error 会抓到 */
      }
    });
    [
      'function piText(value)',
      "function showToast(msg, type = 'info', duration = 0)",
      'function normalizeStudioMode(mode)',
      'function piSafeNode(id)',
      'function piDomWarn(message)',
      'function piEnsureViewRoot()',
      'function piEnsureContainer(id, options = {})',
      'function piEnsureSkeleton(container, message)',
      'function piEnsureStepCapsules()',
      'function piEnsureScenesArea()',
      'function piEnsureRenderArea()',
      'function piRenderWorkflowShell()',
      'function piRenderEnsureStageChips()',
    ].forEach((sig) => {
      try {
        pieces.push(extractFunction(sig));
      } catch (err) {
        /* 同上：让运行时错误显性化 */
      }
    });

    let payload = { error: null };
    try {
      vm.createContext(sandbox);
      vm.runInContext(pieces.join('\n\n'), sandbox, { filename: appPath, timeout: 20000 });
      vm.runInContext('piRenderWorkflowShell();', sandbox, { filename: 't15b-runner', timeout: 20000 });
    } catch (err) {
      payload = { error: '三步渲染外壳在空 DOM 下抛错: ' + (err && err.stack ? err.stack : err) };
      process.stdout.write(JSON.stringify(payload) + '\n');
      process.exit(0);
    }

    const steps = document.getElementById('pi-steps');
    const scenes = document.getElementById('pi-scenes');
    const stages = document.getElementById('pi-progress-stages');
    const result = document.getElementById('pi-result');
    payload = {
      error: null,
      steps: {
        present: !!steps,
        childCount: steps ? steps.childElementCount : 0,
        text: steps ? steps.textContent : '',
      },
      scenes: {
        present: !!scenes,
        childCount: scenes ? scenes.childElementCount : 0,
        text: scenes ? scenes.textContent : '',
      },
      render: {
        stagesPresent: !!stages,
        stageChips: stages ? stages.childElementCount : 0,
        resultPresent: !!result,
        resultText: result ? result.textContent : '',
      },
    };
    process.stdout.write(JSON.stringify(payload) + '\n');
"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = cls.APP_JS.read_text(encoding="utf-8")

    # ------------------------------------------------------------------ #
    # 辅助
    # ------------------------------------------------------------------ #
    @classmethod
    def _function_body(cls, signature: str) -> str:
        """按花括号配平取出某个函数体的完整源码（含签名）。

        注意：函数体起点必须是「参数列表闭合后的第一个 {」——``options = {}`` 这类
        默认参数里的花括号会把配平起点带偏，抽出半个签名导致断言误报。
        """
        start = cls.source.find(signature)
        if start < 0:
            raise AssertionError(f"未找到函数：{signature}")
        # 1) 先跳过参数列表（按圆括号配平，注意跳过字符串字面量）
        i = cls.source.find("(", start)
        paren = 0
        quote = ""
        while i < len(cls.source):
            ch = cls.source[i]
            if quote:
                if ch == quote and cls.source[i - 1] != "\\":
                    quote = ""
            elif ch in ("'", '"', "`"):
                quote = ch
            elif ch == "(":
                paren += 1
            elif ch == ")":
                paren -= 1
                if paren == 0:
                    break
            i += 1
        # 2) 从参数列表之后开始配平函数体花括号
        i += 1
        depth = 0
        while i < len(cls.source):
            ch = cls.source[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return cls.source[start : i + 1]
            i += 1
        raise AssertionError(f"函数花括号未配平：{signature}")

    # ------------------------------------------------------------------ #
    # 1. 防御原语存在
    # ------------------------------------------------------------------ #
    def test_guard_primitives_exist(self) -> None:
        for marker in (
            "function piSafeNode(id)",
            "function piDomWarn(message)",
            "function piEnsureViewRoot()",
            "function piEnsureContainer(id, options = {})",
            "function piEnsureSkeleton(container, message)",
        ):
            self.assertIn(marker, self.source, f"缺少 T15b DOM 防御原语：{marker}")

    def test_safe_node_never_throws_and_probes_by_id(self) -> None:
        body = self._function_body("function piSafeNode(id)")
        self.assertIn("getElementById", body, "piSafeNode 必须先探测既有节点")
        self.assertIn("try {", body, "piSafeNode 必须 try 包裹：document 异常不得外泄")
        self.assertIn("return null", body, "piSafeNode 取不到节点应返回 null 而非抛错")

    def test_dom_warn_degrades_to_toast_then_console(self) -> None:
        body = self._function_body("function piDomWarn(message)")
        self.assertIn("showToast(", body, "piDomWarn 应优先给用户可见 toast")
        self.assertIn("catch (err)", body, "toast 容器缺失时 piDomWarn 必须兜住，不得抛错")
        self.assertIn("console.warn", body, "toast 失败应降级到控制台告警")

    def test_ensure_container_is_lazy_and_creates_missing_node(self) -> None:
        body = self._function_body("function piEnsureContainer(id, options = {})")
        self.assertIn("piSafeNode(id)", body, "piEnsureContainer 应先探测既有节点（幂等）")
        self.assertLess(
            body.find("piSafeNode(id)"),
            body.find("createElement("),
            "piEnsureContainer 必须先查后建（已有节点一律复用）",
        )
        self.assertIn("node.id = id", body, "惰性创建的容器必须带上原 id，后续挂载才找得到")
        self.assertIn("catch (err)", body, "创建失败应返回 null 而非抛错")

    def test_ensure_skeleton_writes_readable_empty_state(self) -> None:
        body = self._function_body("function piEnsureSkeleton(container, message)")
        self.assertIn("childElementCount", body, "已有内容时不应覆盖架构好的骨架/内容")
        self.assertIn("textContent", body, "空态文案必须用 textContent 写入（防 XSS）")
        self.assertIn("内容准备中", body, "缺省空态文案不得为空串（否则仍是空白）")

    # ------------------------------------------------------------------ #
    # 2. 模式切换入口防御
    # ------------------------------------------------------------------ #
    def test_switch_studio_mode_is_wrapped_in_try(self) -> None:
        body = self._function_body("function switchStudioMode(mode)")
        self.assertIn("try {", body, "模式切换入口必须 try 包裹，避免 throw 打断 init")
        self.assertIn("catch (err)", body)
        self.assertIn("piSwitchStudioModeInner(mode)", body, "模式切换应委托给内部实现体")
        self.assertIn("normalizeStudioMode(mode)", body, "异常时应回退到白名单归一化的安全模式")

    def test_switch_mode_lazily_creates_view_and_runs_three_step_shell(self) -> None:
        body = self._function_body("function piSwitchStudioModeInner(mode)")
        self.assertIn("piEnsureViewRoot()", body, "视图根缺失时须惰性创建，否则整页空白")
        self.assertIn("piRenderWorkflowShell()", body, "进入 Project IP 须跑三步渲染外壳")
        self.assertIn("piDomWarn(", body, "视图容器造不出来应 toast 明示而非静默")
        # 旧的裸取节点写法不得回潮
        self.assertNotIn(
            "const piView = document.getElementById('view-project-ip');",
            self.source,
            "view-project-ip 不得再裸取节点（缺失即 throw = 空白页）",
        )

    def test_bind_studio_mode_switch_cannot_break_init(self) -> None:
        body = self._function_body("function bindStudioModeSwitch()")
        self.assertEqual(body.count("try {"), 2, "bindStudioModeSwitch 的绑定与恢复都需 try 包裹")
        self.assertEqual(body.count("catch (err)"), 2)
        self.assertIn("piDomWarn(", body, "绑定/恢复失败要给出可读提示，不得静默空白")

    # ------------------------------------------------------------------ #
    # 3. 三步渲染外壳：胶囊 / 分镜区 / 渲染区
    # ------------------------------------------------------------------ #
    def test_three_step_shell_covers_capsules_scenes_render(self) -> None:
        body = self._function_body("function piRenderWorkflowShell()")
        for step in ("piEnsureStepCapsules()", "piEnsureScenesArea()", "piEnsureRenderArea()"):
            self.assertIn(step, body, f"三步渲染外壳缺少步骤：{step}")
        self.assertEqual(body.count("try {"), 3, "三步各自独立 try，单点缺失不得影响其余两步")
        self.assertEqual(body.count("catch (err)"), 3)

    def test_step_capsules_skeleton_when_container_missing(self) -> None:
        body = self._function_body("function piEnsureStepCapsules()")
        self.assertIn("piEnsureContainer('pi-steps')", body, "步骤胶囊容器须存在性校验 + 惰性创建")
        self.assertIn("piDomWarn(", body, "造不出容器要 toast 并 return（不 throw）")
        for label in ("导入项目", "审校分镜", "渲染成片"):
            self.assertIn(label, body, f"步骤胶囊兜底文案缺少：{label}")

    def test_scenes_area_gets_skeleton_empty_state(self) -> None:
        body = self._function_body("function piEnsureScenesArea()")
        self.assertIn("piEnsureContainer('pi-scenes')", body, "分镜区须存在性校验 + 惰性创建")
        self.assertIn("piEnsureSkeleton(", body, "分镜区为空时要写入骨架/空态文案")
        self.assertIn("pi-scenes-empty", body, "分镜空态节点缺失须惰性补齐")

    def test_render_area_gets_stage_chips_and_result_empty_state(self) -> None:
        body = self._function_body("function piEnsureRenderArea()")
        self.assertIn("piEnsureContainer('pi-progress-stages')", body, "渲染阶段胶囊须存在性校验")
        self.assertIn("piRenderEnsureStageChips()", body, "渲染区须补齐四阶段胶囊")
        self.assertIn("piEnsureContainer('pi-result')", body, "渲染结果区须存在性校验")
        self.assertIn("piEnsureSkeleton(", body, "渲染区空白要写入空态文案")

    def test_stage_chips_and_scene_cards_no_longer_throw_on_missing_nodes(self) -> None:
        chips = self._function_body("function piRenderEnsureStageChips()")
        self.assertIn("piEnsureContainer('pi-progress-stages')", chips, "阶段胶囊应惰性创建容器")
        self.assertNotIn("document.getElementById('pi-progress-stages')", chips)
        cards = self._function_body("function renderSceneCards(plan)")
        self.assertIn("piEnsureContainer('pi-scenes')", cards, "分镜列表应惰性创建容器")
        self.assertNotIn("document.getElementById('pi-scenes')", cards)

    def test_progress_helpers_use_safe_node_lookups(self) -> None:
        for signature in (
            "function piRenderUpdateProgress(info = {})",
            "function piRenderResetProgress()",
        ):
            body = self._function_body(signature)
            for node_id in ("pi-progress-fill", "pi-progress-stage", "pi-progress-pct"):
                self.assertNotIn(
                    f"document.getElementById('{node_id}')",
                    body,
                    f"{signature} 仍裸取 #{node_id}：节点缺失会 throw",
                )
            self.assertIn("piSafeNode(", body, f"{signature} 应改用 piSafeNode 安全取节点")

    # ------------------------------------------------------------------ #
    # 4. 边界：不改 index.html / styles.css，不破坏既有 T13 / T15a 行为
    # ------------------------------------------------------------------ #
    def test_index_html_and_styles_untouched_by_t15b(self) -> None:
        index_html = (WEB_DIR / "static" / "index.html").read_text(encoding="utf-8")
        styles_css = (WEB_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        for marker in ("pi-skeleton-empty", "pi-fallback"):
            self.assertNotIn(
                marker, index_html,
                f"index.html 不应新增 {marker}（T15b 边界：零改动 HTML）",
            )
            self.assertNotIn(
                marker, styles_css,
                f"styles.css 不应新增 {marker} 规则（T15b 边界：零改动 CSS）",
            )

    def test_existing_t13_and_t15a_behaviour_preserved(self) -> None:
        for marker in (
            "function normalizeStudioMode(mode)",
            "function readStudioMode()",
            "function piInstallFatalErrorFallback()",
            "function piEdgeTtsApplySubmitGuard()",
            "function piValidateAssetFile(",
            "function piRenderSubmit()",
            "function piGeneratePlan(",
        ):
            self.assertIn(marker, self.source, f"既有交付入口被破坏：{marker}")

    # ------------------------------------------------------------------ #
    # 5. 无头 DOM 实测：空 DOM 下三步外壳必须产出骨架/空态
    # ------------------------------------------------------------------ #
    def test_headless_dom_three_step_shell_renders_skeleton(self) -> None:
        import shutil
        import subprocess

        node = shutil.which("node")
        if not node:
            self.skipTest("环境无 node，跳过无头 DOM 实测（源码结构断言已覆盖）")
        self.assertTrue(
            self.HEADLESS_JS_SOURCE.strip(),
            "缺少无头 DOM 校验脚本源码（HEADLESS_JS_SOURCE 不得为空）",
        )
        # 脚本内嵌在测试里，落到临时目录执行（不新增仓库文件）
        with tempfile.TemporaryDirectory() as tmpdir:
            script = Path(tmpdir) / "t15b_headless.js"
            script.write_text(self.HEADLESS_JS_SOURCE, encoding="utf-8")
            proc = subprocess.run(
                [node, str(script), str(self.APP_JS)],
                capture_output=True,
                text=True,
                timeout=60,
                cwd=str(ROOT),
            )
        self.assertEqual(proc.returncode, 0, f"无头 DOM 脚本执行失败：{proc.stderr}")
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertIsNone(payload.get("error"), f"空 DOM 下三步渲染抛错：{payload.get('error')}")

        steps = payload["steps"]
        self.assertTrue(steps["present"], "步骤胶囊容器未创建（缺 #pi-steps 时应惰性创建）")
        self.assertEqual(steps["childCount"], 3, "步骤胶囊应兜底渲染三步占位")
        self.assertIn("导入项目", steps["text"])

        scenes = payload["scenes"]
        self.assertTrue(scenes["present"], "分镜区未创建（缺 #pi-scenes 时应惰性创建）")
        self.assertGreaterEqual(scenes["childCount"], 1, "分镜区空白：应渲染骨架或空态文案")
        self.assertIn("还没有分镜", scenes["text"])

        render = payload["render"]
        self.assertTrue(render["stagesPresent"], "渲染阶段胶囊容器未创建")
        self.assertEqual(render["stageChips"], 4, "渲染区应补齐四阶段胶囊")
        self.assertTrue(render["resultPresent"], "渲染结果区未创建")
        self.assertIn("尚未渲染", render["resultText"], "渲染区空白：应有明确空态文案")

class VoiceKeyPanelStructureTest(unittest.TestCase):
    """``web/static/app.js`` 云端声纹 Key 配置区结构回归（T16b-1）。

    本类只读 ``app.js`` 源码做静态结构断言（不执行 JS、不依赖浏览器）：
    * IP 声纹库弹窗内的「云端声纹 Key 配置」区块已追加，且走 ``apiFetch``
      调 ``GET /api/voice-keys``（复用 T14a 的 fetch 封装）；
    * 三个白名单 Provider 名（FishAudio / MiniMax / ElevenLabs → fish_audio /
      minimax / elevenlabs）齐备，且「已配置 / 未配置」状态文案齐备；
    * 状态绝不回显明文 Key：归一化只接受 ``=== true``，状态对象只存布尔值；
    * 弹窗打开时用 wrap 尾钩子自动刷新，T13d1a / T13d1b 已交付函数体一行未改；
    * DOM 惰性创建（先探测再 createElement），index.html / styles.css 零改动，
      沿用既有 pi-* / pill 样式类。
    """

    APP_JS = WEB_DIR / "static" / "app.js"
    SECTION_MARKER = "// ── 云端声纹 Key 配置状态展示（T16b-1）"

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = cls.APP_JS.read_text(encoding="utf-8")
        cls.marker_found = cls.SECTION_MARKER in cls.source
        # T16b-1 追加段落：从区块标题注释到文件末尾（本段是文件最后一段交付）。
        cls.region = cls.source.split(cls.SECTION_MARKER, 1)[1] if cls.marker_found else ""

    def _function_body(self, signature: str) -> str:
        """按花括号配平从源码里抽出 ``signature`` 开头的函数体（不做正则猜）。"""
        start = self.source.find(signature)
        self.assertGreater(start, -1, f"app.js 缺少函数：{signature}")
        # 从签名末尾往后找函数体的 "{"：签名参数里的默认值也可能含 "{"，
        # 所以先跳到签名本身的结尾（行尾的 ``) {``）再定位。
        sig_end = self.source.find("{", start + len(signature))
        self.assertGreater(sig_end, -1, f"函数签名后未找到函数体：{signature}")
        i = sig_end
        depth = 0
        while i < len(self.source):
            ch = self.source[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return self.source[start : i + 1]
            i += 1
        raise AssertionError(f"函数花括号未配平：{signature}")

    # ------------------------------------------------------------------ #
    # 1. 区块存在 + 请求点
    # ------------------------------------------------------------------ #
    def test_voice_key_section_appended(self) -> None:
        self.assertTrue(self.marker_found, "app.js 缺少 T16b-1 云端声纹 Key 配置区段落")
        self.assertIn("云端声纹 Key 配置", self.region, "区块标题文案缺失")
        self.assertIn("VOICE_KEY_PANEL_ID", self.region, "缺少 Key 配置区容器 id 常量")
        self.assertIn("ip-profile-voice-key-panel", self.region, "缺少 Key 配置区容器 id")

    def test_request_point_uses_api_fetch_against_voice_keys(self) -> None:
        body = self._function_body("async function vkRefreshKeyStatus(options = {})")
        self.assertIn(
            "apiFetch('/api/voice-keys'",
            body,
            "状态回读必须走 T14a 的 apiFetch 调 GET /api/voice-keys",
        )
        self.assertIn("'GET'", body, "回读必须是显式 GET")
        # T16b-2 起写入请求已经落地，但仍只允许出现在独立的保存函数里：
        # 回读函数 ``vkRefreshKeyStatus`` 本身必须保持纯 GET（不含任何 PUT 字样）。
        self.assertNotIn("PUT", body, "回读函数自身不得混入 PUT 写入逻辑")
        self.assertIn(
            "method: 'PUT'",
            self.region,
            "T16b-2 需要保存交互：PUT /api/voice-keys 请求点必须存在",
        )
        self.assertEqual(
            self.region.count("method: 'PUT'"),
            1,
            "写入请求点应只有一处（vkSaveProviderKey），避免散落重复实现",
        )
        self.assertIn("headers: { 'Content-Type': 'application/json' }", self.region)

    # ------------------------------------------------------------------ #
    # 2. 三个白名单 Provider + 状态文案
    # ------------------------------------------------------------------ #
    def test_three_whitelisted_providers_present(self) -> None:
        self.assertIn("const VOICE_KEY_PROVIDERS = [", self.region, "缺少 Provider 白名单数组")
        for key, label in (
            ("fish_audio", "FishAudio"),
            ("minimax", "MiniMax"),
            ("elevenlabs", "ElevenLabs"),
        ):
            self.assertIn(f"key: '{key}'", self.region, f"缺少白名单 Provider key：{key}")
            self.assertIn(f"label: '{label}'", self.region, f"缺少 Provider 显示名：{label}")

    def test_configured_and_missing_status_text_present(self) -> None:
        self.assertIn("const VOICE_KEY_CONFIGURED_TEXT = '已配置';", self.region)
        self.assertIn("const VOICE_KEY_MISSING_TEXT = '未配置';", self.region)
        render_body = self._function_body("function vkRenderKeyStatuses(status, loaded)")
        self.assertIn("VOICE_KEY_CONFIGURED_TEXT", render_body, "已配置文案未参与渲染")
        self.assertIn("VOICE_KEY_MISSING_TEXT", render_body, "未配置文案未参与渲染")
        self.assertIn("pill-ok", render_body, "已配置徽标应复用既有 pill-ok 样式")
        self.assertIn("pill-warn", render_body, "未配置徽标应复用既有 pill-warn 样式")
        self.assertIn("textContent", render_body, "状态文案必须用 textContent 写入（防 XSS）")

    # ------------------------------------------------------------------ #
    # 3. 绝不回显明文 Key
    # ------------------------------------------------------------------ #
    def test_status_normalization_keeps_only_booleans(self) -> None:
        body = self._function_body("function vkNormalizeStatus(data)")
        self.assertIn("=== true", body, "白名单状态只认严格布尔 true，字符串一律视为未配置")
        # T16b-2 起前端确实会构造 ``{provider, api_key}`` 请求体，但只允许出现在
        # 保存函数的 PUT 请求体那唯一一处（见 VoiceKeySaveInteractionTest），
        # 状态对象与状态渲染永远只存 / 只写布尔值。
        self.assertNotIn("api_key", body, "状态归一化不得读取 / 保留 api_key 字段")
        self.assertNotIn("FISH_AUDIO_API_KEY", self.region, "前端不得回显环境变量名")
        self.assertNotIn("MINIMAX_API_KEY", self.region)
        self.assertNotIn("ELEVENLABS_API_KEY", self.region)
        self.assertEqual(
            self.region.count("api_key"),
            1,
            "api_key 只应出现在 PUT 请求体构造处，其余位置一律不得提及明文 Key",
        )
        state_body = self._function_body("function vkSetKeyStatus(message, tone = '')")
        self.assertIn("textContent", state_body, "状态提示行必须用 textContent 写入")

    def test_refresh_failure_reports_error_instead_of_silent_fallback(self) -> None:
        """读取失败必须明确报错，不得静默降级成「未配置」假象。"""
        body = self._function_body("async function vkRefreshKeyStatus(options = {})")
        self.assertIn("if (!res.ok)", body, "必须显式处理 HTTP 非 2xx")
        self.assertIn("读取云端声纹 Key 配置状态失败", body, "失败文案必须是可读中文诊断")
        self.assertIn("showToast(", body, "失败需向用户给出可见提示")
        self.assertIn("catch (err)", body, "网络层失败同样要捕获并报错")
        self.assertIn("voiceKeyState.loaded = false", body, "失败后应回落「状态未知」而非「未配置」")

    def test_render_distinguishes_failed_from_unconfigured(self) -> None:
        """「读取失败」必须与「未配置」分开建模：故障不得冒充 Key 丢失。"""
        self.assertIn("const VOICE_KEY_FAILED_TEXT = '读取失败';", self.region)
        body = self._function_body("function vkRenderKeyStatuses(status, loaded)")
        self.assertIn("VOICE_KEY_FAILED_TEXT", body, "读取失败态未单独渲染")
        self.assertIn("voiceKeyState.failed", body, "渲染需读取失败原因以区分三态")
        self.assertIn("配置状态读取失败", body, "失败态应给出可读中文诊断")
        # 失败分支必须在「未配置」分支之前 return，避免降级成误导性文案
        self.assertLess(
            body.find("VOICE_KEY_FAILED_TEXT"),
            body.find("VOICE_KEY_MISSING_TEXT"),
            "失败态必须先于「未配置」分支返回",
        )

    # ------------------------------------------------------------------ #
    # 4. 弹窗打开时自动刷新（wrap 尾钩子，不改 T13d1a / T13d1b）
    # ------------------------------------------------------------------ #
    def test_modal_open_wrap_hook_auto_refreshes(self) -> None:
        self.assertIn("function vkWrapModalOpen()", self.source, "缺少弹窗打开 wrap 钩子函数")
        self.assertIn(
            "piDeferUntilDeclarations(vkWrapModalOpen);",
            self.source,
            "wrap 钩子未被调用（打开弹窗不会自动刷新）",
        )
        body = self._function_body("function vkWrapModalOpen()")
        self.assertIn("ipOpenProfileModal", body, "wrap 钩子必须挂到既有 ipOpenProfileModal 上")
        self.assertIn("vkRefreshKeyStatusOnOpen()", body, "wrap 尾钩子应调用自动刷新")
        self.assertIn("vkWrapModalOpen._bound", body, "wrap 钩子必须幂等（避免重复包装）")
        self.assertIn("await originalOpen.apply(this, args)", body, "必须先执行既有打开逻辑再挂尾钩子")
        self.assertLess(
            body.find("await originalOpen.apply(this, args)"),
            body.find("vkRefreshKeyStatusOnOpen()"),
            "自动刷新必须挂在既有打开逻辑尾部（不改其行为）",
        )

    def test_open_refresh_is_non_blocking_and_guarded(self) -> None:
        body = self._function_body("function vkRefreshKeyStatusOnOpen()")
        self.assertIn("try {", body, "自动刷新入口需 try 包裹：失败不得影响弹窗打开")
        self.assertIn("catch (err)", body)
        self.assertNotIn("await", body, "自动刷新不得阻塞既有列表加载链路")

    # ------------------------------------------------------------------ #
    # 5. 惰性 DOM + 零改动 HTML/CSS
    # ------------------------------------------------------------------ #
    def test_key_panel_dom_is_lazily_created(self) -> None:
        body = self._function_body("function vkEnsureKeyPanel()")
        self.assertIn("vkSafeNode(VOICE_KEY_PANEL_ID)", body, "必须先探测既有区块（幂等）")
        self.assertLess(
            body.find("vkSafeNode(VOICE_KEY_PANEL_ID)"),
            body.find("createElement("),
            "必须「先查后建」：已有区块一律复用，避免反复打开弹窗时堆叠",
        )
        self.assertIn("createElement", body, "缺失时应惰性创建")
        self.assertIn("panel.id = VOICE_KEY_PANEL_ID", body, "惰性创建的区块必须带上固定 id")
        self.assertIn("catch (err)", body, "创建失败应返回 null 而非抛错")

    def test_reuses_existing_style_classes_only(self) -> None:
        for cls in ("pill", "pi-status-line", "panel-title-row", "pi-voice-key-row"):
            self.assertIn(cls, self.region, f"Key 配置区未复用样式类：{cls}")
        index_html = (WEB_DIR / "static" / "index.html").read_text(encoding="utf-8")
        styles_css = (WEB_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        for marker in ("ip-profile-voice-key-panel", "pi-voice-key-row", "voice-keys"):
            self.assertNotIn(
                marker,
                index_html,
                f"index.html 不应预置 {marker}（T16b-1 边界：DOM 由 JS 惰性创建）",
            )
        self.assertNotIn(
            "pi-voice-key-panel",
            styles_css,
            "styles.css 不应新增 pi-voice-key-panel 规则（T16b-1 边界：零改动 CSS）",
        )

    # ------------------------------------------------------------------ #
    # 6. 不破坏 T13 系列 / T14a / T15 系列既有逻辑
    # ------------------------------------------------------------------ #
    def test_existing_t13_t14a_t15_logic_preserved(self) -> None:
        for marker in (
            "async function apiFetch(path, options = {}, base = API_BASE)",
            "function ipOpenProfileModal()",
            "async function ipRefreshProfileList(options = {})",
            "function bindIpProfileModal()",
            "function ipEnsureAvatarNodes()",
            "function ipWrapModalOpen()",
            "function piEdgeTtsApplySubmitGuard()",
            "function piInstallFatalErrorFallback()",
            "function piEnsureContainer(id, options = {})",
            "function switchStudioMode(mode)",
        ):
            self.assertIn(marker, self.source, f"既有 T13 / T14a / T15 交付入口被破坏：{marker}")

    def test_server_route_and_frontend_contract_are_aligned(self) -> None:
        """前端白名单必须与后端 VOICE_KEY_PROVIDERS 严格一致。"""
        self.assertEqual(
            set(web_server.VOICE_KEY_PROVIDERS.keys()),
            {"fish_audio", "minimax", "elevenlabs"},
            "后端 voice-keys 白名单被改动，前端 Key 配置区需要同步",
        )
        for provider in web_server.VOICE_KEY_PROVIDERS:
            self.assertIn(
                f"key: '{provider}'",
                self.region,
                f"前端 Key 配置区缺少后端白名单 Provider：{provider}",
            )


class VoiceKeySaveInteractionTest(VoiceKeyPanelStructureTest):
    """``web/static/app.js`` Provider API Key 密码输入与保存交互回归（T16b-2）。

    只读 ``app.js`` 源码做静态结构断言（不执行 JS、不依赖浏览器）：
    * 三行 Provider 每行都有 ``type=password`` 输入框 + 保存按钮（沿用既有
      ``pi-input`` / ``btn btn-gold btn-sm`` 样式类，index.html / styles.css 零改动）；
    * 保存走 ``apiFetch`` → ``PUT /api/voice-keys``，请求体是
      ``{provider, api_key}``（与后端 PUT 契约一一对应）；
    * 成功后：中文 toast 成功提示 → 清空密码输入框 → 重新 ``GET /api/voice-keys``
      刷新状态徽标；失败：原样展示后端语义化错误文案（``error`` + ``message``
      + ``fields``）；
    * 任何位置都不回显明文 Key（``api_key`` 只在 PUT 请求体出现一次）；
    * 继承 ``VoiceKeyPanelStructureTest`` 的全部用例，保证 T16b-1 结构回归继续跑绿。
    """

    # ---------------------------------------------------------------- #
    # 1. 每行密码输入框 + 保存按钮
    # ---------------------------------------------------------------- #
    def test_each_provider_row_has_password_input_and_save_button(self) -> None:
        body = self._function_body("function vkEnsureKeyPanel()")
        self.assertIn("input.type = 'password'", body, "每行必须渲染 type=password 密码输入框")
        self.assertIn("VOICE_KEY_INPUT_PREFIX", body, "密码输入框 id 需按 Provider 前缀生成")
        self.assertIn("VOICE_KEY_SAVE_PREFIX", body, "保存按钮 id 需按 Provider 前缀生成")
        self.assertIn("input.placeholder", body, "密码框需给占位提示（且不得回显已有 Key）")
        self.assertIn("save.textContent = '保存'", body, "保存按钮文案必须是中文「保存」")
        self.assertIn("btn btn-gold btn-sm", body, "保存按钮沿用既有按钮样式类（零改动 CSS）")
        self.assertIn("pi-input", body, "密码输入框沿用既有 pi-input 样式类")
        self.assertIn(
            "save.addEventListener('click'",
            body,
            "保存按钮需绑定点击事件触发保存",
        )
        self.assertIn(
            "vkSaveProviderKey(provider.key)",
            body,
            "点击保存必须按 Provider key 调用保存逻辑",
        )
        # 输入框默认值必须为空：绝不把后端回读的状态倒进输入框冒充明文 Key
        self.assertNotIn("input.value = ", body.replace("input.value = ''", ""), 
                         "输入框不得被写入任何已有值（不回显明文 Key）")

    # ---------------------------------------------------------------- #
    # 2. PUT /api/voice-keys 请求契约
    # ---------------------------------------------------------------- #
    def test_save_uses_api_fetch_put_voice_keys(self) -> None:
        body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertIn(
            "apiFetch('/api/voice-keys'",
            body,
            "保存必须走 T14a 的 apiFetch 调 /api/voice-keys",
        )
        self.assertIn("method: 'PUT'", body, "保存必须是 PUT 请求")
        self.assertIn("JSON.stringify({ provider: provider.key, api_key: rawKey })", body)
        self.assertIn("Content-Type", body, "PUT 必须带 application/json 请求头")

    def test_save_rejects_non_whitelisted_provider_without_request(self) -> None:
        body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertIn("VOICE_KEY_PROVIDERS.find(", body, "必须按封闭白名单校验 Provider")
        self.assertLess(
            body.find("VOICE_KEY_PROVIDERS.find("),
            body.find("apiFetch('/api/voice-keys'"),
            "白名单校验必须在发出请求之前",
        )
        self.assertIn("VOICE_KEY_SAVE_FAILED_TEXT", body, "非白名单 Provider 必须给出失败提示")

    # ---------------------------------------------------------------- #
    # 3. 成功路径：中文 toast + 清空输入 + 重新回读
    # ---------------------------------------------------------------- #
    def test_success_clears_input_and_refreshes_status(self) -> None:
        body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertIn("if (!res.ok)", body, "必须显式处理 HTTP 非 2xx")
        self.assertIn("input.value = ''", body, "保存成功后必须清空密码输入框（不留明文）")
        self.assertIn("vkSaveSuccessMessage", body, "成功提示必须走统一中文文案函数")
        self.assertIn("showToast(", body, "成功后必须给用户可见中文 toast")
        self.assertIn("vkRefreshKeyStatus(", body, "成功后必须重新 GET /api/voice-keys 刷新徽标")
        self.assertLess(
            body.find("input.value = ''"),
            body.find("vkRefreshKeyStatus("),
            "必须先清空输入框再重新回读状态",
        )
        self.assertIn("finally {", body, "按钮禁用状态必须无条件恢复")
        self.assertIn("saveBtn.disabled = false", body)

    def test_success_and_failure_copy_is_chinese_and_explicit(self) -> None:
        self.assertIn("const VOICE_KEY_SAVE_OK_TEXT = '保存成功';", self.region)
        self.assertIn("const VOICE_KEY_SAVE_FAILED_TEXT = '保存失败';", self.region)
        helper = self._function_body("function vkSaveSuccessMessage(label)")
        self.assertIn("VOICE_KEY_SAVE_OK_TEXT", helper, "成功 toast 必须复用中文成功文案")
        self.assertIn("${label}", helper, "成功 toast 应指明是哪个 Provider")

    def test_empty_input_is_rejected_locally_with_hint(self) -> None:
        body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertIn("if (!rawKey)", body, "空 Key 必须本地前置拦截")
        self.assertIn("不能为空", body, "空 Key 需给出可执行中文提示")
        self.assertLess(
            body.find("if (!rawKey)"),
            body.find("apiFetch('/api/voice-keys'"),
            "空 Key 不得发出无意义的 PUT 往返",
        )

    # ---------------------------------------------------------------- #
    # 4. 失败路径：后端语义化错误文案原样透传
    # ---------------------------------------------------------------- #
    def test_failure_surfaces_backend_error_text(self) -> None:
        body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertIn("vkBackendErrorText(", body, "失败文案必须由后端语义化错误构造")
        self.assertIn("res.status", body, "失败文案需带 HTTP 状态兜底")
        self.assertIn("catch (err)", body, "网络层失败同样要捕获并报错")
        self.assertIn(
            "vkRefreshKeyStatus({ silent: true })",
            body,
            "保存后的回读应静默刷新状态行，避免再弹一次 toast 干扰成功提示",
        )

    def test_backend_error_text_extracts_code_message_and_fields(self) -> None:
        body = self._function_body("function vkBackendErrorText(data, status)")
        self.assertIn("source.error", body, "应读取后端 error 错误码")
        self.assertIn("source.message", body, "应读取后端 message 语义化文案")
        self.assertIn("source.fields", body, "应展开后端 fields 字段级明细")
        self.assertNotIn("rawKey", body, "错误文案构造不得接触用户提交的 Key")

    # ---------------------------------------------------------------- #
    # 5. 任何位置不回显明文 Key
    # ---------------------------------------------------------------- #
    def test_no_plaintext_key_echo_anywhere(self) -> None:
        self.assertEqual(
            self.region.count("api_key"),
            1,
            "api_key 只允许出现在 PUT 请求体构造处",
        )
        save_body = self._function_body("async function vkSaveProviderKey(providerKey)")
        self.assertNotIn("showToast(`${rawKey}", save_body, "toast 不得拼接 Key 明文")
        self.assertNotIn("textContent = rawKey", save_body, "DOM 不得写入 Key 明文")
        self.assertIn("input.type = 'password'", self._function_body("function vkEnsureKeyPanel()"))
        # 状态对象只存布尔值：保存成功也不得把 Key 存进内存状态
        self.assertNotIn("api_key", self._function_body("function vkNormalizeStatus(data)"))
        self.assertNotIn(
            "voiceKeyState.api_key",
            self.region,
            "内存状态不得持有 Key 明文",
        )

    # ---------------------------------------------------------------- #
    # 6. 边界：index.html / styles.css 锁定不动
    # ---------------------------------------------------------------- #
    def test_html_and_css_untouched_by_save_interaction(self) -> None:
        index_html = (WEB_DIR / "static" / "index.html").read_text(encoding="utf-8")
        styles_css = (WEB_DIR / "static" / "styles.css").read_text(encoding="utf-8")
        for marker in (
            "ip-profile-voice-key-input-",
            "ip-profile-voice-key-save-",
            "pi-voice-key-input",
            "voice-keys",
        ):
            self.assertNotIn(
                marker,
                index_html,
                f"index.html 不应预置 {marker}（T16b-2 边界：DOM 由 JS 惰性创建）",
            )
        self.assertNotIn(
            "pi-voice-key-input",
            styles_css,
            "styles.css 不应新增 pi-voice-key-input 规则（T16b-2 边界：零改动 CSS）",
        )


class HealthProbeRecoveryReplayTest(unittest.TestCase):
    """T17b 静态结构回归：探活失败早退后，恢复路径必须重放 Project IP 首屏加载器。

    只读 ``app.js`` 源码做结构断言（不执行 JS、不依赖浏览器）：

    * ``piReplayFirstScreenLoader()`` 存在，且幂等（内部复用 ``piBootFirstScreen()``
      的 ``_rendered`` 标记 + ``childElementCount`` 判断，不重复渲染骨架）；
    * 探活恢复成功的回调（``#backendBannerRetry`` 点击）必须引用首屏加载器重放入口，
      否则「重试成功」只是半恢复，用户仍看到空白三步工作流；
    * 重放必须发生在首屏数据补载之前（先画骨架，再拉数据）。
    """

    APP_JS = WEB_DIR / "static" / "app.js"

    @classmethod
    def setUpClass(cls) -> None:
        cls.source = cls.APP_JS.read_text(encoding="utf-8")

    # ---------------------------------------------------------------- #
    # 辅助：按大括号配平抽函数体（与其它结构测试保持同款做法）
    # ---------------------------------------------------------------- #
    def _function_body(self, signature: str) -> str:
        """抽出 ``<signature> { ... }`` 的函数体；找不到直接 fail。"""
        start_at = self.source.find(signature)
        if start_at == -1:
            raise AssertionError(f"app.js 里找不到：{signature}")
        open_at = self.source.index("{", start_at + len(signature) - 1)
        depth = 0
        for idx in range(open_at, len(self.source)):
            ch = self.source[idx]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return self.source[open_at:idx + 1]
        raise AssertionError(f"{signature} 的大括号没有配平")

    # ---------------------------------------------------------------- #
    # 1. 重放函数存在 + 幂等 + 自带 try 兜底
    # ---------------------------------------------------------------- #
    def test_replay_loader_function_exists(self) -> None:
        self.assertIn("function piReplayFirstScreenLoader()", self.source)

    def test_replay_loader_is_idempotent_via_first_screen_entry(self) -> None:
        """重放必须复用 piBootFirstScreen()（其自带 _rendered / childElementCount 幂等）。"""
        body = self._function_body("function piReplayFirstScreenLoader()")
        self.assertIn("piBootFirstScreen()", body, "重放必须复用首屏渲染入口，才能保证幂等不重复渲染")
        self.assertNotIn("createElement", body, "重放不得自造节点 —— 骨架创建一律走 piBootFirstScreen 幂等路径")

    def test_replay_loader_is_try_wrapped(self) -> None:
        """重放失败不得打断恢复流程（横幅已收起，不能再抛错）。"""
        body = self._function_body("function piReplayFirstScreenLoader()")
        self.assertIn("try {", body)
        self.assertIn("} catch (err) {", body)
        self.assertNotIn("throw err", body)

    # ---------------------------------------------------------------- #
    # 2. 探活恢复成功回调必须引用首屏加载器重放
    # ---------------------------------------------------------------- #
    def test_health_recovery_callback_references_first_screen_loader(self) -> None:
        """#backendBannerRetry 的恢复回调必须调用首屏加载器重放（T17b 核心断言）。"""
        ensure_body = self._function_body("function backendBannerEnsure()")
        marker = "retry.addEventListener('click', async () =>"
        retry_at = ensure_body.find(marker)
        self.assertGreater(retry_at, -1, "backendBannerEnsure() 里找不到 #backendBannerRetry 的点击回调")
        retry_body = ensure_body[retry_at:]
        self.assertIn("apiProbeHealth()", retry_body, "恢复回调必须先重新探活")
        self.assertIn(
            "backendRecoverFirstScreenLoaders()",
            retry_body,
            "探活恢复成功后必须重放首屏加载器，否则保持『半恢复空页』",
        )
        self.assertNotIn(
            "retry.disabled = true;\n      const health = await apiProbeHealth();\n      if (health) {\n        // 后端恢复",
            retry_body,
            "旧的『只补 loadHealth』恢复分支必须已被替换",
        )

    def test_recovery_helper_replays_before_loading_data(self) -> None:
        """补载助手必须先重放首屏加载器（画骨架），再补拉首屏数据。"""
        body = self._function_body("async function backendRecoverFirstScreenLoaders()")
        replay_at = body.find("piReplayFirstScreenLoader()")
        first_loader_at = body.find("await fn();")
        self.assertGreater(replay_at, -1, "补载助手必须调用 piReplayFirstScreenLoader()")
        self.assertGreater(first_loader_at, -1, "补载助手必须逐个重放首屏加载器")
        self.assertLess(replay_at, first_loader_at, "首屏加载器重放必须先于数据补载")

    def test_recovery_helper_replays_all_skipped_boot_loaders(self) -> None:
        """boot() 早退跳过的加载器，恢复时必须逐个补回来（不能只补 loadHealth）。"""
        helper_body = self._function_body("async function backendRecoverFirstScreenLoaders()")
        for loader in (
            "loadHealth",
            "loadThemes",
            "loadBgms",
            "loadTemplates",
            "loadSkills",
            "loadJobs",
            "loadRenders",
        ):
            self.assertIn(loader, helper_body, f"恢复补载缺少 {loader}(...)，该首屏区域会保持空白")

    def test_recovery_helper_isolates_loader_failures(self) -> None:
        """单个加载器失败不得打断其余首屏区域恢复。"""
        body = self._function_body("async function backendRecoverFirstScreenLoaders()")
        self.assertIn("} catch (err) {", body)
        self.assertIn("piDomWarn(", body, "加载器失败需留痕（piDomWarn 多级降级提示）")

    # ---------------------------------------------------------------- #
    # 3. 探活早退分支仍保留可执行提示（不静默降级）
    # ---------------------------------------------------------------- #
    def test_boot_early_return_branch_has_actionable_hint(self) -> None:
        """探活失败早退分支必须给出可执行指引，且提示可被恢复后的 loadHealth 覆盖。"""
        boot_body = self._function_body("async function boot()")
        self.assertIn("if (!health) {", boot_body)
        self.assertIn("重新检测", boot_body, "早退分支应指引用户点横幅『重新检测』")
        self.assertIn("return;", boot_body, "探活失败必须早退（不带着不可用的后端继续拉数据）")

    def test_first_screen_still_renders_before_probe(self) -> None:
        """回归：首屏骨架仍在探活之前渲染（T17a 结论不得被 T17b 改坏）。"""
        boot_body = self._function_body("async function boot()")
        self.assertGreater(boot_body.find("piBootFirstScreen()"), -1)
        self.assertLess(
            boot_body.find("piBootFirstScreen()"),
            boot_body.find("apiProbeHealth()"),
            "piBootFirstScreen() 必须在 apiProbeHealth() 之前（不依赖后端在线）",
        )


_HEALTH_RECOVERY_PROBE_JS = r"""
// 行为回归：后端先不可用（fetch reject）→ boot() 探活失败早退 →
// 点横幅「重新检测」且后端恢复 → 首屏加载器必须重放，三步骨架可见且幂等。
const fs = require('fs');
const vm = require('vm');

const code = fs.readFileSync(process.env.APP_JS_PATH, 'utf8');

function makeEl(tag) {
  const el = {
    tagName: (tag || 'div').toUpperCase(), id: '', className: '', textContent: '',
    innerHTML: '', value: '', hidden: false, disabled: false, checked: false, type: '',
    style: {}, dataset: {}, files: null, parentElement: null, children: [], isConnected: true,
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    setAttribute() {}, getAttribute() { return null; }, removeAttribute() {},
    appendChild(c) { this.children.push(c); if (c) c.parentElement = this; return c; },
    removeChild(c) { this.children = this.children.filter((x) => x !== c); return c; },
    remove() { this.isConnected = false; },
    insertBefore(c, ref) {
      const i = this.children.indexOf(ref);
      if (i >= 0) this.children.splice(i, 0, c); else this.children.unshift(c);
      if (c) c.parentElement = this;
      return c;
    },
    addEventListener(type, fn) {
      // 注意：必须把新对象写回 this._listeners，否则监听丢失（(this._listeners || {}) = {} 是临时值）。
      if (!this._listeners) this._listeners = {};
      this._listeners[type] = fn;
    },
    removeEventListener() {},
    dispatchEvent() { return true; },
    querySelector(sel) {
      // innerHTML 不是真 DOM：按 id 选择器现场造/复用节点（真实页面里由 innerHTML 得到）。
      if (sel && sel.startsWith('#')) {
        const id = sel.slice(1);
        if (els.has(id)) return els.get(id);
        const e = makeEl('button');
        e.id = id;
        els.set(id, e);
        return e;
      }
      return null;
    },
    querySelectorAll() { return []; }, closest() { return null; },
    focus() {},
    click() { const fn = (this._listeners || {}).click; return fn ? fn() : null; },
    contains() { return false; },
    get firstChild() { return this.children[0] || null; },
    get childElementCount() { return this.children.length; },
    getBoundingClientRect() { return { top: 0, left: 0, width: 0, height: 0 }; },
    scrollIntoView() {},
  };
  return el;
}

const els = new Map();
const documentStub = {
  readyState: 'complete', head: makeEl('head'), body: makeEl('body'), documentElement: makeEl('html'),
  getElementById(id) {
    if (!id) return null;
    if (els.has(id)) return els.get(id);
    // 横幅由 JS 惰性创建：真实页面里 innerHTML 才造出按钮，这里不预先返回，
    // 否则 backendBannerEnsure() 会误判「横幅已存在」而不再绑「重新检测」监听。
    if (id === 'backendBanner' || id === 'backendBannerRetry') return null;
    const el = makeEl('div');
    el.id = id;
    els.set(id, el);
    return el;
  },
  createElement(tag) {
    const e = makeEl(tag);
    let _id = '';
    Object.defineProperty(e, 'id', {
      get() { return _id; },
      set(v) { _id = v; if (v) els.set(v, e); },
      enumerable: true, configurable: true,
    });
    return e;
  },
  createTextNode: (t) => ({ nodeValue: t }),
  querySelector(sel) {
    if (sel === '.topbar') return els.get('__topbar') || null;
    if (sel === '#backendBannerRetry') return els.get('backendBannerRetry') || null;
    return null;
  },
  querySelectorAll() { return []; },
  addEventListener() {}, removeEventListener() {},
};
documentStub.documentElement.appendChild(documentStub.body);
const topbar = makeEl('div'); topbar.id = '__topbar'; topbar.className = 'topbar';
els.set('__topbar', topbar);
documentStub.body.appendChild(topbar);

// Project IP 模式：视图与三步容器就位（#pi-steps 保持空 → 首屏骨架靠重放补齐）。
const view = makeEl('section'); view.id = 'view-project-ip'; els.set('view-project-ip', view);
documentStub.body.appendChild(view);
['pi-steps', 'pi-scenes', 'pi-progress-stages', 'pi-result'].forEach((id) => {
  const n = makeEl('div'); n.id = id; els.set(id, n); view.appendChild(n);
});

// 探活 / 数据接口的行为开关：down=true → 全部 reject（后端未启动）。
const state = { down: true, healthCalls: 0 };

function jsonResponse(payload) {
  return {
    ok: true, status: 200,
    json: async () => payload,
    text: async () => JSON.stringify(payload),
    headers: { get() { return 'application/json'; } },
  };
}

const fetchStub = async (url) => {
  const target = String(url);
  if (target.includes('/api/health')) {
    state.healthCalls += 1;
    if (state.down) throw new Error('ECONNREFUSED');
    return jsonResponse({
      ok: true, hasYtDlp: false, hasDemucs: false, hasDeepSeekKey: false,
      hasFfmpeg: true, hasRemotion: true, voice_providers: {},
    });
  }
  if (state.down) throw new Error('ECONNREFUSED');
  // 其它首屏接口：按调用方的期望给出最小可解析载荷。
  const payload = Array.isArray(URL_PARSE_HINT(target)) ? [] : {};
  return jsonResponse(Object.assign({ ok: true, items: [], profiles: [], themes: [],
    bgms: [], templates: [], skills: [], jobs: [], renders: [] }, payload));
};
function URL_PARSE_HINT(u) {
  return /\/api\/(themes|bgms|templates|skills|jobs|renders|ip-profiles)$/.test(u) ? [] : {};
}

const sandbox = {
  document: documentStub,
  console: { log() {}, warn() {}, error() {} },
  navigator: { userAgent: 'node', clipboard: { writeText: async () => {} } },
  location: { href: 'http://127.0.0.1:8888/', origin: 'http://127.0.0.1:8888', search: '', pathname: '/', hash: '' },
  localStorage: { getItem: (k) => (k === 'studio-mode' ? 'project-ip' : null), setItem() {}, removeItem() {} },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  fetch: fetchStub,
  setTimeout: () => 0, clearTimeout: () => {}, setInterval: () => 0, clearInterval: () => {},
  requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
  addEventListener() {}, removeEventListener() {},
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL() {} },
  alert() {}, confirm: () => true, prompt: () => '',
  Headers: class {}, FormData: class {}, Event: class {}, CustomEvent: class {}, ErrorEvent: class {},
  JSON, Math, Date, Promise, Error, TypeError, String, Number, Boolean, Object, Array, RegExp,
};
sandbox.window = sandbox; sandbox.self = sandbox; sandbox.globalThis = sandbox;
vm.createContext(sandbox);

const out = { errors: [], rejections: [] };
process.on('unhandledRejection', (r) => out.rejections.push(String((r && r.message) || r)));

try {
  vm.runInContext(code, sandbox, { filename: 'app.js' });
} catch (err) {
  out.errors.push(String((err && err.message) || err));
}

const flush = () => new Promise((r) => setImmediate(r));

(async () => {
  for (let i = 0; i < 6; i += 1) await flush();

  const steps = els.get('pi-steps');
  out.stepsBefore = steps ? steps.childElementCount : -1;
  out.bannerPresent = Boolean(els.get('backendBanner'));
  out.probeCallsAfterBoot = state.healthCalls;

  // 后端恢复 → 点横幅「重新检测」→ 恢复路径必须重放首屏加载器。
  state.down = false;
  out.replayEntryExists = typeof sandbox.piReplayFirstScreenLoader === 'function';
  out.recoveryHelperExists = typeof sandbox.backendRecoverFirstScreenLoaders === 'function';
  const retry = els.get('backendBannerRetry');
  if (retry) await retry.click();
  else out.errors.push('未找到 #backendBannerRetry（横幅未渲染 → 恢复入口缺失）');
  for (let i = 0; i < 6; i += 1) await flush();

  out.stepsAfter = steps ? steps.childElementCount : -1;
  out.probeCallsAfterRecovery = state.healthCalls;
  out.bannerAfterRecovery = Boolean(els.get('backendBanner') && els.get('backendBanner').isConnected);

  // 幂等：再重放一次不得堆叠骨架。
  if (out.recoveryHelperExists) await sandbox.backendRecoverFirstScreenLoaders();
  for (let i = 0; i < 6; i += 1) await flush();
  out.stepsAfterTwice = steps ? steps.childElementCount : -1;

  console.log(JSON.stringify(out));
  process.exit(0);
})();
"""


class HealthProbeRecoveryBehaviourTest(unittest.TestCase):
    """T17b 行为回归：探活早退 → 恢复后首屏加载器被重放，三步骨架可见且幂等。

    用 Node 在最小 DOM stub 下真实执行整份 app.js：
    fetch 先一律 reject（后端未启动），`boot()` 探活失败早退；
    随后后端恢复并点击横幅「重新检测」，断言首屏加载器被重放、骨架有内容、
    重复恢复不堆叠骨架。
    """

    @classmethod
    def setUpClass(cls) -> None:
        node = shutil.which("node")
        if not node:
            raise unittest.SkipTest("未找到 node，跳过 T17b 探活恢复行为回归（需 Node 24）")
        cls.node = node
        proc = subprocess.run(
            [node, "-e", _HEALTH_RECOVERY_PROBE_JS],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
            env=dict(os.environ, APP_JS_PATH=str(HealthProbeRecoveryReplayTest.APP_JS)),
        )
        if proc.returncode != 0:
            raise AssertionError(
                "node 执行 app.js 探活恢复探针失败：\n"
                f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
            )
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        if not lines:  # pragma: no cover
            raise AssertionError(f"探活恢复探针无输出；stderr: {proc.stderr}")
        cls.result = json.loads(lines[-1])

    def test_no_top_level_or_recovery_errors(self) -> None:
        self.assertEqual(self.result.get("errors"), [], msg=f"探活恢复链路抛错：{self.result.get('errors')}")
        self.assertEqual(
            self.result.get("rejections"), [],
            msg=f"探活恢复链路留下未处理拒绝：{self.result.get('rejections')}",
        )

    def test_recovery_helper_and_replay_entry_exist_at_runtime(self) -> None:
        self.assertTrue(
            self.result.get("recoveryHelperExists"),
            "backendRecoverFirstScreenLoaders() 必须在运行期可调用",
        )
        self.assertTrue(
            self.result.get("replayEntryExists"),
            "piReplayFirstScreenLoader() 必须在运行期可调用",
        )

    def test_backend_banner_rendered_when_probe_failed(self) -> None:
        """探活失败必须渲染带「重新检测」的横幅 —— 那是唯一的恢复入口。"""
        self.assertTrue(self.result.get("bannerPresent"), "探活失败后 #backendBanner 未渲染")

    def test_first_screen_has_content_after_recovery(self) -> None:
        """恢复后首屏必须可见三步骨架（不是半恢复空页）。"""
        self.assertGreater(
            self.result.get("stepsAfter", 0), 0,
            msg="探活恢复后三步工作流骨架仍为空 —— 仍是『半恢复空页』",
        )

    def test_recovery_banner_is_removed(self) -> None:
        """恢复成功后横幅必须收起（不能与已恢复的首屏并存）。"""
        self.assertFalse(self.result.get("bannerAfterRecovery"), "恢复成功后 #backendBanner 仍未移除")

    def test_recovery_retry_probes_health_again(self) -> None:
        """恢复回调必须重新探活（health 至少被调用两次：boot + 重试）。"""
        self.assertGreaterEqual(
            self.result.get("probeCallsAfterRecovery", 0), 2,
            msg="恢复回调未重新探活（health 调用次数未增加）",
        )
        self.assertGreater(
            self.result.get("probeCallsAfterRecovery", 0),
            self.result.get("probeCallsAfterBoot", 0),
            "点击「重新检测」后 health 调用次数应增加",
        )

    def test_repeated_recovery_is_idempotent(self) -> None:
        """重复恢复不得堆叠骨架（幂等，不重复渲染）。"""
        self.assertEqual(
            self.result.get("stepsAfterTwice"),
            self.result.get("stepsAfter"),
            msg="重复触发首屏加载器重放后骨架子节点数变化 —— 幂等被破坏",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
