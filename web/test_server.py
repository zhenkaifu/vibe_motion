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
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
WEB_DIR = ROOT / "web"
for entry in (str(WEB_DIR), str(ROOT), str(PIPELINE_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import ip_profile  # noqa: E402

try:  # aiohttp 测试工具（TestServer / TestClient）
    from aiohttp.test_utils import TestClient, TestServer  # type: ignore
except Exception as exc:  # pragma: no cover - 依赖缺失时明确失败而非静默跳过
    raise RuntimeError(f"web/test_server.py 需要 aiohttp.test_utils：{exc}") from exc

import server as web_server  # noqa: E402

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

        self.app = web_server.create_app()
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        ip_profile.IP_PROFILES_DIR = self._orig_ip_profiles_dir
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
