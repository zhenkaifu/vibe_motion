#!/usr/bin/env python3
"""端到端分段原创生成集成测试（脚本对话审查 -> 总纲规划 -> 3 段原生 TSX + 四重门禁 -> 单段重生成）。"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))

from director import verify_director_plan
from scene_animator import generate_all_segments, regenerate_single_segment
from script_workshop import (
    ScriptSessionStore,
    approve_script_session,
    create_script_session,
    revise_script_with_chat,
)
from segment_quality_gate import (
    VisualMemoryLedger,
    check_motion_and_layout_hygiene,
    check_visual_novelty,
    extract_visual_fingerprint,
    validate_segment_imports_and_assets,
)
from template_runner import create_vibemotion_plan
from vibemotion_render import JobStore

GENERATED_DIR = ROOT / "remotion" / "src" / "director" / "generated"

SEG2_ALT_TSX = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_BOUNCE, easeSpring} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';

export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme, segment}) => {
  const s = easeSpring(segmentFrame, fps, SPRING_BOUNCE);
  return (
    <AbsoluteFill style={{background: theme.bgGradient, display: 'flex', flexDirection: 'column', justifyContent: 'center', padding: '0 180px'}}>
      <header style={{transform: `translate3d(${(1 - s) * 120}px, 0, 0)`}}>
        <h1>{segment.title} · 重生成版</h1>
      </header>
      <main>
        <ul>
          <li>全新纵向对比骨架</li>
          <li>零历史模板复制</li>
        </ul>
      </main>
    </AbsoluteFill>
  );
};
export default Segment02;
"""


