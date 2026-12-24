#!/usr/bin/env python3
"""5 幕导演编排引擎 project_director 的单元测试。"""
from __future__ import annotations

import json
import os
from unittest import mock

import unittest

try:
    from . import project_director as pd
except ImportError:  # pragma: no cover
    import project_director as pd  # type: ignore


BRIEF = {
    "name": "Anything2Explainer",
    "tagline": "把任意视频拆成可复用的科普模板",
    "tech_stack": ["Python", "Remotion", "TypeScript"],
    "directory_tree": (
        ".\n"
        "├── pipeline/\n"
        "│   └── director.py\n"
        "├── remotion/\n"
        "│   └── src/\n"
        "└── web/\n"
        "    └── server.py\n"
    ),
    "code_snippets": [
        {"filepath": "pipeline/director.py", "language": "python", "content": "def main(): pass",
         "line_count": 1},
        {"filepath": "web/server.py", "language": "python", "content": "app = None", "line_count": 1},
    ],
    "readme_excerpt": "Anything2Explainer 自动生成科普视频",
    "root": "/tmp/demo",
    "stats": {"files": 12},
}

IP_PROFILE = {
    "id": "ip_1",
    "display_name": "张三",
    "handle": "@ai_zhangsan",
    "tagline": "让项目自己会说话",
    "catchphrase": "上代码，看效果",
    "cta": "关注我，做点真东西",
    "accent_color": "#5E6AD2",
    "avatar_file": "avatar.png",
    "voice_id": None,
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z",
}


def _clean_env(**extra: str) -> dict[str, str]:
    """返回一个不含 DEEPSEEK_API_KEY 的环境变量字典。"""
    env = {k: v for k, v in os.environ.items() if k != "DEEPSEEK_API_KEY"}
    env.update(extra)
    return env



