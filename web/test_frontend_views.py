#!/usr/bin/env python3
"""VibeMotion 前端视图模块测试。"""
from __future__ import annotations

from pathlib import Path
import unittest

STATIC = Path(__file__).resolve().parent / "static"


class FrontendViewsTests(unittest.TestCase):
    def test_vm_views_exports_all_renderers_and_cache_busting(self) -> None:
        js = (STATIC / "vm_views.js").read_text(encoding="utf-8")
        for sym in (
            "VibeMotionViews",
            "renderThemes",
            "renderScriptWorkshop",
            "collectEditedScript",
            "renderPlanEditor",
            "collectEditedPlan",
            "renderProgressBoard",
            "renderStillsGallery",
            "renderJobsHistory",
            "?t=",
        ):
            self.assertIn(sym, js)


if __name__ == "__main__":
    unittest.main()
