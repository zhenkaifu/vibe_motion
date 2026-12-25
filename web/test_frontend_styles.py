#!/usr/bin/env python3
"""VibeMotion Studio 样式表零 pi-* 残留与核心状态选择器测试。"""
from __future__ import annotations

from pathlib import Path
import unittest

STATIC = Path(__file__).resolve().parent / "static"


class FrontendStylesTests(unittest.TestCase):
    def test_zero_pi_residue_and_required_selectors_present(self) -> None:
        css = (STATIC / "styles.css").read_text(encoding="utf-8")
        self.assertNotIn("pi-", css, "styles.css 不得残留任何 pi-* 选择器")
        for selector in (
            ".vm-theme-card",
            ".vm-badge-queued",
            ".vm-badge-generating",
            ".vm-badge-repairing",
            ".vm-badge-passed",
            ".vm-badge-failed",
            ".vm-stills-gallery",
            ".vm-still-frame",
            ".vm-regen-drawer",
            ".vm-script-split",
            ".vm-chat-history",
            "@media (max-width: 960px)",
        ):
            self.assertIn(selector, css, f"styles.css 缺少必要选择器：{selector}")


if __name__ == "__main__":
    unittest.main()
