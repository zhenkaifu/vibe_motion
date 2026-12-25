#!/usr/bin/env python3
"""滑动视觉记忆账本与零素材安全门禁单元测试。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from segment_security_gate import (
    ALLOWED_IMPORTS,
    VisualMemoryLedger,
    validate_segment_imports_and_assets,
    validate_segment_sandbox_path,
)

VALID_TSX = """
import React from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import {SPRING_CINEMA, easeSpring, beatImpulse, sanitizeSvgId} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment01: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme, beatAccentFrames}) => {
  const p = easeSpring(segmentFrame, fps, SPRING_CINEMA);
  const pulse = beatImpulse(segmentFrame, beatAccentFrames);
  const gid = sanitizeSvgId('seg01-grad');
  return (
    <AbsoluteFill style={{background: theme.bg}}>
      <svg viewBox="0 0 1920 1080" width="1920" height="1080">
        <defs><linearGradient id={gid}><stop offset="0%" stopColor={theme.accent} /></linearGradient></defs>
        <circle cx={960} cy={540} r={120 + p * 60 + pulse * 10} fill={`url(#${gid})`} />
      </svg>
    </AbsoluteFill>
  );
};
export default Segment01;
"""


class SecurityGateTests(unittest.TestCase):
    def test_valid_segment_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "Segment_01.tsx"
            res = validate_segment_imports_and_assets(VALID_TSX, target_path=target, generated_root=root)
            self.assertTrue(res.passed, res.errors)
            self.assertEqual(res.errors, [])

    def test_blocks_non_whitelisted_import(self) -> None:
        bad = "import axios from 'axios';\n" + VALID_TSX
        res = validate_segment_imports_and_assets(bad)
        self.assertFalse(res.passed)
        self.assertTrue(any("axios" in e for e in res.errors))
        self.assertIn("../types", ALLOWED_IMPORTS)

    def test_blocks_static_file_and_media_tags(self) -> None:
        bad = VALID_TSX + "\nconst x = staticFile('foo.png'); const el = <img src='a.png' />;"
        res = validate_segment_imports_and_assets(bad)
        self.assertFalse(res.passed)
        self.assertTrue(any("staticFile" in e for e in res.errors))
        self.assertTrue(any("img" in e for e in res.errors))

    def test_blocks_external_url_and_dangerous_apis(self) -> None:
        bad = VALID_TSX + "\nconst u = 'https://evil.example/a.jpg'; fetch(u); eval('1');"
        res = validate_segment_imports_and_assets(bad)
        self.assertFalse(res.passed)
        self.assertTrue(any("URL" in e for e in res.errors))
        self.assertTrue(any("危险 API" in e for e in res.errors))

    def test_blocks_legacy_prefab_references(self) -> None:
        bad = VALID_TSX + "\n// VisualProps\n"
        res = validate_segment_imports_and_assets(bad)
        self.assertFalse(res.passed)
        self.assertTrue(any("VisualProps" in e for e in res.errors))

    def test_blocks_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "generated"
            root.mkdir()
            ok, err = validate_segment_sandbox_path(root / ".." / "escape.tsx", generated_root=root)
            self.assertFalse(ok)
            self.assertIn("路径穿越", err)

    def test_ledger_never_leaks_tsx_source(self) -> None:
        ledger = VisualMemoryLedger()
        ledger.record_segment(
            "segment_01",
            used_concept="倾斜玻璃棱镜 ```tsx const a = <div/>;``` 折射时间流",
            used_composition="左偏焦点 + 右侧大留白",
            used_motion="贝塞尔光束生长",
            dominant_elements=["prism", "<svg>bad</svg>"],
            ending_visual_state="右上角细金线收束",
        )
        summary = ledger.to_prompt_summary()
        serialized = str(summary)
        self.assertNotIn("<div", serialized)
        self.assertNotIn("```", serialized)
        self.assertEqual(summary["lastSegmentEndingCue"], "右上角细金线收束")
        self.assertTrue(summary["forbiddenPatterns"])


if __name__ == "__main__":
    unittest.main()