class E2ESegmentedPipelineTests(unittest.TestCase):
    def test_default_three_generated_segments_pass_all_static_gates(self) -> None:
        ledger = VisualMemoryLedger()
        plan = json.loads((ROOT / "remotion" / "public" / "director_plan.json").read_text(encoding="utf-8"))
        self.assertEqual(verify_director_plan(plan), [])
        self.assertEqual(len(plan["segments"]), 3)

        for idx, seg in enumerate(plan["segments"], start=1):
            tsx_path = GENERATED_DIR / f"Segment_{idx:02d}.tsx"
            self.assertTrue(tsx_path.is_file(), f"缺少默认原生组件：{tsx_path}")
            code = tsx_path.read_text(encoding="utf-8")

            sec = validate_segment_imports_and_assets(code, target_path=tsx_path, generated_root=GENERATED_DIR)
            self.assertTrue(sec.passed, f"{seg['id']} 安全门禁失败：{sec.errors}")

            nov = check_visual_novelty(code, ledger, segment_id=seg["id"])
            self.assertTrue(nov.passed, f"{seg['id']} 去重门禁失败：{nov.errors}")

            hyg = check_motion_and_layout_hygiene(code)
            self.assertTrue(hyg.passed, f"{seg['id']} 动效布局门禁失败：{hyg.errors}")

            fp = extract_visual_fingerprint(code)
            ledger.record_segment(
                seg["id"],
                used_concept=seg["assignedVisualConcept"],
                used_composition=seg["assignedComposition"],
                used_motion=seg["assignedMotion"],
                fingerprint=fp,
            )

    def test_full_e2e_script_chat_plan_generate_and_single_regen(self) -> None:
        seg1_src = (GENERATED_DIR / "Segment_01.tsx").read_text(encoding="utf-8")
        seg2_src = (GENERATED_DIR / "Segment_02.tsx").read_text(encoding="utf-8")
        seg3_src = (GENERATED_DIR / "Segment_03.tsx").read_text(encoding="utf-8")

        def stub_llm(sys_p: str, user_p: str) -> str:
            if "科普视频编剧" in sys_p and "latestUserFeedback" not in user_p:
                return json.dumps(
                    {
                        "assistantReply": "已生成三段初版脚本，请审查。",
                        "script": {
                            "title": "秩序与涌现",
                            "hook": "简单规则如何涌现复杂秩序？",
                            "summary": "三幕拆解复杂系统。",
                            "sections": [
                                {"id": "sec_01", "title": "开场", "narration": "为什么最复杂的秩序往往诞生于最简单的底层规则？当我们把一束白光拆解成三道时间流，隐藏的规律开始显现。这一幕将带你从直觉切入底层世界。", "visualIdea": "棱镜", "durationSec": 18},
                                {"id": "sec_02", "title": "矩阵", "narration": "系统里的每个节点只感知周围极少数的邻居状态。但只要局部反馈持续叠加，全局就会出现令人震撼的信号矩阵。这就是从量变走向结构跃迁的关键瞬间。", "visualIdea": "矩阵", "durationSec": 18},
                                {"id": "sec_03", "title": "收束", "narration": "正如阻尼钟摆经过振荡终将找到唯一的平衡点。看似混沌的复杂现象背后始终蕴藏着精确节律。看懂这套底层结构，你就能一眼穿透复杂世界。", "visualIdea": "钟摆", "durationSec": 18},
                            ],
                        },
                    },
                    ensure_ascii=False,
                )
            if "latestUserFeedback" in user_p:
                sc = json.loads(user_p)["currentScript"]
                sc["sections"][0]["narration"] = "为什么最简单的规则总能涌现最壮观的秩序？把光拆成三道时间流就能看懂。这一幕我们直接切入最核心的物理直觉。"
                return json.dumps({"assistantReply": "已强化开场悬念。", "changesSummary": ["强化开场悬念"], "script": sc}, ensure_ascii=False)
            if "总导演" in sys_p:
                req = json.loads(user_p)
                specs = [
                    ("倾斜玻璃棱镜折射时间流", "非对称左偏焦点与右侧留白", "光束贝塞尔生长"),
                    ("三维透视双栏信号矩阵", "左右双栏网格透视构图", "错峰物理弹簧上浮"),
                    ("居中大留白谐振钟摆圆轨", "居中放射同心构图", "阻尼钟摆谐振展开"),
                ]
                return json.dumps(
                    {
                        "artBible": {"motif": "秩序与涌现"},
                        "segments": [
                            {
                                "id": s["id"],
                                "title": f"第 {i + 1} 幕",
                                "transitionIn": ["mask-wipe", "zoom-through", "light-sweep"][i % 3],
                                "assignedVisualConcept": specs[i % 3][0],
                                "assignedComposition": specs[i % 3][1],
                                "assignedMotion": specs[i % 3][2],
                            }
                            for i, s in enumerate(req["segments"])
                        ],
                    },
                    ensure_ascii=False,
                )
            if '"id": "segment_01"' in user_p:
                return seg1_src
            if '"id": "segment_02"' in user_p:
                return SEG2_ALT_TSX if "改为纵向列表" in user_p else seg2_src
            return seg3_src

        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            script_store = ScriptSessionStore(tp / "scripts")
            job_store = JobStore(tp / "jobs")
            gen_dir = tp / "generated"

            # 1. AI 生成脚本 -> 人类对话修改 -> 确认锁定
            sess = create_script_session("秩序与涌现", store=script_store, llm_client=stub_llm)
            sess = revise_script_with_chat(sess["sessionId"], "开场更有悬念一点", store=script_store, llm_client=stub_llm)
            sess = approve_script_session(sess["sessionId"], store=script_store)
            self.assertEqual(sess["status"], "approved")

            # 2. Phase 1 分段总纲规划
            job = create_vibemotion_plan(
                sess["script"]["title"],
                script_text=sess["script"]["fullNarration"],
                visual_style="black_gold_cinema",
                script_session_id=sess["sessionId"],
                store=job_store,
                llm_client=stub_llm,
            )
            plan = job["plan"]
            self.assertEqual(len(plan["segments"]), 3)

            # 3. 3 段原生生成 + 账本无源码校验 + 注册表装配
            gen_out = generate_all_segments(plan, generated_dir=gen_dir, llm_client=stub_llm, run_tsc=False)
            self.assertEqual(gen_out["segmentIds"], ["segment_01", "segment_02", "segment_03"])
            self.assertNotIn("<svg", json.dumps(gen_out["ledger"], ensure_ascii=False))

            seg1_before = (gen_dir / "Segment_01.tsx").read_text(encoding="utf-8")
            seg3_before = (gen_dir / "Segment_03.tsx").read_text(encoding="utf-8")

            # 4. 单段重生成 segment_02，验证 segment_01 / segment_03 完好无损
            regen = regenerate_single_segment(
                plan,
                "segment_02",
                user_notes="改为纵向列表",
                generated_dir=gen_dir,
                llm_client=stub_llm,
                run_tsc=False,
            )
            self.assertEqual(regen["segmentId"], "segment_02")
            self.assertEqual((gen_dir / "Segment_01.tsx").read_text(encoding="utf-8"), seg1_before)
            self.assertEqual((gen_dir / "Segment_03.tsx").read_text(encoding="utf-8"), seg3_before)
            self.assertIn("重生成版", (gen_dir / "Segment_02.tsx").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
