#!/usr/bin/env python3
"""web/vibemotion_preview.py 单元测试（T23a1）。"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

WEB_DIR = Path(__file__).resolve().parent
if str(WEB_DIR) not in sys.path:
    sys.path.insert(0, str(WEB_DIR))

import vibemotion_preview as vp  # noqa: E402


class ValidatePreviewRequestTests(unittest.TestCase):
    def test_none_and_empty_defaults(self) -> None:
        for payload in (None, {}):
            req = vp.validate_preview_request(payload)
            self.assertIsNone(req["frames"])
            self.assertIsNone(req["theme"])
            self.assertIsNone(req["plan"])

    def test_valid_frames_dedup_preserve_order(self) -> None:
        req = vp.validate_preview_request({"frames": [180, 25, 180, 0]})
        self.assertEqual(req["frames"], [180, 25, 0])

    def test_invalid_frames_rejected(self) -> None:
        bad_cases = [
            "25",
            25,
            True,
            [],
            [1, 2, 3, 4, 5, 6, 7],
            [-1],
            [1.5],
            ["25"],
            [True],
            [None],
        ]
        for frames in bad_cases:
            with self.subTest(frames=frames):
                with self.assertRaises(vp.PreviewValidationError):
                    vp.validate_preview_request({"frames": frames})

    def test_theme_and_plan_validation(self) -> None:
        self.assertEqual(
            vp.validate_preview_request({"theme": "vox_magazine"})["theme"],
            "vox_magazine",
        )
        self.assertEqual(
            vp.validate_preview_request({"visualStyle": "vox-editorial"})["theme"],
            "vox_magazine",
        )
        for bad in [{"theme": "unknown-style"}, {"theme": ""}, {"theme": 123}, {"theme": "../x"}]:
            with self.assertRaises(vp.PreviewValidationError):
                vp.validate_preview_request(bad)
        for bad_plan in [[], "x", {"shots": "nope"}]:
            with self.assertRaises(vp.PreviewValidationError):
                vp.validate_preview_request({"plan": bad_plan})
        with self.assertRaises(vp.PreviewValidationError):
            vp.validate_preview_request(["not", "dict"])


class ResolvePreviewStillPathTests(unittest.TestCase):
    def test_traversal_and_bad_names_rejected(self) -> None:
        bad_names = [
            "../vm-preview-abcdef123456-f1.png",
            "..%2fvm-preview-abcdef123456-f1.png",
            "%2e%2e%5cvm-preview-abcdef123456-f1.png",
            "/tmp/vm-preview-abcdef123456-f1.png",
            "..\\vm-preview-abcdef123456-f1.png",
            "sub/vm-preview-abcdef123456-f1.png",
            "vm-preview-abcdef123456-f1.jpg",
            "vm-preview-abcdef123456-f1.png.sh",
            "evil.png",
            "",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name in bad_names:
                with self.subTest(name=name):
                    with self.assertRaises(vp.PreviewValidationError):
                        vp.resolve_preview_still_path(name, Path(tmp))

    def test_valid_name_resolves_under_cache_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            path = vp.resolve_preview_still_path("vm-preview-abcdef123456-f180.png", base)
            self.assertEqual(path, base / "vm-preview-abcdef123456-f180.png")
            self.assertEqual(path.parent, base)


class RenderPreviewStillsTests(unittest.TestCase):
    def _make_fake_remotion(self, root: Path) -> Path:
        remotion = root / "remotion"
        (remotion / "src").mkdir(parents=True)
        (remotion / "src" / "index.ts").write_text("// entry", encoding="utf-8")
        (remotion / "node_modules").mkdir()
        public = remotion / "public"
        public.mkdir()
        (public / "director_plan.json").write_text(
            json.dumps(
                {
                    "metadata": {"visualStyle": "vox_magazine", "totalFrames": 1200, "fps": 30},
                    "artDirection": {"seed": 1},
                    "shots": [
                        {"id": "s0", "sceneId": "scene-01", "startFrame": 0, "durationInFrames": 150, "archetype": "kinetic_hero"},
                        {"id": "s1", "sceneId": "scene-01", "startFrame": 150, "durationInFrames": 200, "archetype": "metric_spotlight"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        (public / "timeline.json").write_text(
            json.dumps(
                {
                    "metadata": {"totalFrames": 1200, "fps": 30, "width": 1920, "height": 1080, "language": "zh-CN"},
                    "scenes": [{"id": "scene-01"}],
                    "subtitles": [],
                }
            ),
            encoding="utf-8",
        )
        return remotion

    def test_mock_subprocess_success_returns_metadata_and_cleans_props(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remotion = self._make_fake_remotion(root)
            cache = root / "cache"

            def fake_run(cmd, cwd=None, capture_output=None, text=None, timeout=None, check=None):
                self.assertEqual(Path(cwd), remotion)
                self.assertIn("DirectedVideo", cmd)
                out_file = Path(cmd[cmd.index("DirectedVideo") + 1])
                out_file.write_bytes(b"\x89PNG\r\n\x1a\n-fake")
                return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

            with mock.patch.object(vp.shutil, "which", return_value="/usr/bin/npx"), mock.patch.object(
                vp.subprocess, "run", side_effect=fake_run
            ):
                items = vp.render_preview_stills({"frames": [40, 200], "theme": "black_gold_cinema"}, cache_dir=cache, remotion_dir=remotion)

            self.assertEqual(len(items), 2)
            self.assertEqual(items[0]["frame"], 40)
            self.assertEqual(items[0]["archetype"], "kinetic_hero")
            self.assertTrue(items[0]["url"].startswith("/api/vibemotion/preview-stills/vm-preview-"))
            self.assertEqual(items[1]["archetype"], "metric_spotlight")
            # props 临时文件必须已清理，只留下 PNG
            self.assertEqual(list(cache.glob("*.json")), [])

    def test_nonzero_exit_raises_render_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remotion = self._make_fake_remotion(root)
            fake = subprocess.CompletedProcess(["npx"], 1, stdout="", stderr="Webpack exploded at line 42")
            with mock.patch.object(vp.shutil, "which", return_value="/usr/bin/npx"), mock.patch.object(
                vp.subprocess, "run", return_value=fake
            ):
                with self.assertRaises(vp.PreviewRenderError) as ctx:
                    vp.render_preview_stills({"frames": [10]}, cache_dir=root / "c", remotion_dir=remotion)
            self.assertIn("Webpack exploded", str(ctx.exception))

    def test_timeout_raises_render_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remotion = self._make_fake_remotion(root)
            with mock.patch.object(vp.shutil, "which", return_value="/usr/bin/npx"), mock.patch.object(
                vp.subprocess, "run", side_effect=subprocess.TimeoutExpired(cmd=["npx"], timeout=1)
            ):
                with self.assertRaises(vp.PreviewRenderError) as ctx:
                    vp.render_preview_stills({"frames": [10]}, cache_dir=root / "c", remotion_dir=remotion, timeout=1)
            self.assertIn("超时", str(ctx.exception))

    def test_missing_output_or_missing_env_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            remotion = self._make_fake_remotion(root)
            ok_proc = subprocess.CompletedProcess(["npx"], 0, stdout="ok", stderr="")
            with mock.patch.object(vp.shutil, "which", return_value="/usr/bin/npx"), mock.patch.object(
                vp.subprocess, "run", return_value=ok_proc
            ):
                with self.assertRaises(vp.PreviewRenderError):
                    vp.render_preview_stills({"frames": [10]}, cache_dir=root / "c", remotion_dir=remotion)

            with mock.patch.object(vp.shutil, "which", return_value=None):
                with self.assertRaises(vp.PreviewRenderError):
                    vp.render_preview_stills({"frames": [10]}, cache_dir=root / "c", remotion_dir=remotion)


if __name__ == "__main__":
    unittest.main()
