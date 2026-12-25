#!/usr/bin/env python3
"""JSX 结构查重引擎与动效布局质检门禁单元测试。"""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from segment_quality_gate import (
    VisualMemoryLedger,
    check_motion_and_layout_hygiene,
    check_visual_novelty,
    extract_visual_fingerprint,
)

SEG_A = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_CINEMA, easeSpring} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment01: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const p = easeSpring(segmentFrame, fps, SPRING_CINEMA);
  return (
    <AbsoluteFill style={{background: theme.bg}}>
      <svg viewBox="0 0 1920 1080" width="1920" height="1080">
        <polygon points="960,200 1200,720 720,720" fill={theme.accent} style={{transform: `scale(${0.8 + p * 0.2})`}} />
        <path d="M 200 540 Q 960 220 1720 540" stroke={theme.accentSecondary} strokeDashoffset={500 * (1 - p)} fill="none" />
      </svg>
    </AbsoluteFill>
  );
};
export default Segment01;
"""

SEG_B_DIFFERENT = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const items = [0, 1, 2];
  return (
    <AbsoluteFill style={{background: theme.bg, display: 'grid', gridTemplateColumns: '1fr 1fr 1fr', perspective: 1200}}>
      {items.map((idx) => {
        const s = easeSpring(segmentFrame, fps, SPRING_SNAPPY, staggerDelay(idx, 5));
        return (
          <section key={idx} style={{transform: `translate3d(0, ${(1 - s) * 80}px, 0) rotateY(${(1 - s) * 18}deg)`}}>
            <h3>指标 {idx + 1}</h3>
            <article><p>精简要点</p></article>
          </section>
        );
      })}
    </AbsoluteFill>
  );
};
export default Segment02;
"""

SEG_LINEAR_OPACITY_ONLY = """
import React from 'react';
import {AbsoluteFill, interpolate} from 'remotion';
import type {SegmentRenderProps} from '../types';

export const BadSeg: React.FC<SegmentRenderProps> = ({segmentFrame, theme}) => {
  const op = interpolate(segmentFrame, [0, 30], [0, 1]);
  return (
    <AbsoluteFill style={{background: theme.bg, opacity: op}}>
      <div style={{background: 'rgba(0, 0, 0, 0.92)'}}>黑盒字幕</div>
    </AbsoluteFill>
  );
};
"""


class QualityGateTests(unittest.TestCase):
    def test_novelty_rejects_duplicate_and_accepts_distinct_segment(self) -> None:
        ledger = VisualMemoryLedger()
        fp_a = extract_visual_fingerprint(SEG_A)
        ledger.record_segment(
            "segment_01",
            used_concept="棱镜光束",
            used_composition="居中几何",
            used_motion="路径描绘",
            fingerprint=fp_a,
        )

        dup = check_visual_novelty(SEG_A, ledger, segment_id="segment_02")
        self.assertFalse(dup.passed)
        self.assertIn("segment_01", dup.feedback)

        distinct = check_visual_novelty(SEG_B_DIFFERENT, ledger, segment_id="segment_02")
        self.assertTrue(distinct.passed, distinct.errors)

    def test_hygiene_blocks_linear_opacity_only_and_black_box(self) -> None:
        bad = check_motion_and_layout_hygiene(SEG_LINEAR_OPACITY_ONLY)
        self.assertFalse(bad.passed)
        self.assertTrue(any("弹簧" in e for e in bad.errors))
        self.assertTrue(any("opacity" in e for e in bad.errors))
        self.assertTrue(any("黑盒" in e for e in bad.errors))

    def test_hygiene_passes_spring_geometric_segment(self) -> None:
        good = check_motion_and_layout_hygiene(SEG_A)
        self.assertTrue(good.passed, good.errors)


if __name__ == "__main__":
    unittest.main()
