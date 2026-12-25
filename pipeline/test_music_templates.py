#!/usr/bin/env python3
"""纯 BGM 音乐库、节拍分析与伴奏分离回归测试（零视觉模板耦合）。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from music_analysis import next_downbeat_after, snap_to_nearest_beat
from music_library import (
    _load_index,
    _save_index,
    ensure_preset_bgms,
    get_bgm,
    list_bgms,
    resolve_bgm_path,
    save_uploaded_bgm,
)
from vocal_separator import separate_accompaniment


class PureBgmLibraryTest(unittest.TestCase):
    def test_preset_bgms_and_real_bpm_detection(self) -> None:
        bgms = ensure_preset_bgms()
        by_id = {b["id"]: b for b in bgms}
        self.assertIn("preset-tech-pulse", by_id)
        self.assertIn("preset-cinematic-gold", by_id)
        tech_bpm = by_id["preset-tech-pulse"]["analysis"]["bpm"]
        self.assertTrue(110.0 <= tech_bpm <= 124.0, f"unexpected tech bpm={tech_bpm}")
        gold_bpm = by_id["preset-cinematic-gold"]["analysis"]["bpm"]
        self.assertTrue(80.0 <= gold_bpm <= 92.0, f"unexpected gold bpm={gold_bpm}")
        self.assertGreaterEqual(len(by_id["preset-tech-pulse"]["analysis"]["sections"]), 4)
        self.assertEqual(len(by_id["preset-tech-pulse"]["analysis"]["waveform"]), 180)

    def test_bgm_entries_have_zero_visual_slot_coupling(self) -> None:
        bgms = ensure_preset_bgms()
        self.assertTrue(bgms)
        forbidden_keys = {"slots", "visualSlots", "sceneType", "archetype", "templateId", "composition"}
        for entry in bgms:
            for fk in forbidden_keys:
                self.assertNotIn(fk, entry, f"BGM 条目不应耦合视觉槽位字段：{fk}")
            self.assertIsNotNone(resolve_bgm_path(entry))
            fetched = get_bgm(entry["id"])
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched["id"], entry["id"])
        self.assertGreaterEqual(len(list_bgms()), 4)

    def test_legacy_visual_template_dirs_are_empty(self) -> None:
        leftovers = [
            str(p)
            for d in ("templates/library", "templates/references")
            if (ROOT / d).exists()
            for p in (ROOT / d).rglob("*")
            if p.is_file() and p.name != ".gitkeep"
        ]
        self.assertEqual(leftovers, [], f"旧版预制视觉模板/参考缓存未清空：{leftovers}")

    def test_beat_helper_functions(self) -> None:
        self.assertEqual(snap_to_nearest_beat(2.05, [0.0, 1.0, 2.0, 3.0]), 2.0)
        self.assertEqual(next_downbeat_after(4.1, [0.0, 2.0, 4.0, 6.0], 0.5), 6.0)
        self.assertEqual(next_downbeat_after(7.1, [0.0, 2.0, 4.0, 6.0], 0.5), 8.0)

    def test_spectral_accompaniment_separation_suppresses_center_vocal(self) -> None:
        sr = 44100
        t = np.arange(sr * 3, dtype=np.float32) / sr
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

            sample_mp4 = ROOT / "remotion" / "out" / "rag-deepseek-soundscape.mp4"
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
                    idx = _load_index()
                    idx.pop(entry["id"], None)
                    _save_index(idx)
                    for p in (entry["path"], entry.get("originalPath")):
                        if p and Path(p).exists():
                            Path(p).unlink()


if __name__ == "__main__":
    unittest.main()
