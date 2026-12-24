#!/usr/bin/env python3
"""ip_profile 单元测试。

覆盖范围
--------
* CRUD 往返（创建 / 读取 / 部分更新 / 删除 / 列举）与 JSON 原子落盘；
* 字段级校验错误（缺创作者名、Handle 非法、强调色非 hex）；
* 资产上传白名单（拒绝 .sh、.svg）、大小限制（空文件 / 超 20MB）；
* 文件名规范化与 ``../`` 目录穿越拒绝（save_asset / get_asset_path）；
* delete_profile 清理整棵档案目录（含 assets）。
"""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from pipeline.ip_profile import (
    ASSET_EXTENSIONS,
    IP_PROFILES_DIR,
    MAX_ASSET_BYTES,
    AssetNotFound,
    IPProfile,
    ProfileNotFound,
    ProfileValidationError,
    assets_dir,
    create_profile,
    delete_profile,
    get_asset_path,
    get_profile,
    list_assets,
    list_profiles,
    new_profile_id,
    save_asset,
    secure_asset_filename,
    update_profile,
)


def _valid_payload(**overrides: object) -> dict:
    payload = {
        "display_name": "张三",
        "handle": "@ai_zhangsan",
        "tagline": "用代码讲清楚 AI",
        "catchphrase": "今天我们用三分钟搞懂它",
        "cta": "关注我，下期继续拆解",
        "accent_color": "#4ECDC4",
    }
    payload.update(overrides)
    return payload


class IPProfileTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="ip-profile-test-"))

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def _create(self, **overrides: object) -> IPProfile:
        return create_profile(_valid_payload(**overrides), root=self.root)


