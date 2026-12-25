#!/usr/bin/env python3
"""VibeMotion API 处理器单元测试（含健康检查脱敏、路径穿越防护、脚本审查对话与分段重生成）。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "web"))
sys.path.insert(0, str(ROOT / "pipeline"))

from script_workshop import ScriptSessionStore
from vibemotion_api import VibeMotionApiHandler
from vibemotion_render import JobStore

SEG1 = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_CINEMA, easeSpring, sanitizeSvgId} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';
export const Segment01: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => {
  const p = easeSpring(segmentFrame, fps, SPRING_CINEMA);
  const gid = sanitizeSvgId('a');
  return <AbsoluteFill style={{background: theme.bg}}><svg viewBox="0 0 1920 1080"><defs><linearGradient id={gid}><stop offset="0%" stopColor={theme.accent} /></linearGradient></defs><polygon points="100,100 400,200 200,500" fill={`url(#${gid})`} style={{transform: `scale(${0.8 + p * 0.2})`}} /></svg></AbsoluteFill>;
};
export default Segment01;
"""

SEG2 = """
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {SPRING_SNAPPY, easeSpring, staggerDelay} from '../../motion/primitives';
import type {SegmentRenderProps} from '../types';
export const Segment02: React.FC<SegmentRenderProps> = ({segmentFrame, fps, theme}) => (
  <AbsoluteFill style={{background: theme.bg, display: 'grid', gridTemplateColumns: '1fr 1fr', perspective: 1000}}>
    {[0, 1].map((i) => <section key={i} style={{transform: `translate3d(0, ${(1 - easeSpring(segmentFrame, fps, SPRING_SNAPPY, staggerDelay(i, 4))) * 60}px, 0)`}}><h2>项 {i}</h2><article><p>内容</p></article></section>)}
  </AbsoluteFill>
);
export default Segment02;
"""


