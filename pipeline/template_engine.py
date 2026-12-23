#!/usr/bin/env python3
"""音乐驱动的可复用科普视频模版引擎：AI 分析音乐段落与主题方向 → 固化为可反复出片的节拍模版。"""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any

try:
    from .generate import AMBIENCES, ROOT, SCENE_TYPES, clean_text, load_env
    from .music_analysis import analyze_audio_file
    from .music_library import ensure_preset_bgms, get_bgm, resolve_bgm_path
    from .visual_themes import VALID_THEME_IDS
except ImportError:
    from generate import AMBIENCES, ROOT, SCENE_TYPES, clean_text, load_env
    from music_analysis import analyze_audio_file
    from music_library import ensure_preset_bgms, get_bgm, resolve_bgm_path
    from visual_themes import VALID_THEME_IDS

TEMPLATES_DIR = ROOT / "templates" / "library"
COMPOSITIONS = ["full", "left", "right", "center", "split", "diagonal"]
CAMERAS = ["push", "pull", "pan-left", "pan-right", "rise"]
MEDIUMS = ["painting", "geometry", "diagram"]
DOMAINS = ["humanities", "math", "science", "technology", "general"]


def _infer_domain(text: str, default_domain: str = "general") -> str:
    lower = text.lower()
    if any(k in lower for k in ["哲学", "历史", "文学", "艺术", "道德经", "人文", "思想", "朝代", "history", "philosophy"]):
        return "humanities"
    if any(k in lower for k in ["数学", "函数", "微积分", "几何", "概率", "定理", "公式", "math", "calculus", "geometry"]):
        return "math"
    if any(k in lower for k in ["物理", "量子", "生物", "化学", "大脑", "多巴胺", "心理", "宇宙", "science", "physics", "biology"]):
        return "science"
    if any(k in lower for k in ["ai", "模型", "算法", "芯片", "rag", "transformer", "代码", "科技", "网络", "tech", "software"]):
        return "technology"
    return default_domain if default_domain in DOMAINS else "general"


def _default_medium_for_domain(domain: str) -> str:
    if domain == "humanities":
        return "painting"
    if domain == "math":
        return "geometry"
    if domain == "science":
        return "geometry"
    return "diagram"


def _word_budget(duration_sec: float, language: str, pacing: str = "balanced") -> int:
    is_zh = language.lower().startswith("zh")
    rate_mult = {"brisk": 1.06, "measured": 0.90, "balanced": 1.0}.get(pacing, 1.0)
    # 贴合 Edge-TTS 真实语速（中文约 4.75 字/秒，英文约 2.55 词/秒），避免每段念完剩一大截静音
    base_rate = (4.75 if is_zh else 2.55) * rate_mult
    effective = max(2.5, duration_sec - 0.5)
    return max(12, int(round(effective * base_rate)))


