import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import wave

MODULE_PATH = Path(__file__).with_name("generate.py")
SPEC = importlib.util.spec_from_file_location("generate", MODULE_PATH)
generate = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(generate)


class GenerateTests(unittest.TestCase):
    def test_sample_to_frame_uses_samples_not_bytes(self):
        self.assertEqual(generate.sample_to_frame(48_000), 30)
        self.assertEqual(generate.sample_to_frame(24_000), 15)

    def test_demo_storyboard_has_only_supported_scenes(self):
        storyboard = generate.demo_storyboard()
        self.assertEqual(len(storyboard["scenes"]), 4)
        self.assertTrue(all(scene["type"] in generate.SCENE_TYPES for scene in storyboard["scenes"]))

    def test_silent_timeline_is_contiguous(self):
        timeline = generate.create_silent_timeline(generate.demo_storyboard())
        cursor = 0
        for scene in timeline["scenes"]:
            self.assertEqual(scene["startFrame"], cursor)
            cursor += scene["durationInFrames"]
            self.assertLess(scene["audioEndFrame"], cursor)
        self.assertEqual(cursor, timeline["metadata"]["totalFrames"])
        self.assertTrue(timeline["subtitles"])

    def test_word_boundaries_restore_chinese_punctuation(self):
        words = [
            {"text": "人工智能", "startFrame": 0, "endFrame": 10},
            {"text": "的学习", "startFrame": 10, "endFrame": 20},
            {"text": "并不神秘", "startFrame": 20, "endFrame": 30},
        ]
        restored = generate.restore_punctuation(words, "人工智能的学习，并不神秘。")
        self.assertEqual([word["text"] for word in restored], ["人工智能", "的学习，", "并不神秘。"])

    def test_env_file_loads_without_overriding_terminal_values(self):
        path = generate.ROOT / "remotion" / "build" / "test-settings.env"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("DEEPSEEK_API_KEY=file-key\nDEEPSEEK_BASE_URL=https://example.com\n", encoding="utf-8")
        try:
            with patch.dict(generate.os.environ, {"DEEPSEEK_API_KEY": "terminal-key"}, clear=True):
                generate.load_env(path)
                self.assertEqual(generate.os.environ["DEEPSEEK_API_KEY"], "terminal-key")
                self.assertEqual(generate.os.environ["DEEPSEEK_BASE_URL"], "https://example.com")
        finally:
            path.unlink()

    def test_fallback_subtitles_cover_speech(self):
        storyboard = generate.demo_storyboard()
        scene = storyboard["scenes"][0]
        cues = generate.make_subtitles(scene, [], "zh-CN", 30, 150)
        self.assertGreater(len(cues), 1)
        self.assertEqual(cues[0]["startFrame"], 30)
        self.assertLessEqual(cues[-1]["endFrame"], 150)

    def test_sound_design_has_safe_defaults_and_clamped_cues(self):
        storyboard = generate.demo_storyboard()
        self.assertTrue(all(scene["sound"]["effects"] for scene in storyboard["scenes"]))
        sound = generate.validate_sound({
            "ambience": "unknown",
            "effects": [{"type": "chime", "at": 4, "intensity": 9, "pan": -4}],
        }, "hero")
        self.assertEqual(sound["ambience"], "curious")
        self.assertEqual(sound["effects"], [{"type": "chime", "at": 0.96, "intensity": 1.0, "pan": -0.8}])

    def test_soundscape_matches_timeline_duration(self):
        from pipeline.sound_design import create_soundscape

        timeline = {
            "metadata": {"fps": 30, "totalFrames": 60},
            "scenes": [{
                "id": "scene-01", "startFrame": 0, "durationInFrames": 60,
                "audioStartFrame": 10, "audioEndFrame": 45,
                "sound": {"ambience": "calm", "effects": [
                    {"type": "whoosh", "at": 0.0, "intensity": 0.6, "pan": 0.0},
                    {"type": "chime", "at": 0.5, "intensity": 0.7, "pan": 0.2},
                ]},
            }],
        }
        path = generate.ROOT / "remotion" / "build" / "test-soundscape.wav"
        try:
            config = create_soundscape(timeline, path)
            with wave.open(str(path), "rb") as audio:
                self.assertEqual(audio.getnchannels(), 2)
                self.assertEqual(audio.getframerate(), generate.SAMPLE_RATE)
                self.assertEqual(audio.getnframes(), 2 * generate.SAMPLE_RATE)
                self.assertTrue(any(audio.readframes(4800)))
            self.assertEqual(config["soundEffectCount"], 2)
            self.assertEqual(config["soundCues"][1]["frame"], 30)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
