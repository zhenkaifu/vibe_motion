#!/usr/bin/env python3
"""BGM 路径自愈解析与模块双导入方式的回归测试。

对应两个真实故障：

1. **工程目录改名/搬迁后模版无法出片**：``templates/library/*.json`` 与音乐库索引里存的是
   入库当时的**绝对路径**，项目目录改名后集体悬空，模版渲染在 ``convert_to_render_bgm``
   的 ffmpeg 处直接 ``No such file or directory``。``resolve_bgm_path`` 必须在不动索引、
   不建文件的前提下，按同名文件在 ``templates/bgm`` 下把音频找回来。
2. **``unittest discover -s pipeline`` 下无法导入编排器**：``project_runner`` 的回退分支走
   顶层导入，而 ``voice_clone_extra`` / ``voice_clone_cloud`` 曾只有硬相对导入，导致
   ``test_project_runner`` 收集阶段就 ImportError。
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(PIPELINE_DIR))

from music_analysis import convert_to_render_bgm  # noqa: E402
from music_library import (  # noqa: E402
    BGM_PRESETS_DIR,
    BGM_UPLOADS_DIR,
    resolve_bgm_path,
)


class ResolveBgmPathTest(unittest.TestCase):
    """``resolve_bgm_path`` 的解析顺序、自愈能力与只读契约。"""

    def test_existing_absolute_path_is_returned_as_is(self) -> None:
        """绝对路径仍然有效时零行为变化（不做任何额外查找）。"""
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "keep-me.wav"
            audio.write_bytes(b"RIFF-fake")
            entry = {"id": "upload-x", "path": str(audio), "filename": audio.name}
            self.assertEqual(resolve_bgm_path(entry), audio)

    def test_dangling_absolute_path_self_heals_by_filename_in_uploads(self) -> None:
        """悬空绝对路径 + 上传目录里有同名文件 → 必须找回真实路径（不返回悬空路径）。"""
        BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        probe = BGM_UPLOADS_DIR / "_t_bgm_resolve_probe.wav"
        probe.write_bytes(b"RIFF-fake")
        try:
            stale = {
                "id": "upload-t",
                # 故意指向一个不存在的旧工程目录
                "path": "/nonexistent/old-project/templates/bgm/uploads/" + probe.name,
                "filename": probe.name,
            }
            resolved = resolve_bgm_path(stale)
            self.assertIsNotNone(resolved, "同名文件存在时必须能自愈定位")
            self.assertEqual(Path(resolved).resolve(), probe.resolve())
            self.assertTrue(Path(resolved).exists(), "解析结果必须是真实存在的文件")
        finally:
            probe.unlink(missing_ok=True)

    def test_dangling_absolute_path_self_heals_by_filename_in_presets(self) -> None:
        """预设 BGM 同样按同名文件在 presets 目录找回。"""
        BGM_PRESETS_DIR.mkdir(parents=True, exist_ok=True)
        probe = BGM_PRESETS_DIR / "_t_bgm_resolve_preset_probe.wav"
        probe.write_bytes(b"RIFF-fake")
        try:
            stale = {"id": "preset-t", "path": "/nonexistent/presets/" + probe.name}
            resolved = resolve_bgm_path(stale)
            self.assertIsNotNone(resolved)
            self.assertEqual(Path(resolved).resolve(), probe.resolve())
        finally:
            probe.unlink(missing_ok=True)

    def test_unresolvable_entry_returns_none_never_a_missing_path(self) -> None:
        """彻底找不到时返回 None，交给调用方抛显式错误（绝不返回不存在的路径）。"""
        entry = {
            "id": "upload-ghost",
            "path": "/nonexistent/dir/definitely-absent-bgm.wav",
            "filename": "definitely-absent-bgm.wav",
        }
        self.assertIsNone(resolve_bgm_path(entry))

    def test_prefer_original_never_falls_back_to_the_accompaniment(self) -> None:
        """``prefer_original=True`` 不得把纯伴奏当成原音返回（避免静默给出错误音轨）。"""
        entry = {"path": "/nonexistent/acc.wav", "originalPath": "/nonexistent/orig.wav"}
        self.assertIsNone(resolve_bgm_path(entry, prefer_original=True))
        # 非 prefer_original 时允许回退到 path，用于渲染取「可播放的那条」
        self.assertIsNone(resolve_bgm_path(entry))

    def test_prefer_original_resolves_existing_original_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            orig = Path(tmp) / "orig.wav"
            orig.write_bytes(b"RIFF-fake")
            entry = {"path": "/nonexistent/acc.wav", "originalPath": str(orig)}
            self.assertEqual(resolve_bgm_path(entry, prefer_original=True), orig)

    def test_non_dict_and_empty_entries_are_tolerated(self) -> None:
        """索引/模版数据损坏时不得抛异常（返回 None 交由上层报错）。"""
        for bad in (None, {}, {"path": ""}, {"path": None}, "not-a-dict"):  # type: ignore[list-item]
            self.assertIsNone(resolve_bgm_path(bad))  # type: ignore[arg-type]

    def test_resolution_is_read_only(self) -> None:
        """解析必须纯只读：不得创建文件，也不得改写传入的条目。"""
        with tempfile.TemporaryDirectory() as tmp:
            audio = Path(tmp) / "ro.wav"
            audio.write_bytes(b"RIFF-fake")
            entry = {"path": str(audio), "filename": audio.name}
            snapshot = dict(entry)
            before = sorted(p.name for p in Path(tmp).iterdir())
            resolve_bgm_path(entry)
            self.assertEqual(entry, snapshot, "resolve_bgm_path 不得修改条目")
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), before, "不得创建文件")


class ConvertToRenderBgmHealsDanglingSourceTest(unittest.TestCase):
    """``convert_to_render_bgm`` 收到悬空旧绝对路径时必须自愈，而不是哑炸 exit 254。

    真实故障形态：``templates/library/*.json`` 里存的是工程改名前的旧绝对路径
    （``.../anything2explainer/templates/bgm/uploads/xxx.wav``），文件早已不在那里，
    渲染前转码 BGM 的 ffmpeg 于是返回 254，用户只看到一串 ``Command [...] returned
    non-zero exit status 254``。此时只要仓库 ``templates/bgm`` 下有同名音频，就应当
    自愈到真实文件并正常产出 WAV。
    """

    def test_dangling_source_is_healed_by_same_name_file(self) -> None:
        BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        probe = BGM_UPLOADS_DIR / "_t_convert_heal_probe.wav"
        # 1 秒静音 8kHz 单声道 16bit PCM，保证真实 ffmpeg 能解码
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            wf.writeframes(b"\x00\x00" * 8000)
        probe.write_bytes(buf.getvalue())

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bgm.wav"
            dangling = Path("/nonexistent/old-project/templates/bgm/uploads") / probe.name
            try:
                result = convert_to_render_bgm(dangling, out, 48000)
            finally:
                probe.unlink(missing_ok=True)
            self.assertEqual(Path(result), out)
            self.assertTrue(out.is_file() and out.stat().st_size > 0, "自愈后必须真的产出 BGM WAV")

    def test_still_raises_readable_error_when_nothing_can_be_resolved(self) -> None:
        """自愈只能兜底，不能把「找不到」变成静默成功。"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "bgm.wav"
            with self.assertRaises(FileNotFoundError) as ctx:
                convert_to_render_bgm(
                    Path("/nonexistent/old-project/templates/bgm/uploads/definitely-absent.wav"),
                    out,
                )
            self.assertIn("背景音乐源文件不存在", str(ctx.exception))
            self.assertFalse(out.exists(), "失败时不得残留半截输出")


class SeparateExistingBgmStrictnessTest(unittest.TestCase):
    """明确声明了 ``originalPath`` 却定位不到时，必须显式报错而不是静默改用纯伴奏。"""

    def test_declared_but_missing_original_raises_instead_of_using_accompaniment(self) -> None:
        """``path`` 可播放也不算数：声明了原音就必须用原音，缺了就报错。"""
        from music_library import _load_index, _save_index, separate_existing_bgm

        BGM_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
        # 纯伴奏文件真实存在（可播放），但声明的原音找不到
        accompaniment = BGM_UPLOADS_DIR / "_t_strict_orig_acc.wav"
        accompaniment.write_bytes(b"RIFF-fake")

        bgm_id = "upload-t-strict-orig"
        index = _load_index()
        index[bgm_id] = {
            "id": bgm_id,
            "title": "严格性测试条目",
            "filename": "_t_strict_orig_acc.wav",
            "path": str(accompaniment),
            "originalPath": "/nonexistent/orig-missing.wav",
            "isPreset": False,
            "analysis": {"bpm": 100.0, "duration": 10.0},
        }
        _save_index(index)
        try:
            with self.assertRaises(FileNotFoundError):
                separate_existing_bgm(bgm_id)
        finally:
            index = _load_index()
            index.pop(bgm_id, None)
            _save_index(index)
            accompaniment.unlink(missing_ok=True)


class TemplateRenderAfterProjectMoveTest(unittest.TestCase):
    """提交进仓库的模版里存的是旧工程绝对路径：搬迁后仍必须能取出 BGM 完成出片。"""

    def test_committed_templates_all_resolve_their_bgm(self) -> None:
        from template_engine import list_templates

        templates = list_templates()
        self.assertTrue(templates, "模版库不应为空")
        for tpl in templates:
            bgm = tpl.get("bgm") or {}
            resolved = resolve_bgm_path(bgm)
            self.assertIsNotNone(
                resolved,
                f"模版 {tpl.get('id')} 的 BGM 无法定位：{bgm.get('path') or bgm.get('filename')}",
            )
            self.assertTrue(Path(resolved).exists())


class PipelineDiscoveryImportTest(unittest.TestCase):
    """``unittest discover -s pipeline`` 方式下编排器必须可导入（双导入约定回归）。"""

    def test_voice_clone_extra_imports_as_top_level_module(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-c", "import voice_clone_extra; print(voice_clone_extra.get_provider)"],
            cwd=str(PIPELINE_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"顶层导入 voice_clone_extra 失败：{proc.stderr[-800:]}")

    def test_project_runner_imports_as_top_level_module(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-c", "import project_runner; print(project_runner.run_project_render)"],
            cwd=str(PIPELINE_DIR),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"顶层导入 project_runner 失败：{proc.stderr[-800:]}")

    def test_voice_clone_modules_import_as_package(self) -> None:
        """包导入方式（web/server.py 使用）必须继续可用。"""
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "from pipeline.voice_clone_extra import get_provider; "
                "from pipeline.voice_clone_cloud import FishAudioProvider; print('ok')",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"包导入方式失败：{proc.stderr[-800:]}")


if __name__ == "__main__":
    unittest.main()
