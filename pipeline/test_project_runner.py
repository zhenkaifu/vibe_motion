#!/usr/bin/env python3
"""T9：渲染编排器 project_runner 的单元测试。

覆盖编排顺序（配音→音效→渲染→封包）、计划落盘字段、素材拷贝与路径安全、
六类事件 SFX 与整轨混音、BGM 开关两分支、以及渲染失败 / 配音失败的显式报错路径。
所有 Remotion 渲染调用均通过 mock ``subprocess.run`` 拦截，不真实启动 Node。
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
from unittest import mock
import wave

import numpy as np
import unittest

try:
    from . import project_runner as pr
    from .voice_clone import PROVIDER_ERROR, SynthesisResult, VoiceCloneError
except ImportError:  # pragma: no cover
    import project_runner as pr  # type: ignore
    from voice_clone import PROVIDER_ERROR, SynthesisResult, VoiceCloneError  # type: ignore


# --------------------------------------------------------------------------- #
# 测试夹具
# --------------------------------------------------------------------------- #
def _write_wav(path: Path, seconds: float = 0.4, rate: int = 24000) -> None:
    """写一个 16bit 单声道 WAV（正弦波，避免静音被误判）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = int(seconds * rate)
    samples = (np.sin(np.arange(count) / 12.0) * 8000).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(samples.tobytes())


class FakeProvider:
    """最小可用 Provider：逐幕写一个短 WAV 并返回词级时间戳。"""

    name = "fake"

    def __init__(self, *, rate: int = 24000, seconds: float = 0.4) -> None:
        self.rate = rate
        self.seconds = seconds
        self.calls: list[tuple[str, str, str]] = []

    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        self.calls.append((text, voice_id, out_path))
        target = Path(out_path)
        _write_wav(target, self.seconds, self.rate)
        return SynthesisResult(
            audio_file=str(target),
            duration_seconds=self.seconds,
            word_timestamps=[
                {"word": text[:2], "start": 0.0, "end": round(self.seconds / 2, 3)},
            ],
        )


class FailingProvider:
    """合成即抛 VoiceCloneError 的 Provider（模拟缺 Key / 云端报错）。"""

    name = "elevenlabs"

    def __init__(self, code: str = PROVIDER_ERROR) -> None:
        self.code = code

    def synthesize(self, text: str, voice_id: str, out_path: str) -> SynthesisResult:
        raise VoiceCloneError("声音克隆服务未配置 API Key", code=self.code)


def _plan(asset: str | None = None, **audio_extra) -> dict:
    """一份最小但字段完整的 5 幕 ProjectLaunchPlan。"""
    audio = {
        "voiceoverFile": None,
        "sfxFile": None,
        "bgmFile": None,
        "voiceProvider": "fake",
    }
    audio.update(audio_extra)
    ui_payload: dict = {"asset": asset}
    return {
        "metadata": {
            "fps": 30,
            "width": 1080,
            "height": 1920,
            "aspectRatio": "9:16",
            "totalFrames": 900,
            "durationSeconds": 30,
            "draftSource": "rule",
            "draft_source": "rule",
            "warnings": [],
        },
        "project": {
            "name": "Demo",
            "tagline": "让项目自己会说话",
            "techStack": ["Python", "Remotion"],
            "root": "/tmp/demo",
        },
        "ipProfile": {
            "id": "ip_1",
            "displayName": "张三",
            "handle": "@zs",
            "accentColor": "#5E6AD2",
            "avatarFile": None,
        },
        "audio": audio,
        "scenes": [
            {
                "id": "s1", "kind": "hook", "startFrame": 0, "durationInFrames": 180,
                "narration": "开场先看痛点。", "headline": "开场", "payload": {},
                "events": [{"frame": 0, "sfx": "whoosh"}, {"frame": 30, "sfx": "pop"}],
            },
            {
                "id": "s2", "kind": "code_demo", "startFrame": 180, "durationInFrames": 180,
                "narration": "核心代码只有三步。", "headline": "代码", "payload": {},
                "events": [{"frame": 5, "sfx": "typing"}, {"frame": 100, "sfx": "click"}],
            },
            {
                "id": "s3", "kind": "architecture", "startFrame": 360, "durationInFrames": 180,
                "narration": "架构分三层解耦。", "headline": "架构",
                "payload": {"nodes": [], "edges": []},
                "events": [{"frame": 10, "sfx": "pop"}, {"frame": 90, "sfx": "spark"}],
            },
            {
                "id": "s4", "kind": "ui_showcase", "startFrame": 540, "durationInFrames": 180,
                "narration": "真实界面一眼就懂。", "headline": "界面", "payload": ui_payload,
                "events": [{"frame": 20, "sfx": "click"}, {"frame": 60, "sfx": "spark"}],
            },
            {
                "id": "s5", "kind": "ip_outro", "startFrame": 720, "durationInFrames": 180,
                "narration": "关注我，下个项目见。", "headline": "结尾", "payload": {},
                "events": [{"frame": 20, "sfx": "rise"}],
            },
        ],
    }


