#!/usr/bin/env python3
"""VibeMotion 前端 API 客户端模块测试。"""
from __future__ import annotations

from pathlib import Path
import unittest

STATIC = Path(__file__).resolve().parent / "static"


class FrontendApiTests(unittest.TestCase):
    def test_vm_api_exports_and_zero_legacy_endpoints(self) -> None:
        js = (STATIC / "vm_api.js").read_text(encoding="utf-8")
        self.assertIn("VibeMotionApi", js)
        for banned in ("/api/ip-profiles", "/api/projects", "/api/voice-clone"):
            self.assertNotIn(banned, js)
        for endpoint in (
            "/api/health",
            "/api/themes",
            "/api/bgm",
            "/api/vibemotion/scripts",
            "/api/vibemotion/plan",
            "/api/vibemotion/generate",
            "/api/vibemotion/jobs",
        ):
            self.assertIn(endpoint, js)
        for state in ("unknown", "error", "ready", "deepseekConfigured"):
            self.assertIn(state, js)


if __name__ == "__main__":
    unittest.main()
