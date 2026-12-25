#!/usr/bin/env python3
"""VibeMotion Studio 前端 HTML 骨架与入口 app.js 契约测试。"""
from __future__ import annotations

from pathlib import Path
import unittest

STATIC = Path(__file__).resolve().parent / "static"


class FrontendUiTests(unittest.TestCase):
    def test_index_html_zero_project_ip_residue_and_complete_core_ids(self) -> None:
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        for banned in ("ip-profiles", "ProjectLaunch", "pi-", "voice-clone", "mode-switcher"):
            self.assertNotIn(banned, html, f"index.html 存在旧版残留：{banned}")

        for req_id in (
            "vm-health-banner",
            "vm-health-retry-btn",
            "vm-apikey-alert",
            "vm-topic-input",
            "vm-theme-grid",
            "vm-bgm-select",
            "vm-generate-script-btn",
            "vm-script-workshop-panel",
            "vm-script-chat-history",
            "vm-script-chat-input",
            "vm-script-chat-send-btn",
            "vm-script-approve-btn",
            "vm-plan-panel",
            "vm-art-bible-card",
            "vm-segments-editor",
            "vm-progress-board",
            "vm-stills-gallery",
            "vm-video-player",
            "vm-jobs-history",
        ):
            self.assertIn(f'id="{req_id}"', html, f"index.html 缺少核心 DOM ID：{req_id}")

        # 确认脚本按顺序引入：vm_api.js -> vm_views.js -> app.js
        i_api = html.index("/vm_api.js")
        i_views = html.index("/vm_views.js")
        i_app = html.index("/app.js")
        self.assertTrue(i_api < i_views < i_app)

    def test_app_js_zero_project_ip_and_wires_script_and_video_flow(self) -> None:
        js = (STATIC / "app.js").read_text(encoding="utf-8")
        for banned in ("/api/ip-profiles", "/api/projects", "voice-clone", "pi-"):
            self.assertNotIn(banned, js)
        for required in ("checkHealth", "loadInitialResources", "createScript", "chatReviseScript", "approveScript", "createPlan", "startGenerate", "regenerateSegment"):
            self.assertIn(required, js)


if __name__ == "__main__":
    unittest.main()
