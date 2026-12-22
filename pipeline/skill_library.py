#!/usr/bin/env python3
"""Skill 技能库与“参考视频 → 可复用模版 + 绘画/剪辑 SKILL.md”双产物提取引擎。"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import time
import uuid
from typing import Any

try:
    from .generate import ROOT, clean_text, load_env
    from .music_library import ensure_preset_bgms, get_bgm
    from .template_engine import create_template_from_music, save_template
    from .video_extractor import analyze_reference_video
except ImportError:
    from generate import ROOT, clean_text, load_env
    from music_library import ensure_preset_bgms, get_bgm
    from template_engine import create_template_from_music, save_template
    from video_extractor import analyze_reference_video

SKILLS_DIR = ROOT / "templates" / "skills"


def _slugify(text: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", text.lower()).strip("-")
    return slug[:36] or fallback


def _render_skill_markdown(skill: dict[str, Any]) -> str:
    art = skill["artTechnique"]
    nar = skill["narrativeRules"]
    m = skill["metrics"]
    palette_str = " / ".join(m.get("palette", []))
    return f"""---
name: {skill['slug']}
description: {skill['description']}
---

# {skill['name']}

> 来源参考视频：{skill.get('sourceVideoTitle', '参考视频')}  
> 适用分类：{skill.get('category', '科普视频')}  
> 核心节拍：{m.get('bpm', 110)} BPM · 平均镜头时长 {m.get('avgShotSec', 4.0)}s · 节拍切镜重合度 {round(float(m.get('beatSyncRatio', 0)) * 100)}%

## 1. 画面创作与绘画技法（Drawing & Visual Craft）

- **画面流派**：{art['drawingStyle']}
- **视觉基调与色板**：{m.get('visualTone', '')}（参考主色：`{palette_str}`）
- **分层绘制法**：{art['layeringStyle']}
- **构图与留白规律**：{art['compositionGrammar']}（实测留白率约 {round(float(m.get('negativeSpaceRatio', 0.45)) * 100)}%，线条密度 {m.get('lineDensity', 0.2)}）
- **绘制动画与运镜法则**：{art['animationGrammar']}

### 可直接复用的 SVG 绘画指令（SVG Craft Prompt）
{art['svgCraftPrompt']}

## 2. 叙事结构与剪辑节奏（Pacing & Beat Alignment）

- **开篇钩子公式**：{nar['hookFormula']}
- **旁白与切镜节奏**：{nar['pacingRules']}
- **转场与卡点规则**：{nar['transitionRules']}

## 3. 执行检查清单（Checklist）

1. 每幕画布（800×520）严格遵循上述分层画法与留白比例，避免堆砌同心圆、网格或通用模板图标。
2. 镜头切换优先落在背景音乐强拍（downbeat）上，留出 0.3s–1.2s 的音乐呼吸空间。
3. 旁白字数严格匹配该段落音乐时长，确保节奏流畅、不拖沓、不抢拍。
"""


def _deterministic_skill_blueprint(
    analysis: dict[str, Any],
    bgm: dict[str, Any],
    user_notes: str,
    custom_name: str,
) -> dict[str, Any]:
    visual = analysis["visual"]
    drawing = visual["drawing"]
    bpm = bgm["analysis"]["bpm"]
    avg_shot = analysis["avgShotSec"]
    sync_pct = round(analysis["beatSyncRatio"] * 100)
    title_base = custom_name.strip() or f"{analysis['title'][:14]} · 创作技法"

    svg_craft = (
        f"采用「{drawing['drawingStyle']}」技法绘制每幕 800×520 原创矢量画面："
        f"1) 分层策略：{drawing['layeringStyle']}；"
        f"2) 构图与留白：{drawing['layoutDescription']}，保持约 {round(drawing['negativeSpaceRatio'] * 100)}% 负空间让主体呼吸；"
        f"3) 动效策略：{drawing['animationStyle']}，按 0–48 帧错峰设置 delay，让主轮廓先描边显现、辅助细节后浮现；"
        f"4) 视觉隐喻必须紧扣本幕具体概念，严禁重复通用圆圈或默认图表。"
    )
    if user_notes.strip():
        svg_craft += f" 5) 用户特别指定学习要点：{user_notes.strip()}。"

    return {
        "name": title_base[:36],
        "description": (
            f"从参考视频《{analysis['title']}》提取的「{drawing['drawingStyle']}」绘画技法与 "
            f"{bpm} BPM / 平均 {avg_shot}s 切镜节奏规范。"
        ),
        "category": "视频拆解技法",
        "artTechnique": {
            "drawingStyle": drawing["drawingStyle"],
            "medium": drawing["recommendedMedium"],
            "layeringStyle": drawing["layeringStyle"],
            "compositionGrammar": drawing["layoutDescription"],
            "animationGrammar": drawing["animationStyle"],
            "svgCraftPrompt": svg_craft,
        },
        "narrativeRules": {
            "hookFormula": "前 3–5 秒抛出反直觉现象或核心视觉隐喻，配合强拍进入直接抓住注意力",
            "pacingRules": f"参考原片平均 {avg_shot}s/镜的「{analysis['pacingLabel']}」，每幕控制紧凑短句并留出音乐呼吸间隙",
            "transitionRules": f"原片切镜与节拍重合度约 {sync_pct}%，转场优先踩在 {bpm} BPM 的小节强拍上，配合微推拉镜头衔接",
        },
        "aiEnhanced": False,
    }


def _request_ai_skill_blueprint(
    analysis: dict[str, Any],
    bgm: dict[str, Any],
    user_notes: str,
    custom_name: str,
    model: str = "deepseek-chat",
) -> dict[str, Any] | None:
    load_env(ROOT / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    try:
        from openai import OpenAI
    except ImportError:
        return None

    visual = analysis["visual"]
    drawing = visual["drawing"]

    system = """你是顶尖的视觉导演、插画美术指导与 AI Skill 架构师。