def _deterministic_template_plan(
    bgm: dict[str, Any],
    analysis: dict[str, Any],
    topic_direction: str,
    name: str,
    language: str,
) -> dict[str, Any]:
    """当未配置 API Key 或离线时，基于真实音乐分析与主题方向生成高质量节拍模版。"""
    sections = analysis["sections"]
    bpm = float(analysis["bpm"])
    domain = _infer_domain(f"{topic_direction} {bgm.get('genre', '')}", bgm.get("domain", "general"))
    medium = _default_medium_for_domain(domain)
    pacing = "brisk" if bpm >= 115 else ("measured" if bpm <= 92 else "balanced")
    voice = "zh-CN-YunxiNeural" if language.lower().startswith("zh") else "en-US-AndrewNeural"
    rate = "+4%" if pacing == "brisk" else ("-4%" if pacing == "measured" else "+0%")

    comp_cycle = ["full", "split", "diagonal", "left", "right", "center"]
    cam_cycle = ["push", "pan-right", "rise", "pan-left", "pull"]
    role_hints = {
        "intro": "开篇抛出反直觉问题或核心悬念，踩在第一段低能量引入拍上建立好奇心",
        "build": "顺着音乐渐强层层拆解机制或背景，每句旁白干脆利落，为高潮铺垫",
        "climax": "踩在全曲能量最高点，用最直观的对比或核心机制揭示答案，形成记忆点",
        "explain": "补充关键边界条件、生活案例或深层意义，保持节奏张弛有度",
        "outro": "音乐回落收束，用 3-4 个关键词凝练金句，让观众看完能复述核心原理",
    }
    role_ambience = {
        "intro": "curious",
        "build": "focused",
        "climax": "bright" if bpm >= 112 else "tense",
        "explain": "focused",
        "outro": "warm",
    }

    slots: list[dict[str, Any]] = []
    total = len(sections)
    for idx, sec in enumerate(sections):
        role = sec.get("role", "explain")
        if idx == 0:
            scene_type = "hero"
        elif idx == total - 1:
            scene_type = "text"
        elif role == "climax" or idx % 2 == 1:
            scene_type = "flow"
        else:
            scene_type = "compare"

        slots.append({
            "index": idx,
            "sceneType": scene_type,
            "musicalRole": role,
            "musicalLabel": sec.get("label", role),
            "startSec": sec["startSec"],
            "endSec": sec["endSec"],
            "targetDurationSec": sec["durationSec"],
            "energy": sec["energy"],
            "beatSyncRule": "drop-impact" if role == "climax" else "snap-downbeat",
            "composition": comp_cycle[idx % len(comp_cycle)],
            "camera": cam_cycle[idx % len(cam_cycle)],
            "medium": medium,
            "ambience": role_ambience.get(role, "focused"),
            "narrationWordBudget": _word_budget(sec["durationSec"], language, pacing),
            "promptHint": role_hints.get(role, role_hints["explain"]),
        })

    auto_name = name.strip() or f"{bgm['title'].split('·')[0].strip()} · {topic_direction[:12] or '通用科普'}模版"
    return {
        "name": auto_name[:40],
        "description": (
            f"基于《{bgm['title']}》（{bpm} BPM，{analysis['duration']}s）的真实强拍与能量段落构建，"
            f"锁定 {total} 幕卡点结构，适合「{topic_direction or bgm.get('genre', '科普')}」类内容一键复用。"
        ),
        "category": bgm.get("genre", "自定义音乐"),
        "styleProfile": {
            "domain": domain,
            "visualTheme": "黑金生成艺术",
            "mediumPreference": medium,
            "pacing": pacing,
            "language": language,
            "voice": voice,
            "rate": rate,
            "bgmVolume": 0.24,
            "mood": bgm.get("mood", "focused"),
            "artNotes": f"围绕「{topic_direction or '核心科普主题'}」展开，画面动态响应 {bpm} BPM 节拍推进。",
        },
        "slots": slots,
        "aiEnhanced": False,
    }


def _request_ai_template_plan(
    bgm: dict[str, Any],
    analysis: dict[str, Any],
    topic_direction: str,
    name: str,
    language: str,
    model: str = "deepseek-chat",
) -> dict[str, Any] | None:
    """调用 DeepSeek 分析音乐特征与主题方向，产出高质量可复用模版结构。"""
    load_env(ROOT / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI
    except ImportError:
        return None

    sections_summary = [
        {
            "index": s["index"],
            "role": s["role"],
            "label": s["label"],
            "startSec": s["startSec"],
            "endSec": s["endSec"],
            "durationSec": s["durationSec"],
            "energy": s["energy"],
        }
        for s in analysis["sections"]
    ]

    system = """你是顶尖的短视频音乐导演与科普内容模版架构师。
你的任务是根据一首背景音乐的真实音频分析结果（BPM、能量曲线、对齐强拍的段落划分、情绪标签）和用户想要做的主题方向，设计一个**可反复复用的视频模版**。
以后用户进入这个模版，只需输入任意新主题，系统就会严格按此模版的节拍段落、镜头语言、画面风格和字数预算直接生成视频，无需再与 AI 反复沟通。

只输出严格 JSON 对象，不要输出 Markdown 代码块或任何解释。
JSON 结构：
{
  "name": "简洁有辨识度的模版名称（16字以内）",
  "description": "说明这首音乐的节奏如何带动该类主题的叙事（60字以内）",
  "category": "分类标签（如 科技硬核 / 历史哲学 / 轻快科普 / 数理几何 / 商业洞察）",
  "styleProfile": {
    "domain": "humanities|math|science|technology|general",
    "mediumPreference": "painting|geometry|diagram",
    "pacing": "brisk|balanced|measured",
    "bgmVolume": 0.22,
    "mood": "calm|curious|focused|warm|tense|bright",
    "artNotes": "全片视觉隐喻、构图节奏与音乐情绪呼应的指导原则（60字以内）"
  },
  "slots": [
    {
      "index": 0,
      "sceneType": "hero|compare|flow|text",
      "composition": "full|left|right|center|split|diagonal",
      "camera": "push|pull|pan-left|pan-right|rise",
      "medium": "painting|geometry|diagram",
      "ambience": "calm|curious|focused|warm|tense|bright",
      "beatSyncRule": "snap-downbeat|drop-impact|pulse-accent",
      "promptHint": "给这一幕的复用写作指令：结合该段音乐能量说明这一幕该讲什么、怎么切入（45字以内）"
    }
  ]
}
硬性约束：
1. slots 数量必须与输入 sections 数量完全一致，index 从 0 顺序递增。
2. 第 0 幕 sceneType 必须为 hero，最后一幕 sceneType 必须为 text，中间幕在 flow 和 compare 中合理搭配。
3. 全片至少使用 3 种不同 composition，且相邻幕不得重复 composition。
4. promptHint 必须是**可复用结构指令**（不写死某一个具体知识点，而是告诉 AI 套用任何新主题时这一幕该怎么讲）。"""

    user = json.dumps(
        {
            "musicTitle": bgm["title"],
            "musicGenre": bgm.get("genre", ""),
            "bpm": analysis["bpm"],
            "durationSec": analysis["duration"],
            "moodTags": analysis.get("moodTags", []),
            "brightness": analysis.get("brightness", 0.3),
            "avgEnergy": analysis.get("avgEnergy", 0.5),
            "sections": sections_summary,
            "userTopicDirection": topic_direction or "通用硬核科普与知识拆解",
            "preferredName": name or "",
            "targetLanguage": language,
        },
        ensure_ascii=False,
    )

    try:
        client = OpenAI(
            api_key=api_key,
            base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            timeout=60,
            max_retries=1,
        )
        resp = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            response_format={"type": "json_object"},
            temperature=0.65,
        )
        raw = json.loads(resp.choices[0].message.content or "{}")
    except Exception:
        return None

    return _merge_and_validate_ai_plan(raw, bgm, analysis, topic_direction, name, language)