class FakeCompleted:
    """subprocess.CompletedProcess 的最小替身。"""

    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = "") -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _make_workdir() -> Path:
    return Path(tempfile.mkdtemp()) / "remotion"


class ProjectRunnerTestCase(unittest.TestCase):
    """公共夹具：临时 workdir + 拦截 subprocess 的渲染替身。"""

    def setUp(self) -> None:
        self.workdir = _make_workdir()
        self.workdir.mkdir(parents=True)
        # 默认把所有 subprocess.run 换成「渲染成功」替身，任何用例都不会真的启动 npx。
        self.render_commands: list[list[str]] = []
        recorded, fake_run = self._render_stub()
        self.render_commands = recorded
        patcher = mock.patch.object(pr.subprocess, "run", side_effect=fake_run)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _render_stub(self, *, returncode: int = 0, stderr: str = "boom"):
        """返回 (命令记录列表, 替身函数)：成功时按返回值写出 MP4 文件。"""
        recorded: list[list[str]] = []

        def fake_run(command, **kwargs):
            recorded.append(list(command))
            if returncode == 0:
                output = Path(command[5])
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(b"mp4-bytes")
            return FakeCompleted(returncode=returncode, stderr=stderr)

        return recorded, fake_run

    def _use_render_stub(self, **kwargs):
        """按新参数重装 subprocess.run 替身，返回命令记录列表。"""
        recorded, fake_run = self._render_stub(**kwargs)
        patcher = mock.patch.object(pr.subprocess, "run", side_effect=fake_run)
        patcher.start()
        self.addCleanup(patcher.stop)
        return recorded


