from pathlib import Path
import unittest
import wave

from pipeline.director import build_director_plan, clean_display, group_cues, verify_director_plan


class DirectorTests(unittest.TestCase):
    def test_sentence_boundaries_inside_one_subtitle_cue(self):
        words = [
            {"text": "先打比方。", "startFrame": 10, "endFrame": 35},
            {"text": "闭卷依靠记忆；", "startFrame": 40, "endFrame": 115},
            {"text": "开卷先查资料。", "startFrame": 120, "endFrame": 210},
            {"text": "所以更容易核对。", "startFrame": 215, "endFrame": 285},
        ]
        cues = [{"sceneId": "scene-01", "startFrame": 10, "endFrame": 285, "words": words}]
        groups = group_cues(cues, 30)
        self.assertGreaterEqual(len(groups), 2)
        self.assertEqual(groups[0][0]["startFrame"], 10)
        self.assertTrue(all(group[-1]["words"][-1]["text"].endswith(("。", "；")) for group in groups))

    def test_plan_is_contiguous_and_has_animation_events(self):
        timeline = {
            "metadata": {"title": "测试", "language": "zh-CN", "fps": 30, "totalFrames": 300},
            "scenes": [{
                "id": "scene-01", "type": "hero", "title": "测试", "subtitle": "完整句子",
                "startFrame": 0, "durationInFrames": 300,
                "audioStartFrame": 10, "audioEndFrame": 285,
                "sound": {"ambience": "curious", "effects": []}, "visual": {},
            }],
            "subtitles": [{
                "sceneId": "scene-01", "startFrame": 10, "endFrame": 285,
                "words": [
                    {"text": "第一句完整。", "startFrame": 10, "endFrame": 100},
                    {"text": "第二句也完整。", "startFrame": 110, "endFrame": 200},
                    {"text": "第三句收尾。", "startFrame": 210, "endFrame": 285},
                ],
            }],
        }
        plan = build_director_plan(timeline)
        self.assertEqual(verify_director_plan(plan, timeline), [])
        self.assertEqual(plan["shots"][-1]["startFrame"] + plan["shots"][-1]["durationInFrames"], 300)
        self.assertNotIn("musicSections", plan)
        self.assertTrue(all(shot["events"] for shot in plan["shots"]))
        self.assertTrue(all(shot["text"] == clean_display(shot["text"]) for shot in plan["shots"]))

    def test_animation_sfx_is_silent_before_the_event(self):
        from pipeline.sfx_design import create_animation_sfx

        plan = {
            "metadata": {"fps": 30, "totalFrames": 60},
            "shots": [{
                "id": "scene-01-shot-01", "sceneId": "scene-01", "startFrame": 0,
                "events": [{"name": "card-0", "frame": 15, "sound": "click", "intensity": 0.3, "pan": 0.0}],
            }],
        }
        path = Path(__file__).parent.parent / "remotion" / "build" / "test-animation-sfx.wav"
        try:
            config = create_animation_sfx(plan, path)
            self.assertEqual(config["soundCues"][0]["frame"], 15)
            self.assertFalse(config["hasSoundscape"])
            with wave.open(str(path), "rb") as audio:
                self.assertEqual(audio.getnframes(), 96_000)
                self.assertFalse(any(audio.readframes(12_000)))
                self.assertTrue(any(audio.readframes(24_000)))
        finally:
            path.unlink(missing_ok=True)


class AestheticDirectorGuardTests(unittest.TestCase):
    def _rich_timeline(self):
        sentences = [
            "你有没有发现一个反常的现象。",
            "百分之七十三的人高估了意志力。",
            "一边靠死撑自律，另一边靠环境设计。",
            "差距不在天赋而在反馈速度。",
            "第一步拆解最小行动单元。",
            "第二步把反馈压缩到十秒内。",
            "第三步让系统自动奖励好习惯。",
            "记住，好的机制比硬的意志更可靠。",
        ]
        words = []
        cursor = 10
        for s in sentences:
            words.append({"text": s, "startFrame": cursor, "endFrame": cursor + 85})
            cursor += 95
        total = cursor + 30
        return {
            "metadata": {
                "title": "自律机制美学测试", "language": "zh-CN", "fps": 30,
                "totalFrames": total, "visualStyle": "vox_magazine",
                "downbeatFrames": [20, 130, 240, 350, 460, 570, 680, 790],
                "beatFrames": list(range(10, total, 32)),
            },
            "scenes": [{
                "id": "scene-01", "type": "flow", "title": "习惯回路", "subtitle": "行为设计",
                "startFrame": 0, "durationInFrames": total,
                "audioStartFrame": 10, "audioEndFrame": total - 10,
                "sound": {"ambience": "curious", "effects": []},
                "visual": {"keywords": ["反馈", "自律", "机制"]},
            }],
            "subtitles": [{"sceneId": "scene-01", "startFrame": 10, "endFrame": total - 10, "words": words}],
        }

    def test_director_outputs_full_cinema_contract(self):
        from pipeline.director import (
            CAMERA_MOVES,
            CINEMA_TRANSITIONS,
            SHOT_ARCHETYPES,
            validate_aesthetic_plan,
        )

        timeline = self._rich_timeline()
        plan = build_director_plan(timeline)
        self.assertEqual(verify_director_plan(plan, timeline), [])
        self.assertEqual(validate_aesthetic_plan(plan), [])
        self.assertIn(plan["metadata"]["visualStyle"], ("vox_magazine", "apple_minimal", "black_gold_cinema", "deep_space_tech"))

        for idx, shot in enumerate(plan["shots"]):
            self.assertIn(shot["archetype"], SHOT_ARCHETYPES)
            self.assertIn(shot["transitionIn"], CINEMA_TRANSITIONS)
            self.assertIn(shot["cameraMove"], CAMERA_MOVES)
            self.assertIsInstance(shot["beatAccentFrames"], list)
            self.assertLessEqual(len(shot["beatAccentFrames"]), 3)
            self.assertTrue(all(0 <= f < shot["durationInFrames"] for f in shot["beatAccentFrames"]))
            if idx > 0:
                self.assertNotEqual(shot["archetype"], plan["shots"][idx - 1]["archetype"])

    def test_guard_detects_adjacent_repeat_and_overlong_density(self):
        from pipeline.director import validate_aesthetic_plan

        timeline = self._rich_timeline()
        plan = build_director_plan(timeline)
        if len(plan["shots"]) < 2:
            self.skipTest("镜头数不足 2")
        plan["shots"][1]["archetype"] = plan["shots"][0]["archetype"]
        plan["shots"][0]["visualPayload"]["headline"] = "超" * 60
        plan["shots"][0]["beatAccentFrames"] = [1, 3, 5, 7]
        errors = validate_aesthetic_plan(plan)
        joined = "\n".join(errors)
        self.assertIn("重复构图原型", joined)
        self.assertIn("密度预算", joined)
        self.assertIn("beatAccentFrames 过密", joined)


if __name__ == "__main__":
    unittest.main()
