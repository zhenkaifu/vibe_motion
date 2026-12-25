#!/usr/bin/env python3
"""任务状态持久化、静帧导出与长视频分段拼接渲染器单元测试。"""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from vibemotion_render import (
    JobStore,
    export_segment_stills,
    render_job_video,
    validate_safe_id,
)


def _make_plan(total_frames: int, seg_count: int = 3) -> dict:
    per = total_frames // seg_count
    segs = []
    for i in range(seg_count):
        segs.append(
            {
                "id": f"segment_{i + 1:02d}",
                "index": i,
                "title": f"段落 {i + 1}",
                "startFrame": i * per,
                "durationInFrames": per,
                "transitionIn": "mask-wipe",
                "assignedVisualConcept": f"概念 {i + 1}",
                "assignedComposition": f"构图 {i + 1}",
                "assignedMotion": "弹簧动效",
                "beatAccentFrames": [10, 40],
                "shots": [{"id": f"s{i}", "startOffsetFrame": 0, "durationInFrames": per, "text": "测试"}],
            }
        )
    return {
        "metadata": {"fps": 30, "width": 1920, "height": 1080, "totalFrames": total_frames, "visualStyle": "vox_magazine", "jobId": "job_01"},
        "artBible": {"themeId": "vox_magazine", "narrativeTone": "克制", "colorDirectives": "暖纸", "typographyRule": "衬线", "motionRule": "弹簧", "seed": 1},
        "segments": segs,
    }


class VibeMotionRenderTests(unittest.TestCase):
    def test_job_store_blocks_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp))
            with self.assertRaises(ValueError):
                validate_safe_id("../escape", "job_id")
            with self.assertRaises(ValueError):
                store.get("../escape")
            store.save({"jobId": "job_safe_01", "status": "planned"})
            loaded = store.get("job_safe_01")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["status"], "planned")

    def test_export_segment_stills_supports_single_segment_refresh(self) -> None:
        plan = _make_plan(540, 3)
        recorded: list[list[str]] = []

        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp))
            stills = export_segment_stills(
                "job_01",
                plan,
                segment_ids=["segment_02"],
                store=store,
                run_cmd=lambda cmd, _cwd: recorded.append(cmd),
            )
            self.assertEqual(len(stills), 1)
            self.assertEqual(stills[0]["segmentId"], "segment_02")
            self.assertEqual(len(recorded), 1)
            self.assertIn("--frame=270", recorded[0])

    def test_render_routes_short_single_vs_long_segmented_concat(self) -> None:
        short_plan = _make_plan(1800, 3)  # 60s <= 90s
        long_plan = _make_plan(3600, 3)   # 120s > 90s

        with tempfile.TemporaryDirectory() as tmp:
            short_cmds: list[list[str]] = []
            res_short = render_job_video(
                "job_short",
                short_plan,
                Path(tmp) / "short.mp4",
                run_cmd=lambda cmd, _cwd: short_cmds.append(cmd),
            )
            self.assertEqual(res_short["mode"], "single")
            self.assertEqual(len(short_cmds), 1)

            long_cmds: list[list[str]] = []
            res_long = render_job_video(
                "job_long",
                long_plan,
                Path(tmp) / "long.mp4",
                run_cmd=lambda cmd, _cwd: long_cmds.append(cmd),
            )
            self.assertEqual(res_long["mode"], "segmented_concat")
            # 3 segment renders + 1 ffmpeg concat
            self.assertEqual(len(long_cmds), 4)
            self.assertEqual(long_cmds[-1][0], "ffmpeg")


if __name__ == "__main__":
    unittest.main()