class TestRunProjectRender(ProjectRunnerTestCase):
    """成功路径：四阶段编排、产物落盘、plan 字段与 BGM 开关。"""

    def test_progress_stages_and_order(self) -> None:
        recorded = self.render_commands
        seen: list[tuple[str, float]] = []
        provider = FakeProvider()
        pr.run_project_render(
                "job-1", _plan(), self.workdir, lambda stage, value: seen.append((stage, value)),
                provider_override=provider,
            )

        self.assertEqual(
            [stage for stage, _ in seen], ["配音", "音效", "渲染", "封包", "done"]
        )
        self.assertEqual([value for _, value in seen], [0.1, 0.35, 0.6, 0.95, 1.0])
        # 渲染命令必须是 ProjectLaunchVideo + --props=public/project_plan.json
        self.assertEqual(len(recorded), 1)
        command = recorded[0]
        self.assertEqual(command[:5], [
            "npx", "remotion", "render", "src/index.ts", "ProjectLaunchVideo",
        ])
        self.assertIn("--props=public/project_plan.json", command)
        self.assertTrue(command[5].endswith("out/project-ip-job-1.mp4"))

    def test_plan_file_fields_and_audio_tracks(self) -> None:
        result = pr.run_project_render(
            "job-2", _plan(), self.workdir, None,
            provider_override=FakeProvider(),
        )
        plan_file = Path(result["plan_file"]).resolve()
        self.assertEqual(plan_file, (self.workdir / "public" / "project_plan.json").resolve())
        written = json.loads(plan_file.read_text(encoding="utf-8"))

        self.assertEqual(written["audio"]["voiceoverFile"], "project_voiceover.wav")
        self.assertEqual(written["audio"]["sfxFile"], "project_sfx_track.wav")
        self.assertIsNone(written["audio"]["bgmFile"])
        self.assertEqual(written["audio"]["voiceProvider"], "fake")
        # 五幕结构与 metadata 原样保留（与 types.ts 一一对应）
        self.assertEqual(
            [scene["kind"] for scene in written["scenes"]],
            ["hook", "code_demo", "architecture", "ui_showcase", "ip_outro"],
        )
        self.assertEqual(written["metadata"]["totalFrames"], 900)
        self.assertGreater(written["metadata"]["totalFrames"], 0)

        # 旁白整段 WAV 与事件音效整轨 WAV 均真实落盘且非空
        voiceover = self.workdir / "public" / "project_voiceover.wav"
        sfx_track = self.workdir / "public" / "project_sfx_track.wav"
        for path in (voiceover, sfx_track):
            self.assertTrue(path.is_file(), f"{path} 未生成")
            self.assertGreater(path.stat().st_size, 44)
        # 结果字典字段齐全
        self.assertEqual(
            Path(result["mp4"]).resolve(),
            (self.workdir / "out" / "project-ip-job-2.mp4").resolve(),
        )
        self.assertGreater(result["duration"], 0.0)
        self.assertEqual(result["bgm"], None)
        self.assertEqual(len(result["sceneTimeline"]), 5)

    def test_sfx_clips_are_synthesized_for_all_six_names(self) -> None:
        pr.run_project_render(
            "job-3", _plan(), self.workdir, None, provider_override=FakeProvider()
        )
        sfx_dir = self.workdir / "public" / "project_sfx"
        produced = sorted(path.name for path in sfx_dir.iterdir())
        self.assertEqual(
            produced,
            sorted(f"{name}.wav" for name in pr.SFX_NAMES),
        )
        # 六种音效都不得为空文件
        for name in pr.SFX_NAMES:
            self.assertGreater((sfx_dir / f"{name}.wav").stat().st_size, 44)

    def test_scene_timeline_offsets_are_contiguous(self) -> None:
        provider = FakeProvider(seconds=0.5)
        result = pr.run_project_render(
            "job-4", _plan(), self.workdir, None, provider_override=provider
        )
        timeline = result["sceneTimeline"]
        self.assertEqual(len(timeline), 5)
        self.assertEqual(len(provider.calls), 5)
        cursor = 0.0
        for item in timeline:
            self.assertAlmostEqual(item["start"], cursor, places=3)
            self.assertAlmostEqual(item["end"], item["start"] + item["duration"], places=3)
            cursor = item["end"]
            # 词级时间戳已平移到整段音轨的绝对时间轴
            for word in item["wordTimestamps"]:
                self.assertGreaterEqual(word["start"], item["start"] - 1e-6)
                self.assertLessEqual(word["end"], item["end"] + 1e-6)
        self.assertAlmostEqual(result["duration"], cursor, places=2)

    def test_asset_copied_into_project_assets_and_reference_rewritten(self) -> None:
        source_dir = Path(tempfile.mkdtemp())
        source = source_dir / "shot.png"
        source.write_bytes(b"\x89PNG\r\n\x1a\nfake-image")

        pr.run_project_render(
            "job-5", _plan(asset=str(source)), self.workdir, None,
            provider_override=FakeProvider(),
        )

        copied = self.workdir / "public" / "project_assets" / "shot.png"
        self.assertTrue(copied.is_file())
        self.assertEqual(copied.read_bytes(), source.read_bytes())

        written = json.loads((self.workdir / "public" / "project_plan.json").read_text())
        self.assertEqual(
            written["scenes"][3]["payload"]["asset"], "public/project_assets/shot.png"
        )

    def test_name_conflict_appends_short_hash(self) -> None:
        dir_a = Path(tempfile.mkdtemp())
        dir_b = Path(tempfile.mkdtemp())
        first = dir_a / "shot.png"
        second = dir_b / "shot.png"
        first.write_bytes(b"first-bytes")
        second.write_bytes(b"second-bytes")

        plan = _plan(asset=str(first))
        plan["scenes"][2]["payload"]["thumbnail"] = str(second)

        pr.run_project_render(
            "job-6", plan, self.workdir, None, provider_override=FakeProvider()
        )

        names = sorted(path.name for path in (self.workdir / "public" / "project_assets").iterdir())
        self.assertEqual(len(names), 2)
        self.assertIn("shot.png", names)
        hashed = [name for name in names if name != "shot.png"][0]
        self.assertTrue(hashed.startswith("shot-") and hashed.endswith(".png"))

    def test_dirty_asset_paths_are_rejected(self) -> None:
        dir_a = Path(tempfile.mkdtemp())
        secret = dir_a / ".env"
        secret.write_text("DEEPSEEK_API_KEY=leak")
        pem = dir_a / "server.pem"
        pem.write_text("-----BEGIN PRIVATE KEY-----")

        plan = _plan(asset="../../etc/passwd")
        plan["scenes"][1]["payload"]["image"] = str(secret)
        plan["scenes"][2]["payload"]["screenshot"] = str(pem)

        pr.run_project_render(
            "job-7", plan, self.workdir, None, provider_override=FakeProvider()
        )

        asset_dir = self.workdir / "public" / "project_assets"
        leftovers = [path.name for path in asset_dir.iterdir()] if asset_dir.is_dir() else []
        self.assertEqual(leftovers, [])
        written = json.loads((self.workdir / "public" / "project_plan.json").read_text())
        # 脏值引用未被改写成 project_assets/ 路径（交由渲染层占位分支）
        self.assertEqual(written["scenes"][3]["payload"]["asset"], "../../etc/passwd")
        self.assertNotIn("project_assets", json.dumps(written, ensure_ascii=False))

    def test_bgm_enabled_copies_template_and_sets_field(self) -> None:
        bgm_source = Path(tempfile.mkdtemp()) / "custom-bgm.wav"
        _write_wav(bgm_source, seconds=0.3)

        result = pr.run_project_render(
            "job-8", _plan(), self.workdir, None,
            options={"bgm": True, "bgmPath": str(bgm_source)},
            provider_override=FakeProvider(),
        )

        self.assertEqual(result["bgm"], "project_bgm.wav")
        self.assertTrue((self.workdir / "public" / "project_bgm.wav").is_file())
        written = json.loads((self.workdir / "public" / "project_plan.json").read_text())
        self.assertEqual(written["audio"]["bgmFile"], "project_bgm.wav")

    def test_bgm_disabled_leaves_field_null_and_file_absent(self) -> None:
        result = pr.run_project_render(
            "job-9", _plan(), self.workdir, None,
            options={"bgm": False}, provider_override=FakeProvider(),
        )
        self.assertIsNone(result["bgm"])
        self.assertFalse((self.workdir / "public" / "project_bgm.wav").exists())
        written = json.loads((self.workdir / "public" / "project_plan.json").read_text())
        self.assertIsNone(written["audio"]["bgmFile"])

    def test_bgm_enabled_without_source_raises_explicit_error(self) -> None:
        with mock.patch.object(pr, "_bgm_candidates", return_value=[]):
            with self.assertRaises(pr.RenderError) as ctx:
                pr.run_project_render(
                    "job-10", _plan(), self.workdir, None,
                    options={"bgm": True}, provider_override=FakeProvider(),
                )
        self.assertEqual(ctx.exception.stage, "音效")
        self.assertIn("BGM", ctx.exception.message)

    def test_bgm_missing_explicit_path_raises(self) -> None:
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-11", _plan(), self.workdir, None,
                options={"bgm": True, "bgmPath": str(Path(tempfile.mkdtemp()) / "nope.wav")},
                provider_override=FakeProvider(),
            )
        self.assertEqual(ctx.exception.stage, "音效")
        self.assertIn("BGM", ctx.exception.message)

    def test_skip_render_produces_audio_only(self) -> None:
        result = pr.run_project_render(
            "job-12", _plan(), self.workdir, None,
            provider_override=FakeProvider(), skip_render=True,
        )
        # skip_render 时一次 Remotion 调用都不能发生
        self.assertEqual(self.render_commands, [])
        self.assertIsNone(result["mp4"])
        self.assertTrue(Path(result["plan_file"]).is_file())


