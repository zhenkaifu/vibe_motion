#!/usr/bin/env python3
"""VibeMotion AI 视频脚本生成与人机多轮对话审查修改工坊（Script Workshop）。

完整工作流：
1. ``create_script_session``：根据用户输入主题、时长与风格，由 DeepSeek 生成结构化初版视频脚本；
2. ``revise_script_with_chat``：用户审查脚本后，通过自然语言对话持续提出修改意见（如节奏、例子、语气、增删段落），
   AI 结合多轮上下文修订脚本并说明改动要点；
3. ``update_script_directly``：支持用户在界面上直接手工微调脚本标题与各段旁白；
4. ``approve_script_session``：用户确认最终脚本后锁定版本，一键移交 Phase 1 分段导演规划与视频生成。
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
from typing import Any
import uuid

try:
    from .segment_codegen import LlmClient, MissingApiKeyError, call_deepseek_chat, require_deepseek_api_key
    from .visual_themes import canonical_theme_id, get_theme_tokens
except ImportError:
    from segment_codegen import LlmClient, MissingApiKeyError, call_deepseek_chat, require_deepseek_api_key
    from visual_themes import canonical_theme_id, get_theme_tokens

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "templates" / "scripts"

_SAFE_SESSION_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{4,64}$")


def validate_session_id(session_id: str) -> str:
    sid = str(session_id or "").strip()
    if not _SAFE_SESSION_ID_RE.match(sid):
        raise ValueError(f"非法的脚本会话 ID：{session_id!r}")
    return sid


class ScriptSessionStore:
    """脚本审查会话持久化存储（防路径穿越）。"""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or SCRIPTS_DIR).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _session_path(self, session_id: str) -> Path:
        sid = validate_session_id(session_id)
        path = (self.base_dir / f"{sid}.json").resolve()
        path.relative_to(self.base_dir)
        return path

    def save(self, session: dict[str, Any]) -> dict[str, Any]:
        sid = validate_session_id(str(session["sessionId"]))
        session["updatedAt"] = int(time.time())
        path = self._session_path(sid)
        path.write_text(json.dumps(session, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return session

    def get(self, session_id: str) -> dict[str, Any] | None:
        path = self._session_path(session_id)
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for p in self.base_dir.glob("*.json"):
            try:
                items.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception:
                continue
        items.sort(key=lambda x: int(x.get("updatedAt", 0)), reverse=True)
        return items[:limit]


def _extract_json_obj(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*\n([\s\S]*?)\n```", text)
    if m:
        text = m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("AI 返回的脚本内容不是有效 JSON 对象")
    return data


def _normalize_script_payload(raw_script: dict[str, Any], fallback_topic: str = "") -> dict[str, Any]:
    title = str(raw_script.get("title") or fallback_topic or "未命名科普视频").strip()
    hook = str(raw_script.get("hook") or "").strip()
    summary = str(raw_script.get("summary") or "").strip()

    raw_sections = raw_script.get("sections") or []
    sections: list[dict[str, Any]] = []
    for idx, sec in enumerate(raw_sections):
        if not isinstance(sec, dict):
            continue
        narration = str(sec.get("narration") or "").strip()
        if not narration:
            continue
        sections.append(
            {
                "id": str(sec.get("id") or f"sec_{idx + 1:02d}").strip(),
                "title": str(sec.get("title") or f"第 {idx + 1} 部分").strip(),
                "narration": narration,
                "visualIdea": str(sec.get("visualIdea") or "").strip(),
                "durationSec": max(4, int(round(float(sec.get("durationSec") or 12)))),
            }
        )

    if not sections and raw_script.get("fullNarration"):
        full = str(raw_script["fullNarration"]).strip()
        sections.append(
            {
                "id": "sec_01",
                "title": "主体口播",
                "narration": full,
                "visualIdea": "",
                "durationSec": 20,
            }
        )

    if not sections:
        raise ValueError("脚本必须包含至少一个有效段落（sections 不能为空）")

    full_narration = "\n".join(s["narration"] for s in sections)
    total_duration_sec = sum(int(s["durationSec"]) for s in sections)
    return {
        "title": title,
        "hook": hook or sections[0]["narration"][:48],
        "summary": summary or f"共 {len(sections)} 段，预计 {total_duration_sec} 秒",
        "sections": sections,
        "fullNarration": full_narration,
        "estimatedDurationSec": total_duration_sec,
    }


def create_script_session(
    topic: str,
    *,
    target_duration_sec: int = 60,
    visual_style: str = "deep_space_tech",
    language: str = "zh-CN",
    audience: str = "大众知识爱好者",
    extra_requirements: str = "",
    store: ScriptSessionStore | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
) -> dict[str, Any]:
    """第一步：让 AI 根据主题生成初版结构化视频脚本，等待人工审查与对话修改。"""
    clean_topic = str(topic or "").strip()
    if not clean_topic:
        raise ValueError("请输入视频主题或创意方向")

    if llm_client is None:
        api_key = require_deepseek_api_key(api_key)

    theme_id = canonical_theme_id(visual_style)
    theme = get_theme_tokens(theme_id)
    dur = max(20, min(300, int(target_duration_sec or 60)))

    system_prompt = (
        "你是资深科普视频编剧与内容策划。请根据用户给定的主题，先创作一份高质量、口语化、节奏明快的视频脚本供用户审查。\n"
        "请严格输出 JSON，不要包含额外文字，格式如下：\n"
        "{\n"
        '  "assistantReply": "简短友好的中文说明，概括这份初版脚本的结构亮点，并邀请用户提出修改意见",\n'
        '  "script": {\n'
        '    "title": "视频标题",\n'
        '    "hook": "开场 3 秒反直觉抓手",\n'
        '    "summary": "整条视频的核心逻辑脉络",\n'
        '    "sections": [\n'
        "      {\n"
        '        "id": "sec_01",\n'
        '        "title": "段落标题",\n'
        '        "narration": "自然流畅的完整口播旁白句（可直接配音）",\n'
        '        "visualIdea": "建议的画面视觉意象与构图方向",\n'
        '        "durationSec": 15\n'
        "      }\n"
        "    ]\n"
        "  }\n"
        "}\n"
        "要求：一般划分为 3~6 个叙事段落，每段旁白清晰自然、无口水话、避免生硬学术堆砌，总时长接近目标时长。"
    )
    user_prompt = json.dumps(
        {
            "topic": clean_topic,
            "targetDurationSec": dur,
            "language": language,
            "visualStyle": theme_id,
            "narrativeTone": theme["narrativeTone"],
            "audience": audience,
            "extraRequirements": extra_requirements.strip(),
        },
        ensure_ascii=False,
        indent=2,
    )

    raw = (
        llm_client(system_prompt, user_prompt)
        if llm_client is not None
        else call_deepseek_chat(system_prompt, user_prompt, api_key=api_key, temperature=0.75)
    )
    parsed = _extract_json_obj(raw)
    script_data = _normalize_script_payload(parsed.get("script") or parsed, fallback_topic=clean_topic)
    reply = str(
        parsed.get("assistantReply")
        or f"已为你生成初版视频脚本《{script_data['title']}》（共 {len(script_data['sections'])} 段，约 {script_data['estimatedDurationSec']} 秒）。你可以直接告诉我哪里需要修改，满意后点击确认即可进入视频生成。"
    ).strip()

    now = int(time.time())
    session_id = f"script_{uuid.uuid4().hex[:10]}"
    session: dict[str, Any] = {
        "sessionId": session_id,
        "topic": clean_topic,
        "visualStyle": theme_id,
        "language": language,
        "targetDurationSec": dur,
        "status": "reviewing",
        "version": 1,
        "createdAt": now,
        "updatedAt": now,
        "script": script_data,
        "messages": [
            {"role": "user", "content": f"请为主题「{clean_topic}」生成约 {dur} 秒的视频脚本。" + (f" 补充要求：{extra_requirements.strip()}" if extra_requirements.strip() else ""), "ts": now},
            {"role": "assistant", "content": reply, "changes": ["生成初版结构化视频脚本"], "version": 1, "ts": now},
        ],
    }

    active_store = store or ScriptSessionStore()
    return active_store.save(session)


def revise_script_with_chat(
    session_id: str,
    user_message: str,
    *,
    store: ScriptSessionStore | None = None,
    api_key: str | None = None,
    llm_client: LlmClient | None = None,
) -> dict[str, Any]:
    """第二步：人机多轮对话审查与修改脚本，保留上下文并更新脚本版本。"""
    msg = str(user_message or "").strip()
    if not msg:
        raise ValueError("请输入你对脚本的修改意见或对话内容")

    active_store = store or ScriptSessionStore()
    session = active_store.get(session_id)
    if session is None:
        raise KeyError(f"找不到脚本审查会话：{session_id}")

    if llm_client is None:
        api_key = require_deepseek_api_key(api_key)

    recent_history = [
        {"role": m["role"], "content": m["content"]}
        for m in (session.get("messages") or [])[-8:]
    ]

    system_prompt = (
        "你是资深科普视频编剧，正在与人类创作者协作审查并打磨视频脚本。\n"
        "请仔细理解用户最新提出的修改意见，结合当前脚本与历史对话，精准修改脚本内容（未要求改动的部分保持高质量连贯）。\n"
        "请严格输出 JSON，格式如下：\n"
        "{\n"
        '  "assistantReply": "用清晰友好的中文回复用户，说明本轮做了哪些调整，并询问是否继续修改或确认进入视频制作",\n'
        '  "changesSummary": ["改动点1", "改动点2"],\n'
        '  "script": {\n'
        '    "title": "更新后的标题",\n'
        '    "hook": "更新后的开场抓手",\n'
        '    "summary": "更新后的核心脉络",\n'
        '    "sections": [\n'
        '      {"id": "sec_01", "title": "...", "narration": "...", "visualIdea": "...", "durationSec": 15}\n'
        "    ]\n"
        "  }\n"
        "}"
    )
    user_prompt = json.dumps(
        {
            "topic": session.get("topic", ""),
            "visualStyle": session.get("visualStyle", "deep_space_tech"),
            "currentVersion": session.get("version", 1),
            "currentScript": session.get("script"),
            "recentConversation": recent_history,
            "latestUserFeedback": msg,
        },
        ensure_ascii=False,
        indent=2,
    )

    raw = (
        llm_client(system_prompt, user_prompt)
        if llm_client is not None
        else call_deepseek_chat(system_prompt, user_prompt, api_key=api_key, temperature=0.7)
    )
    parsed = _extract_json_obj(raw)
    updated_script = _normalize_script_payload(
        parsed.get("script") or parsed,
        fallback_topic=str(session.get("topic", "")),
    )
    changes = [str(c).strip() for c in (parsed.get("changesSummary") or []) if str(c).strip()]
    reply = str(
        parsed.get("assistantReply")
        or "已按你的意见更新脚本内容，请审查新版脚本；如果还需要调整可以继续告诉我，满意后点击确认即可开始生成视频。"
    ).strip()

    now = int(time.time())
    new_version = int(session.get("version", 1)) + 1
    session["version"] = new_version
    session["status"] = "reviewing"
    session["script"] = updated_script
    session.setdefault("messages", []).append({"role": "user", "content": msg, "ts": now})
    session["messages"].append(
        {
            "role": "assistant",
            "content": reply,
            "changes": changes,
            "version": new_version,
            "ts": now,
        }
    )
    return active_store.save(session)


def update_script_directly(
    session_id: str,
    script_patch: dict[str, Any],
    *,
    store: ScriptSessionStore | None = None,
) -> dict[str, Any]:
    """允许人类审查者在对话之外直接手工编辑脚本标题、段落旁白或画面建议。"""
    active_store = store or ScriptSessionStore()
    session = active_store.get(session_id)
    if session is None:
        raise KeyError(f"找不到脚本审查会话：{session_id}")

    merged = dict(session.get("script") or {})
    for k in ("title", "hook", "summary", "sections", "fullNarration"):
        if k in script_patch and script_patch[k] is not None:
            merged[k] = script_patch[k]
    updated_script = _normalize_script_payload(merged, fallback_topic=str(session.get("topic", "")))
    session["version"] = int(session.get("version", 1)) + 1
    session["status"] = "reviewing"
    session["script"] = updated_script
    return active_store.save(session)


def approve_script_session(
    session_id: str,
    *,
    store: ScriptSessionStore | None = None,
) -> dict[str, Any]:
    """第三步：人类审查通过并锁定脚本，准备进入 Phase 1 导演规划与视频生成。"""
    active_store = store or ScriptSessionStore()
    session = active_store.get(session_id)
    if session is None:
        raise KeyError(f"找不到脚本审查会话：{session_id}")

    now = int(time.time())
    session["status"] = "approved"
    session["approvedAt"] = now
    return active_store.save(session)
