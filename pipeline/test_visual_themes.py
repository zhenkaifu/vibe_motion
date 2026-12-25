#!/usr/bin/env python3
"""Python 端四套纯美学视觉主题 Token 单元测试。"""
from __future__ import annotations

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from visual_themes import (
    CANONICAL_THEME_IDS,
    THEME_TOKENS,
    canonical_theme_id,
    get_theme_tokens,
    list_visual_themes,
    resolve_visual_style,
)


class VisualThemesTests(unittest.TestCase):
    def test_exact_four_canonical_themes(self) -> None:
        expected = ("vox_magazine", "apple_minimal", "black_gold_cinema", "deep_space_tech")
        self.assertEqual(CANONICAL_THEME_IDS, expected)
        self.assertEqual(tuple(THEME_TOKENS.keys()), expected)
        themes = list_visual_themes()
        self.assertEqual([t["id"] for t in themes], list(expected))

    def test_theme_ids_match_remotion_themes_ts(self) -> None:
        ts_path = ROOT / "remotion" / "src" / "director" / "themes.ts"
        ts_text = ts_path.read_text(encoding="utf-8")
        for tid in CANONICAL_THEME_IDS:
            self.assertRegex(ts_text, rf"\b{re.escape(tid)}\b", f"remotion themes.ts 缺少 {tid}")

    def test_zero_template_or_archetype_coupling(self) -> None:
        banned_keys = {"archetype", "archetypes", "templateId", "slots", "sceneType", "component"}
        for tid in CANONICAL_THEME_IDS:
            token = get_theme_tokens(tid)
            for bk in banned_keys:
                self.assertNotIn(bk, token)
            for required in ("bg", "text", "accent", "accentSecondary", "typography", "narrativeTone", "motionRule"):
                self.assertIn(required, token)

    def test_legacy_aliases_and_auto_resolve(self) -> None:
        self.assertEqual(canonical_theme_id("vox-editorial"), "vox_magazine")
        self.assertEqual(canonical_theme_id("minimal-white"), "apple_minimal")
        self.assertEqual(canonical_theme_id("black-gold"), "black_gold_cinema")
        self.assertEqual(canonical_theme_id("cyber-studio"), "deep_space_tech")
        self.assertEqual(resolve_visual_style("unknown", domain="humanities"), "black_gold_cinema")
        self.assertEqual(resolve_visual_style("unknown", domain="math"), "apple_minimal")


if __name__ == "__main__":
    unittest.main()