你会收到一条参考视频的真实拆解数据：
- 剪辑数据（真实切镜点、平均镜头时长、快慢节奏、切镜与音频节拍的对齐比例）
- 音频数据（BPM、能量段落、情绪标签）
- 画面与绘画技法 CV 数据（主色板、明暗对比度、线条/描边密度、色彩平坦度、边缘锐度、留白率、3×3 构图重心、相邻帧动效活跃度）
- 用户补充说明（如想重点模仿原片的哪种画风、分镜或口播风格）

你的任务是把这条视频的**画面创作/绘画技术** + **音乐剪辑节奏**总结成一份高度可执行、可直接复用的 AI Skill。
特别是 `artTechnique.svgCraftPrompt`，必须写出具体可落地的 SVG 矢量绘制技法（如何用 path/polygon/rect/circle/line 搭配 fill/stroke/wash 分层、如何控制留白与构图、如何设置 draw/fade/rise/float 动画和 delay 错峰），让后续 AI 画新主题时能真正复刻这种画风！

只输出严格 JSON 对象，不要输出 Markdown 代码块或任何解释：
{
  "name": "有辨识度的 Skill 名称（16字以内）",
  "description": "一句话说明这个 Skill 学会了什么画风和节奏（60字以内）",
  "category": "分类标签（如 手绘科普 / 极简几何 / 暗黑史诗 / 动态信息图）",
  "artTechnique": {
    "drawingStyle": "画面与绘画流派定义（24字以内）",
    "medium": "painting|geometry|diagram",
    "layeringStyle": "前中后景分层与上色/描边画法（50字以内）",
    "compositionGrammar": "构图重心、留白比例与视觉引导规律（50字以内）",
    "animationGrammar": "元素绘制动画、镜头运动与音乐节拍的联动规律（50字以内）",
    "svgCraftPrompt": "给 AI 矢量画师的详细绘画技法指令（120-200字，具体说明图元选择、路径笔触、wash/stroke/fill 比例、留白、delay 节奏）"
  },
  "narrativeRules": {
    "hookFormula": "开篇留人钩子公式（45字以内）",
    "pacingRules": "旁白句长、停顿与信息密度节奏法则（45字以内）",
    "transitionRules": "转场与音乐卡点衔接法则（45字以内）"
  }
}"""

    user = json.dumps(
        {
            "referenceTitle": analysis["title"],
            "preferredName": custom_name,
            "userNotes": user_notes or "学习原片的画面创作技法、构图留白与音乐卡点节奏",
            "videoMeta": analysis["videoMeta"],
            "editing": {
                "shotCount": analysis["shotCount"],
                "avgShotSec": analysis["avgShotSec"],
                "minShotSec": analysis["minShotSec"],
                "maxShotSec": analysis["maxShotSec"],
                "pacingLabel": analysis["pacingLabel"],
                "beatSyncRatio": analysis["beatSyncRatio"],
            },
            "audio": {
                "bpm": bgm["analysis"]["bpm"],
                "duration": bgm["analysis"]["duration"],
                "moodTags": bgm["analysis"].get("moodTags", []),
                "sections": bgm["analysis"].get("sections", []),
            },
            "visualAndDrawing": {
                "palette": visual["palette"],
                "visualTone": visual["visualTone"],
                "brightness": visual["brightness"],
                "contrast": visual["contrast"],
                "saturation": visual["saturation"],
                "lineDensity": drawing["lineDensity"],
                "negativeSpaceRatio": drawing["negativeSpaceRatio"],
                "colorFlatness": drawing["colorFlatness"],
                "edgeSharpness": drawing["edgeSharpness"],
                "motionIntensity": drawing["motionIntensity"],
                "focalLayout": drawing["focalLayout"],
                "detectedDrawingStyle": drawing["drawingStyle"],
                "detectedLayering": drawing["layeringStyle"],
                "detectedAnimation": drawing["animationStyle"],
            },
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

    fb = _deterministic_skill_blueprint(analysis, bgm, user_notes, custom_name)
    if not isinstance(raw, dict):
        return fb

    ra = raw.get("artTechnique") if isinstance(raw.get("artTechnique"), dict) else {}
    rn = raw.get("narrativeRules") if isinstance(raw.get("narrativeRules"), dict) else {}
    medium = str(ra.get("medium", fb["artTechnique"]["medium"]))
    if medium not in {"painting", "geometry", "diagram"}:
        medium = fb["artTechnique"]["medium"]

    return {
        "name": clean_text(custom_name or raw.get("name"), 36) or fb["name"],
        "description": clean_text(raw.get("description"), 180) or fb["description"],
        "category": clean_text(raw.get("category"), 24) or fb["category"],
        "artTechnique": {
            "drawingStyle": clean_text(ra.get("drawingStyle"), 60) or fb["artTechnique"]["drawingStyle"],
            "medium": medium,
            "layeringStyle": clean_text(ra.get("layeringStyle"), 120) or fb["artTechnique"]["layeringStyle"],
            "compositionGrammar": clean_text(ra.get("compositionGrammar"), 120) or fb["artTechnique"]["compositionGrammar"],
            "animationGrammar": clean_text(ra.get("animationGrammar"), 120) or fb["artTechnique"]["animationGrammar"],
            "svgCraftPrompt": clean_text(ra.get("svgCraftPrompt"), 480) or fb["artTechnique"]["svgCraftPrompt"],
        },
        "narrativeRules": {
            "hookFormula": clean_text(rn.get("hookFormula"), 120) or fb["narrativeRules"]["hookFormula"],
            "pacingRules": clean_text(rn.get("pacingRules"), 120) or fb["narrativeRules"]["pacingRules"],
            "transitionRules": clean_text(rn.get("transitionRules"), 120) or fb["narrativeRules"]["transitionRules"],
        },
        "aiEnhanced": True,
    }


def save_skill(skill: dict[str, Any]) -> dict[str, Any]:
    skill_dir = SKILLS_DIR / skill["id"]
    skill_dir.mkdir(parents=True, exist_ok=True)
    md = _render_skill_markdown(skill)
    skill["skillMarkdown"] = md
    (skill_dir / "SKILL.md").write_text(md, encoding="utf-8")
    (skill_dir / "meta.json").write_text(json.dumps(skill, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return skill


def list_skills() -> list[dict[str, Any]]:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for meta_path in SKILLS_DIR.glob("*/meta.json"):
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("id"):
                items.append(data)
        except json.JSONDecodeError:
            continue
    items.sort(key=lambda x: -int(x.get("createdAt", 0)))
    return items


def get_skill(skill_id: str) -> dict[str, Any] | None:
    meta_path = SKILLS_DIR / skill_id / "meta.json"
    if not meta_path.exists():
        return None
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def get_skill_markdown_path(skill_id: str) -> Path | None:
    path = SKILLS_DIR / skill_id / "SKILL.md"
    return path if path.exists() else None


def delete_skill(skill_id: str) -> bool:
    skill_dir = SKILLS_DIR / skill_id
    if not skill_dir.exists():
        return False
    shutil.rmtree(skill_dir, ignore_errors=True)
    return True


def extract_template_and_skill_from_video(
    video_path: Path,
    *,
    title: str = "",
    user_notes: str = "",
    bgm_override_id: str = "",
    separate_vocals: bool = True,
    separation_engine: str = "auto",
    visual_style: str = "auto",
    language: str = "zh-CN",
    scene_count: int | None = None,
    use_ai: bool = True,
) -> dict[str, Any]:
    """从参考视频一次性提取：1) 可复用的音乐节拍+画风模版（默认先剥离人声提取纯伴奏）；2) 标准 SKILL.md 创作与绘画技能。"""
    ensure_preset_bgms()
    analysis = analyze_reference_video(
        video_path,
        title=title,
        extract_audio=True,
        separate_vocals=separate_vocals,
        separation_engine=separation_engine,
    )

    # 决定模版使用的 BGM：优先用户指定的无版权 BGM，其次原视频提取音轨，若原视频无声则自动匹配预设 BGM
    chosen_bgm: dict[str, Any] | None = None
    if bgm_override_id:
        chosen_bgm = get_bgm(bgm_override_id)
    if chosen_bgm is None and analysis.get("extractedBgm"):
        chosen_bgm = analysis["extractedBgm"]
    if chosen_bgm is None:
        # 按画面媒介挑一首最匹配的内置 BGM
        med = analysis["visual"]["drawing"]["recommendedMedium"]
        fallback_id = {
            "painting": "preset-cinematic-gold",
            "geometry": "preset-minimal-math",
        }.get(med, "preset-tech-pulse")
        chosen_bgm = get_bgm(fallback_id)
    if chosen_bgm is None:
        raise RuntimeError("没有可用的背景音乐")

    blueprint = None
    if use_ai:
        blueprint = _request_ai_skill_blueprint(analysis, chosen_bgm, user_notes, title)
    if blueprint is None:
        blueprint = _deterministic_skill_blueprint(analysis, chosen_bgm, user_notes, title)

    # 基于原片节拍、画风与学习到的绘画技法生成可复用模版
    topic_dir = f"{blueprint['artTechnique']['drawingStyle']}；{user_notes or analysis['title']}"
    tpl = create_template_from_music(
        bgm_id=chosen_bgm["id"],
        topic_direction=topic_dir,
        name=title or blueprint["name"],
        language=language,
        scene_count=scene_count,
        visual_style=visual_style,
        use_ai=use_ai,
    )

    skill_id = f"skill-{uuid.uuid4().hex[:10]}"
    slug = _slugify(f"{blueprint['artTechnique']['medium']}-{skill_id[-6:]}", skill_id)
    now = int(time.time())
    visual = analysis["visual"]
    drawing = visual["drawing"]

    skill = {
        "id": skill_id,
        "slug": slug,
        "name": blueprint["name"],
        "description": blueprint["description"],
        "category": blueprint["category"],
        "sourceVideoTitle": analysis["title"],
        "templateId": tpl["id"],
        "createdAt": now,
        "aiEnhanced": bool(blueprint.get("aiEnhanced", False)),
        "previewUrls": analysis["previewUrls"],
        "metrics": {
            "bpm": chosen_bgm["analysis"]["bpm"],
            "duration": analysis["videoMeta"]["duration"],
            "shotCount": analysis["shotCount"],
            "avgShotSec": analysis["avgShotSec"],
            "beatSyncRatio": analysis["beatSyncRatio"],
            "pacingLabel": analysis["pacingLabel"],
            "palette": visual["palette"],
            "visualTone": visual["visualTone"],
            "lineDensity": drawing["lineDensity"],
            "negativeSpaceRatio": drawing["negativeSpaceRatio"],
            "colorFlatness": drawing["colorFlatness"],
            "focalLayout": drawing["focalLayout"],
        },
        "artTechnique": blueprint["artTechnique"],
        "narrativeRules": blueprint["narrativeRules"],
    }
    save_skill(skill)

    # 把提取到的 Skill、绘画技法与参考关键帧绑定到模版上，进入模版即可一键复用
    tpl["skillId"] = skill["id"]
    tpl["skillName"] = skill["name"]
    tpl["artTechnique"] = skill["artTechnique"]
    tpl["sourceReference"] = {
        "refId": analysis["refId"],
        "title": analysis["title"],
        "avgShotSec": analysis["avgShotSec"],
        "beatSyncRatio": analysis["beatSyncRatio"],
        "palette": visual["palette"],
        "previewUrls": analysis["previewUrls"],
    }
    tpl["styleProfile"]["mediumPreference"] = skill["artTechnique"]["medium"]
    tpl["styleProfile"]["artNotes"] = skill["artTechnique"]["svgCraftPrompt"][:180]
    save_template(tpl)

    return {
        "template": tpl,
        "skill": skill,
        "analysis": {
            "refId": analysis["refId"],
            "title": analysis["title"],
            "videoMeta": analysis["videoMeta"],
            "shotCount": analysis["shotCount"],
            "avgShotSec": analysis["avgShotSec"],
            "pacingLabel": analysis["pacingLabel"],
            "beatSyncRatio": analysis["beatSyncRatio"],
            "visual": analysis["visual"],
            "previewUrls": analysis["previewUrls"],
            "separation": (analysis.get("extractedBgm") or {}).get("separation"),
        },
    }