class TestRenderFailures(ProjectRunnerTestCase):
    """渲染阶段失败：必须抛 RenderError 且携带阶段 + 日志尾部。"""

    def test_nonzero_returncode_raises_render_error_with_log_tail(self) -> None:
        stderr = "E_PROJECT_PLAN_SCENE_KIND: plan.scenes[0].kind 非法" * 3
        self._use_render_stub(returncode=1, stderr=stderr)
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-20", _plan(), self.workdir, None,
                provider_override=FakeProvider(),
            )

        error = ctx.exception
        self.assertEqual(error.stage, "渲染")
        self.assertIn("Remotion 渲染失败", error.message)
        self.assertIn("E_PROJECT_PLAN_SCENE_KIND", error.log_tail)
        self.assertLessEqual(len(error.log_tail), pr.LOG_TAIL_CHARS)
        self.assertEqual(error.to_dict()["stage"], "渲染")
        # 失败路径不得留下 MP4
        self.assertFalse((self.workdir / "out" / "project-ip-job-20.mp4").exists())

    def test_log_tail_is_truncated_to_limit(self) -> None:
        stderr = "x" * (pr.LOG_TAIL_CHARS + 5000)
        self._use_render_stub(returncode=2, stderr=stderr)
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-21", _plan(), self.workdir, None,
                provider_override=FakeProvider(),
            )
        self.assertEqual(len(ctx.exception.log_tail), pr.LOG_TAIL_CHARS)

    def test_missing_npx_raises_render_error(self) -> None:
        with mock.patch.object(
            pr.subprocess, "run", side_effect=FileNotFoundError("npx")
        ):
            with self.assertRaises(pr.RenderError) as ctx:
                pr.run_project_render(
                    "job-22", _plan(), self.workdir, None,
                    provider_override=FakeProvider(),
                )
        self.assertEqual(ctx.exception.stage, "渲染")
        self.assertIn("npx", ctx.exception.message)

    def test_timeout_raises_render_error(self) -> None:
        def raise_timeout(command, **kwargs):
            raise subprocess.TimeoutExpired(command, 1, stderr="render hang")

        with mock.patch.object(pr.subprocess, "run", side_effect=raise_timeout):
            with self.assertRaises(pr.RenderError) as ctx:
                pr.run_project_render(
                    "job-23", _plan(), self.workdir, None,
                    provider_override=FakeProvider(),
                )
        self.assertEqual(ctx.exception.stage, "渲染")
        self.assertIn("超时", ctx.exception.message)
        self.assertIn("render hang", ctx.exception.log_tail)

    def test_success_returncode_without_output_file_raises(self) -> None:
        def silent_success(command, **kwargs):
            # 返回码为 0 但没真的写出 MP4：属于「假成功」，必须报错而不是放过
            return FakeCompleted(returncode=0, stderr="")

        patcher = mock.patch.object(pr.subprocess, "run", side_effect=silent_success)
        patcher.start()
        self.addCleanup(patcher.stop)
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-24", _plan(), self.workdir, None,
                provider_override=FakeProvider(),
            )
        self.assertEqual(ctx.exception.stage, "渲染")
        self.assertIn("未产出有效 MP4", ctx.exception.message)