class VibeMotionApiTests(unittest.TestCase):
    def test_health_never_leaks_secret_env_name_or_dotenv_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            api = VibeMotionApiHandler(job_store=JobStore(Path(tmp) / "jobs"), script_store=ScriptSessionStore(Path(tmp) / "scripts"))
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "sk-super-secret-value-123"}, clear=False):
                status, data = api.handle_health()
                self.assertEqual(status, 200)
                self.assertTrue(data["deepseekConfigured"])
                raw = json.dumps(data, ensure_ascii=False)
                self.assertNotIn("sk-super-secret-value-123", raw)
                self.assertNotIn("DEEPSEEK_API_KEY", raw)
                self.assertNotIn(".env", raw)

    def test_save_and_clear_apikey_never_leaks_secret_env_name_or_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            api = VibeMotionApiHandler(job_store=JobStore(tp / "jobs"), script_store=ScriptSessionStore(tp / "scripts"))
            api.env_file = tp / ".env"
            secret = "sk-test-secret-key-987654"
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("DEEPSEEK_API_KEY", None)
                st, data = api.handle_save_apikey(
                    {"provider": "deepseek", "apiKey": secret, "baseUrl": "https://api.deepseek.com", "model": "deepseek-chat"}
                )
                self.assertEqual(st, 200)
                self.assertTrue(data["deepseekConfigured"])
                raw = json.dumps(data, ensure_ascii=False)
                self.assertNotIn(secret, raw)
                self.assertNotIn("DEEPSEEK_API_KEY", raw)
                self.assertNotIn(".env", raw)

                st_cfg, cfg_data = api.handle_config_status()
                self.assertEqual(st_cfg, 200)
                self.assertTrue(cfg_data["providers"]["deepseek"]["configured"])
                raw_cfg = json.dumps(cfg_data, ensure_ascii=False)
                self.assertNotIn(secret, raw_cfg)
                self.assertNotIn("DEEPSEEK_API_KEY", raw_cfg)
                self.assertNotIn(".env", raw_cfg)

                # Clear key
                st_clr, clr_data = api.handle_save_apikey({"provider": "deepseek", "clear": True})
                self.assertEqual(st_clr, 200)
                self.assertFalse(clr_data["deepseekConfigured"])

                # Verify common presets (ChatGPT / Gemini / Kimi) auto-fill baseUrl & defaultModel
                preset_ids = {p["id"] for p in cfg_data.get("presets") or []}
                self.assertTrue({"deepseek", "openai", "gemini", "kimi", "qwen", "zhipu", "custom"}.issubset(preset_ids))
                st_kimi, kimi_data = api.handle_save_apikey({"provider": "kimi", "apiKey": secret})
                self.assertEqual(st_kimi, 200)
                self.assertEqual(kimi_data["activeProvider"], "kimi")
                self.assertNotIn(secret, json.dumps(kimi_data, ensure_ascii=False))

    def test_missing_dir_returns_empty_list_and_corrupted_file_returns_500(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            jobs_dir = Path(tmp) / "jobs"
            store = JobStore(jobs_dir)
            jobs_dir.rmdir()
            api = VibeMotionApiHandler(job_store=store, script_store=ScriptSessionStore(Path(tmp) / "scripts"))
            st, data = api.handle_list_jobs()
            self.assertEqual(st, 200)
            self.assertEqual(data["jobs"], [])

            # 写入损坏 JSON 应返回 500 语义化错误
            bad_job = jobs_dir / "job_bad"
            bad_job.mkdir(parents=True)
            (bad_job / "job.json").write_text("{broken json", encoding="utf-8")
            st2, data2 = api.handle_list_jobs()
            self.assertEqual(st2, 500)
            self.assertIn("损坏", data2["error"])

    def test_path_traversal_blocked_and_missing_key_returns_503(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            api = VibeMotionApiHandler(job_store=JobStore(Path(tmp) / "jobs"), script_store=ScriptSessionStore(Path(tmp) / "scripts"))
            st, _ = api.handle_get_job("../secret")
            self.assertEqual(st, 400)
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False), patch(
                "segment_codegen.load_dotenv_key", return_value=""
            ):
                st2, data2 = api.handle_plan({"topic": "量子力学"})
                self.assertEqual(st2, 503)
                self.assertIn("密钥", data2["error"])

    def test_script_chat_to_plan_to_generate_end_to_end(self) -> None:
        def mock_llm(sys_p: str, user_p: str) -> str:
            if "科普视频编剧" in sys_p and "latestUserFeedback" not in user_p:
                return json.dumps(
                    {
                        "assistantReply": "已生成初版脚本，请审查。",
                        "script": {
                            "title": "熵增定律的直觉理解",
                            "hook": "为什么打碎的杯子永远不会自己复原？",
                            "summary": "从概率微观态理解熵增。",
                            "sections": [
                                {"id": "sec_01", "title": "设问", "narration": "打碎的杯子为什么不会自己拼回去？这背后藏着宇宙最底层的方向感。", "visualIdea": "碎片扩散", "durationSec": 15},
                                {"id": "sec_02", "title": "微观态", "narration": "有序的排列只有极少数，而无序的排列却多到天文数字。", "visualIdea": "点阵分布", "durationSec": 18},
                                {"id": "sec_03", "title": "收束", "narration": "生命正是靠不断消耗能量来维持局部低熵的奇迹。", "visualIdea": "逆流光环", "durationSec": 15},
                            ],
                        },
                    },
                    ensure_ascii=False,
                )
            if "latestUserFeedback" in user_p:
                payload = json.loads(user_p)
                sc = payload["currentScript"]
                sc["sections"][0]["narration"] = "为什么咖啡和牛奶混合后永远不会自己分开？这就是熵增。"
                return json.dumps({"assistantReply": "已按要求改为咖啡与牛奶的例子。", "changesSummary": ["更换开场比喻"], "script": sc}, ensure_ascii=False)
            if "总导演" in sys_p:
                req = json.loads(user_p)
                concepts = [("棱镜概率扇面", "左偏焦点留白", "光束生长"), ("双栏微观态矩阵", "双栏透视", "弹簧上浮")]
                return json.dumps(
                    {
                        "artBible": {"motif": "时间之箭"},
                        "segments": [
                            {
                                "id": s["id"],
                                "title": f"段落 {i + 1}",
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
            return SEG1 if '"id": "segment_01"' in user_p else SEG2

        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            api = VibeMotionApiHandler(
                job_store=JobStore(tp / "jobs"),
                script_store=ScriptSessionStore(tp / "scripts"),
                generated_dir=tp / "generated",
                public_dir=tp / "public",
                out_dir=tp / "out",
                llm_client=mock_llm,
                run_tsc=False,
                run_cmd=lambda _cmd, _cwd: None,
                async_jobs=False,
            )
            # 1. AI 生成初版脚本
            s1, d1 = api.handle_create_script({"topic": "熵增定律", "visualStyle": "vox_magazine"})
            self.assertEqual(s1, 201)
            sid = d1["session"]["sessionId"]

            # 2. 人类对话修改脚本
            s2, d2 = api.handle_chat_script(sid, {"message": "把开场例子换成咖啡和牛奶混合"})
            self.assertEqual(s2, 200)
            self.assertIn("咖啡和牛奶", d2["session"]["script"]["fullNarration"])

            # 3. 人类确认脚本
            s3, d3 = api.handle_approve_script(sid)
            self.assertEqual(s3, 200)
            self.assertEqual(d3["session"]["status"], "approved")

            # 4. 用已确认脚本生成分段总纲
            s4, d4 = api.handle_plan({"scriptSessionId": sid, "visualStyle": "vox_magazine"})
            self.assertEqual(s4, 201)
            jid = d4["job"]["jobId"]

            # 5. 生成分段并导出静帧与成片
            s5, d5 = api.handle_generate({"jobId": jid})
            self.assertEqual(s5, 200)
            self.assertEqual(d5["job"]["status"], "completed")


if __name__ == "__main__":
    unittest.main()