class ProfileCrudTests(IPProfileTestBase):
    """CRUD 往返与持久化。"""

    def test_create_persists_json(self) -> None:
        profile = self._create()

        self.assertIsInstance(profile, IPProfile)
        self.assertEqual(profile.display_name, "张三")
        self.assertEqual(profile.handle, "@ai_zhangsan")
        self.assertEqual(profile.accent_color, "#4ECDC4")
        self.assertIsNone(profile.avatar_file)
        self.assertIsNone(profile.voice_id)
        # 短 uuid4 id
        self.assertEqual(len(profile.id), 12)
        self.assertTrue(all(ch in "0123456789abcdef" for ch in profile.id))
        # ISO8601 时间戳
        self.assertRegex(profile.created_at, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
        self.assertEqual(profile.created_at, profile.updated_at)

        json_path = self.root / f"{profile.id}.json"
        self.assertTrue(json_path.is_file())
        stored = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["id"], profile.id)
        self.assertEqual(stored["display_name"], "张三")
        self.assertEqual(stored["handle"], "@ai_zhangsan")
        self.assertEqual(stored["catchphrase"], "今天我们用三分钟搞懂它")
        self.assertEqual(stored["cta"], "关注我，下期继续拆解")
        # 原子写入不留临时文件
        leftovers = [p.name for p in self.root.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_get_profile_roundtrip(self) -> None:
        created = self._create()
        loaded = get_profile(created.id, root=self.root)
        self.assertEqual(loaded.to_dict(), created.to_dict())

    def test_get_profile_missing_raises(self) -> None:
        with self.assertRaises(ProfileNotFound):
            get_profile("not_exists_1234", root=self.root)

    def test_get_profile_rejects_traversal_id(self) -> None:
        for bad_id in ("../evil", "a/../../b", "sub/dir"):
            with self.assertRaises(ProfileValidationError):
                get_profile(bad_id, root=self.root)

    def test_update_merges_partial_fields(self) -> None:
        created = self._create()
        updated = update_profile(
            created.id,
            {"tagline": "新的简介", "avatar_file": "avatar.png", "voice_id": "voice-abc"},
            root=self.root,
        )

        self.assertEqual(updated.tagline, "新的简介")
        self.assertEqual(updated.avatar_file, "avatar.png")
        self.assertEqual(updated.voice_id, "voice-abc")
        # 未提交字段保持原值
        self.assertEqual(updated.display_name, created.display_name)
        self.assertEqual(updated.catchphrase, created.catchphrase)
        self.assertEqual(updated.accent_color, created.accent_color)
        # id / created_at 不可被覆盖
        self.assertEqual(updated.id, created.id)
        self.assertEqual(updated.created_at, created.created_at)
        # 落盘生效
        self.assertEqual(get_profile(created.id, root=self.root).tagline, "新的简介")

    def test_update_ignores_id_and_timestamps(self) -> None:
        created = self._create()
        updated = update_profile(
            created.id,
            {"id": "hacked", "created_at": "1999-01-01T00:00:00Z", "display_name": "李四"},
            root=self.root,
        )
        self.assertEqual(updated.id, created.id)
        self.assertEqual(updated.created_at, created.created_at)
        self.assertEqual(updated.display_name, "李四")
        self.assertFalse((self.root / "hacked.json").exists())

    def test_update_invalid_field_does_not_write_disk(self) -> None:
        created = self._create()
        before = (self.root / f"{created.id}.json").read_text(encoding="utf-8")
        with self.assertRaises(ProfileValidationError):
            update_profile(created.id, {"handle": "no_at_sign"}, root=self.root)
        after = (self.root / f"{created.id}.json").read_text(encoding="utf-8")
        self.assertEqual(before, after)
        self.assertEqual(get_profile(created.id, root=self.root).handle, "@ai_zhangsan")

    def test_update_missing_profile_raises(self) -> None:
        with self.assertRaises(ProfileNotFound):
            update_profile("missing_id_0001", {"tagline": "x"}, root=self.root)

    def test_list_profiles(self) -> None:
        first = self._create(display_name="甲", handle="@jia")
        second = self._create(display_name="乙", handle="@yi")

        listed = list_profiles(root=self.root)
        self.assertEqual({p.id for p in listed}, {first.id, second.id})
        self.assertEqual(len(listed), 2)

    def test_list_profiles_empty_root(self) -> None:
        self.assertEqual(list_profiles(root=self.root / "no_such_dir"), [])

    def test_list_profiles_skips_broken_json(self) -> None:
        profile = self._create()
        (self.root / "broken.json").write_text("{ not json", encoding="utf-8")
        listed = list_profiles(root=self.root)
        self.assertEqual([p.id for p in listed], [profile.id])

    def test_delete_profile_removes_json_and_assets(self) -> None:
        profile = self._create()
        save_asset(profile.id, "shot.png", b"png-bytes", root=self.root)
        save_asset(profile.id, "clip.mp4", b"mp4-bytes", root=self.root)

        assets_path = assets_dir(profile.id, root=self.root)
        self.assertTrue(assets_path.is_dir())
        self.assertEqual(list_assets(profile.id, root=self.root), ["clip.mp4", "shot.png"])

        delete_profile(profile.id, root=self.root)

        self.assertFalse((self.root / f"{profile.id}.json").exists())
        self.assertFalse(assets_path.exists())
        self.assertFalse((self.root / profile.id).exists())
        self.assertEqual(list_profiles(root=self.root), [])

    def test_delete_missing_profile_raises(self) -> None:
        with self.assertRaises(ProfileNotFound):
            delete_profile("missing_id_0002", root=self.root)

    def test_delete_rejects_traversal_id(self) -> None:
        with self.assertRaises(ProfileValidationError):
            delete_profile("../outside", root=self.root)

    def test_delete_rejects_traversal_before_any_filesystem_side_effect(self) -> None:
        """越界 id 必须在 unlink / 递归删除之前被拒绝：root 之上的目录不得被删。"""
        sibling = self.root.parent / f"outside_{new_profile_id()}"
        sibling.mkdir(parents=True, exist_ok=True)
        marker = sibling / "keep.txt"
        marker.write_text("must-survive", encoding="utf-8")
        try:
            for bad_id in ("..", "../..", "../" + sibling.name, "..\\..", "/etc", "C:\\Windows"):
                with self.subTest(profile_id=bad_id):
                    with self.assertRaises(ProfileValidationError) as ctx:
                        delete_profile(bad_id, root=self.root)
                    self.assertIn("id", ctx.exception.fields)
            # 越界目录与其中的文件必须完好无损
            self.assertTrue(sibling.is_dir())
            self.assertEqual(marker.read_text(encoding="utf-8"), "must-survive")
        finally:
            shutil.rmtree(sibling, ignore_errors=True)

    def test_all_entrypoints_reject_traversal_id_with_id_field(self) -> None:
        """所有 *_profile_id 入口都复用同一校验：抛 ProfileValidationError 且错误键为 id。"""
        bad_ids = ("..", "../evil", "a/../../b", "/abs/path", "sub/dir", "", "   ")
        for bad_id in bad_ids:
            with self.subTest(profile_id=bad_id):
                for call in (
                    lambda: get_profile(bad_id, root=self.root),
                    lambda: update_profile(bad_id, {"tagline": "x"}, root=self.root),
                    lambda: delete_profile(bad_id, root=self.root),
                    lambda: list_assets(bad_id, root=self.root),
                    lambda: assets_dir(bad_id, root=self.root),
                    lambda: save_asset(bad_id, "a.png", b"x", root=self.root),
                    lambda: get_asset_path(bad_id, "a.png", root=self.root),
                ):
                    with self.assertRaises(ProfileValidationError) as ctx:
                        call()
                    self.assertIn("id", ctx.exception.fields)

    def test_default_root_constant_is_templates_dir(self) -> None:
        self.assertEqual(IP_PROFILES_DIR.name, "ip_profiles")
        self.assertEqual(IP_PROFILES_DIR.parent.name, "templates")


class ProfileValidationTests(IPProfileTestBase):
    """字段级校验错误。"""

    def test_missing_display_name(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(display_name=""), root=self.root)
        fields = ctx.exception.fields
        self.assertIn("display_name", fields)
        self.assertIn("创作者名", fields["display_name"])
        # 未落盘任何文件
        self.assertEqual(list(self.root.glob("*.json")), [])

    def test_whitespace_display_name(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(display_name="   "), root=self.root)
        self.assertIn("display_name", ctx.exception.fields)

    def test_invalid_handle_no_at(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(handle="ai_zhangsan"), root=self.root)
        self.assertIn("handle", ctx.exception.fields)
        self.assertIn("Handle", ctx.exception.fields["handle"])

    def test_invalid_handle_bad_chars(self) -> None:
        for bad in ("@ai-zhang", "@ai zhang", "@", "@中文名", "@a.b", ""):
            with self.subTest(handle=bad):
                with self.assertRaises(ProfileValidationError) as ctx:
                    create_profile(_valid_payload(handle=bad), root=self.root)
                self.assertIn("handle", ctx.exception.fields)

    def test_valid_handles_accepted(self) -> None:
        for good in ("@a", "@ai_zhangsan", "@User123", "@" + "x" * 48):
            with self.subTest(handle=good):
                profile = self._create(handle=good)
                self.assertEqual(profile.handle, good)

    def test_invalid_accent_color(self) -> None:
        for bad in ("4ECDC4", "#4ECDC", "#GGGGGG", "red", "#4ECDC4FF", ""):
            with self.subTest(color=bad):
                with self.assertRaises(ProfileValidationError) as ctx:
                    create_profile(_valid_payload(accent_color=bad), root=self.root)
                self.assertIn("accent_color", ctx.exception.fields)
                self.assertIn("RRGGBB", ctx.exception.fields["accent_color"])

    def test_valid_accent_colors_accepted(self) -> None:
        for good in ("#4ECDC4", "#e3b35a", "#000000", "#FFFFFF"):
            with self.subTest(color=good):
                profile = self._create(accent_color=good)
                self.assertEqual(profile.accent_color, good)

    def test_multiple_field_errors_reported_together(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(
                _valid_payload(display_name="", handle="bad handle", accent_color="not-hex"),
                root=self.root,
            )
        fields = ctx.exception.fields
        self.assertEqual(set(fields), {"display_name", "handle", "accent_color"})
        for message in fields.values():
            self.assertTrue(message.strip())

    def test_handle_and_color_errors_are_chinese(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(handle="bad", accent_color="0x00ff00"), root=self.root)
        for message in ctx.exception.fields.values():
            self.assertTrue(
                any("\u4e00" <= ch <= "\u9fff" for ch in message),
                f"错误信息应包含中文：{message}",
            )

    def test_avatar_file_rejects_path_components(self) -> None:
        for bad in ("../avatar.png", "sub/avatar.png", "/etc/avatar.png"):
            with self.subTest(avatar=bad):
                with self.assertRaises(ProfileValidationError) as ctx:
                    create_profile(_valid_payload(avatar_file=bad), root=self.root)
                self.assertIn("avatar_file", ctx.exception.fields)

    def test_avatar_file_rejects_non_image_extension(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(avatar_file="payload.sh"), root=self.root)
        self.assertIn("avatar_file", ctx.exception.fields)

    def test_avatar_file_accepts_image_names(self) -> None:
        for good in ("avatar.png", "me.JPG", "portrait.webp", None):
            with self.subTest(avatar=good):
                profile = self._create(avatar_file=good)
                self.assertEqual(profile.avatar_file, good)

    def test_voice_id_nullable(self) -> None:
        self.assertIsNone(self._create(voice_id=None).voice_id)
        self.assertEqual(self._create(voice_id="voice_123").voice_id, "voice_123")

    # ---------------- voice_provider（克隆成功的服务商）----------------
    def test_voice_provider_nullable_and_whitelisted(self) -> None:
        """voice_provider 可为 None，也可写白名单内 Provider。"""
        self.assertIsNone(self._create(voice_provider=None).voice_provider)
        for provider in ("fish_audio", "minimax", "elevenlabs", "local"):
            with self.subTest(provider=provider):
                profile = self._create(voice_id="vc_1", voice_provider=provider)
                self.assertEqual(profile.voice_provider, provider)

    def test_voice_provider_rejects_edge_tts(self) -> None:
        """edge_tts 是系统音色回退，无法克隆 —— 绝不能记为已克隆的服务商。"""
        with self.assertRaises(ProfileValidationError) as ctx:
            self._create(voice_id="vc_1", voice_provider="edge_tts")
        fields = ctx.exception.fields
        self.assertIn("voice_provider", fields)
        self.assertIn("edge_tts", fields["voice_provider"])
        self.assertIn("不能克隆", fields["voice_provider"])

    def test_voice_provider_rejects_unknown_and_blank(self) -> None:
        """未知 Provider 与纯空白一律拒绝（纯空白不得被当成「已设置」）。"""
        for bad in ("bogus", "   ", "fish"):
            with self.subTest(bad=bad):
                with self.assertRaises(ProfileValidationError) as ctx:
                    self._create(voice_provider=bad)
                self.assertIn("voice_provider", ctx.exception.fields)

    def test_voice_provider_empty_string_clears_to_null(self) -> None:
        """空串按「清空」处理（与 voice_id 同款语义），不视为非法值。"""
        self.assertIsNone(self._create(voice_provider="").voice_provider)

    def test_voice_provider_persists_and_roundtrips(self) -> None:
        """voice_provider 必须落盘并在 to_dict/from_dict 往返后保留。"""
        profile = self._create(voice_id="vc_abc", voice_provider="fish_audio")
        self.assertEqual(profile.to_dict()["voice_provider"], "fish_audio")
        loaded = get_profile(profile.id, root=self.root)
        self.assertEqual(loaded.voice_provider, "fish_audio")
        self.assertEqual(
            IPProfile.from_dict(profile.to_dict()).voice_provider, "fish_audio"
        )

    def test_voice_provider_updatable_via_update_profile(self) -> None:
        """update_profile 必须接受 voice_provider（否则克隆成功后写不回去）。"""
        profile = self._create()
        updated = update_profile(
            profile.id,
            {"voice_id": "vc_xyz", "voice_provider": "elevenlabs"},
            root=self.root,
        )
        self.assertEqual(updated.voice_id, "vc_xyz")
        self.assertEqual(updated.voice_provider, "elevenlabs")

    def test_too_long_name_rejected(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            create_profile(_valid_payload(display_name="名" * 200), root=self.root)
        self.assertIn("display_name", ctx.exception.fields)

    def test_non_dict_payload_rejected(self) -> None:
        with self.assertRaises(ProfileValidationError):
            create_profile("not-a-dict", root=self.root)  # type: ignore[arg-type]

    def test_validate_directly(self) -> None:
        profile = IPProfile(id=new_profile_id(), display_name="", handle="bad", accent_color="x")
        with self.assertRaises(ProfileValidationError) as ctx:
            profile.validate()
        self.assertEqual(set(ctx.exception.fields), {"display_name", "handle", "accent_color"})

    def test_to_dict_from_dict_roundtrip(self) -> None:
        profile = self._create()
        again = IPProfile.from_dict(profile.to_dict())
        self.assertEqual(again.to_dict(), profile.to_dict())
        self.assertEqual(profile.clone().to_dict(), profile.to_dict())


class AssetTests(IPProfileTestBase):
    """资产上传、白名单、大小限制与穿越防护。"""

    def setUp(self) -> None:
        super().setUp()
        self.profile = self._create()

    # --------------------------- 正常路径 --------------------------- #
    def test_save_and_read_image_asset(self) -> None:
        name = save_asset(self.profile.id, "shot.png", b"\x89PNG\r\n", root=self.root)
        self.assertEqual(name, "shot.png")

        path = get_asset_path(self.profile.id, name, root=self.root)
        self.assertTrue(path.is_file())
        self.assertEqual(path.read_bytes(), b"\x89PNG\r\n")
        self.assertTrue(path.is_relative_to(assets_dir(self.profile.id, root=self.root).resolve()))

    def test_all_whitelisted_extensions_accepted(self) -> None:
        for ext in sorted(ASSET_EXTENSIONS):
            with self.subTest(ext=ext):
                name = save_asset(self.profile.id, f"asset{ext}", b"0" * 16, root=self.root)
                self.assertEqual(name, f"asset{ext}")
                self.assertTrue(get_asset_path(self.profile.id, name, root=self.root).is_file())

    def test_uppercase_extension_normalized_ok(self) -> None:
        name = save_asset(self.profile.id, "CLIP.MP4", b"vid", root=self.root)
        self.assertEqual(name, "CLIP.MP4")
        self.assertTrue(get_asset_path(self.profile.id, name, root=self.root).is_file())

    def test_list_assets(self) -> None:
        save_asset(self.profile.id, "b.png", b"1", root=self.root)
        save_asset(self.profile.id, "a.mp4", b"2", root=self.root)
        self.assertEqual(list_assets(self.profile.id, root=self.root), ["a.mp4", "b.png"])

    # --------------------------- 扩展名白名单 --------------------------- #
    def test_rejects_shell_extension(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            save_asset(self.profile.id, "evil.sh", b"#!/bin/sh\necho pwned\n", root=self.root)
        self.assertIn("filename", ctx.exception.fields)
        self.assertEqual(list_assets(self.profile.id, root=self.root), [])

    def test_rejects_other_disallowed_extensions(self) -> None:
        for bad in ("x.svg", "x.exe", "x.py", "x.html", "x", "x.gif"):
            with self.subTest(name=bad):
                with self.assertRaises(ProfileValidationError) as ctx:
                    save_asset(self.profile.id, bad, b"data", root=self.root)
                self.assertIn("filename", ctx.exception.fields)
        self.assertEqual(list_assets(self.profile.id, root=self.root), [])

    # --------------------------- 大小限制 --------------------------- #
    def test_rejects_empty_file(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            save_asset(self.profile.id, "empty.png", b"", root=self.root)
        self.assertIn("filename", ctx.exception.fields)

    def test_rejects_oversized_file(self) -> None:
        with self.assertRaises(ProfileValidationError) as ctx:
            save_asset(self.profile.id, "huge.mp4", b"0" * (MAX_ASSET_BYTES + 1), root=self.root)
        self.assertIn("filename", ctx.exception.fields)
        self.assertEqual(list_assets(self.profile.id, root=self.root), [])

    def test_exactly_max_size_accepted(self) -> None:
        name = save_asset(self.profile.id, "limit.mp4", b"0" * MAX_ASSET_BYTES, root=self.root)
        path = get_asset_path(self.profile.id, name, root=self.root)
        self.assertEqual(path.stat().st_size, MAX_ASSET_BYTES)

    def test_max_asset_bytes_is_20mb(self) -> None:
        self.assertEqual(MAX_ASSET_BYTES, 20 * 1024 * 1024)

    def test_non_bytes_payload_rejected(self) -> None:
        with self.assertRaises(ProfileValidationError):
            save_asset(self.profile.id, "x.png", "not-bytes", root=self.root)  # type: ignore[arg-type]

    def test_save_asset_unknown_profile_raises(self) -> None:
        with self.assertRaises(ProfileNotFound):
            save_asset("missing_id_0003", "x.png", b"data", root=self.root)

    # --------------------------- 文件名规范化 --------------------------- #
    def test_traversal_filename_lands_inside_assets(self) -> None:
        """``../x.png`` 规范化成 ``x.png``，且必须落在 assets 目录内。"""
        name = save_asset(self.profile.id, "../x.png", b"data", root=self.root)
        self.assertEqual(name, "x.png")

        assets_root = assets_dir(self.profile.id, root=self.root).resolve()
        resolved = get_asset_path(self.profile.id, name, root=self.root)
        self.assertEqual(resolved.parent, assets_root)
        self.assertEqual(resolved.read_bytes(), b"data")
        # 绝不写到 assets 目录之外
        self.assertFalse((self.root / "x.png").exists())
        self.assertFalse((self.root / self.profile.id / "x.png").exists())

    # --------------------------- 穿越防护 --------------------------- #
    def test_get_asset_path_rejects_traversal(self) -> None:
        # 在 assets 目录外放一个真实文件，确认穿越读取被拒
        outside = self.root / "secret.png"
        outside.write_bytes(b"top-secret")

        for bad in (
            "../secret.png",
            "../../secret.png",
            "sub/../../secret.png",
            str(outside),
            "../" + f"{self.profile.id}.json",
            "..",
            "",
            "  ",
        ):
            with self.subTest(asset=bad):
                with self.assertRaises(AssetNotFound):
                    get_asset_path(self.profile.id, bad, root=self.root)

    def test_get_asset_path_missing_file(self) -> None:
        with self.assertRaises(AssetNotFound):
            get_asset_path(self.profile.id, "nope.png", root=self.root)

    def test_get_asset_path_rejects_symlink_escape(self) -> None:
        outside = self.root / "outside.png"
        outside.write_bytes(b"leak")
        link = assets_dir(self.profile.id, root=self.root) / "link.png"
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(outside)

        with self.assertRaises(AssetNotFound):
            get_asset_path(self.profile.id, "link.png", root=self.root)

    def test_get_asset_path_rejects_assets_dir_itself(self) -> None:
        assets_dir(self.profile.id, root=self.root).mkdir(parents=True, exist_ok=True)
        with self.assertRaises(AssetNotFound):
            get_asset_path(self.profile.id, ".", root=self.root)

    def test_get_asset_path_rejects_traversal_profile_id(self) -> None:
        with self.assertRaises(ProfileValidationError):
            get_asset_path("../other", "x.png", root=self.root)

    def test_secure_asset_filename_only_keeps_safe_chars(self) -> None:
        self.assertEqual(secure_asset_filename("../../etc/passwd.png"), "passwd.png")
        self.assertEqual(secure_asset_filename("C:\\tmp\\clip.mp4"), "clip.mp4")
        self.assertEqual(secure_asset_filename("我的 截图(1).png"), "1_.png")
        self.assertEqual(secure_asset_filename("..png"), "png")
        self.assertNotIn("/", secure_asset_filename("a/b/c.png"))
        self.assertNotIn("..", secure_asset_filename("a..b.png"))
        for safe in (secure_asset_filename("x.png"), secure_asset_filename("a-b_c.png")):
            self.assertRegex(safe, r"^[A-Za-z0-9._-]+$")

    def test_secure_asset_filename_rejects_empty(self) -> None:
        for bad in ("", "   ", "../../", "/"):
            with self.subTest(name=bad):
                with self.assertRaises(ProfileValidationError):
                    secure_asset_filename(bad)

    def test_assets_isolated_between_profiles(self) -> None:
        other = self._create(display_name="乙", handle="@yi")
        save_asset(self.profile.id, "mine.png", b"mine", root=self.root)

        with self.assertRaises(AssetNotFound):
            get_asset_path(other.id, "mine.png", root=self.root)

        save_asset(other.id, "mine.png", b"theirs", root=self.root)
        self.assertEqual(
            get_asset_path(self.profile.id, "mine.png", root=self.root).read_bytes(), b"mine"
        )
        self.assertEqual(
            get_asset_path(other.id, "mine.png", root=self.root).read_bytes(), b"theirs"
        )

    def test_asset_write_is_atomic_no_temp_left(self) -> None:
        save_asset(self.profile.id, "shot.png", b"payload", root=self.root)
        leftovers = [
            p.name for p in assets_dir(self.profile.id, root=self.root).iterdir() if p.name.endswith(".tmp")
        ]
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
