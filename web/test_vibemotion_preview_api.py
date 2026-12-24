#!/usr/bin/env python3
"""VibeMotion 关键帧静帧预览 Web API 契约测试（T23a2）。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT / "web"
PIPELINE_DIR = ROOT / "pipeline"
for entry in (str(WEB_DIR), str(ROOT), str(PIPELINE_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import server as web_server  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class VibeMotionPreviewApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.cache_dir = Path(self._tmpdir.name) / "preview_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._orig_cache_dir = web_server.vibemotion_preview.PREVIEW_CACHE_DIR
        web_server.vibemotion_preview.PREVIEW_CACHE_DIR = self.cache_dir

        self.app = web_server.create_app()
        self.client = TestClient(TestServer(self.app))
        await self.client.start_server()

    async def asyncTearDown(self) -> None:
        await self.client.close()
        web_server.vibemotion_preview.PREVIEW_CACHE_DIR = self._orig_cache_dir
        self._tmpdir.cleanup()

    async def test_post_success_returns_items_structure(self) -> None:
        items = [
            {
                "url": "/api/vibemotion/preview-stills/vm-preview-abcdef123456-f25.png",
                "frame": 25,
                "archetype": "kinetic_hero",
                "filename": "vm-preview-abcdef123456-f25.png",
            }
        ]
        with mock.patch.object(
            web_server.vibemotion_preview, "render_preview_stills", return_value=items
        ) as mocked:
            resp = await self.client.post(
                "/api/vibemotion/preview-stills",
                json={"frames": [25], "theme": "vox_magazine"},
            )
        self.assertEqual(resp.status, 200)
        body = await resp.json()
        self.assertEqual(body["items"], items)
        self.assertEqual(body["count"], 1)
        self.assertTrue(mocked.called)

    async def test_post_invalid_json_returns_400(self) -> None:
        resp = await self.client.post(
            "/api/vibemotion/preview-stills",
            data=b"{not-json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status, 400)
        body = await resp.json()
        self.assertIn("error", body)

    async def test_post_validation_error_maps_to_400(self) -> None:
        with mock.patch.object(
            web_server.vibemotion_preview,
            "render_preview_stills",
            side_effect=web_server.vibemotion_preview.PreviewValidationError("frames 必须是 1~6 个非负整数组成的数组。"),
        ):
            resp = await self.client.post("/api/vibemotion/preview-stills", json={"frames": [-3]})
        self.assertEqual(resp.status, 400)
        body = await resp.json()
        self.assertIn("非负整数", body["error"])

    async def test_post_render_error_maps_to_500(self) -> None:
        with mock.patch.object(
            web_server.vibemotion_preview,
            "render_preview_stills",
            side_effect=web_server.vibemotion_preview.PreviewRenderError("第 25 帧 Remotion 渲染失败：退出码 1"),
        ):
            resp = await self.client.post("/api/vibemotion/preview-stills", json={"frames": [25]})
        self.assertEqual(resp.status, 500)
        body = await resp.json()
        self.assertIn("Remotion", body["error"])

    async def test_get_serves_valid_png_and_404_for_missing(self) -> None:
        name = "vm-preview-abcdef123456-f25.png"
        (self.cache_dir / name).write_bytes(PNG_MAGIC + b"payload")

        ok = await self.client.get(f"/api/vibemotion/preview-stills/{name}")
        self.assertEqual(ok.status, 200)
        self.assertEqual(await ok.read(), PNG_MAGIC + b"payload")

        missing = await self.client.get("/api/vibemotion/preview-stills/vm-preview-abcdef123456-f99.png")
        self.assertEqual(missing.status, 404)
        body = await missing.json()
        self.assertIn("error", body)

    async def test_get_rejects_traversal_and_bad_extension(self) -> None:
        # 不含正斜杠的编码反斜杠 / 目录穿越可命中路由，由模块白名单返回 400
        for filename in ("..%5csecret.png", "vm-preview-abcdef123456-f1.jpg", "evil.png"):
            resp = await self.client.get(f"/api/vibemotion/preview-stills/{filename}")
            self.assertEqual(resp.status, 400, filename)
            body = await resp.json()
            self.assertIn("error", body)

        # 含正斜杠的编码路径可能被路由层拦截为 404，同样绝不泄露文件内容
        for url in (
            "/api/vibemotion/preview-stills/..%2f..%2fetc%2fpasswd",
            "/api/vibemotion/preview-stills/%2e%2e%2fvm-preview-abcdef123456-f1.png",
        ):
            resp = await self.client.get(url)
            self.assertIn(resp.status, (400, 404), url)


if __name__ == "__main__":
    unittest.main()
