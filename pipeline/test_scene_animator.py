#!/usr/bin/env python3
"""T20a：视觉主题 Token 与结构化 visualPayload 契约单元测试。"""
from __future__ import annotations

import json
import unittest

from pipeline.scene_animator import (
    ARCHETYPES,
    MAX_HEADLINE_WEIGHT,
    build_fallback_visual_payload,
    generate_bespoke_shot_animations,
    normalize_visual_payload,
    select_shot_archetype,
    text_weight,
    validate_visual_payload,
)
from pipeline.visual_themes import (
    CONCRETE_THEME_IDS,
    THEME_ALIASES,
    VALID_THEME_IDS,
    get_theme_tokens,
    list_visual_themes,
    resolve_visual_style,
)


class VisualThemeTokenTests(unittest.TestCase):
    def test_four_high_aesthetic_themes_exist_with_tokens(self):
        ids = {t["id"] for t in list_visual_themes()}
        for required in ("vox_magazine", "apple_minimal", "black_gold_cinema", "deep_space_tech"):
            self.assertIn(required, ids)
            tokens = get_theme_tokens(required)
            self.assertEqual(len(tokens["meshColors"]), 4)
            self.assertGreaterEqual(tokens["grainOpacity"], 0.0)
            self.assertLessEqual(tokens["grainOpacity"], 0.2)
            self.assertGreater(tokens["glassHighlight"], 0.5)
            self.assertIn("fontDisplay", tokens["typography"])
            self.assertGreater(tokens["contrastRatio"] if "contrastRatio" in tokens else 7.0, 4.5)

    def test_legacy_aliases_resolve_to_canonical_themes(self):
        for alias, target in THEME_ALIASES.items():
            self.assertIn(alias, VALID_THEME_IDS)
            result = resolve_visual_style(alias)
            self.assertEqual(result["resolvedStyle"], target)
            self.assertFalse(result["isAuto"])

    def test_unknown_style_falls_back_to_auto_matching(self):
        result = resolve_visual_style("not-a-theme", domain="technology")
        self.assertTrue(result["isAuto"])
        self.assertIn(result["resolvedStyle"], CONCRETE_THEME_IDS)
        self.assertIn("themeTokens", result)


class VisualPayloadTests(unittest.TestCase):
    def test_all_eight_archetypes_have_valid_payloads(self):
        text = "为什么只有 42% 的人能坚持下来？对比盲目努力，系统方法更有效。第一步拆解问题，第二步小步验证，第三步复盘迭代。本质上像水流穿过岩石。"
        for idx, arch in enumerate(ARCHETYPES):
            payload = build_fallback_visual_payload(arch, text, title="坚持的本质", seed_index=idx)
            self.assertEqual(validate_visual_payload(payload, arch), [], msg=f"archetype={arch} failed")
            self.assertLessEqual(text_weight(payload["headline"]), MAX_HEADLINE_WEIGHT + 1)
            self.assertNotIn("ConceptPill", json.dumps(payload))
            self.assertNotIn("<svg", json.dumps(payload).lower())
            if arch != "visual_metaphor":
                self.assertIsNone(payload["mediaBackdrop"])
                self.assertEqual(payload["motif"], "")

    def test_media_backdrop_only_allowed_on_visual_metaphor(self):
        payload = build_fallback_visual_payload("visual_metaphor", "心如止水", title="心境", seed_index=1)
        payload["mediaBackdrop"] = "assets/bg-zen.png"
        self.assertEqual(validate_visual_payload(payload, "visual_metaphor"), [])

        payload["mediaBackdrop"] = "../secret.env"
        self.assertTrue(validate_visual_payload(payload, "visual_metaphor"))

        for arch in ARCHETYPES:
            if arch == "visual_metaphor":
                continue
            bad = dict(payload, mediaBackdrop="assets/bg.png")
            self.assertTrue(validate_visual_payload(bad, arch))

    def test_normalize_strips_pill_and_svg_and_enforces_budget(self):
        raw = {
            "headline": "这是一个非常非常长的标题用来测试字数护栏是否真的会生效否则画面就会挤成一团完全失去留白",
            "cards": [{"title": f"卡片{i}", "detail": "很详细很长的说明文字" * 5} for i in range(8)],
            "ConceptPill": [{"text": "标签"}],
            "mediaBackdrop": "javascript:alert(1)",
        }
        norm = normalize_visual_payload(raw, "kinetic_hero", fallback_text="测试")
        self.assertEqual(validate_visual_payload(norm, "kinetic_hero"), [])
        self.assertNotIn("ConceptPill", norm)
        self.assertLessEqual(len(norm["cards"]), 4)
        self.assertIsNone(norm["mediaBackdrop"])

    def test_select_archetype_never_repeats_adjacent(self):
        prev = None
        for i in range(30):
            arch = select_shot_archetype("对比与选择", "compare", i, prev)
            self.assertNotEqual(arch, prev)
            prev = arch

    def test_generate_bespoke_payloads_offline(self):
        plan = {
            "metadata": {"title": "离线测试", "visualStyle": "vox_magazine", "language": "zh-CN"},
            "artDirection": {"domain": "general"},
            "shots": [
                {"id": f"s{i}", "sceneId": "sc1", "text": f"第 {i} 个观点：对比与验证 {i * 10}%", "startFrame": i * 90, "durationInFrames": 90}
                for i in range(6)
            ],
        }
        from unittest import mock
        with mock.patch.dict("os.environ", {"DEEPSEEK_API_KEY": ""}):
            stats = generate_bespoke_shot_animations(plan, {"scenes": [{"id": "sc1", "title": "测试", "type": "hero"}]}, model="unused")
        self.assertEqual(stats["totalShots"], 6)
        self.assertEqual(stats["generatedCount"], 6)
        self.assertFalse(stats["usedAi"])
        for i, shot in enumerate(plan["shots"]):
            self.assertEqual(validate_visual_payload(shot["visualPayload"], shot["archetype"]), [])
            if i > 0:
                self.assertNotEqual(shot["archetype"], plan["shots"][i - 1]["archetype"])


if __name__ == "__main__":
    unittest.main()
