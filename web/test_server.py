#!/usr/bin/env python3
"""Web Server 路由与 Project IP 下线回归测试（内存路由器直测，零端口占用）。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(ROOT / "pipeline"))

from script_workshop import ScriptSessionStore
from server import VibeMotionRouter
from vibemotion_api import VibeMotionApiHandler
from vibemotion_render import JobStore


class WebServerRouterTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        tp = Path(self._tmp.name)
        api = VibeMotionApiHandler(
            job_store=JobStore(tp / "jobs"),
            script_store=ScriptSessionStore(tp / "scripts"),
            generated_dir=tp / "generated",
            public_dir=tp / "public",
            out_dir=tp / "out",
            async_jobs=False,
        )
        self.router = VibeMotionRouter(api)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_deprecated_project_ip_and_voice_clone_routes_return_404(self) -> None:
        for method, path in (
            ("GET", "/api/ip-profiles"),
            ("POST", "/api/ip-profiles"),
            ("GET", "/api/projects"),
            ("POST", "/api/projects/analyze"),
            ("POST", "/api/voice-clone/synthesize"),
            ("GET", "/api/voice-clone"),
            ("POST", "/api/voice/synthesize"),
            ("POST", "/api/voices/clone"),
            ("POST", "/api/clone-voice"),
        ):
            status, data = self.router.dispatch_json(method, path)
            self.assertEqual(status, 404, f"{method} {path} 应返回 404，实际 {status}")
            self.assertIn("下线", data["error"])

    def test_bgm_detail_and_script_delete_routes(self) -> None:
        st_list, data_list = self.router.dispatch_json("GET", "/api/bgm")
        self.assertEqual(st_list, 200)
        bgm_id = data_list["bgms"][0]["id"]

        st_one, data_one = self.router.dispatch_json("GET", f"/api/bgm/{bgm_id}")
        self.assertEqual(st_one, 200)
        self.assertEqual(data_one["bgm"]["id"], bgm_id)

        st_missing, _ = self.router.dispatch_json("GET", "/api/bgm/not_exist_bgm_id")
        self.assertEqual(st_missing, 404)

        # 脚本会话删除路由：非法 ID 400，不存在 404
        st_bad, _ = self.router.dispatch_json("DELETE", "/api/vibemotion/scripts/bad$id")
        self.assertEqual(st_bad, 400)
        st_none, _ = self.router.dispatch_json("DELETE", "/api/vibemotion/scripts/sess_not_exist")
        self.assertEqual(st_none, 404)

        # 含斜杠的穿越路径不会命中任何路由（404），且不会解析出文件
        st_trav, _ = self.router.dispatch_json("DELETE", "/api/vibemotion/scripts/..%2Fescape")
        self.assertEqual(st_trav, 404)
        self.assertIsNone(self.router.resolve_binary_file("/api/vibemotion/scripts/..%2Fescape/json")[0])

    def test_binary_resolution_blocks_traversal(self) -> None:
        for path in (
            "/api/vibemotion/jobs/..%2Fescape/stills/segment_01.png",
            "/api/vibemotion/jobs/vm_ok/stills/..%2F..%2Fjob.json.png",
            "/api/vibemotion/jobs/..%2Fescape/video",
            "/api/vibemotion/scripts/..%2Fescape/json",
            "/static/../../server.py",
        ):
            file_path, mime = self.router.resolve_binary_file(path)
            self.assertIsNone(file_path, f"{path} 不应解析出任何文件")
            self.assertEqual(mime, "")

    def test_health_themes_bgm_and_jobs_contracts(self) -> None:
        st_h, data_h = self.router.dispatch_json("GET", "/api/health")
        self.assertEqual(st_h, 200)
        self.assertIn("deepseekConfigured", data_h)

        st_t, data_t = self.router.dispatch_json("GET", "/api/themes")
        self.assertEqual(st_t, 200)
        self.assertEqual(len(data_t["themes"]), 4)

        st_b, data_b = self.router.dispatch_json("GET", "/api/bgm")
        self.assertEqual(st_b, 200)
        self.assertGreaterEqual(len(data_b["bgms"]), 4)

        st_j, data_j = self.router.dispatch_json("GET", "/api/vibemotion/jobs")
        self.assertEqual(st_j, 200)
        self.assertEqual(data_j["jobs"], [])

        st_s, data_s = self.router.dispatch_json("GET", "/api/vibemotion/scripts")
        self.assertEqual(st_s, 200)
        self.assertEqual(data_s["sessions"], [])


if __name__ == "__main__":
    unittest.main()