class BuildLaunchPlanRulePathTest(unittest.TestCase):
    """无 DEEPSEEK_API_KEY 时必须走规则草案并且不抛错。"""

    def setUp(self) -> None:
        self._patch = mock.patch.dict(os.environ, _clean_env(), clear=True)
        self._patch.start()
        self.addCleanup(self._patch.stop)
        self._env_patch = mock.patch.object(pd, "_read_env_file", return_value={})
        self._env_patch.start()
        self.addCleanup(self._env_patch.stop)

    def test_no_api_key_falls_back_to_rule_without_raising(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        metadata = plan["metadata"]
        self.assertEqual(metadata["draft_source"], "rule")
        self.assertEqual(metadata["fps"], 30)
        self.assertEqual(metadata["aspectRatio"], "9:16")
        self.assertEqual(metadata["width"], 1080)
        self.assertEqual(metadata["height"], 1920)
        self.assertEqual(metadata["totalFrames"], 900)
        self.assertIsInstance(metadata["warnings"], list)

    def test_plan_top_level_shape(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(
            set(plan.keys()), {"metadata", "project", "ipProfile", "audio", "scenes"}
        )
        self.assertEqual(plan["project"]["name"], "Anything2Explainer")
        self.assertEqual(plan["project"]["techStack"], ["Python", "Remotion", "TypeScript"])
        self.assertEqual(plan["ipProfile"]["displayName"], "张三")
        self.assertEqual(plan["ipProfile"]["handle"], "@ai_zhangsan")
        self.assertEqual(plan["ipProfile"]["accentColor"], "#5E6AD2")
        self.assertIsNone(plan["audio"]["voiceoverFile"])
        self.assertIsNone(plan["audio"]["sfxFile"])
        self.assertIsNone(plan["audio"]["bgmFile"])

    def test_five_scene_kinds_in_order(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        kinds = [scene["kind"] for scene in plan["scenes"]]
        self.assertEqual(kinds, ["hook", "code_demo", "architecture", "ui_showcase", "ip_outro"])
        self.assertEqual([s["id"] for s in plan["scenes"]], ["s1", "s2", "s3", "s4", "s5"])

    def test_start_frames_accumulate_to_total_frames(self) -> None:
        for duration in (30, 45, 60):
            with self.subTest(duration=duration):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": duration})
                total = plan["metadata"]["totalFrames"]
                self.assertEqual(total, duration * 30)
                cursor = 0
                for scene in plan["scenes"]:
                    self.assertEqual(scene["startFrame"], cursor)
                    self.assertGreater(scene["durationInFrames"], 0)
                    cursor += scene["durationInFrames"]
                self.assertEqual(cursor, total)

    def test_hook_is_three_seconds(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        hook = plan["scenes"][0]
        self.assertEqual(hook["durationInFrames"], 90)

    def test_scene_ratio_budget(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 60})
        total = plan["metadata"]["totalFrames"]
        remaining = total - 90
        by_kind = {s["kind"]: s["durationInFrames"] for s in plan["scenes"]}
        self.assertAlmostEqual(by_kind["code_demo"], round(remaining * 0.25), delta=1)
        self.assertAlmostEqual(by_kind["architecture"], round(remaining * 0.20), delta=1)
        self.assertAlmostEqual(by_kind["ui_showcase"], round(remaining * 0.25), delta=1)
        self.assertGreater(by_kind["ip_outro"], 0)

    def test_aspect_ratio_resolution_switch(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"aspect_ratio": "16:9"})
        self.assertEqual(plan["metadata"]["aspectRatio"], "16:9")
        self.assertEqual(plan["metadata"]["width"], 1920)
        self.assertEqual(plan["metadata"]["height"], 1080)
        self.assertEqual(plan["metadata"]["totalFrames"], 900)

    def test_unknown_aspect_ratio_and_duration_normalized(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"aspect_ratio": "bogus", "duration": 17})
        self.assertEqual(plan["metadata"]["aspectRatio"], "9:16")
        self.assertIn(plan["metadata"]["durationSeconds"], (30, 45, 60))
        self.assertEqual(plan["metadata"]["totalFrames"], plan["metadata"]["durationSeconds"] * 30)

    def test_voice_provider_recorded(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"voice_provider": "fish_audio"})
        self.assertEqual(plan["audio"]["voiceProvider"], "fish_audio")

    # ---------------- 克隆声纹必须传进 plan（否则配音阶段必炸）----------------
    def test_cloned_voice_id_reaches_plan_for_runner(self) -> None:
        """克隆成功的 voice_id 必须出现在 ipProfile.voiceId 与 audio.voiceId。

        `project_runner._voice_id` 依次读 audio.voiceId → audio.voice_id →
        ipProfile.voiceId。此前 plan 一个都不带，克隆型 Provider 合成时直接抛
        「缺少可用的 voice_id」，克隆等于白做。
        """
        profile = dict(IP_PROFILE, voice_id="vc_fish_001", voice_provider="fish_audio")
        plan = pd.build_launch_plan(BRIEF, profile, {"voice_provider": "fish_audio"})
        self.assertEqual(plan["ipProfile"]["voiceId"], "vc_fish_001")
        self.assertEqual(plan["audio"]["voiceId"], "vc_fish_001")
        self.assertEqual(plan["ipProfile"]["voiceProvider"], "fish_audio")

    def test_voice_id_round_trips_through_runner_helper(self) -> None:
        """plan 里的 voiceId 必须能被 runner 的 _voice_id 取到（端到端契约）。"""
        from pipeline.project_runner import _voice_id

        profile = dict(IP_PROFILE, voice_id="vc_fish_001")
        plan = pd.build_launch_plan(BRIEF, profile, {"voice_provider": "fish_audio"})
        # 走一遍 JSON 往返：plan 要被写进 project_plan.json 再被 runner 读取。
        round_tripped = json.loads(json.dumps(plan))
        self.assertEqual(_voice_id(round_tripped), "vc_fish_001")

    def test_missing_voice_id_stays_null_not_fabricated(self) -> None:
        """档案没克隆过声纹时，plan 的两处 voiceId 必须是 null（绝不伪造）。"""
        plan = pd.build_launch_plan(BRIEF, dict(IP_PROFILE, voice_id=None), {})
        self.assertIsNone(plan["ipProfile"]["voiceId"])
        self.assertIsNone(plan["audio"]["voiceId"])
        self.assertIsNone(plan["ipProfile"]["voiceProvider"])

    def test_hook_narration_starts_with_pain_point_question(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        hook = plan["scenes"][0]
        self.assertIn("？", hook["narration"][:40])
        self.assertTrue(hook["narration"].endswith("？") or "？" in hook["narration"])

    def test_headline_within_fourteen_chars_for_rule_draft(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        for scene in plan["scenes"]:
            self.assertLessEqual(len(scene["headline"]), 14, scene["headline"])

    def test_payloads_are_kind_specific(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        by_kind = {s["kind"]: s for s in plan["scenes"]}

        snippet = by_kind["code_demo"]["payload"]["code_snippet"]
        self.assertEqual(snippet["index"], 0)
        self.assertEqual(snippet["language"], "python")

        architecture = by_kind["architecture"]["payload"]
        self.assertGreaterEqual(len(architecture["nodes"]), 2)
        self.assertEqual(len(architecture["edges"]), len(architecture["nodes"]) - 1)
        labels = [node["label"] for node in architecture["nodes"]]
        self.assertIn("pipeline", labels)
        self.assertIn("Python", labels)
        for edge in architecture["edges"]:
            self.assertIn(edge["from"], [n["id"] for n in architecture["nodes"]])
            self.assertIn(edge["to"], [n["id"] for n in architecture["nodes"]])

        self.assertIsNone(by_kind["ui_showcase"]["payload"]["asset"])
        self.assertEqual(by_kind["ip_outro"]["payload"]["handle"], "@ai_zhangsan")

    def test_events_use_sfx_vocabulary_and_local_frames(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        allowed = {"whoosh", "typing", "click", "pop", "spark", "rise"}
        for scene in plan["scenes"]:
            events = scene["events"]
            self.assertTrue(events, scene["id"])
            self.assertEqual(events[0]["frame"], 0)
            self.assertEqual(events[0]["sfx"], "whoosh")
            for event in events:
                self.assertIn(event["sfx"], allowed)
                self.assertGreaterEqual(event["frame"], 0)
                self.assertLess(event["frame"], scene["durationInFrames"])

    def test_code_demo_typing_every_six_frames(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        code_scene = next(s for s in plan["scenes"] if s["kind"] == "code_demo")
        typing_frames = [e["frame"] for e in code_scene["events"] if e["sfx"] == "typing"]
        self.assertGreaterEqual(len(typing_frames), 3)
        self.assertEqual(typing_frames[0], 6)
        diffs = {typing_frames[i + 1] - typing_frames[i] for i in range(len(typing_frames) - 1)}
        self.assertEqual(diffs, {6})

    def test_events_never_negative_or_duplicate_for_tiny_durations(self) -> None:
        for duration in (0, 1, 2, 3, 8, 9):
            with self.subTest(duration=duration):
                events = pd._events("code_demo", duration)
                seen = set()
                for event in events:
                    self.assertGreaterEqual(event["frame"], 0)
                    self.assertLess(event["frame"], max(duration, 1))
                    key = (event["frame"], event["sfx"])
                    self.assertNotIn(key, seen)
                    seen.add(key)

    def test_code_demo_click_on_last_frame_for_normal_duration(self) -> None:
        events = pd._events("code_demo", 300)
        clicks = [e for e in events if e["sfx"] == "click"]
        self.assertEqual(len(clicks), 1)
        self.assertEqual(clicks[0]["frame"], 299)

    def test_empty_brief_still_produces_valid_plan(self) -> None:
        plan = pd.build_launch_plan({}, {}, {})
        self.assertEqual(len(plan["scenes"]), 5)
        self.assertEqual(plan["metadata"]["draft_source"], "rule")
        self.assertTrue(plan["project"]["name"])


class BudgetTest(unittest.TestCase):
    def test_over_budget_narration_warning(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        hook = plan["scenes"][0]
        too_long = "啊" * (pd._narration_limit(hook["durationInFrames"]) + 10)
        plan = pd.regenerate_scene(plan, "s1", {"narration": too_long})
        warnings = plan["metadata"]["warnings"]
        narration_warnings = [w for w in warnings if w["field"] == "narration"]
        self.assertEqual(len(narration_warnings), 1)
        entry = narration_warnings[0]
        self.assertEqual(entry["scene_id"], "s1")
        self.assertEqual(entry["actual"], len(too_long))
        self.assertLess(entry["limit"], entry["actual"])

    def test_over_budget_headline_warning(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        plan = pd.regenerate_scene(plan, "s2", {"headline": "这是一个超过十四个字的大字标题文案"})
        headline_warnings = [w for w in plan["metadata"]["warnings"] if w["field"] == "headline"]
        self.assertEqual(len(headline_warnings), 1)
        self.assertEqual(headline_warnings[0]["scene_id"], "s2")
        self.assertEqual(headline_warnings[0]["limit"], 14)
        self.assertEqual(headline_warnings[0]["actual"], len("这是一个超过十四个字的大字标题文案"))

    def test_check_budget_returns_empty_for_legal_scene(self) -> None:
        scene = {"id": "s1", "durationInFrames": 90, "narration": "短句。", "headline": "小标题"}
        self.assertEqual(pd._check_budget(scene), [])

    def test_rule_draft_has_no_budget_warnings(self) -> None:
        for duration in (30, 45, 60):
            with self.subTest(duration=duration):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": duration})
                self.assertEqual(plan["metadata"]["warnings"], [])


class RegenerateSceneTest(unittest.TestCase):
    def test_regenerate_only_touches_target_scene(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        before = json.loads(json.dumps(plan))
        updated = pd.regenerate_scene(
            plan,
            "s2",
            {
                "narration": "新的口播词",
                "headline": "新标题",
                "code_snippet": {"index": 1, "language": "typescript"},
            },
        )

        self.assertIsNot(updated, plan)
        self.assertEqual(plan, before, "入参 plan 不应被原地修改")

        for index, scene in enumerate(updated["scenes"]):
            if scene["id"] == "s2":
                continue
            self.assertEqual(scene, before["scenes"][index])

        target = updated["scenes"][1]
        self.assertEqual(target["narration"], "新的口播词")
        self.assertEqual(target["headline"], "新标题")
        self.assertEqual(target["payload"]["code_snippet"]["index"], 1)
        self.assertEqual(target["payload"]["code_snippet"]["language"], "typescript")

    def test_regenerate_keeps_frame_layout_and_events(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 60})
        updated = pd.regenerate_scene(plan, "s3", {"narration": "架构讲解"})
        for before_scene, after_scene in zip(plan["scenes"], updated["scenes"]):
            self.assertEqual(before_scene["startFrame"], after_scene["startFrame"])
            self.assertEqual(before_scene["durationInFrames"], after_scene["durationInFrames"])
            self.assertEqual(before_scene["events"], after_scene["events"])
        self.assertEqual(
            plan["metadata"]["totalFrames"], updated["metadata"]["totalFrames"]
        )

    def test_regenerate_revalidates_budget(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        updated = pd.regenerate_scene(plan, "s4", {"headline": "标" * 30})
        warnings = [w for w in updated["metadata"]["warnings"] if w["scene_id"] == "s4"]
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0]["field"], "headline")

        # 改回合法长度后，该幕 warning 必须被清掉（不会残留旧标黄）
        fixed = pd.regenerate_scene(updated, "s4", {"headline": "真实界面"})
        self.assertEqual(
            [w for w in fixed["metadata"]["warnings"] if w["scene_id"] == "s4"], []
        )

    def test_regenerate_unknown_scene_raises(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        with self.assertRaises(ValueError):
            pd.regenerate_scene(plan, "s9", {"headline": "x"})

    def test_code_snippet_index_out_of_range_raises(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        # BRIEF 只有 2 段代码，index=2 越界，绝不能被静默写入 payload
        with self.assertRaises(ValueError):
            pd.regenerate_scene(plan, "s2", {"code_snippet": {"index": 2}})

    def test_code_snippet_index_illegal_type_raises(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        for bad in ("abc", "1x", 1.5, True, [1], {"a": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    pd.regenerate_scene(plan, "s2", {"code_snippet": {"index": bad}})

    def test_code_snippet_index_negative_raises(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        with self.assertRaises(ValueError):
            pd.regenerate_scene(plan, "s2", {"code_snippet": {"index": -1}})

    def test_code_snippet_index_none_explicitly_clears(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["scenes"][1]["payload"]["code_snippet"]["index"], 0)
        updated = pd.regenerate_scene(plan, "s2", {"code_snippet": {"index": None}})
        self.assertIsNone(updated["scenes"][1]["payload"]["code_snippet"]["index"])

    def test_code_snippet_patch_non_dict_raises(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        with self.assertRaises(ValueError):
            pd.regenerate_scene(plan, "s2", {"code_snippet": "whatever"})

    def test_code_snippet_none_patch_is_noop_not_reset(self) -> None:
        # 显式 code_snippet=None 不静默清空，且不改动 payload
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        updated = pd.regenerate_scene(plan, "s2", {"code_snippet": None, "headline": "新标题"})
        self.assertEqual(updated["scenes"][1]["headline"], "新标题")
        self.assertEqual(updated["scenes"][1]["payload"], plan["scenes"][1]["payload"])

    def test_regenerate_keeps_other_scene_and_global_warnings(self) -> None:
        plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        # 让 s1 与 s3 各带一条超预算告警，再人工注入一条全局 LLM_FALLBACK 告警
        plan = pd.regenerate_scene(plan, "s1", {"headline": "标" * 30})
        plan = pd.regenerate_scene(plan, "s3", {"headline": "标" * 30})
        plan["metadata"]["warnings"].append(
            {"scene_id": "*", "field": "llm", "limit": 0, "actual": 0, "code": "LLM_FALLBACK"}
        )
        updated = pd.regenerate_scene(plan, "s1", {"headline": "短标题"})
        warnings = updated["metadata"]["warnings"]
        self.assertEqual([w for w in warnings if w["scene_id"] == "s1"], [])
        self.assertEqual(len([w for w in warnings if w["scene_id"] == "s3"]), 1)
        self.assertEqual(len([w for w in warnings if w["scene_id"] == "*"]), 1)


class LLMPathTest(unittest.TestCase):
    def _llm_payload(self) -> str:
        return json.dumps(
            {
                "scenes": [
                    {"id": "s1", "kind": "hook", "headline": "代码没人看？",
                     "narration": "辛苦写的项目，为什么没人看见？"},
                    {"id": "s2", "kind": "code_demo", "headline": "一屏看懂",
                     "narration": "上代码，核心逻辑只有几十行。"},
                    {"id": "s3", "kind": "architecture", "headline": "数据怎么流",
                     "narration": "三个模块串起来，数据一路走到底。"},
                    {"id": "s4", "kind": "ui_showcase", "headline": "界面真香",
                     "narration": "界面推近看，操作一步到位。"},
                    {"id": "s5", "kind": "ip_outro", "headline": "关注张三",
                     "narration": "关注我，下个项目见。"},
                ]
            },
            ensure_ascii=False,
        )

    def test_llm_path_sets_draft_source_llm(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", return_value=self._llm_payload()) as mocked:
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 30})
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(plan["metadata"]["draft_source"], "llm")
        self.assertEqual(plan["scenes"][0]["narration"], "辛苦写的项目，为什么没人看见？")
        self.assertEqual(plan["scenes"][4]["headline"], "关注张三")

    def test_llm_path_preserves_frame_budget_and_payloads(self) -> None:
        with mock.patch.dict(os.environ, _clean_env(), clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            rule_plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", return_value=self._llm_payload()):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 45})
        for rule_scene, llm_scene in zip(rule_plan["scenes"], plan["scenes"]):
            self.assertEqual(rule_scene["startFrame"], llm_scene["startFrame"])
            self.assertEqual(rule_scene["durationInFrames"], llm_scene["durationInFrames"])
            self.assertEqual(rule_scene["events"], llm_scene["events"])
            self.assertEqual(rule_scene["payload"], llm_scene["payload"])

    def test_llm_invalid_json_falls_back_to_rule(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", return_value="{not-json!!"):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {"duration": 30})
        self.assertEqual(plan["metadata"]["draft_source"], "rule")
        self.assertEqual(len(plan["scenes"]), 5)
        llm_warnings = [w for w in plan["metadata"]["warnings"] if w["field"] == "llm"]
        self.assertEqual(len(llm_warnings), 1)
        self.assertEqual(llm_warnings[0]["code"], "LLM_FALLBACK")

    def test_llm_missing_scenes_field_falls_back_to_rule(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        bad = json.dumps({"scenes": [{"id": "s1", "kind": "hook", "headline": "x",
                                      "narration": "y"}]})
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch.object(pd, "_call_deepseek", return_value=bad):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["metadata"]["draft_source"], "rule")
        self.assertTrue(any(w.get("code") == "LLM_FALLBACK" for w in plan["metadata"]["warnings"]))

    def test_llm_wrong_scene_order_falls_back_to_rule(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        wrong = json.loads(self._llm_payload())
        wrong["scenes"][0]["kind"] = "ip_outro"
        with mock.patch.dict(os.environ, env, clear=True):
            with mock.patch.object(pd, "_call_deepseek", return_value=json.dumps(wrong)):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["metadata"]["draft_source"], "rule")
        self.assertEqual(
            [s["kind"] for s in plan["scenes"]],
            ["hook", "code_demo", "architecture", "ui_showcase", "ip_outro"],
        )

    def test_llm_exception_falls_back_to_rule(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", side_effect=RuntimeError("boom")):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["metadata"]["draft_source"], "rule")
        self.assertTrue(any(w.get("code") == "LLM_FALLBACK" for w in plan["metadata"]["warnings"]))

    def test_llm_over_budget_copy_still_reported_in_warnings(self) -> None:
        payload = json.loads(self._llm_payload())
        payload["scenes"][0]["narration"] = "啊" * 200
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", return_value=json.dumps(payload)):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["metadata"]["draft_source"], "llm")
        hit = [w for w in plan["metadata"]["warnings"] if w["scene_id"] == "s1"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0]["field"], "narration")

    def test_model_read_from_dotenv_not_just_environ(self) -> None:
        # 仅 .env 里配置 DEEPSEEK_MODEL 时必须生效，不能静默退回默认模型
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        env_file = {"DEEPSEEK_MODEL": "deepseek-reasoner"}
        created: dict = {}

        def _fake_openai(**kwargs):
            created["kwargs"] = kwargs
            client = mock.MagicMock()
            client.chat.completions.create.side_effect = lambda **kw: created.setdefault(
                "model", kw.get("model")
            )
            return client

        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value=env_file
        ):
            with mock.patch("openai.OpenAI", _fake_openai):
                try:
                    pd._call_deepseek([{"role": "user", "content": "hi"}], env_file)
                except Exception:
                    pass
        self.assertEqual(created.get("model"), "deepseek-reasoner")

    def test_model_defaults_when_unset(self) -> None:
        env = _clean_env(DEEPSEEK_API_KEY="test-key")
        created: dict = {}

        def _fake_openai(**kwargs):
            client = mock.MagicMock()
            client.chat.completions.create.side_effect = lambda **kw: created.setdefault(
                "model", kw.get("model")
            )
            return client

        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch("openai.OpenAI", _fake_openai):
                try:
                    pd._call_deepseek([{"role": "user", "content": "hi"}], {})
                except Exception:
                    pass
        self.assertEqual(created.get("model"), "deepseek-chat")

    def test_missing_api_key_never_calls_llm(self) -> None:
        with mock.patch.dict(os.environ, _clean_env(), clear=True), mock.patch.object(
            pd, "_read_env_file", return_value={}
        ):
            with mock.patch.object(pd, "_call_deepseek", side_effect=AssertionError("不应调用")):
                plan = pd.build_launch_plan(BRIEF, IP_PROFILE, {})
        self.assertEqual(plan["metadata"]["draft_source"], "rule")


class AllocateFramesTest(unittest.TestCase):
    def test_allocation_totals_match_for_all_durations(self) -> None:
        for duration in (30, 45, 60):
            with self.subTest(duration=duration):
                total = duration * 30
                budget = pd._allocate_frames(total)
                self.assertEqual(sum(budget.values()), total)
                self.assertEqual(budget["hook"], 90)
                for kind in ("hook", "code_demo", "architecture", "ui_showcase", "ip_outro"):
                    self.assertGreater(budget[kind], 0)

    def test_ratio_is_computed_from_remaining_frames_not_floor_padded(self) -> None:
        """比例必须严格来自 remaining 的 25/20/25，不能被"每幕保底 N 帧"挤偏。

        旧实现用 max(round(remaining*0.25), 10) 保底，再按 while 循环从
        ui_showcase 往回压缩，导致 ip_outro 吃掉本属于其它幕的帧（duration=60 时
        code_demo 只有 23.8%，ip_outro 涨到 28.4%，与 25%/余量的契约不符）。
        """
        for duration in (30, 45, 60):
            with self.subTest(duration=duration):
                total = duration * 30
                budget = pd._allocate_frames(total)
                remaining = total - 90
                self.assertEqual(budget["code_demo"], int(remaining * 0.25))
                self.assertEqual(budget["architecture"], int(remaining * 0.20))
                self.assertEqual(budget["ui_showcase"], int(remaining * 0.25))
                # ip_outro 只拿余量（含全部取整误差），不得被硬编码保底抬高
                self.assertEqual(
                    budget["ip_outro"],
                    remaining - budget["code_demo"] - budget["architecture"] - budget["ui_showcase"],
                )

    def test_tiny_total_never_inflates_timeline(self) -> None:
        """总帧数小于既定 hook 时也不能凭空拉长时间轴（旧实现固定输出 210 帧）。"""
        for total in (1, 5, 10, 30, 120):
            with self.subTest(total=total):
                budget = pd._allocate_frames(total)
                self.assertEqual(sum(budget.values()), total)
                for kind, frames in budget.items():
                    self.assertGreaterEqual(frames, 0, kind)
        self.assertEqual(sum(pd._allocate_frames(120).values()), 120)
        self.assertGreater(pd._allocate_frames(120)["hook"], 0)
        # 总帧数不足 3 秒时 hook 让位给其它幕，而不是把时间轴撑到 90 帧
        self.assertEqual(pd._allocate_frames(10)["hook"], 0)
        self.assertEqual(sum(pd._allocate_frames(10).values()), 10)


class UsableSfxTest(unittest.TestCase):
    """事件音效名必须真实存在于 sfx_design 的发音表里，未知名字显式抛错。"""

    def test_known_sfx_names_pass_through(self) -> None:
        for name in pd.VAULT_EVENT_CYCLE:
            with self.subTest(name=name):
                self.assertEqual(pd._usable(name), name)

    def test_unknown_sfx_raises_instead_of_silently_degrading(self) -> None:
        """``sound_design._effect`` 对未知 kind 会静默按 0.5 秒发音，

        因此这里绝不能悄悄改成 ``pop``（静默降级），必须给出可执行报错。
        """
        for name in ("gears", "tick", "bogus", ""):
            with self.subTest(name=name):
                with self.assertRaises(ValueError) as ctx:
                    pd._usable(name)
                self.assertIn("未知音效事件", str(ctx.exception))

    def test_sfx_vocabulary_exists_in_sound_design_effect(self) -> None:
        """事件词表与 sound_design._effect 的时长表同源，否则真的播不出声音。"""
        imported = pd._sound_effect if hasattr(pd, "_sound_effect") else None
        if imported is None:
            self.skipTest("sound_design._effect 不可用")
        consts = {c for c in (imported.__code__.co_consts or ()) if isinstance(c, str)}
        for name in pd.VAULT_EVENT_CYCLE:
            with self.subTest(name=name):
                self.assertIn(name, consts, f"{name} 不在 sound_design._effect 的时长表里")


if __name__ == "__main__":
    unittest.main()
