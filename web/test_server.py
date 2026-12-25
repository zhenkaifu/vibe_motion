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
        ):
            status, data = self.router.dispatch_json(method, path)
            self.assertEqual(status, 404, f"{method} {path} 应返回 404，实际 {status}")
            self.assertIn("下线", data["error"])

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
