#!/usr/bin/env python3
"""分段四重门禁自愈闭环与多段/单段重生成引擎单元测试。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from scene_animator import (
    compile_and_repair_segment,
    generate_all_segments,
    regenerate_single_segment,
)
from segment_codegen import SegmentGenerationError
from segment_security_gate import VisualMemoryLedger

GOOD_SEG_1 = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_CINEMA, easeSpring, beatImpulse, sanitizeSvgId} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment01: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme, beatAccentFrames}) => {
  const p = easeSpring(segmentFrame, fps, SPRING_CINEMA);
  const pulse = beatImpulse(segmentFrame, beatAccentFrames);
  const gid = sanitizeSvgId('g1');
  return (
    <AbsoluteFill style={{background: theme.bg}}>
      <svg viewBox="0 0 1920 1080" width="1920" height="1080">
        <defs><linearGradient id={gid}><stop offset="0%" stopColor={theme.accent} /></linearGradient></defs>
        <polygon points="960,180 1280,740 640,740" fill={`url(#${gid})`} style={{transform: `scale(${0.8 + p * 0.2 + pulse * 0.04})`}} />
      </svg>
    </AbsoluteFill>
  );
};
export default Segment01;
"""

GOOD_SEG_2 = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  return (
    <AbsoluteFill style={{background: theme.bg, display: 'grid', gridTemplateColumns: '1fr 1fr', perspective: 1000}}>
      {[0, 1].map((idx) => {
        const s = easeSpring(segmentFrame, fps, SPRING_SNAPPY, staggerDelay(idx, 6));
        return (
          <section key={idx} style={{transform: `translate3d(0, ${(1 - s) * 90}px, 0)`}}>
            <h2>节点 {idx + 1}</h2>
            <article><p>独立结构</p></article>
          </section>
        );
      })}
    </AbsoluteFill>
  );
};
export default Segment02;
"""

GOOD_SEG_2_REGEN = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_BOUNCE, easeSpring} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const s = easeSpring(segmentFrame, fps, SPRING_BOUNCE);
  return (
    <AbsoluteFill style={{background: theme.bg, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
      <header style={{transform: `translateX(${(1 - s) * 120}px)`}}>
        <h1>重生成视觉</h1>
      </header>
      <main><ul><li>对比项 A</li><li>对比项 B</li></ul></main>
    </AbsoluteFill>
  );
};
export default Segment02;
"""

BAD_SEG_SECURITY = """
import React from 'react';
import {AbsoluteFill, staticFile} from 'remotion';
import type {SegmentRenderProps} from '../types';
export const Segment01: React.FC<SegmentRenderProps> = () => <AbsoluteFill><img src={staticFile('x.png')} /></AbsoluteFill>;
export default Segment01;
"""


def _sample_plan() -> dict:
    return {
        "metadata": {"fps": 30, "width": 1920, "height": 1080, "totalFrames": 360, "visualStyle": "vox_magazine", "jobId": "job_t"},
        "artBible": {"themeId": "vox_magazine", "narrativeTone": "克制", "colorDirectives": "暖纸", "typographyRule": "衬线", "motionRule": "弹簧", "seed": 9},
        "segments": [
            {
                "id": "segment_01",
                "index": 0,
                "title": "开场",
                "startFrame": 0,
                "durationInFrames": 180,
                "transitionIn": "mask-wipe",
                "assignedVisualConcept": "棱镜折射",
                "assignedComposition": "居中几何",
                "assignedMotion": "弹簧缩放",
                "beatAccentFrames": [15, 60],
                "shots": [{"id": "s1", "startOffsetFrame": 0, "durationInFrames": 180, "text": "开场"}],
            },
            {
                "id": "segment_02",
                "index": 1,
                "title": "展开",
                "startFrame": 180,
                "durationInFrames": 180,
                "transitionIn": "zoom-through",
                "assignedVisualConcept": "双栏节点透视",
                "assignedComposition": "双栏网格",
                "assignedMotion": "错峰上浮",
                "beatAccentFrames": [20, 80],
                "shots": [{"id": "s2", "startOffsetFrame": 0, "durationInFrames": 180, "text": "展开"}],
            },
        ],
    }


class SceneAnimatorTests(unittest.TestCase):
    def test_self_healing_recovers_from_security_failure(self) -> None:
        plan = _sample_plan()
        ledger = VisualMemoryLedger()
        attempts = {"n": 0}

        def mock_llm(_sys: str, user: str) -> str:
            attempts["n"] += 1
            if attempts["n"] == 1:
                return BAD_SEG_SECURITY
            self.assertIn("staticFile", user)
            return GOOD_SEG_1

        with tempfile.TemporaryDirectory() as tmp:
            res = compile_and_repair_segment(
                plan["segments"][0],
                plan["artBible"],
                ledger,
                generated_dir=Path(tmp),
                llm_client=mock_llm,
                run_tsc=False,
            )
            self.assertEqual(res["attempts"], 2)
            self.assertTrue((Path(tmp) / "Segment_01.tsx").is_file())

    def test_exhausted_retries_deletes_bad_file_and_raises_segment_error(self) -> None:
        plan = _sample_plan()
        ledger = VisualMemoryLedger()

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SegmentGenerationError) as ctx:
                compile_and_repair_segment(
                    plan["segments"][0],
                    plan["artBible"],
                    ledger,
                    generated_dir=Path(tmp),
                    llm_client=lambda _s, _u: BAD_SEG_SECURITY,
                    run_tsc=False,
                    max_retries=2,
                )
            self.assertEqual(ctx.exception.segment_id, "segment_01")
            self.assertFalse((Path(tmp) / "Segment_01.tsx").exists())

    def test_generate_all_and_regenerate_single_preserves_other_segments(self) -> None:
        plan = _sample_plan()
        statuses: list[tuple[str, str]] = []

        def mock_all(_sys: str, user: str) -> str:
            return GOOD_SEG_1 if '"id": "segment_01"' in user else GOOD_SEG_2

        with tempfile.TemporaryDirectory() as tmp:
            gen_dir = Path(tmp)
            out = generate_all_segments(
                plan,
                generated_dir=gen_dir,
                llm_client=mock_all,
                run_tsc=False,
                on_segment_status=lambda sid, st, _d: statuses.append((sid, st)),
            )
            self.assertEqual(out["segmentIds"], ["segment_01", "segment_02"])
            self.assertIn(("segment_01", "passed"), statuses)
            self.assertIn(("segment_02", "passed"), statuses)
            seg1_before = (gen_dir / "Segment_01.tsx").read_text(encoding="utf-8")

            regen = regenerate_single_segment(
                plan,
                "segment_02",
                user_notes="改成纵向列表对比",
                generated_dir=gen_dir,
                llm_client=lambda _s, _u: GOOD_SEG_2_REGEN,
                run_tsc=False,
            )
            self.assertEqual(regen["segmentId"], "segment_02")
            self.assertEqual((gen_dir / "Segment_01.tsx").read_text(encoding="utf-8"), seg1_before)
            self.assertIn("重生成视觉", (gen_dir / "Segment_02.tsx").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