def _merge_and_validate_ai_plan(
    raw: dict[str, Any],
    bgm: dict[str, Any],
    analysis: dict[str, Any],
    topic_direction: str,
    name: str,
    language: str,
) -> dict[str, Any]:
    fallback = _deterministic_template_plan(bgm, analysis, topic_direction, name, language)
    if not isinstance(raw, dict):
        return fallback

    raw_style = raw.get("styleProfile") if isinstance(raw.get("styleProfile"), dict) else {}
    domain = str(raw_style.get("domain", fallback["styleProfile"]["domain"]))
    if domain not in DOMAINS:
        domain = fallback["styleProfile"]["domain"]
    medium_pref = str(raw_style.get("mediumPreference", fallback["styleProfile"]["mediumPreference"]))
    if medium_pref not in MEDIUMS:
        medium_pref = fallback["styleProfile"]["mediumPreference"]
    pacing = str(raw_style.get("pacing", fallback["styleProfile"]["pacing"]))
    if pacing not in {"brisk", "balanced", "measured"}:
        pacing = fallback["styleProfile"]["pacing"]
    mood = str(raw_style.get("mood", fallback["styleProfile"]["mood"]))
    if mood not in AMBIENCES:
        mood = fallback["styleProfile"]["mood"]
    try:
        bgm_vol = round(min(0.38, max(0.10, float(raw_style.get("bgmVolume", 0.24)))), 2)
    except (TypeError, ValueError):
        bgm_vol = 0.24

    voice = "zh-CN-YunxiNeural" if language.lower().startswith("zh") else "en-US-AndrewNeural"
    rate = "+4%" if pacing == "brisk" else ("-4%" if pacing == "measured" else "+0%")

    raw_slots = raw.get("slots") if isinstance(raw.get("slots"), list) else []
    validated_slots: list[dict[str, Any]] = []
    prev_comp = ""
    for idx, fb_slot in enumerate(fallback["slots"]):
        rs = raw_slots[idx] if idx < len(raw_slots) and isinstance(raw_slots[idx], dict) else {}
        if idx == 0:
            stype = "hero"
        elif idx == len(fallback["slots"]) - 1:
            stype = "text"
        else:
            cand = str(rs.get("sceneType", fb_slot["sceneType"]))
            stype = cand if cand in {"compare", "flow"} else fb_slot["sceneType"]

        comp = str(rs.get("composition", fb_slot["composition"]))
        if comp not in COMPOSITIONS or comp == prev_comp:
            comp = next((c for c in COMPOSITIONS if c != prev_comp), fb_slot["composition"])
        prev_comp = comp

        cam = str(rs.get("camera", fb_slot["camera"]))
        if cam not in CAMERAS:
            cam = fb_slot["camera"]
        med = str(rs.get("medium", medium_pref))
        if med not in MEDIUMS:
            med = medium_pref
        amb = str(rs.get("ambience", fb_slot["ambience"]))
        if amb not in AMBIENCES:
            amb = fb_slot["ambience"]
        sync_rule = str(rs.get("beatSyncRule", fb_slot["beatSyncRule"]))
        if sync_rule not in {"snap-downbeat", "drop-impact", "pulse-accent"}:
            sync_rule = fb_slot["beatSyncRule"]

        validated_slots.append({
            **fb_slot,
            "sceneType": stype,
            "composition": comp,
            "camera": cam,
            "medium": med,
            "ambience": amb,
            "beatSyncRule": sync_rule,
            "narrationWordBudget": _word_budget(fb_slot["targetDurationSec"], language, pacing),
            "promptHint": clean_text(rs.get("promptHint"), 120) or fb_slot["promptHint"],
        })

    # 确保至少 3 种不同构图
    if len({s["composition"] for s in validated_slots}) < min(3, len(validated_slots)):
        for idx, slot in enumerate(validated_slots):
            slot["composition"] = COMPOSITIONS[idx % len(COMPOSITIONS)]

    return {
        "name": clean_text(name or raw.get("name"), 40) or fallback["name"],
        "description": clean_text(raw.get("description"), 180) or fallback["description"],
        "category": clean_text(raw.get("category"), 24) or fallback["category"],
        "styleProfile": {
            "domain": domain,
            "visualTheme": "黑金生成艺术",
            "mediumPreference": medium_pref,
            "pacing": pacing,
            "language": language,
            "voice": voice,
            "rate": rate,
            "bgmVolume": bgm_vol,
            "mood": mood,
            "artNotes": clean_text(raw_style.get("artNotes"), 160) or fallback["styleProfile"]["artNotes"],
        },
        "slots": validated_slots,
        "aiEnhanced": True,
    }


