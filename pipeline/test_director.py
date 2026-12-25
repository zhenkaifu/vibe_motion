#!/usr/bin/env python3
"""Phase 1 全局艺术总纲、分段导演规划与跨段隐喻互斥校验单元测试。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from director import (
    build_director_plan,
    group_shots_into_segments,
    validate_plan_concept_uniqueness,
    verify_director_plan,
)
from segment_codegen import MissingApiKeyError


def _make_timeline(num_shots: int, shot_sec: float = 4.5, fps: int = 30) -> dict:
    subtitles = []
    cursor = 0
    dur = int(round(shot_sec * fps))
    for i in range(num_shots):
        subtitles.append(
            {
                "startFrame": cursor,
                "endFrame": cursor + dur,
                "text": f"第 {i + 1} 句旁白：探讨复杂系统的核心规律与演化机制。",
                "words": [],
            }
        )
        cursor += dur
    return {
        "metadata": {
            "fps": fps,
            "width": 1920,
            "height": 1080,
            "totalFrames": cursor,
            "language": "zh-CN",
            "hasAudio": False,
            "hasBgm": True,
        },
        "subtitles": subtitles,
        "scenes": [],
    }


class DirectorPhase1Tests(unittest.TestCase):
    def test_missing_api_key_raises_immediately(self) -> None:
        tl = _make_timeline(4)
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False), patch(
            "segment_codegen.load_dotenv_key", return_value=""
        ):
            with self.assertRaises(MissingApiKeyError) as ctx:
                build_director_plan(tl, topic="量子纠缠", visual_style="vox_magazine")
            self.assertIn("DEEPSEEK_API_KEY", str(ctx.exception))

    def test_normal_and_long_video_segmentation_and_schema(self) -> None:
        tl = _make_timeline(10, shot_sec=5.0)
        concepts = [
            ("倾斜玻璃棱镜折射三道时间光束", "非对称左偏焦点与右侧竖排留白", "光束沿贝塞尔曲线逐帧生长"),
            ("双轨同心齿轮咬合驱动数据粒子", "上下双分屏对照构图", "齿轮弹簧咬合旋转与粒子脉冲"),
            ("悬浮三维拓扑网格映射相位波谷", "斜向透视黄金分割构图", "网格随节拍弹性起伏"),
            ("极简钟摆轨迹刻画收束黄金弧线", "居中大留白放射构图", "钟摆阻尼收敛落位"),
        ]

        def mock_llm(_sys: str, user: str) -> str:
            req = json.loads(user)
            segs = []
            for idx, s in enumerate(req["segments"]):
                c, p, m = concepts[idx % len(concepts)]
                segs.append(
                    {
                        "id": s["id"],
                        "title": f"段落 {idx + 1}",
                        "transitionIn": ["mask-wipe", "zoom-through", "light-sweep", "cross-slide"][idx % 4],
                        "assignedVisualConcept": c,
                        "assignedComposition": p,
                        "assignedMotion": m,
                    }
                )
            return json.dumps({"artBible": {"motif": "秩序与涌现"}, "segments": segs}, ensure_ascii=False)

        plan = build_director_plan(
            tl,
            topic="复杂系统与涌现",
            visual_style="vox_magazine",
            job_id="job_long_01",
            llm_client=mock_llm,
        )
        self.assertEqual(verify_director_plan(plan), [])
        self.assertGreaterEqual(len(plan["segments"]), 3)
        for seg in plan["segments"]:
            self.assertTrue(2 <= len(seg["shots"]) <= 4)

    def test_collision_detection_and_auto_resolve(self) -> None:
        tl = _make_timeline(6, shot_sec=5.0)
        calls = {"n": 0}

        def colliding_then_fixed_llm(_sys: str, user: str) -> str:
            calls["n"] += 1
            if calls["n"] == 1:
                req = json.loads(user)
                return json.dumps(
                    {
                        "artBible": {"motif": "测试"},
                        "segments": [
                            {
                                "id": s["id"],
                                "title": f"幕 {i + 1}",
                                "transitionIn": "mask-wipe",
                                "assignedVisualConcept": "倾斜玻璃棱镜折射时间光束",
                                "assignedComposition": "左图右文非对称留白",
                                "assignedMotion": "光束生长",
                            }
                            for i, s in enumerate(req["segments"])
                        ],
                    },
                    ensure_ascii=False,
                )
            return json.dumps(
                {
                    "rewrites": [
                        {
                            "id": "segment_02",
                            "assignedVisualConcept": "同心波纹干涉图谱展现概率峰谷",
                            "assignedComposition": "对角线双焦点景深构图",
                            "assignedMotion": "弹簧驱动波纹扩散",
                        }
                    ]
                },
                ensure_ascii=False,
            )

        plan = build_director_plan(tl, topic="双缝干涉", visual_style="deep_space_tech", llm_client=colliding_then_fixed_llm)
        self.assertEqual(calls["n"], 2)
        ok, errs = validate_plan_concept_uniqueness(plan, auto_resolve=False)
        self.assertTrue(ok, errs)

    def test_group_shots_keeps_2_to_4_bounds(self) -> None:
        shots = [{"id": f"s{i}", "startFrame": i * 120, "durationInFrames": 120, "text": "t"} for i in range(9)]
        groups = group_shots_into_segments(shots, fps=30)
        self.assertTrue(all(2 <= len(g) <= 4 for g in groups))
        self.assertEqual(sum(len(g) for g in groups), 9)


if __name__ == "__main__":
    unittest.main()