class TestVoiceFailures(ProjectRunnerTestCase):
    """配音阶段失败：VoiceCloneError 原样上抛，无静默回退、无 MP4。"""

    def test_provider_voice_clone_error_propagates_and_no_mp4(self) -> None:
        with self.assertRaises(VoiceCloneError) as ctx:
            pr.run_project_render(
                "job-30", _plan(), self.workdir, None,
                provider_override=FailingProvider(),
            )

        self.assertEqual(ctx.exception.code, PROVIDER_ERROR)
        # 配音失败后不得进入渲染阶段
        self.assertEqual(self.render_commands, [])
        self.assertFalse((self.workdir / "out" / "project-ip-job-30.mp4").exists())
        # 没有偷偷回退成 edge_tts：不应产出任何旁白文件
        self.assertFalse((self.workdir / "public" / "project_voiceover.wav").exists())

    def test_cloned_voice_id_flows_from_profile_into_synthesis(self) -> None:
        """端到端：从 IP 档案生成的 plan，克隆声纹必须真的传到 Provider.synthesize。

        曾经的断链：project_director._ip_payload 不带 voice_id，plan 里因此没有
        任何 voiceId，克隆型 Provider 合成时会抛「缺少可用的 voice_id」，克隆白做。
        """
        from pipeline import project_director as pd

        brief = {"name": "Demo", "tagline": "让项目自己会说话",
                 "tech_stack": ["Python"], "root": "/tmp/demo"}
        profile = {"display_name": "张三", "handle": "@zs", "accent_color": "#5E6AD2",
                   "voice_id": "vc_cloned_001", "voice_provider": "fish_audio"}
        plan = pd.build_launch_plan(brief, profile, {"voice_provider": "fake"})
        # plan 必须带 voiceId（后续渲染读得到）
        self.assertEqual(plan["ipProfile"]["voiceId"], "vc_cloned_001")

        provider = FakeProvider()
        workdir = Path(tempfile.mkdtemp(prefix="voice-id-flow-"))
        pr.run_project_render(
            "job-voice-id",
            plan,
            workdir,
            options={"skipRender": True, "bgm": False},
            provider_override=provider,
        )
        self.assertTrue(provider.calls, "Provider 未被调用，配音根本没跑")
        voice_ids = {call[1] for call in provider.calls}
        self.assertEqual(
            voice_ids, {"vc_cloned_001"},
            "克隆声纹没有传到 Provider.synthesize —— 等于用空 voice_id 合成",
        )

    def test_missing_provider_name_raises_explicit_error(self) -> None:
        plan = _plan()
        plan["audio"]["voiceProvider"] = ""
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render("job-31", plan, self.workdir, None)
        self.assertEqual(ctx.exception.stage, "配音")
        self.assertIn("voiceProvider", ctx.exception.message)

    def test_unknown_provider_raises_explicit_error(self) -> None:
        plan = _plan()
        plan["audio"]["voiceProvider"] = "no_such_provider"
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render("job-32", plan, self.workdir, None)
        self.assertEqual(ctx.exception.stage, "配音")
        self.assertIn("no_such_provider", ctx.exception.message)

    def test_empty_narration_raises_explicit_error(self) -> None:
        plan = _plan()
        for scene in plan["scenes"]:
            scene["narration"] = "   "
        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-33", plan, self.workdir, None, provider_override=FakeProvider()
            )
        self.assertEqual(ctx.exception.stage, "配音")
        self.assertIn("narration", ctx.exception.message)

    def test_unexpected_provider_exception_is_wrapped_with_stage(self) -> None:
        class BoomProvider:
            name = "fake"

            def synthesize(self, text, voice_id, out_path):
                raise RuntimeError("网络中断")

        with self.assertRaises(pr.RenderError) as ctx:
            pr.run_project_render(
                "job-34", _plan(), self.workdir, None, provider_override=BoomProvider()
            )
        self.assertEqual(ctx.exception.stage, "配音")
        self.assertIn("网络中断", ctx.exception.message)


