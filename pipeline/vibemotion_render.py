#!/usr/bin/env python3
"""VibeMotion 任务状态持久化、分段静帧导出与自动分流视频渲染器。

核心职责：
1. ``JobStore``：防 ``job_id`` / ``segment_id`` 路径穿越的任务状态持久化；
2. ``export_segment_stills``：按分段导出关键帧预览图（Contact Sheet），支持仅刷新指定单段静帧；
3. ``render_job_video``：自动分流渲染策略（<=90 秒单次 Remotion 渲染；>90 秒按分段独立渲染并经
   ``ffmpeg`` 无损拼接与混音，显著降低长视频内存峰值）。
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
REMOTION_DIR = ROOT / "remotion"
JOBS_DIR = ROOT / "templates" / "vibemotion_jobs"
LONG_VIDEO_THRESHOLD_SEC = 90.0

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{2,64}$")

CommandRunner = Callable[[list[str], Path], None]


def validate_safe_id(value: str, label: str = "id") -> str:
    cleaned = str(value or "").strip()
    if not _SAFE_ID_RE.match(cleaned):
        raise ValueError(f"非法的 {label}（禁止路径穿越与特殊字符）：{value!r}")
    return cleaned


def _default_run_cmd(cmd: list[str], cwd: Path) -> None:
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[-800:]
        raise RuntimeError(f"命令执行失败（exit {proc.returncode}）：{' '.join(cmd[:5])} -> {err}")


class JobStore:
    """VibeMotion 任务状态持久化存储（严格沙箱防路径穿越）。"""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or JOBS_DIR).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def job_dir(self, job_id: str) -> Path:
        jid = validate_safe_id(job_id, "job_id")
        target = (self.base_dir / jid).resolve()
        target.relative_to(self.base_dir)
        target.mkdir(parents=True, exist_ok=True)
        return target

    def stills_dir(self, job_id: str) -> Path:
        d = self.job_dir(job_id) / "stills"
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _state_path(self, job_id: str) -> Path:
        return self.job_dir(job_id) / "job.json"

    def save(self, job: dict[str, Any]) -> dict[str, Any]:
        jid = validate_safe_id(str(job["jobId"]), "job_id")
        job["updatedAt"] = int(time.time())
        path = self._state_path(jid)
        path.write_text(json.dumps(job, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return job

    def get(self, job_id: str) -> dict[str, Any] | None:
        jid = validate_safe_id(job_id, "job_id")
        path = (self.base_dir / jid / "job.json").resolve()
        path.relative_to(self.base_dir)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list_jobs(self, limit: int = 30) -> list[dict[str, Any]]:
        jobs: list[dict[str, Any]] = []
        for sub in self.base_dir.iterdir():
            if not sub.is_dir():
                continue
            jf = sub / "job.json"
            if jf.is_file():
                try:
                    jobs.append(json.loads(jf.read_text(encoding="utf-8")))
                except Exception:
                    continue
        jobs.sort(key=lambda j: int(j.get("updatedAt", 0)), reverse=True)
        return jobs[:limit]


def export_segment_stills(
    job_id: str,
    plan: dict[str, Any],
    *,
    segment_ids: list[str] | None = None,
    store: JobStore | None = None,
    remotion_dir: Path | None = None,
    run_cmd: CommandRunner | None = None,
) -> list[dict[str, Any]]:
    """导出各分段中点关键帧 PNG，支持仅刷新指定 segment_ids。"""
    active_store = store or JobStore()
    stills_root = active_store.stills_dir(job_id)
    rdir = (remotion_dir or REMOTION_DIR).resolve()
    runner = run_cmd or _default_run_cmd

    target_set = {validate_safe_id(sid, "segment_id") for sid in segment_ids} if segment_ids else None
    results: list[dict[str, Any]] = []

    for seg in plan.get("segments") or []:
        sid = validate_safe_id(str(seg["id"]), "segment_id")
        if target_set is not None and sid not in target_set:
            continue
        start_f = int(seg.get("startFrame", 0))
        dur_f = max(1, int(seg.get("durationInFrames", 30)))
        mid_frame = start_f + max(1, dur_f // 2)
        out_png = (stills_root / f"{sid}.png").resolve()
        out_png.relative_to(stills_root)

        cmd = [
            "npx",
            "remotion",
            "still",
            "src/index.ts",
            "DirectedVideo",
            str(out_png),
            f"--frame={mid_frame}",
        ]
        runner(cmd, rdir)
        results.append(
            {
                "segmentId": sid,
                "title": seg.get("title", sid),
                "frame": mid_frame,
                "file": str(out_png),
                "url": f"/api/vibemotion/jobs/{validate_safe_id(job_id, 'job_id')}/stills/{sid}.png",
            }
        )
    return results


def render_job_video(
    job_id: str,
    plan: dict[str, Any],
    output_mp4: Path,
    *,
    remotion_dir: Path | None = None,
    threshold_sec: float = LONG_VIDEO_THRESHOLD_SEC,
    concurrency: int = 4,
    run_cmd: CommandRunner | None = None,
) -> dict[str, Any]:
    """自动分流渲染器：<=threshold_sec 单次渲染，>threshold_sec 分段渲染后 ffmpeg 无损拼接。"""
    validate_safe_id(job_id, "job_id")
    rdir = (remotion_dir or REMOTION_DIR).resolve()
    runner = run_cmd or _default_run_cmd
    output_mp4 = output_mp4.resolve()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)

    meta = plan.get("metadata") or {}
    fps = max(1, int(meta.get("fps") or 30))
    total_frames = max(1, int(meta.get("totalFrames") or 30))
    duration_sec = total_frames / fps
    segments = plan.get("segments") or []

    if duration_sec <= threshold_sec or len(segments) <= 1:
        cmd = [
            "npx",
            "remotion",
            "render",
            "src/index.ts",
            "DirectedVideo",
            str(output_mp4),
            f"--concurrency={concurrency}",
        ]
        runner(cmd, rdir)
        return {
            "mode": "single",
            "outputPath": str(output_mp4),
            "durationSec": round(duration_sec, 2),
            "segmentCount": len(segments),
        }

    # 长视频分段渲染 + ffmpeg concat 无损拼接
    with tempfile.TemporaryDirectory(prefix=f"vm_concat_{job_id}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        part_files: list[Path] = []
        for seg in segments:
            sid = validate_safe_id(str(seg["id"]), "segment_id")
            start_f = int(seg["startFrame"])
            end_f = start_f + max(1, int(seg["durationInFrames"])) - 1
            part_mp4 = tmp_path / f"{sid}.mp4"
            cmd = [
                "npx",
                "remotion",
                "render",
                "src/index.ts",
                "DirectedVideo",
                str(part_mp4),
                f"--frames={start_f}-{end_f}",
                f"--concurrency={concurrency}",
            ]
            runner(cmd, rdir)
            part_files.append(part_mp4)

        concat_list = tmp_path / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n",
            encoding="utf-8",
        )
        ffmpeg_cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(output_mp4),
        ]
        runner(ffmpeg_cmd, rdir)

    return {
        "mode": "segmented_concat",
        "outputPath": str(output_mp4),
        "durationSec": round(duration_sec, 2),
        "segmentCount": len(segments),
    }
