#!/usr/bin/env python3
"""端到端纯 VibeMotion 分段原创编排器单元测试。"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from template_runner import (
    create_vibemotion_plan,
    regenerate_job_segment,
    run_vibemotion_job,
)
from vibemotion_render import JobStore

SEG1_TSX = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_CINEMA, easeSpring, sanitizeSvgId} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment01: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const p = easeSpring(segmentFrame, fps, SPRING_CINEMA);
  const gid = sanitizeSvgId('s1');
  return (
    <AbsoluteFill style={{background: theme.bg}}>
      <svg viewBox="0 0 1920 1080" width="1920" height="1080">
        <defs><linearGradient id={gid}><stop offset="0%" stopColor={theme.accent} /></linearGradient></defs>
        <polygon points="960,180 1240,740 680,740" fill={`url(#${gid})`} style={{transform: `scale(${0.8 + p * 0.2})`}} />
      </svg>
    </AbsoluteFill>
  );
};
export default Segment01;
"""

SEG2_TSX = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  return (
    <AbsoluteFill style={{background: theme.bg, display: 'grid', gridTemplateColumns: '1fr 1fr', perspective: 1000}}>
      {[0, 1].map((i) => {
        const s = easeSpring(segmentFrame, fps, SPRING_SNAPPY, staggerDelay(i, 5));
        return (
          <section key={i} style={{transform: `translate3d(0, ${(1 - s) * 80}px, 0)`}}>
            <h2>节点 {i + 1}</h2>
            <article><p>核心对比</p></article>
          </section>
        );
      })}
    </AbsoluteFill>
  );
};
export default Segment02;
"""

SEG2_REGEN_TSX = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_BOUNCE, easeSpring} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const s = easeSpring(segmentFrame, fps, SPRING_BOUNCE);
  return (
    <AbsoluteFill style={{background: theme.bg, display: 'flex', flexDirection: 'column', justifyContent: 'center'}}>
      <header style={{transform: `translateX(${(1 - s) * 100}px)`}}><h1>更新后的第二段</h1></header>
      <main><ul><li>要点一</li><li>要点二</li></ul></main>
    </AbsoluteFill>
  );
};
export default Segment02;
"""


class TemplateRunnerTests(unittest.TestCase):
    def test_plan_run_and_single_segment_regenerate(self) -> None:
        def mock_plan_llm(_sys: str, user: str) -> str:
            req = json.loads(user)
            concepts = [
                ("倾斜棱镜折射时间流", "左偏焦点与右侧留白", "光束曲线生长"),
                ("双栏拓扑信号矩阵", "对称双栏景深构图", "弹簧错峰上浮"),
            ]
            return json.dumps(
                {
                    "artBible": {"motif": "深度解析"},
                    "segments": [
                        {
                            "id": s["id"],
                            "title": f"第 {i + 1} 幕",
                            "transitionIn": "mask-wipe" if i == 0 else "zoom-through",
                            "assignedVisualConcept": concepts[i % 2][0],
                            "assignedComposition": concepts[i % 2][1],
                            "assignedMotion": concepts[i % 2][2],
                        }
                        for i, s in enumerate(req["segments"])
                    ],
                },
                ensure_ascii=False,
            )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            store = JobStore(tmp_path / "jobs")
            gen_dir = tmp_path / "generated"
            pub_dir = tmp_path / "public"
            out_dir = tmp_path / "out"

            script = "第一句开场设问。第二句展开机制。第三句深入对比。第四句给出结论。第五句升华收束。"
            job = create_vibemotion_plan(
                "博弈论入门",
                script_text=script,
                visual_style="vox_magazine",
                store=store,
                llm_client=mock_plan_llm,
            )
            self.assertEqual(job["status"], "planned")
            self.assertEqual(len(job["plan"]["segments"]), 2)

            cmds: list[list[str]] = []
            completed = run_vibemotion_job(
                job["jobId"],
                store=store,
                generated_dir=gen_dir,
                public_dir=pub_dir,
                out_dir=out_dir,
                llm_client=lambda _s, u: SEG1_TSX if '"id": "segment_01"' in u else SEG2_TSX,
                run_tsc=False,
                run_cmd=lambda cmd, _cwd: cmds.append(cmd),
            )
            self.assertEqual(completed["status"], "completed")
            self.assertTrue((pub_dir / "director_plan.json").is_file())
            self.assertEqual(len(completed["stills"]), 2)
            self.assertIsNotNone(completed["outputVideo"])

            # 单段重生成仅刷新 segment_02 静帧
            regen_cmds: list[list[str]] = []
            regen = regenerate_job_segment(
                job["jobId"],
                "segment_02",
                user_notes="改成要点列表",
                store=store,
                generated_dir=gen_dir,
                llm_client=lambda _s, _u: SEG2_REGEN_TSX,
                run_tsc=False,
                run_cmd=lambda cmd, _cwd: regen_cmds.append(cmd),
            )
            self.assertEqual(len(regen_cmds), 1)
            self.assertEqual(regen["still"]["segmentId"], "segment_02")
            self.assertIn("更新后的第二段", (gen_dir / "Segment_02.tsx").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