class TestEventNormalization(unittest.TestCase):
    """事件音效防御：非数组 / 负帧 / 白名单外 / 越界帧。"""

    def test_non_array_events_are_treated_as_empty(self) -> None:
        plan = _plan()
        plan["scenes"][0]["events"] = "not-a-list"
        events = pr._normalize_events(plan)
        # 第一幕的坏 events 被整体忽略，其余四幕的事件仍正常展开
        self.assertNotIn("s1", {event["sceneId"] for event in events})
        self.assertTrue(all(event["sfx"] in pr.SFX_NAMES for event in events))
        self.assertTrue(events, "其余幕的事件不应被一起丢弃")

    def test_bad_frames_and_unknown_sfx_are_dropped(self) -> None:
        plan = _plan()
        plan["scenes"][0]["events"] = [
            {"frame": -5, "sfx": "pop"},
            {"frame": "abc", "sfx": "pop"},
            {"frame": 10, "sfx": "undefined"},
            {"frame": 10, "sfx": None},
            {"frame": float("nan"), "sfx": "pop"},
            {"frame": 12, "sfx": "pop"},
        ]
        events = pr._normalize_events(plan)
        s1_events = [event for event in events if event["sceneId"] == "s1"]
        self.assertEqual(len(s1_events), 1)
        self.assertEqual(s1_events[0]["sfx"], "pop")
        self.assertEqual(s1_events[0]["frame"], 12)

    def test_relative_frame_is_clamped_inside_scene(self) -> None:
        plan = _plan()
        plan["scenes"][0]["events"] = [{"frame": 9999, "sfx": "whoosh"}]
        events = pr._normalize_events(plan)
        s1_events = [event for event in events if event["sceneId"] == "s1"]
        self.assertEqual(s1_events[0]["frame"], 179)

    def test_absolute_frame_uses_scene_start(self) -> None:
        plan = _plan()
        events = pr._normalize_events(plan)
        s5_events = [event for event in events if event["sceneId"] == "s5"]
        self.assertEqual(s5_events[0]["absoluteFrame"], 720 + 20)


