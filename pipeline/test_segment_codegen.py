#!/usr/bin/env python3
"""分段原生 TSX 代码生成、独立 TS 检查与注册表装配器单元测试。"""
from __future__ import annotations

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from segment_codegen import (
    MissingApiKeyError,
    build_segment_prompts,
    clean_generated_segments_dir,
    generate_segment_tsx,
    segment_id_to_component_name,
    segment_id_to_filename,
    write_segment_registry,
)


class SegmentCodegenTests(unittest.TestCase):
    def test_missing_api_key_raises_chinese_guidance(self) -> None:
        seg = {
            "id": "segment_01",
            "index": 0,
            "title": "开场",
            "durationInFrames": 180,
            "assignedVisualConcept": "棱镜折射",
            "assignedComposition": "左偏焦点",
            "assignedMotion": "路径生长",
            "beatAccentFrames": [15, 60],
            "shots": [{"id": "s1", "startOffsetFrame": 0, "durationInFrames": 180, "text": "测试"}],
        }
        bible = {"themeId": "vox_magazine", "narrativeTone": "克制", "colorDirectives": "暖纸", "typographyRule": "衬线", "motionRule": "弹簧", "seed": 1}
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False), patch(
            "segment_codegen.load_dotenv_key", return_value=""
        ):
            with self.assertRaises(MissingApiKeyError) as ctx:
                generate_segment_tsx(seg, bible, {"completedSegments": [], "forbiddenPatterns": []})
            self.assertIn("DEEPSEEK_API_KEY", str(ctx.exception))

    def test_prompt_injects_only_summary_no_source_code(self) -> None:
        seg = {
            "id": "segment_02",
            "index": 1,
            "title": "展开",
            "durationInFrames": 180,
            "assignedVisualConcept": "脉冲波纹",
            "assignedComposition": "对角张力",
            "assignedMotion": "弹簧推进",
            "beatAccentFrames": [12, 48],
            "shots": [{"id": "s2", "startOffsetFrame": 0, "durationInFrames": 180, "text": "展开内容"}],
        }
        bible = {"themeId": "deep_space_tech", "narrativeTone": "冷峻", "colorDirectives": "深空", "typographyRule": "无衬线", "motionRule": "弹簧", "seed": 42}
        ledger_summary = {
            "completedSegments": [{"segmentId": "segment_01", "usedConcept": "棱镜"}],
            "lastSegmentEndingCue": "光束收束",
            "forbiddenPatterns": ["禁止再次使用棱镜"],
        }
        sys_p, usr_p = build_segment_prompts(seg, bible, ledger_summary, user_notes="加强对比度")
        self.assertIn("Segment02", sys_p)
        self.assertIn("加强对比度", usr_p)
        self.assertIn("禁止再次使用棱镜", usr_p)

    def test_clean_and_write_segment_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gen_dir = Path(tmp)
            (gen_dir / "Segment_99.tsx").write_text("// old", encoding="utf-8")
            clean_generated_segments_dir(gen_dir)
            self.assertFalse((gen_dir / "Segment_99.tsx").exists())
            self.assertTrue((gen_dir / "index.ts").exists())

            idx = write_segment_registry(["segment_01", "segment_02"], generated_dir=gen_dir)
            text = idx.read_text(encoding="utf-8")
            self.assertIn("import Segment01 from './Segment_01';", text)
            self.assertIn("import Segment02 from './Segment_02';", text)
            self.assertIn("'segment_01': Segment01,", text)
            self.assertIn("export function getGeneratedSegment", text)
            self.assertEqual(segment_id_to_component_name("segment_01"), "Segment01")
            self.assertEqual(segment_id_to_filename("segment_01"), "Segment_01.tsx")


if __name__ == "__main__":
    unittest.main()
