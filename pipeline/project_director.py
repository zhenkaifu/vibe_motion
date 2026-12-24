#!/usr/bin/env python3
"""5 幕导演编排引擎：把 ProjectBrief + IPProfile 编排成 ProjectLaunchPlan。

核心入口：``build_launch_plan(brief, ip_profile, options) -> dict``。

设计要点
--------
* 5 幕结构固定：``hook``（3 秒痛点钩子）→ ``code_demo`` → ``architecture``
  → ``ui_showcase`` → ``ip_outro``。
* 帧预算：hook 固定 3 秒（默认 90 帧），其余按比例分配
  （code_demo 25% / architecture 20% / ui_showcase 25% / ip_outro 余量），
  且 5 幕 ``durationInFrames`` 之和严格等于 ``metadata.totalFrames``，
  ``startFrame`` 连续累加。
* 音效事件复用 ``sfx_design`` 的事件类型（whoosh/typing/click/pop/spark/rise）。
* 未配置 ``DEEPSEEK_API_KEY`` 时直接用规则模板走草案，``metadata.draft_source="rule"``，
  绝不抛错；配置了则调用 DeepSeek 生成，返回非法 JSON 或缺字段时同样回退规则草案，
  并写入 ``metadata.warnings``（让前端明确提示，而不是静默假成功）。
* 文案超字数预算时写入 ``metadata.warnings``，供前端标黄。
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

try:  # 允许作为包导入（pipeline.project_director）或脚本方式直接运行
    from .sfx_design import create_animation_sfx  # noqa: F401  (复用 SFX 模块，保证事件词汇同源)
    from .sound_design import _effect as _sound_effect  # noqa: F401  (事件词汇的直接真理源)
except ImportError:  # pragma: no cover
    try:
        from sfx_design import create_animation_sfx  # type: ignore  # noqa: F401
        from sound_design import _effect as _sound_effect  # type: ignore  # noqa: F401
    except Exception:  # pragma: no cover
        create_animation_sfx = None  # type: ignore[assignment]
        _sound_effect = None  # type: ignore[assignment]

# --------------------------------------------------------------------------- #
# 常量
# --------------------------------------------------------------------------- #
FPS = 30
SCENE_ORDER: tuple[str, ...] = ("hook", "code_demo", "architecture", "ui_showcase", "ip_outro")
HOOK_FRAMES = 3 * FPS  # 痛点钩子固定 3 秒
RATIO_BUDGET: dict[str, float] = {
    "code_demo": 0.25,
    "architecture": 0.20,
    "ui_showcase": 0.25,
}
DURATION_CHOICES: tuple[int, ...] = (30, 45, 60)
ASPECT_RATIO_SIZE: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}
DEFAULT_ASPECT_RATIO = "9:16"
DEFAULT_DURATION = 30
DEFAULT_VOICE_PROVIDER = "edge_tts"

# 单幕字数预算
NARRATION_CHARS_PER_3S = 45  # 每 3 秒 ≤45 字
HEADLINE_MAX_CHARS = 14  # 大字标题 ≤14 字

TYPING_EVERY_FRAMES = 6  # code_demo 打字音每 6 帧一次
#: 本引擎允许触发的事件音效，与 ``sound_design._effect`` 的时长表同源
#: （``sfx_design.create_animation_sfx`` 正是按 kind 调它发音）。
VAULT_EVENT_CYCLE: tuple[str, ...] = ("whoosh", "typing", "click", "pop", "spark", "rise")

USABLE_SFX: frozenset[str] = frozenset(VAULT_EVENT_CYCLE)


def _usable(sfx: str) -> str:
    """校验事件音效名落在可用集合内；未知音效显式抛错，绝不静默改写。

    ``sound_design._effect`` 对未知 kind 会静默按 0.5 秒兜底发音，所以这里绝不能
    把 ``gears`` 悄悄改成 ``pop``——那会让用户拿到完全不对的音效轨却不自知。
    """
    name = _text(sfx)
    if name not in USABLE_SFX:
        raise ValueError(f"未知音效事件：{sfx!r}，可用值为 {sorted(USABLE_SFX)}")
    return name


# --------------------------------------------------------------------------- #
# 基础工具
# --------------------------------------------------------------------------- #
def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        value = str(value)
    return re.sub(r"\s+", " ", value).strip()


def _clip(value: str, limit: int) -> str:
    value = _text(value)
    if len(value) <= limit:
        return value
    if limit <= 1:
        return value[:limit]
    return value[: limit - 1] + "…"


def _normalize_aspect_ratio(value: Any) -> str:
    text = _text(value)
    if text in ASPECT_RATIO_SIZE:
        return text
    if text:
        parts = re.split(r"[:x×/]", text)
        if len(parts) == 2:
            try:
                w, h = int(parts[0]), int(parts[1])
            except ValueError:
                w = h = 0
            if w > 0 and h > 0:
                if w >= h:
                    return "16:9"
                return "9:16"
    return DEFAULT_ASPECT_RATIO


def _normalize_duration(value: Any) -> int:
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        return DEFAULT_DURATION
    if seconds in DURATION_CHOICES:
        return seconds
    # 非法档位就近取可选项，避免生成不可渲染的超长/超短时间轴
    return min(DURATION_CHOICES, key=lambda item: (abs(item - seconds), item))


def _normalize_options(options: Any) -> dict[str, Any]:
    opts = options if isinstance(options, dict) else {}
    aspect_ratio = _normalize_aspect_ratio(opts.get("aspect_ratio"))
    duration = _normalize_duration(opts.get("duration"))
    voice_provider = _text(opts.get("voice_provider")) or DEFAULT_VOICE_PROVIDER
    return {
        "aspect_ratio": aspect_ratio,
        "duration": duration,
        "voice_provider": voice_provider,
    }


def _brief_dict(brief: Any) -> dict[str, Any]:
    if hasattr(brief, "to_dict"):
        try:
            data = brief.to_dict()
            if isinstance(data, dict):
                return data
        except Exception:  # pragma: no cover
            pass
    return dict(brief) if isinstance(brief, dict) else {}


def _profile_dict(ip_profile: Any) -> dict[str, Any]:
    if hasattr(ip_profile, "to_dict"):
        try:
            data = ip_profile.to_dict()
            if isinstance(data, dict):
                return data
        except Exception:  # pragma: no cover
            pass
    return dict(ip_profile) if isinstance(ip_profile, dict) else {}


def _tech_stack(brief: dict[str, Any]) -> list[str]:
    raw = brief.get("tech_stack") or brief.get("techStack") or []
    if isinstance(raw, str):
        raw = [item for item in re.split(r"[,\n;]+", raw)]
    items: list[str] = []
    for entry in raw:
        if isinstance(entry, dict):
            entry = entry.get("name", "")
        name = _text(entry)
        if name and name not in items:
            items.append(name)
    return items[:8]


def _snippets(brief: dict[str, Any]) -> list[dict[str, Any]]:
    raw = brief.get("code_snippets") or brief.get("codeSnippets") or []
    return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


# --------------------------------------------------------------------------- #
# 帧预算
# --------------------------------------------------------------------------- #
def _allocate_frames(total_frames: int) -> dict[str, int]:
    """按比例分配 5 幕帧数，保证合计严格等于 ``total_frames``。

    分配规则与验收契约一致：hook 固定 3 秒；``code_demo`` / ``architecture`` /
    ``ui_showcase`` 按 25% / 20% / 25% 的比例从**剩余帧**里取整，``ip_outro``
    拿余量（含全部取整误差）。因此五幕之和恒等于 ``total_frames``，比例也不会
    被「每幕保底 N 帧」挤偏（旧实现里 duration=60 时 code_demo 只有 23.8%、
    ip_outro 却涨到 28.4%，与 25%/余量的契约不符）。
    """
    total = max(int(total_frames), 1)
    # hook 固定 3 秒；总帧数本身不足 3 秒时按剩余比例退让，绝不凭空拉长时间轴。
    hook = HOOK_FRAMES if total > HOOK_FRAMES else 0
    remaining = max(total - hook, 0)

    code_demo = int(remaining * RATIO_BUDGET["code_demo"])
    architecture = int(remaining * RATIO_BUDGET["architecture"])
    ui_showcase = int(remaining * RATIO_BUDGET["ui_showcase"])

    # 极小总帧数时按比例取整会退化成 0（无法成幕），这里保底 1 帧，再从余量扣回。
    if remaining >= 4:
        if code_demo == 0:
            code_demo = 1
        if architecture == 0:
            architecture = 1
        if ui_showcase == 0:
            ui_showcase = 1

    ip_outro = remaining - code_demo - architecture - ui_showcase
    if ip_outro < 0:  # pragma: no cover - 保底分支的兜底，正常取整不会走到
        for step, current in (("ui_showcase", ui_showcase), ("architecture", architecture),
                              ("code_demo", code_demo)):
            if ip_outro >= 0:
                break
            take = min(current, -ip_outro)
            if step == "ui_showcase":
                ui_showcase -= take
            elif step == "architecture":
                architecture -= take
            else:
                code_demo -= take
            ip_outro += take
        ip_outro = 0

    return {
        "hook": hook,
        "code_demo": code_demo,
        "architecture": architecture,
        "ui_showcase": ui_showcase,
        "ip_outro": ip_outro,
    }


# --------------------------------------------------------------------------- #
# 字数预算校验
# --------------------------------------------------------------------------- #
def _narration_limit(duration_in_frames: int) -> int:
    seconds = max(int(duration_in_frames), 1) / FPS
    return max(NARRATION_CHARS_PER_3S, int(seconds / 3.0 * NARRATION_CHARS_PER_3S))


def _check_budget(scene: dict[str, Any]) -> list[dict[str, Any]]:
    """校验单幕文案是否超出字数预算，返回超预算条目列表（供前端标黄）。"""
    if not isinstance(scene, dict):
        return []
    scene_id = _text(scene.get("id")) or "?"
    duration = int(scene.get("durationInFrames") or 0)
    over: list[dict[str, Any]] = []

    narration = _text(scene.get("narration"))
    narration_limit = _narration_limit(duration)
    if len(narration) > narration_limit:
        over.append({
            "scene_id": scene_id,
            "field": "narration",
            "limit": narration_limit,
            "actual": len(narration),
        })

    headline = _text(scene.get("headline"))
    if len(headline) > HEADLINE_MAX_CHARS:
        over.append({
            "scene_id": scene_id,
            "field": "headline",
            "limit": HEADLINE_MAX_CHARS,
            "actual": len(headline),
        })
    return over


def _collect_warnings(scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    for scene in scenes:
        warnings.extend(_check_budget(scene))
    return warnings


# --------------------------------------------------------------------------- #
# 规则草案：文案 / payload / 事件
# --------------------------------------------------------------------------- #
def _project_name(brief: dict[str, Any]) -> str:
    return _text(brief.get("name")) or "这个项目"


def _pain_point(brief: dict[str, Any]) -> str:
    tagline = _text(brief.get("tagline"))
    if not tagline:
        return f"做完 {_project_name(brief)} 却没人知道"
    return tagline


def _hook_narration(brief: dict[str, Any]) -> str:
    """hook 幕口播词：以痛点提问开头，并严格压进 3 秒 × 45 字预算内。

    规则草案必须自己先合规，否则用户拿到的第一屏就全是标黄。
    """
    limit = _narration_limit(HOOK_FRAMES)
    name = _project_name(brief)
    pain = _pain_point(brief)

    question = "做完的项目，为什么没人看见？"
    tail = f"三秒讲清 {name} 的价值。"
    room = limit - len(question) - len(tail)
    if room > 6:
        pain_part = _clip(pain, min(room - 1, 22))
        narration = f"{question}{pain_part}。{tail}"
    else:
        narration = _clip(f"{question}{tail}", limit)
    if "？" not in narration:
        narration = _clip(f"{question}{narration}", limit)
    return _clip(narration, limit)


def _rule_copy(kind: str, brief: dict[str, Any], ip: dict[str, Any]) -> tuple[str, str]:
    """模板填空生成单幕 (headline, narration)。hook 幕以痛点提问开头。"""
    name = _project_name(brief)
    stack = _tech_stack(brief)
    stack_text = " + ".join(stack[:2]) if stack else "现代技术栈"
    snippet_count = len(_snippets(brief))
    tree = _text(brief.get("directory_tree"))
    node_count = sum(1 for line in tree.splitlines() if "├──" in line or "└──" in line)
    display_name = _text(ip.get("display_name")) or "我"
    handle = _text(ip.get("handle"))
    cta = _text(ip.get("cta")) or (f"关注 {handle}，合作请联系我" if handle else "关注我，一起做点东西")

    if kind == "hook":
        headline = _clip(f"{name}，到底解决了什么", HEADLINE_MAX_CHARS)
        narration = _hook_narration(brief)
    elif kind == "code_demo":
        headline = _clip("核心代码一屏看懂", HEADLINE_MAX_CHARS)
        narration = (
            f"上代码。{name} 的核心逻辑只用 {snippet_count or 1} 段代码就能看懂，"
            f"{stack_text} 一手托住，逐行高亮给你看关键实现。"
        )
    elif kind == "architecture":
        headline = _clip("架构数据怎么流", HEADLINE_MAX_CHARS)
        narration = (
            f"再看架构。{node_count or 4} 个核心模块串起来，"
            f"数据从输入进、从结果出，{stack_text} 各司其职。"
        )
    elif kind == "ui_showcase":
        headline = _clip("真实界面长这样", HEADLINE_MAX_CHARS)
        narration = "把镜头推到真实界面上，聚焦最顺手的那一步，看它实际用起来有多轻快。"
    else:  # ip_outro
        headline = _clip(f"关注 {display_name}", HEADLINE_MAX_CHARS)
        narration = f"{cta}。我是 {display_name}{('，' + handle) if handle else ''}，下个项目见。"
    return headline, narration


def _code_payload(brief: dict[str, Any]) -> dict[str, Any]:
    snippets = _snippets(brief)
    if snippets:
        first = snippets[0]
        index = 0
        language = _text(first.get("language")) or "text"
    else:
        index = None
        language = (_tech_stack(brief) or ["text"])[0].lower()
    return {
        "code_snippet": {
            "index": index,
            "language": language,
            "filepath": _text((snippets[0].get("filepath") if snippets else "")),
        },
        "snippetCount": len(snippets),
    }


def _architecture_payload(brief: dict[str, Any]) -> dict[str, Any]:
    """由 directory_tree 与 tech_stack 生成架构节点与边。"""
    tree = _text(brief.get("directory_tree"))
    labels: list[str] = []
    for line in tree.splitlines():
        stripped = line.strip()
        match = re.search(r"[├└]──\s*([^\s/]+)/?", stripped)
        if not match:
            continue
        label = match.group(1).strip()
        if not label or label.startswith("."):
            continue
        if label not in labels:
            labels.append(label)
    for item in _tech_stack(brief):
        if item not in labels:
            labels.append(item)
    if not labels:
        labels = ["input", "core", "output"]
    labels = labels[:6]

    nodes = [
        {"id": f"n{index}", "label": label}
        for index, label in enumerate(labels, start=1)
    ]
    edges = [
        {"from": nodes[index]["id"], "to": nodes[index + 1]["id"]}
        for index in range(len(nodes) - 1)
    ]
    return {"nodes": nodes, "edges": edges}


def _ui_payload() -> dict[str, Any]:
    # 截图素材由前端在审校阶段绑定；此处先留占位 null，绝不假装已有素材。
    return {"asset": None}


def _ip_payload(ip: dict[str, Any]) -> dict[str, Any]:
    """把档案字段映射成 plan.ipProfile（渲染层 IPBrandConfig 契约）。

    ``voiceId`` 必须带上：``project_runner._voice_id`` 依次读
    ``audio.voiceId`` → ``audio.voice_id`` → ``ipProfile.voiceId``。此前这里漏了它，
    克隆成功的声纹在渲染阶段取不到 voice_id，配音直接抛
    ``INVALID_ARGUMENT: 缺少可用的 voice_id``，等于克隆白做。
    """
    return {
        "displayName": _text(ip.get("display_name")) or "创作者",
        "handle": _text(ip.get("handle")),
        "tagline": _text(ip.get("tagline")),
        "catchphrase": _text(ip.get("catchphrase")),
        "cta": _text(ip.get("cta")),
        "accentColor": _text(ip.get("accent_color")) or "#5E6AD2",
        "avatarFile": ip.get("avatar_file") if isinstance(ip.get("avatar_file"), str) else None,
        "voiceId": _text(ip.get("voice_id")) or None,
        "voiceProvider": _text(ip.get("voice_provider")) or None,
    }


def _scene_payload(kind: str, brief: dict[str, Any], ip: dict[str, Any]) -> dict[str, Any]:
    if kind == "code_demo":
        return _code_payload(brief)
    if kind == "architecture":
        return _architecture_payload(brief)
    if kind == "ui_showcase":
        return _ui_payload()
    if kind == "ip_outro":
        return _ip_payload(ip)
    return {}


def _events(kind: str, duration_frames: int) -> list[dict[str, Any]]:
    """生成相对 scene 起始的音效触发点（音效名复用 sfx_design 的事件类型）。"""
    duration = max(int(duration_frames), 1)
    events: list[dict[str, Any]] = [{"frame": 0, "sfx": "whoosh"}]

    if kind == "code_demo":
        frame = TYPING_EVERY_FRAMES
        while frame <= max(0, duration - 6):
            events.append({"frame": frame, "sfx": _usable("typing")})
            frame += TYPING_EVERY_FRAMES
        # 收尾点击落在幕内最后一帧；duration 极小时由下方裁剪+去重统一收敛到 frame 0，
        # 这里不再自行判断阈值，避免负帧与 duration>8 的语义漂移。
        events.append({"frame": duration - 1, "sfx": _usable("click")})
    elif kind == "architecture":
        for frame, sfx in ((min(16, duration // 3), "pop"), (min(duration - 8, int(duration * 0.6)), "spark")):
            if frame > 0:
                events.append({"frame": frame, "sfx": _usable(sfx)})
    elif kind == "ui_showcase":
        for frame, sfx in ((min(20, duration // 3), "click"), (min(duration - 8, int(duration * 0.55)), "spark")):
            if frame > 0:
                events.append({"frame": frame, "sfx": _usable(sfx)})
    elif kind == "ip_outro":
        for frame, sfx in ((min(18, duration // 3), "rise"), (min(duration - 8, int(duration * 0.6)), "spark")):
            if frame > 0:
                events.append({"frame": frame, "sfx": _usable(sfx)})
    else:  # hook
        for frame, sfx in ((min(15, duration // 3), "pop"), (min(duration - 8, int(duration * 0.55)), "spark")):
            if frame > 0:
                events.append({"frame": frame, "sfx": _usable(sfx)})

    # 去重 + 升序 + 裁剪到幕内，保证事件帧始终合法
    deduped: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for event in events:
        frame = min(max(int(event["frame"]), 0), duration - 1)
        key = (frame, str(event["sfx"]))
        if key in seen:
            continue
        seen.add(key)
        deduped.append({"frame": frame, "sfx": str(event["sfx"])})
    deduped.sort(key=lambda item: (item["frame"], item["sfx"]))
    return deduped


def _build_rule_scenes(
    brief: dict[str, Any],
    ip: dict[str, Any],
    budget: dict[str, int],
) -> list[dict[str, Any]]:
    scenes: list[dict[str, Any]] = []
    cursor = 0
    for index, kind in enumerate(SCENE_ORDER, start=1):
        duration = int(budget[kind])
        headline, narration = _rule_copy(kind, brief, ip)
        scenes.append({
            "id": f"s{index}",
            "kind": kind,
            "startFrame": cursor,
            "durationInFrames": duration,
            "narration": narration,
            "headline": headline,
            "payload": _scene_payload(kind, brief, ip),
            "events": _events(kind, duration),
        })
        cursor += duration
    return scenes


# --------------------------------------------------------------------------- #
# LLM 路径
# --------------------------------------------------------------------------- #
def _read_env_file(project_root: "os.PathLike[str] | str | None" = None) -> dict[str, str]:
    """只读解析项目根目录 .env，返回键值对（绝不写回 os.environ）。

    与 ``generate.load_env`` 的关键差异：本模块不污染进程环境变量，避免
    「读过一次 .env 之后所有调用都以为已配置 Key」，也便于测试用最小环境做
    确定性断言。终端环境变量天然优先（调用方先查 os.environ 再查 .env）。
    """
    values: dict[str, str] = {}
    try:
        if project_root is None:
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        else:
            root = os.fspath(project_root)
        env_path = os.path.join(root, ".env")
        if not os.path.isfile(env_path):
            return values
        with open(env_path, "r", encoding="utf-8") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("export "):
                    line = line[7:].lstrip()
                key, separator, value = line.partition("=")
                key = key.strip()
                if not separator or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                    continue
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                    value = value[1:-1]
                if value:
                    values[key] = value
    except OSError:  # pragma: no cover - .env 不可读时按未配置处理
        return values
    return values


def _resolve_credential(name: str, env_file: dict[str, str]) -> str:
    """优先取终端环境变量，其次取 .env（只读，不写回 os.environ）。"""
    return (os.environ.get(name) or env_file.get(name) or "").strip()


LLM_SYSTEM_PROMPT = """你是资深科技短视频导演，负责把开源项目的代码仓库洞察编排成 5 幕发布短片的分镜脚本。

