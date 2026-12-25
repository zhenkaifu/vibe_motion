#!/usr/bin/env python3
"""AI 视频脚本生成与人机多轮对话审查修改工坊单元测试。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from script_workshop import (
    ScriptSessionStore,
    approve_script_session,
    create_script_session,
    revise_script_with_chat,
    update_script_directly,
)
from segment_codegen import MissingApiKeyError


def _mock_create_llm(_sys: str, _user: str) -> str:
    return json.dumps(
        {
            "assistantReply": "初版脚本已生成，共 3 段，你可以告诉我哪里需要调整。",
            "script": {
                "title": "为什么大模型会产生幻觉？",
                "hook": "你以为 AI 在撒谎，其实它只是在拼命猜下一个词。",
                "summary": "从概率预测本质讲到 RAG 检索增强如何压低幻觉。",
                "sections": [
                    {
                        "id": "sec_01",
                        "title": "反直觉开场",
                        "narration": "大模型并不是在查数据库，而是在做超高维度的文字接龙。",
                        "visualIdea": "发光文字概率树展开",
                        "durationSec": 18,
                    },
                    {
                        "id": "sec_02",
                        "title": "幻觉根因",
                        "narration": "当上下文缺少事实时，模型会挑最顺口但未必真实的词补齐。",
                        "visualIdea": "断裂桥面被虚线强行填平",
                        "durationSec": 22,
                    },
                    {
                        "id": "sec_03",
                        "title": "破局之道",
                        "narration": "给它加上实时检索和引用校验，幻觉就会大幅收敛。",
                        "visualIdea": "锚点锁定光束收束",
                        "durationSec": 20,
                    },
                ],
            },
        },
        ensure_ascii=False,
    )


def _mock_revise_llm(_sys: str, user: str) -> str:
    payload = json.loads(user)
    self_feedback = payload["latestUserFeedback"]
    script = payload["currentScript"]
    script["sections"][1]["narration"] = f"就像开卷考试没带课本，模型只能凭记忆硬编答案（已按反馈调整：{self_feedback}）。"
    return json.dumps(
        {
            "assistantReply": "已把第二段改成更通俗的开卷考试比喻，请查看是否满意。",
            "changesSummary": ["将第二段改为生活化的开卷考试比喻"],
            "script": script,
        },
        ensure_ascii=False,
    )


class ScriptWorkshopTests(unittest.TestCase):
    def test_full_script_review_chat_and_approve_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ScriptSessionStore(Path(tmp))
            session = create_script_session(
                "大模型为什么会产生幻觉",
                target_duration_sec=60,
                visual_style="vox_magazine",
                store=store,
                llm_client=_mock_create_llm,
            )
            self.assertEqual(session["status"], "reviewing")
            self.assertEqual(session["version"], 1)
            self.assertEqual(len(session["script"]["sections"]), 3)
            self.assertIn("文字接龙", session["script"]["fullNarration"])

            # 人类多轮对话提出修改意见
            revised = revise_script_with_chat(
                session["sessionId"],
                "第二段太抽象了，换成开卷考试的比喻",
                store=store,
                llm_client=_mock_revise_llm,
            )
            self.assertEqual(revised["version"], 2)
            self.assertEqual(revised["status"], "reviewing")
            self.assertIn("开卷考试", revised["script"]["fullNarration"])
            self.assertEqual(len(revised["messages"]), 4)

            # 人类手工微调标题
            edited = update_script_directly(
                session["sessionId"],
                {"title": "三分钟看懂 AI 幻觉"},
                store=store,
            )
            self.assertEqual(edited["version"], 3)
            self.assertEqual(edited["script"]["title"], "三分钟看懂 AI 幻觉")

            # 人类确认脚本
            approved = approve_script_session(session["sessionId"], store=store)
            self.assertEqual(approved["status"], "approved")
            self.assertTrue(approved.get("approvedAt"))

    def test_missing_api_key_raises_immediately(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ScriptSessionStore(Path(tmp))
            with patch.dict(os.environ, {"DEEPSEEK_API_KEY": ""}, clear=False), patch(
                "segment_codegen.load_dotenv_key", return_value=""
            ):
                with self.assertRaises(MissingApiKeyError):
                    create_script_session("量子纠缠", store=store)


if __name__ == "__main__":
    unittest.main()