class TestSfxTrackMixing(ProjectRunnerTestCase):
    """事件 SFX 整轨：峰值低于人声、时长对齐 plan。"""

    def test_sfx_track_peak_below_voiceover_level(self) -> None:
        clips = pr._render_sfx_clips(self.workdir)
        target, duration, count = pr._mix_sfx_track(_plan(), self.workdir, clips)
        self.assertTrue(target.is_file())
        self.assertGreater(count, 0)
        self.assertAlmostEqual(duration, 30.0, places=1)

        frames, rate, channels = pr._read_wav(target)
        self.assertEqual(channels, 2)
        self.assertEqual(rate, pr.SFX_SAMPLE_RATE)
        peak = float(np.max(np.abs(frames))) if frames.size else 0.0
        self.assertGreater(peak, 0.0, "整轨必须真的混进了事件音效")
        self.assertLessEqual(peak, pr.SFX_TRACK_PEAK + 1e-3)

    def test_empty_events_produce_silent_track(self) -> None:
        plan = _plan()
        for scene in plan["scenes"]:
            scene["events"] = []
        clips = pr._render_sfx_clips(self.workdir)
        target, _, count = pr._mix_sfx_track(plan, self.workdir, clips)
        self.assertEqual(count, 0)
        frames, _, _ = pr._read_wav(target)
        self.assertEqual(float(np.max(np.abs(frames))), 0.0)


class TestSafeFilename(unittest.TestCase):
    """素材文件名校验：目录穿越 / 敏感文件 / 空值。"""

    def test_rejects_traversal_and_sensitive(self) -> None:
        for value in ("../../etc/passwd", "a/../b.png", ".env", "server.pem", "tls.key",
                      "", "   ", None, 123):
            self.assertIsNone(pr._safe_filename(value), f"{value!r} 应被拒绝")

    def test_accepts_plain_and_absolute_paths_as_basename(self) -> None:
        self.assertEqual(pr._safe_filename("shot.png"), "shot.png")
        self.assertEqual(pr._safe_filename("/tmp/x/shot.png"), "shot.png")
        self.assertEqual(pr._safe_filename("dir/sub/shot.png"), "shot.png")


if __name__ == "__main__":  # pragma: no cover
    unittest.main(verbosity=2)