5 幕结构固定（顺序不可变）：
1. hook       —— 3 秒痛点钩子，口播词必须以痛点提问开头，直击"做完项目没人看见"的焦虑；
2. code_demo  —— 动态代码/终端打字演示，讲清核心实现；
3. architecture —— 架构数据流，讲清模块如何串起来；
4. ui_showcase —— 真实界面聚焦放大，讲清实际体验；
5. ip_outro   —— 个人 IP 名片与关注引导。

硬性约束：
- narration 每 3 秒 ≤45 字（按本幕 durationInFrames/30 秒估算）；
- headline ≤14 字；
- 口播词要口语、有节奏、不写书面语；
- 只返回严格 JSON 对象，不要 Markdown 代码块，不要任何解释。

返回结构：
{
  "scenes": [
    {"id": "s1", "kind": "hook", "headline": "≤14字大字标题", "narration": "口播词"},
    {"id": "s2", "kind": "code_demo", "headline": "...", "narration": "..."},
    {"id": "s3", "kind": "architecture", "headline": "...", "narration": "..."},
    {"id": "s4", "kind": "ui_showcase", "headline": "...", "narration": "..."},
    {"id": "s5", "kind": "ip_outro", "headline": "...", "narration": "..."}
  ]
}
scenes 必须恰好 5 个，kind 顺序必须是 hook, code_demo, architecture, ui_showcase, ip_outro。"""


def _llm_request_payload(
    brief: dict[str, Any],
    ip: dict[str, Any],
    options: dict[str, Any],
    rule_scenes: list[dict[str, Any]],
) -> str:
    return json.dumps(
        {
            "aspectRatio": options["aspect_ratio"],
            "durationSeconds": options["duration"],
            "project": {
                "name": _project_name(brief),
                "tagline": _text(brief.get("tagline")),
                "techStack": _tech_stack(brief),
                "directoryTree": _text(brief.get("directory_tree"))[:600],
                "readmeExcerpt": _text(brief.get("readme_excerpt"))[:600],
                "codeSnippets": [
                    {
                        "filepath": _text(item.get("filepath")),
                        "language": _text(item.get("language")),
                    }
                    for item in _snippets(brief)[:3]
                ],
            },
            "ipProfile": _ip_payload(ip),
            "sceneBudgets": [
                {
                    "id": scene["id"],
                    "kind": scene["kind"],
                    "durationInFrames": scene["durationInFrames"],
                    "seconds": round(scene["durationInFrames"] / FPS, 1),
                }
                for scene in rule_scenes
            ],
            "ruleDraft": [
                {"id": scene["id"], "kind": scene["kind"], "headline": scene["headline"],
                 "narration": scene["narration"]}
                for scene in rule_scenes
            ],
        },
        ensure_ascii=False,
    )


def _call_deepseek(messages: list[dict[str, str]], env_file: dict[str, str] | None = None) -> str:
    """调用 DeepSeek，返回原始文本内容；任何异常由调用方决定回退。"""
    credentials = env_file if env_file is not None else _read_env_file()
    api_key = _resolve_credential("DEEPSEEK_API_KEY", credentials)
    if not api_key:
        raise RuntimeError("MISSING_API_KEY: 未设置 DEEPSEEK_API_KEY")
    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=_resolve_credential("DEEPSEEK_BASE_URL", credentials) or "https://api.deepseek.com",
        timeout=60,
        max_retries=1,
    )
    resp = client.chat.completions.create(
        model=_resolve_credential("DEEPSEEK_MODEL", credentials) or "deepseek-chat",
        messages=messages,
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    return resp.choices[0].message.content or ""


def _extract_llm_scenes(raw_text: str, rule_scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """解析并校验 LLM 返回；结构非法时抛 ValueError 由上层回退规则草案。"""
    raw = json.loads(raw_text)
    if not isinstance(raw, dict):
        raise ValueError("LLM 返回的不是 JSON 对象")
    scenes = raw.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != len(SCENE_ORDER):
        raise ValueError("LLM 返回的 scenes 缺失或不是 5 幕结构")

    merged: list[dict[str, Any]] = []
    for rule_scene, llm_scene in zip(rule_scenes, scenes):
        if not isinstance(llm_scene, dict):
            raise ValueError(f"第 {rule_scene['id']} 幕不是对象")
        kind = _text(llm_scene.get("kind"))
        if kind and kind != rule_scene["kind"]:
            raise ValueError(f"第 {rule_scene['id']} 幕 kind 顺序错误：{kind} != {rule_scene['kind']}")
        narration = _text(llm_scene.get("narration"))
        headline = _text(llm_scene.get("headline"))
        if not narration or not headline:
            raise ValueError(f"第 {rule_scene['id']} 幕缺少 narration 或 headline")
        scene = dict(rule_scene)
        scene["narration"] = narration
        scene["headline"] = headline
        merged.append(scene)
    return merged


# --------------------------------------------------------------------------- #
# 主入口
# --------------------------------------------------------------------------- #
def _assemble_plan(
    brief: dict[str, Any],
    ip: dict[str, Any],
    options: dict[str, Any],
    scenes: list[dict[str, Any]],
    draft_source: str,
    extra_warnings: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    width, height = ASPECT_RATIO_SIZE[options["aspect_ratio"]]
    total_frames = options["duration"] * FPS
    warnings: list[dict[str, Any]] = list(extra_warnings or [])
    warnings.extend(_collect_warnings(scenes))
    return {
        "metadata": {
            "fps": FPS,
            "width": width,
            "height": height,
            "aspectRatio": options["aspect_ratio"],
            "totalFrames": total_frames,
            "durationSeconds": options["duration"],
            "draftSource": draft_source,
            "draft_source": draft_source,
            "warnings": warnings,
        },
        "project": {
            "name": _project_name(brief),
            "tagline": _text(brief.get("tagline")),
            "techStack": _tech_stack(brief),
            "root": _text(brief.get("root")),
        },
        "ipProfile": _ip_payload(ip),
        "audio": {
            "voiceoverFile": None,
            "sfxFile": None,
            "bgmFile": None,
            "voiceProvider": options["voice_provider"],
            # 克隆成功的 voice_id 是配音必需输入：runner 优先读 audio.voiceId，
            # 缺失时会一路读到 ipProfile.voiceId（两处都带上，避免只改一处漏掉）。
            "voiceId": _text(ip.get("voice_id")) or None,
        },
        "scenes": scenes,
    }


def build_launch_plan(brief: dict, ip_profile: dict, options: dict) -> dict:
    """编排 5 幕 ProjectLaunchPlan。

    未配置 ``DEEPSEEK_API_KEY`` 时直接返回规则草案（``draft_source="rule"``），不抛错；
    配置后调用 DeepSeek，返回非法 JSON/缺字段时回退规则草案并写入 warning。
    """
    brief_data = _brief_dict(brief)
    ip_data = _profile_dict(ip_profile)
    opts = _normalize_options(options)

    total_frames = opts["duration"] * FPS
    budget = _allocate_frames(total_frames)
    rule_scenes = _build_rule_scenes(brief_data, ip_data, budget)

    env_file = _read_env_file()
    api_key = _resolve_credential("DEEPSEEK_API_KEY", env_file)
    if not api_key:
        # 未配置 Key：直接给规则草案，不抛错、也不假装 LLM 成功
        return _assemble_plan(brief_data, ip_data, opts, rule_scenes, "rule")

    messages = [
        {"role": "system", "content": LLM_SYSTEM_PROMPT},
        {"role": "user", "content": _llm_request_payload(brief_data, ip_data, opts, rule_scenes)},
    ]
    fallback_warning = {
        "scene_id": "*",
        "field": "llm",
        "limit": 0,
        "actual": 0,
        "code": "LLM_FALLBACK",
    }
    try:
        raw_text = _call_deepseek(messages, env_file)
    except Exception as exc:
        warning = dict(fallback_warning)
        warning["message"] = f"DeepSeek 调用失败，已回退规则草案：{exc}"
        return _assemble_plan(brief_data, ip_data, opts, rule_scenes, "rule", [warning])

    try:
        scenes = _extract_llm_scenes(raw_text, rule_scenes)
    except Exception as exc:
        warning = dict(fallback_warning)
        warning["message"] = f"DeepSeek 返回非法 JSON/缺字段，已回退规则草案：{exc}"
        return _assemble_plan(brief_data, ip_data, opts, rule_scenes, "rule", [warning])

    return _assemble_plan(brief_data, ip_data, opts, scenes, "llm")


# --------------------------------------------------------------------------- #
# 单幕重建
# --------------------------------------------------------------------------- #
def _find_scene(plan: dict[str, Any], scene_id: str) -> tuple[int, dict[str, Any]] | tuple[None, None]:
    scenes = plan.get("scenes") if isinstance(plan, dict) else None
    if not isinstance(scenes, list):
        return None, None
    for index, scene in enumerate(scenes):
        if isinstance(scene, dict) and _text(scene.get("id")) == _text(scene_id):
            return index, scene
    return None, None


def _coerce_snippet_index(raw_index: Any, snippet_count: Any) -> int | None:
    """校验并归一 code_snippet.index；非法类型/越界一律显式抛错，不静默降级。

    None 表示显式清空代码引用（前端不渲染代码块），而非"保持原值"。
    """
    if raw_index is None:
        return None
    bad = f"code_snippet.index 非法：{raw_index!r}（需为非负整数或 null）"
    if isinstance(raw_index, bool):  # bool 是 int 子类，需前置拦截
        raise ValueError(bad)
    if isinstance(raw_index, int):
        index = raw_index
    elif isinstance(raw_index, str):
        # 只接受纯整数字面量："1" 合法；"1.5"/"1.0"/"1x"/"abc" 一律拒绝，
        # 避免 int() 对浮点字符串静默截断造成越界误判。
        literal = raw_index.strip()
        if not re.fullmatch(r"[+-]?[0-9]+", literal):
            raise ValueError(bad)
        index = int(literal)
    else:
        # float / list / dict 等一律拒绝：int(1.5) 会静默截断为 1，绝不可接受。
        raise ValueError(bad)
    if index < 0:
        raise ValueError(f"code_snippet.index 越界：{index}（需为非负整数或 null）")
    if snippet_count is not None:
        try:
            count = int(snippet_count)
        except (TypeError, ValueError):
            count = -1
        if count >= 0 and index >= count:
            raise ValueError(f"code_snippet.index 越界：{index}，本幕仅有 {count} 段代码")
    return index


def regenerate_scene(plan: dict, scene_id: str, patch: dict) -> dict:
    """单幕重建：保持帧预算与 events 不变，应用 patch 后重新校验字数预算。

    返回新的 plan 字典（不原地修改入参），便于前端做不可变状态更新。
    """
    if not isinstance(plan, dict):
        raise ValueError("plan 必须是 ProjectLaunchPlan 字典")

    index, scene = _find_scene(plan, scene_id)
    if index is None or scene is None:
        raise ValueError(f"未找到分镜幕：{scene_id!r}")

    patched = json.loads(json.dumps(plan))  # 深拷贝，避免污染调用方状态
    target = patched["scenes"][index]
    changes = patch if isinstance(patch, dict) else {}

    if "narration" in changes:
        target["narration"] = _text(changes.get("narration"))
    if "headline" in changes:
        target["headline"] = _text(changes.get("headline"))

    if "code_snippet" in changes:
        snippet = changes.get("code_snippet")
        if snippet is not None and not isinstance(snippet, dict):
            raise ValueError(f"code_snippet patch 必须是字典或 None，收到：{type(snippet).__name__}")
        if isinstance(snippet, dict):
            payload = target.get("payload") if isinstance(target.get("payload"), dict) else {}
            current = payload.get("code_snippet") if isinstance(payload.get("code_snippet"), dict) else {}
            merged = dict(current)
            if "index" in snippet:
                # 校验内聚在此：非法类型/越界一律显式抛错，绝不静默保留旧值。
                merged["index"] = _coerce_snippet_index(
                    snippet.get("index"), payload.get("snippetCount")
                )
            if "language" in snippet:
                merged["language"] = _text(snippet.get("language")) or current.get("language", "text")
            if "filepath" in snippet:
                merged["filepath"] = _text(snippet.get("filepath"))
            payload["code_snippet"] = merged
            target["payload"] = payload

    # 帧预算与 events 严格保持不变（单幕重建不得改动时间轴布局）
    target["startFrame"] = scene.get("startFrame", target.get("startFrame"))
    target["durationInFrames"] = scene.get("durationInFrames", target.get("durationInFrames"))
    target["events"] = json.loads(json.dumps(scene.get("events") or []))

    metadata = patched.get("metadata") if isinstance(patched.get("metadata"), dict) else {}
    existing = [
        item for item in (metadata.get("warnings") or [])
        if isinstance(item, dict) and _text(item.get("scene_id")) != _text(scene_id)
    ]
    metadata["warnings"] = existing + _check_budget(target)
    patched["metadata"] = metadata
    return patched


__all__ = [
    "build_launch_plan",
    "regenerate_scene",
    "SCENE_ORDER",
    "FPS",
    "_check_budget",
    "_allocate_frames",
]
