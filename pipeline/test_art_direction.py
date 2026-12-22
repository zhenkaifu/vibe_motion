import unittest

from pipeline.art_direction import ensure_storyboard_art, infer_domain, normalize_direction, validate_art
from pipeline.generate import demo_storyboard, validate_storyboard


class ArtDirectionTests(unittest.TestCase):
    def test_demo_has_original_art_and_global_direction(self):
        storyboard = demo_storyboard()
        self.assertIn("artDirection", storyboard)
        self.assertTrue(all(scene["art"]["elements"] for scene in storyboard["scenes"]))
        self.assertGreaterEqual(len({scene["art"]["composition"] for scene in storyboard["scenes"]}), 3)

    def test_humanities_are_paintings_not_diagrams(self):
        storyboard = demo_storyboard()
        storyboard["title"] = "道可道，非常道"
        storyboard["artDirection"] = {"domain": "general"}
        for scene in storyboard["scenes"]:
            scene["art"] = {
                "medium": "diagram", "composition": "left", "camera": "push", "motif": "圆圈",
                "elements": [{"kind": "circle", "cx": 100, "cy": 100, "r": 40}],
            }
        ensure_storyboard_art(storyboard)
        self.assertEqual(storyboard["artDirection"]["domain"], "humanities")
        self.assertTrue(all(scene["art"]["medium"] == "painting" for scene in storyboard["scenes"]))
        self.assertTrue(all(any(element["kind"] == "path" for element in scene["art"]["elements"]) for scene in storyboard["scenes"]))
        self.assertNotEqual(storyboard["scenes"][0]["art"]["composition"], storyboard["scenes"][1]["art"]["composition"])

    def test_math_is_geometry_and_rejects_markup(self):
        self.assertEqual(infer_domain("用集合解释数学"), "math")
        art = validate_art({
            "medium": "painting", "composition": "center", "camera": "push",
            "elements": [
                {"kind": "path", "d": "M0 0 <script>alert(1)</script>"},
                {"kind": "line", "x1": 0, "y1": 0, "x2": 100, "y2": 100},
                {"kind": "text", "content": "A ∪ B", "x": 100, "y": 200},
            ],
        }, 0, "math")
        self.assertEqual(art["medium"], "geometry")
        self.assertTrue(all("<script>" not in element.get("d", "") for element in art["elements"]))

    def test_generated_seed_is_bounded(self):
        direction = normalize_direction(None, "测试")
        self.assertGreaterEqual(direction["seed"], 1)
        self.assertLessEqual(direction["seed"], 999_999)

    def test_storyboard_validation_preserves_model_art(self):
        storyboard = validate_storyboard({
            "title": "集合入门", "language": "zh-CN",
            "artDirection": {"domain": "math", "thesis": "重叠的圆", "motif": "集合"},
            "scenes": [{
                "type": "hero", "title": "集合", "subtitle": "元素的组合", "narration": "集合把具有共同特征的元素放在一起。",
                "visual": {"symbol": "generic", "keywords": ["集合"]},
                "art": {
                    "medium": "geometry", "composition": "right", "camera": "pull", "motif": "两个重叠集合",
                    "elements": [
                        {"kind": "circle", "cx": 250, "cy": 250, "r": 120, "style": "stroke"},
                        {"kind": "circle", "cx": 420, "cy": 250, "r": 120, "style": "stroke"},
                        {"kind": "text", "content": "A ∩ B", "x": 335, "y": 260},
                    ],
                },
            }],
        })
        self.assertEqual(storyboard["scenes"][0]["art"]["motif"], "两个重叠集合")
        self.assertEqual(len(storyboard["scenes"][0]["art"]["elements"]), 3)
        self.assertEqual(storyboard["scenes"][0]["art"]["camera"], "pull")


if __name__ == "__main__":
    unittest.main()
