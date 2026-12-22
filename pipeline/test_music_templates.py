#!/usr/bin/env python3
"""音乐分析、模版生成与强拍对齐时间轴的回归测试。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from music_analysis import next_downbeat_after, snap_to_nearest_beat
from music_library import BGM_INDEX_PATH, _load_index, _save_index, ensure_preset_bgms, save_uploaded_bgm
from skill_library import delete_skill, extract_template_and_skill_from_video, get_skill, get_skill_markdown_path
from template_engine import (
    create_template_from_music,
    delete_template,
    ensure_starter_templates,
    get_template,
    swap_template_bgm,
)
from template_runner import _fallback_templated_storyboard, create_beat_aligned_timeline
from vocal_separator import separate_accompaniment


class MusicTemplatesTest(unittest.TestCase):
    def test_preset_bgms_and_real_bpm_detection(self) -> None:
        bgms = ensure_preset_bgms()
        by_id = {b["id"]: b for b in bgms}
        self.assertIn("preset-tech-pulse", by_id)
        self.assertIn("preset-cinematic-gold", by_id)
        # 116 BPM 合成曲检测应在合理范围内
        tech_bpm = by_id["preset-tech-pulse"]["analysis"]["bpm"]
        self.assertTrue(110.0 <= tech_bpm <= 124.0, f"unexpected tech bpm={tech_bpm}")
        # 86 BPM 史诗曲检测应在合理范围内
        gold_bpm = by_id["preset-cinematic-gold"]["analysis"]["bpm"]
        self.assertTrue(80.0 <= gold_bpm <= 92.0, f"unexpected gold bpm={gold_bpm}")
        self.assertGreaterEqual(len(by_id["preset-tech-pulse"]["analysis"]["sections"]), 4)
        self.assertEqual(len(by_id["preset-tech-pulse"]["analysis"]["waveform"]), 180)

    def test_starter_templates_and_custom_template_lifecycle(self) -> None:
        templates = ensure_starter_templates()
        self.assertGreaterEqual(len(templates), 4)

        tpl = create_template_from_music(
            bgm_id="preset-minimal-math",
            topic_direction="量子力学与概率波直觉",
            name="测试量子模版",
            scene_count=4,
            use_ai=False,
        )
        try:
            self.assertEqual(tpl["name"], "测试量子模版")
            self.assertEqual(len(tpl["slots"]), 4)
            self.assertEqual(tpl["slots"][0]["sceneType"], "hero")
            self.assertEqual(tpl["slots"][-1]["sceneType"], "text")
            # 相邻幕构图不重复
            comps = [s["composition"] for s in tpl["slots"]]
            for prev, curr in zip(comps, comps[1:]):
                self.assertNotEqual(prev, curr)
            loaded = get_template(tpl["id"])
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["id"], tpl["id"])
        finally:
            self.assertTrue(delete_template(tpl["id"]))
            self.assertIsNone(get_template(tpl["id"]))

    def test_beat_aligned_timeline_snaps_to_downbeats(self) -> None:
        templates = ensure_starter_templates()
        tpl = templates[0]
        sb = _fallback_templated_storyboard(tpl, "测试主题：神经网络为什么能收敛", "zh-CN")
        timeline = create_beat_aligned_timeline(sb, tpl, voice="zh-CN-YunxiNeural", rate="+0%", no_audio=True)

        self.assertTrue(timeline["metadata"]["hasBgm"])
        self.assertEqual(timeline["metadata"]["templateId"], tpl["id"])
        self.assertEqual(len(timeline["scenes"]), len(tpl["slots"]))
        # 验证每幕连续衔接、带节拍对齐元数据，且绝不出现超过 1 秒的无声空尾
        cursor = 0
        fps = timeline["metadata"]["fps"]
        for idx, scene in enumerate(timeline["scenes"]):
            self.assertEqual(scene["startFrame"], cursor)
            self.assertTrue(scene["beatAlignment"]["snappedToDownbeat"])
            scene_end = scene["startFrame"] + scene["durationInFrames"]
            silent_tail_sec = (scene_end - scene["audioEndFrame"]) / fps
            max_allowed = 1.05 if idx == len(timeline["scenes"]) - 1 else 0.78
            self.assertLessEqual(silent_tail_sec, max_allowed, f"{scene['id']} silent tail too long: {silent_tail_sec:.2f}s")
            cursor += scene["durationInFrames"]

    def test_beat_helper_functions(self) -> None:
        self.assertEqual(snap_to_nearest_beat(2.05, [0.0, 1.0, 2.0, 3.0]), 2.0)
        self.assertEqual(next_downbeat_after(4.1, [0.0, 2.0, 4.0, 6.0], 0.5), 6.0)
        # 超出曲长时按小节周期自然延展
        self.assertEqual(next_downbeat_after(7.1, [0.0, 2.0, 4.0, 6.0], 0.5), 8.0)

    def test_extract_template_and_drawing_skill_from_sample_video(self) -> None:
        sample_mp4 = Path(__file__).resolve().parents[1] / "remotion" / "out" / "dao-black-gold-generative.mp4"
        if not sample_mp4.exists():
            self.skipTest("sample mp4 not available")
        out = extract_template_and_skill_from_video(
            sample_mp4,
            title="测试黑金样片拆解",
            user_notes="学习黑金水墨涂抹与留白构图",
            bgm_override_id="preset-cinematic-gold",
            use_ai=False,
        )
        tpl = out["template"]
        skill = out["skill"]
        try:
            self.assertEqual(tpl["skillId"], skill["id"])
            self.assertIn("svgCraftPrompt", skill["artTechnique"])
            self.assertGreater(len(skill["artTechnique"]["svgCraftPrompt"]), 40)
            self.assertGreaterEqual(len(skill["metrics"]["palette"]), 4)
            self.assertGreater(len(out["analysis"]["previewUrls"]), 0)
            md_path = get_skill_markdown_path(skill["id"])
            self.assertIsNotNone(md_path)
            md_text = md_path.read_text(encoding="utf-8")
            self.assertIn("SVG 绘画指令", md_text)
            self.assertIsNotNone(get_skill(skill["id"]))

            # 验证一键替换 BGM 后仍保留 Skill 且更新节拍
            swapped = swap_template_bgm(tpl["id"], "preset-tech-pulse")
            self.assertEqual(swapped["bgm"]["id"], "preset-tech-pulse")
            self.assertEqual(swapped["skillId"], skill["id"])
        finally:
            delete_template(tpl["id"])
            delete_skill(skill["id"])
            ref_bgm_id = f"refbgm-{out['analysis']['refId']}"
            idx = _load_index()
            entry = idx.pop(ref_bgm_id, None)
            if entry:
                _save_index(idx)
                for p in (entry.get("path"), entry.get("originalPath")):
                    if p and Path(p).exists():
                        Path(p).unlink()

    def test_spectral_accompaniment_separation_suppresses_center_vocal(self) -> None:
        sr = 44100
        t = np.arange(sr * 3, dtype=np.float32) / sr
        # 构造测试混音：80Hz 中置底鼓贝斯 + 900Hz 中置人声 + 左右声道宽声场伴奏
        bass = 0.25 * np.sin(2.0 * np.pi * 80.0 * t)
        vocal = 0.45 * np.sin(2.0 * np.pi * 900.0 * t)
        pad_l = 0.20 * np.sin(2.0 * np.pi * 440.0 * t)
        pad_r = 0.20 * np.sin(2.0 * np.pi * 554.37 * t + 1.1)
        stereo = np.stack([bass + vocal + pad_l, bass + vocal + pad_r], axis=1)
        pcm = np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16)

        with tempfile.TemporaryDirectory() as tmp:
            src_wav = Path(tmp) / "mix.wav"
            out_wav = Path(tmp) / "acc.wav"
            orig_wav = Path(tmp) / "orig.wav"
            with wave.open(str(src_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())

            info = separate_accompaniment(src_wav, out_wav, engine="spectral", keep_original_wav=orig_wav)
            self.assertEqual(info["engine"], "spectral")
            self.assertFalse(info["isMonoSource"])
            self.assertGreaterEqual(info["vocalReductionDb"], 8.0)
            self.assertTrue(out_wav.exists() and orig_wav.exists())

            # 也验证视频上传入口直接分离纯伴奏并分析
            sample_mp4 = Path(__file__).resolve().parents[1] / "remotion" / "out" / "rag-deepseek-soundscape.mp4"
            if sample_mp4.exists():
                entry = save_uploaded_bgm(
                    sample_mp4.name,
                    sample_mp4.read_bytes(),
                    title="测试视频伴奏分离",
                    separate_vocals=True,
                    engine="spectral",
                )
                try:
                    self.assertTrue(entry["isAccompaniment"])
                    self.assertEqual(entry["sourceType"], "video")
                    self.assertGreater(entry["separation"]["vocalReductionDb"], 5.0)
                    self.assertGreater(entry["analysis"]["bpm"], 60.0)
                    self.assertTrue(entry["originalPath"] and Path(entry["originalPath"]).exists())
                finally:
                    # 清理测试条目与临时文件，不污染用户 BGM 列表
                    idx = _load_index()
                    idx.pop(entry["id"], None)
                    _save_index(idx)
                    for p in (entry["path"], entry.get("originalPath")):
                        if p and Path(p).exists():
                            Path(p).unlink()


if __name__ == "__main__":
    unittest.main()