def save_template(template: dict[str, Any]) -> dict[str, Any]:
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    path = TEMPLATES_DIR / f"{template['id']}.json"
    path.write_text(json.dumps(template, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return template


def create_template_from_music(
    bgm_id: str,
    topic_direction: str,
    name: str = "",
    language: str = "zh-CN",
    scene_count: int | None = None,
    visual_style: str = "auto",
    use_ai: bool = True,
    is_starter: bool = False,
    template_id: str | None = None,
) -> dict[str, Any]:
    """根据指定 BGM + 用户想要的主题方向，生成并持久化一个可复用的音乐节拍模版。"""
    bgm = get_bgm(bgm_id)
    if not bgm:
        raise ValueError(f"找不到背景音乐：{bgm_id}")
    bgm_path = resolve_bgm_path(bgm)
    if bgm_path is None:
        raise FileNotFoundError(
            f"背景音乐文件不存在：{bgm.get('path') or bgm.get('filename') or bgm_id}"
            "（工程目录搬迁后请重新上传该音频，或在模板库中替换 BGM）"
        )

    analysis = bgm["analysis"]
    if scene_count is not None and scene_count != len(analysis.get("sections", [])):
        analysis = analyze_audio_file(bgm_path, target_sections=max(3, min(12, int(scene_count))))

    plan = None
    if use_ai:
        plan = _request_ai_template_plan(bgm, analysis, topic_direction, name, language)
    if plan is None:
        plan = _deterministic_template_plan(bgm, analysis, topic_direction, name, language)

    style_choice = visual_style if visual_style in VALID_THEME_IDS else "auto"
    plan["styleProfile"]["visualStyle"] = style_choice

    now = int(time.time())
    tid = template_id or f"tpl-{uuid.uuid4().hex[:10]}"
    template = {
        "id": tid,
        "name": plan["name"],
        "description": plan["description"],
        "category": plan["category"],
        "topicDirection": clean_text(topic_direction, 160) or "通用科普解析",
        "isStarter": is_starter,
        "createdAt": now,
        "updatedAt": now,
        "aiEnhanced": bool(plan.get("aiEnhanced", False)),
        "bgm": {
            "id": bgm["id"],
            "title": bgm["title"],
            "genre": bgm.get("genre", ""),
            "color": bgm.get("color", "#E3B35A"),
            "isPreset": bool(bgm.get("isPreset", False)),
            "filename": bgm["filename"],
            "path": str(bgm_path),
            "analysis": analysis,
        },
        "styleProfile": plan["styleProfile"],
        "slots": plan["slots"],
    }
    return save_template(template)


def ensure_starter_templates() -> list[dict[str, Any]]:
    """首次启动时自动为 4 首内置 BGM 生成 4 套即开即用的示范模版。"""
    ensure_preset_bgms()
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    starters = [
        ("tpl-starter-tech", "preset-tech-pulse", "AI 与硬核科技原理解析", "科技脉冲 · 硬核科普"),
        ("tpl-starter-humanities", "preset-cinematic-gold", "哲学思辨与历史脉络讲述", "黑金史诗 · 哲学人文"),
        ("tpl-starter-science", "preset-bright-pluck", "生活科学、心理学与认知现象", "轻快律动 · 现象解惑"),
        ("tpl-starter-math", "preset-minimal-math", "数学概念、几何直觉与物理规律", "极简几何 · 数理推导"),
    ]
    for tid, bgm_id, direction, name in starters:
        target = TEMPLATES_DIR / f"{tid}.json"
        if not target.exists():
            # 预设模版首次启动快速构建，不阻塞服务启动
            create_template_from_music(
                bgm_id=bgm_id,
                topic_direction=direction,
                name=name,
                language="zh-CN",
                use_ai=False,
                is_starter=True,
                template_id=tid,
            )
    return list_templates()


def list_templates() -> list[dict[str, Any]]:
    TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for path in TEMPLATES_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                items.append(data)
        except json.JSONDecodeError:
            continue
    items.sort(key=lambda x: (1 if x.get("isStarter") else 0, -int(x.get("createdAt", 0))))
    return items


def get_template(template_id: str) -> dict[str, Any] | None:
    path = TEMPLATES_DIR / f"{template_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def delete_template(template_id: str) -> bool:
    path = TEMPLATES_DIR / f"{template_id}.json"
    if not path.exists():
        return False
    path.unlink()
    return True


def swap_template_bgm(template_id: str, new_bgm_id: str) -> dict[str, Any]:
    """一键替换模版的 BGM（例如把参考视频原音替换为免版权 BGM），保留原有画风/Skill 并重新对齐新音乐强拍。"""
    tpl = get_template(template_id)
    if not tpl:
        raise ValueError(f"找不到模版：{template_id}")
    bgm = get_bgm(new_bgm_id)
    if not bgm:
        raise ValueError(f"找不到背景音乐：{new_bgm_id}")
    bgm_path = resolve_bgm_path(bgm)
    if bgm_path is None:
        raise FileNotFoundError(
            f"背景音乐文件不存在：{bgm.get('path') or bgm.get('filename') or new_bgm_id}"
            "（工程目录搬迁后请重新上传该音频，或在模板库中替换 BGM）"
        )

    slot_count = len(tpl.get("slots", [])) or 5
    analysis = bgm["analysis"]
    if len(analysis.get("sections", [])) != slot_count:
        analysis = analyze_audio_file(bgm_path, target_sections=max(3, min(8, slot_count)))

    lang = tpl["styleProfile"].get("language", "zh-CN")
    pacing = tpl["styleProfile"].get("pacing", "balanced")
    new_slots = []
    for idx, old_slot in enumerate(tpl.get("slots", [])):
        sec = analysis["sections"][idx] if idx < len(analysis["sections"]) else analysis["sections"][-1]
        new_slots.append({
            **old_slot,
            "startSec": sec["startSec"],
            "endSec": sec["endSec"],
            "targetDurationSec": sec["durationSec"],
            "energy": sec["energy"],
            "narrationWordBudget": _word_budget(sec["durationSec"], lang, pacing),
        })

    tpl["bgm"] = {
        "id": bgm["id"],
        "title": bgm["title"],
        "genre": bgm.get("genre", ""),
        "color": bgm.get("color", "#E3B35A"),
        "isPreset": bool(bgm.get("isPreset", False)),
        "filename": bgm["filename"],
        "path": str(bgm_path),
        "analysis": analysis,
    }
    tpl["slots"] = new_slots
    tpl["updatedAt"] = int(time.time())
    return save_template(tpl)
