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


if __name__ == "__main__":
    unittest.main()
