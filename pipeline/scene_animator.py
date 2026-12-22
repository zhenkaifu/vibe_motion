#!/usr/bin/env python3
"""AI 逐镜程序化动画代码生成器（Vibecoding Scene Compiler v2）：
- 单镜独立聚焦创作 + 多线程并发，彻底告别多代码块截断与整批连坐丢弃；
- 按主题世界观自动隔离古典/自然与现代科技道具，不同内容画出截然不同的专属画面；
- 一次 tsc 全量审计 + 按报错行号精准定位单镜并行自修复，追求 100% 镜头通过率！
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Callable

try:
    from .generate import REMOTION_DIR, ROOT, clean_text, load_env
except ImportError:
    from generate import REMOTION_DIR, ROOT, clean_text, load_env

GENERATED_TSX_PATH = REMOTION_DIR / "src" / "director" / "GeneratedScenes.tsx"
DEFAULT_EMPTY_TSX = """import React from 'react';
import type {VisualTheme} from './themes';

export type ShotAnimProps = {
  frame: number;
  duration: number;
  fps: number;
  theme: VisualTheme;
};

export const GENERATED_SCENES: Record<string, React.FC<ShotAnimProps>> = {};
"""

FORBIDDEN_PATTERNS = (
    r"\beval\s*\(",
    r"\bnew\s+Function\b",
    r"\bwindow\b",
    r"\bdocument\b",
    r"\bfetch\s*\(",
    r"\bXMLHttpRequest\b",
    r"\bprocess\b",
    r"\brequire\s*\(",
    r"\bimport\s*\(",
    r"\bchild_process\b",
    r"dangerouslySetInnerHTML",
    r"<script\b",
    r"<iframe\b",
    r"<foreignObject\b",
    r"localStorage",
    r"sessionStorage",
)

ALL_VISUAL_PROPS = [
    "AbyssWhirlpool",
    "BalanceScale",
    "BellAlert",
    "BrainNodes",
    "BridgeArc",
    "ClockFace",
    "ConceptPill",
    "FlowArrow",
    "GearUnit",
    "HeartIcon",
    "Hourglass",
    "LanternGlow",
    "LightBulb",
    "LockShield",
    "MagnifierLens",
    "MountainMist",
    "NeuronSynapse",
    "OpenBook",
    "OrbitAtom",
    "PersonViewer",
    "PhoneFeed",
    "RadarDish",
    "RocketShip",
    "ServerStack",
    "StatTile",
    "SunHalo",
    "TangledThread",
    "ToggleSwitch",
    "TreeRoots",
    "TrendChart",
    "VesselCup",
    "WaterRipple",
]

ProgressCb = Callable[[str], None]


def _safe_comp_name(shot_id: str, index: int) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "_", shot_id)
    return f"ShotAnim_{index:02d}_{clean}"


def _extract_all_code_blocks(raw: str) -> str:
    """提取所有 Markdown 代码块并拼接；即使缺少结尾换行或反引号也能彻底剥离围栏。"""
    text = raw.strip()
    blocks = re.findall(r"```[a-zA-Z]*[ \t]*\r?\n([\s\S]*?)```", text)
    if blocks:
        return "\n\n".join(b.strip() for b in blocks if b.strip())
    # 若存在未闭合的开头 ```tsx，直接去掉围栏行
    cleaned = re.sub(r"^\s*```[a-zA-Z]*\s*$", "", text, flags=re.MULTILINE)
    return cleaned.strip()


def _is_safe_tsx(code: str) -> tuple[bool, str]:
    for pat in FORBIDDEN_PATTERNS:
        if re.search(pat, code):
            return False, f"检测到不安全代码模式：{pat}"
    if re.search(r"^\s*import\s+", code, flags=re.MULTILINE):
        return False, "片段中不应包含 import 语句"
    if re.search(r"^\s*export\s+default\b", code, flags=re.MULTILINE):
        return False, "片段中不应包含 export default"
    return True, ""


def _sanitize_component_code(raw: str) -> str:
    cleaned = _extract_all_code_blocks(raw)
    lines: list[str] = []
    for line in cleaned.splitlines():
        if re.match(r"^\s*```", line):
            continue
        if re.match(r"^\s*import\s+.*from\s+['\"].*['\"];?\s*$", line):
            continue
        if re.match(r"^\s*export\s+type\s+ShotAnimProps\b", line):
            continue
        if re.match(r"^\s*const\s+clamp\s*=", line):
            continue
        if re.match(r"^\s*const\s+easeOut\s*=", line):
            continue
        if re.match(r"^\s*export\s+const\s+GENERATED_SCENES\b", line):
            break
        lines.append(line)
    out = "\n".join(lines).strip()
    out = re.sub(r"^export\s+(const|function)\s+", r"\1 ", out, flags=re.MULTILINE)
    return out


def _build_system_prompt(domain: str, skill_craft: str) -> str:
    if domain == "humanities":
        world_rule = (
            "【题材世界观铁律：本视频是人文/哲学/古典/历史题材！】\n"
            "- **绝对禁止**使用 PhoneFeed、ServerStack、RadarDish、ToggleSwitch、BellAlert、GearUnit 等现代电子科技道具！\n"
            "- 优先使用古典与自然意象道具：`VesselCup`（虚空器皿）、`AbyssWhirlpool`（深渊万物本源）、`WaterRipple`（澄澈水波）、"
            "`MountainMist`（水墨层峦云雾）、`SunHalo`（和光同尘柔和日光）、`TangledThread`（纷乱丝线渐次理顺）、`TreeRoots`（生命树与深根）、"
            "`LanternGlow`（古典灯笼）、`BridgeArc`（石拱桥）、`OpenBook`（书卷）、`PersonViewer`（人物剪影）、`Hourglass`、`BalanceScale`，"
            "并积极结合原创古典 SVG 图形（如刀锋磨钝、舟行江面、古亭、圆月、水墨笔触、竹影、棋盘等）来具象演绎这一句哲学/历史意境！"
        )
    elif domain in {"math", "science"}:
        world_rule = (
            "【题材世界观：本视频是数理/科学题材！】\n"
            "- 优先使用：`OrbitAtom`（原子/行星轨道）、`TrendChart`（曲线图）、`BalanceScale`（天平）、`ClockFace`、`Hourglass`、"
            "`GearUnit`、`LightBulb`、`MagnifierLens`、`RocketShip`、`BrainNodes`、`NeuronSynapse`、`WaterRipple`、`TreeRoots`，"
            "并结合几何坐标系、波形曲线、矢量箭头的原创 SVG 动画！"
        )
    else:
        world_rule = (
            "【题材世界观：按台词真实语境选择匹配道具！】\n"
            "- 科技/互联网/心理类可用：`PhoneFeed`、`BrainNodes`、`NeuronSynapse`、`RadarDish`、`ServerStack`、`HeartIcon`、`BellAlert`、`ToggleSwitch`、`GearUnit`、`LockShield`、`MagnifierLens`、`ClockFace`、`Hourglass`；\n"
            "- 自然/人文/通用比喻可用：`VesselCup`、`AbyssWhirlpool`、`WaterRipple`、`MountainMist`、`SunHalo`、`TangledThread`、`TreeRoots`、`LanternGlow`、`BridgeArc`、`OpenBook`、`PersonViewer`、`BalanceScale`、`TrendChart`、`RocketShip`、`LightBulb`、`OrbitAtom`。"
        )

    skill_note = f"\n【额外视觉技法要求】{skill_craft[:260]}" if skill_craft else ""

    return f"""你是顶级的 Remotion 科普与人文动画导演（水准对标 Kurzgesagt / Vox / B 站 AI 视频大赏）。
你需要为【单个镜头】编写 1 个专属的 React + SVG 逐帧动画组件，用**直观具象、审美高级、紧扣本句台词**的动态画面把这句话演出来！

{world_rule}

【已导入的标准动画道具签名（画布 viewBox="0 0 1200 540"，安全区 x:110..1090, y:70..470）】
全部道具支持 `x, y, scale?, opacity?, theme`：
- 古典/自然：`VesselCup(fill?, phase?)`、`AbyssWhirlpool(phase?)`、`WaterRipple(phase?)`、`MountainMist(phase?)`、`SunHalo(soften?, phase?)`、`TangledThread(untangle?, phase?)`、`TreeRoots(growth?)`、`LanternGlow(phase?)`、`BridgeArc(progress?)`、`OpenBook(pageLift?)`、`PersonViewer(facing?="right"|"left", glow?)`
- 科技/数理：`PhoneFeed(scroll?, swipePhase?, idPrefix?)`、`BrainNodes(phase?)`、`NeuronSynapse(phase?)`、`ClockFace(angle?, shatter?)`、`Hourglass(progress?)`、`RadarDish(angle?)`、`ServerStack(phase?)`、`HeartIcon(filled?)`、`BellAlert(wobble?, muted?)`、`ToggleSwitch(on?, label?)`、`GearUnit(r?, rot?, teeth?, secondary?)`、`LightBulb(glow?)`、`LockShield(locked?)`、`MagnifierLens(rot?)`、`RocketShip(rot?, flame?)`、`BalanceScale(tiltDeg?, leftLabel?, rightLabel?)`、`TrendChart(progress?, label?)`、`OrbitAtom(phase?)`
- 语义强绑定（必用！）：`FlowArrow(x1, y1, x2, y2, progress?, label?, curved?, theme)`、`ConceptPill(x, y, text, highlight?, theme)`、`StatTile(x, y, label, value, theme)`

【画面质量与防错铁律】
1. **一镜一画，高度具象**：围绕这一句台词的核心意象，设计独特的构图（可组合 1–3 个契合世界观的道具 + 原创 SVG 动画路径/粒子），并配 **1–3 个 `<ConceptPill text="2-5字核心词" />`** 与 **`<FlowArrow label="动词" />`**，让观众不听声音也能一眼看懂本镜含义！
2. **构图变化防雷同**：严格避开 `previousShotHint` 中上一镜的道具和布局；大胆变换构图（大特写居中焦点、左右因果推进、上下镜像对照、斜向流动等）。
3. **防重叠与清爽排版**：主视觉中心放在 `y=200..265`，底部 `<ConceptPill>` 统一放在 `y=455`；任意两个大道具中心间距 ≥ 260px，不要把 `<StatTile>` 与 `<ConceptPill>` 叠在同一坐标！
4. **全程 30fps 丝滑无卡顿**：用 `interpolate(frame, [a, b], [0, 1], {{...clamp, easing: easeOut}})` 与连续柔和的 `Math.sin(frame * 0.05)`；禁止画满屏实心背景矩形，`<defs>` ID 必须以 `uniqueSvgPrefix` 开头，所有 `radialGradient` 100% 处 `stopOpacity={0}`。
5. **严格 TypeScript 语法**：
   - 不写任何 `import` 或 `export`；不调用任何 React hooks；所有 helper 变量写在组件函数体内部（防止多镜重名）。
   - 组件精确签名：`const <componentName>: React.FC<ShotAnimProps> = ({{frame, duration, fps, theme}}) => {{ return (<g>...</g>); }};`
   - 代码精炼控制在 50–85 行以内；直接输出纯 TSX 组件代码，严禁使用 ``` Markdown 代码围栏或任何解释文字。{skill_note}"""


STRICT_REWRITE_NOTE = """

【重写模式：上一版本编译失败，请用最稳妥的写法重写】
- 只使用道具库组件 + 原生 <g>/<path>/<circle>/<ellipse>/<rect>/<line>/<text>/<defs>/<radialGradient>/<linearGradient>/<stop>；
- 所有属性值都用显式 number 或 string，不要传 boolean 给数值参数；不要用可选链/泛型/类型断言；
- map 回调参数写成 (v: number, i: number)；组件控制在 60 行内。"""


def _request_single_shot(
    item: dict[str, Any],
    *,
    system_prompt: str,
    video_title: str,
    visual_style: str,
    prev_text: str,
    model: str = "deepseek-chat",
    temperature: float = 0.72,
    previous_errors: list[str] | None = None,
) -> str:
    load_env(ROOT / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("未设置 DEEPSEEK_API_KEY")
    from openai import OpenAI

    user = json.dumps(
        {
            "videoTitle": video_title,
            "visualStyle": visual_style,
            "componentName": item["compName"],
            "shotIndex": item["index"] + 1,
            "sceneTitle": item["sceneTitle"],
            "narrationSentence": item["text"],
            "durationFrames": item["duration"],
            "uniqueSvgPrefix": f"u{item['index']:02d}",
            "previousShotSentence": prev_text,
            "previousCompileErrors": (previous_errors or [])[:6],
            "layoutHint": [
                "大特写居中视觉焦点 + 周围流动粒子",
                "左到右因果演变（主道具 → 箭头 → 结果）",
                "双侧意象对照呼应",
                "斜向生长/升腾动态构图",
                "上下分层（上景意象 + 下景根基/倒影）",
            ][item["index"] % 5],
        },
        ensure_ascii=False,
    )

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=90,
        max_retries=2,
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=4096,
    )
    code = _sanitize_component_code(resp.choices[0].message.content or "")
    ok, reason = _is_safe_tsx(code)
    if not ok:
        raise ValueError(f"安全校验未通过：{reason}")
    if not re.search(rf"\b(?:const|function)\s+{re.escape(item['compName'])}\b", code):
        raise ValueError(f"未找到预期组件名 {item['compName']}")
    if code.count("{") != code.count("}"):
        raise ValueError("组件代码大括号不匹配（可能被截断）")
    return code


def _assemble_tsx_with_ranges(
    ordered_items: list[tuple[str, str, str]],
) -> tuple[str, list[tuple[int, int, str]]]:
    """组装 GeneratedScenes.tsx，并返回每个 shotId 对应的 [startLine, endLine] 供精准错误定位。"""
    imports_block = ",\n  ".join(ALL_VISUAL_PROPS)
    header = f"""/* eslint-disable */
import React from 'react';
import {{Easing, interpolate, spring}} from 'remotion';
import type {{VisualTheme}} from './themes';
import {{
  {imports_block},
}} from './VisualProps';

export type ShotAnimProps = {{
  frame: number;
  duration: number;
  fps: number;
  theme: VisualTheme;
}};

const clamp = {{extrapolateLeft: 'clamp', extrapolateRight: 'clamp'}} as const;
const easeOut = Easing.out(Easing.cubic);
"""
    lines = header.splitlines()
    ranges: list[tuple[int, int, str]] = []
    mappings: list[tuple[str, str]] = []

    for shot_id, comp_name, code in ordered_items:
        lines.append("")
        start_line = len(lines) + 1
        code_lines = code.splitlines()
        lines.extend(code_lines)
        end_line = len(lines)
        ranges.append((start_line, end_line, shot_id))
        mappings.append((shot_id, comp_name))

    entries = ",\n".join(f"  {json.dumps(sid)}: {cname}" for sid, cname in mappings)
    lines.extend([
        "",
        "export const GENERATED_SCENES: Record<string, React.FC<ShotAnimProps>> = {",
        entries,
        "};",
        "",
    ])
    return "\n".join(lines), ranges


def _run_remotion_typecheck() -> tuple[bool, str]:
    res = subprocess.run(
        ["npm", "run", "typecheck", "--prefix", str(REMOTION_DIR)],
        capture_output=True,
        text=True,
        timeout=45,
    )
    if res.returncode == 0:
        return True, ""
    return False, (res.stdout + "\n" + res.stderr).strip()


def _map_tsc_errors_to_shots(
    tsc_output: str,
    ranges: list[tuple[int, int, str]],
) -> dict[str, list[str]]:
    """从 tsc 报错行号精确反查是哪几个单镜组件出了错。"""
    shot_errors: dict[str, list[str]] = {}
    for line in tsc_output.splitlines():
        m = re.search(r"GeneratedScenes\.tsx\((\d+),\d+\):\s*(.+)", line)
        if not m:
            continue
        err_line = int(m.group(1))
        err_msg = m.group(2).strip()
        for start_l, end_l, sid in ranges:
            if start_l <= err_line <= end_l:
                shot_errors.setdefault(sid, []).append(f"相对行 {err_line - start_l + 1}: {err_msg}")
                break
    return shot_errors


def _repair_single_shot(
    comp_name: str,
    broken_code: str,
    errors: list[str],
    model: str = "deepseek-chat",
) -> str | None:
    load_env(ROOT / ".env")
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=60,
        max_retries=1,
    )
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    f"你是 TypeScript/React 修复专家。最小化修复组件 `{comp_name}` 中的所有 TypeScript 报错，"
                    "保留所有动画效果。不要写 import 或 export，不要用 window/document/eval/fetch。"
                    "只输出修复后的该单个组件代码（不要 Markdown 解释）。"
                ),
            },
            {
                "role": "user",
                "content": f"报错信息：\n" + "\n".join(errors[:8]) + f"\n\n原组件代码：\n{broken_code}",
            },
        ],
        temperature=0.1,
        max_tokens=4096,
    )
    fixed = _sanitize_component_code(resp.choices[0].message.content or "")
    ok, _ = _is_safe_tsx(fixed)
    if not ok or not re.search(rf"\b(?:const|function)\s+{re.escape(comp_name)}\b", fixed):
        return None
    return fixed


def reset_generated_scenes() -> None:
    GENERATED_TSX_PATH.write_text(DEFAULT_EMPTY_TSX, encoding="utf-8")


def _isolate_healthy_shots(ordered: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """二分隔离法：如果整体 tsc 失败且报错行号外溢，快速筛出所有 100% 编译通过的镜头，绝不连坐丢弃。"""
    if not ordered:
        return []
    tsx, _ = _assemble_tsx_with_ranges(ordered)
    GENERATED_TSX_PATH.write_text(tsx, encoding="utf-8")
    ok, _ = _run_remotion_typecheck()
    if ok:
        return ordered
    if len(ordered) == 1:
        return []
    mid = len(ordered) // 2
    return _isolate_healthy_shots(ordered[:mid]) + _isolate_healthy_shots(ordered[mid:])


def _converge_healthy(
    items: list[dict[str, Any]],
    code_by_shot: dict[str, str],
) -> tuple[list[tuple[str, str, str]], dict[str, list[str]]]:
    """把当前所有镜头组装成一个 100% 通过 tsc 的文件，返回健康镜头与各坏镜头的报错。"""
    ordered = [(it["shotId"], it["compName"], code_by_shot[it["shotId"]]) for it in items if it["shotId"] in code_by_shot]
    errors: dict[str, list[str]] = {}
    if not ordered:
        reset_generated_scenes()
        return [], errors
    tsx, ranges = _assemble_tsx_with_ranges(ordered)
    GENERATED_TSX_PATH.write_text(tsx, encoding="utf-8")
    ok, err_text = _run_remotion_typecheck()
    if ok:
        return ordered, errors
    errors = _map_tsc_errors_to_shots(err_text, ranges)
    if errors:
        ordered = [row for row in ordered if row[0] not in errors]
    healthy = _isolate_healthy_shots(ordered)
    if healthy:
        tsx, _ = _assemble_tsx_with_ranges(healthy)
        GENERATED_TSX_PATH.write_text(tsx, encoding="utf-8")
    else:
        reset_generated_scenes()
    return healthy, errors


def generate_bespoke_shot_animations(
    plan: dict[str, Any],
    timeline: dict[str, Any],
    *,
    skill: dict[str, Any] | None = None,
    model: str = "deepseek-chat",
    on_progress: ProgressCb | None = None,
) -> dict[str, Any]:
    """为 director_plan 中的每一个镜头独立并发生成专属动画，并做单镜精准自修复，追求 100% 覆盖。"""
    load_env(ROOT / ".env")
    if not os.environ.get("DEEPSEEK_API_KEY"):
        reset_generated_scenes()
        return {"generatedCount": 0, "totalShots": len(plan.get("shots", [])), "usedAi": False}

    shots = plan.get("shots", [])
    if not shots:
        reset_generated_scenes()
        return {"generatedCount": 0, "totalShots": 0, "usedAi": False}

    scene_titles = {s["id"]: s.get("title", "") for s in timeline.get("scenes", [])}
    visual_style = str(plan.get("metadata", {}).get("visualStyle", "black-gold"))
    video_title = str(plan.get("metadata", {}).get("title", "AI 科普"))
    domain = str(plan.get("artDirection", {}).get("domain", "general"))
    skill_craft = str(((skill or {}).get("artTechnique") or {}).get("svgCraftPrompt", ""))
    system_prompt = _build_system_prompt(domain, skill_craft)

    items = [
        {
            "index": idx,
            "shotId": shot["id"],
            "compName": _safe_comp_name(shot["id"], idx),
            "sceneTitle": scene_titles.get(shot["sceneId"], ""),
            "text": clean_text(shot.get("text", ""), 140),
            "duration": int(shot.get("durationInFrames", 120)),
        }
        for idx, shot in enumerate(shots)
    ]

    if on_progress:
        on_progress(f"正在为全部 {len(items)} 个逐句镜头并行现编专属动画（题材：{domain}）…")

    # 第 1 阶段：6 路并发为每个镜头独立生成专属组件
    code_by_shot: dict[str, str] = {}
    comp_by_shot: dict[str, str] = {it["shotId"]: it["compName"] for it in items}
    completed_count = 0

    with ThreadPoolExecutor(max_workers=min(6, len(items))) as pool:
        futures = {
            pool.submit(
                _request_single_shot,
                it,
                system_prompt=system_prompt,
                video_title=video_title,
                visual_style=visual_style,
                prev_text=items[it["index"] - 1]["text"] if it["index"] > 0 else "",
                model=model,
            ): it
            for it in items
        }
        for fut in as_completed(futures):
            it = futures[fut]
            completed_count += 1
            try:
                code_by_shot[it["shotId"]] = fut.result()
            except Exception:
                pass
            if on_progress and (completed_count % 4 == 0 or completed_count == len(items)):
                on_progress(f"逐镜动画创作进度：{completed_count}/{len(items)} 镜")

    # 第 2 阶段：全量 tsc 审计 + 按行号精准并行修复报错单镜（最多 2 轮）
    for attempt in range(2):
        ordered = [(it["shotId"], it["compName"], code_by_shot[it["shotId"]]) for it in items if it["shotId"] in code_by_shot]
        if not ordered:
            break
        tsx, ranges = _assemble_tsx_with_ranges(ordered)
        GENERATED_TSX_PATH.write_text(tsx, encoding="utf-8")
        ok, err_text = _run_remotion_typecheck()
        if ok:
            return {
                "generatedCount": len(ordered),
                "totalShots": len(items),
                "usedAi": True,
            }

        shot_errs = _map_tsc_errors_to_shots(err_text, ranges)
        if not shot_errs:
            # 极罕见全局错误时退回空文件避免阻断渲染
            break
        if on_progress:
            on_progress(f"第 {attempt + 1} 轮精准修复 {len(shot_errs)} 个镜头的 TypeScript 类型问题…")

        with ThreadPoolExecutor(max_workers=min(6, len(shot_errs))) as pool:
            rep_futs = {
                pool.submit(_repair_single_shot, comp_by_shot[sid], code_by_shot[sid], errs, model): sid
                for sid, errs in shot_errs.items()
                if sid in code_by_shot
            }
            for fut in as_completed(rep_futs):
                sid = rep_futs[fut]
                try:
                    fixed = fut.result()
                    if fixed:
                        code_by_shot[sid] = fixed
                    elif attempt == 1:
                        code_by_shot.pop(sid, None)
                except Exception:
                    if attempt == 1:
                        code_by_shot.pop(sid, None)

    # 第 3 阶段：收敛健康镜头；对仍缺失的镜头带报错整镜重写（最多 2 轮），而不是直接丢给兜底画面
    ordered, last_errors = _converge_healthy(items, code_by_shot)
    strict_prompt = system_prompt + STRICT_REWRITE_NOTE
    for regen_round in range(2):
        healthy_ids = {row[0] for row in ordered}
        missing = [it for it in items if it["shotId"] not in healthy_ids]
        if not missing:
            break
        if on_progress:
            on_progress(f"第 {regen_round + 1} 轮整镜重写 {len(missing)} 个未通过的镜头…")
        code_by_shot = {row[0]: row[2] for row in ordered}
        with ThreadPoolExecutor(max_workers=min(6, len(missing))) as pool:
            regen_futs = {
                pool.submit(
                    _request_single_shot,
                    it,
                    system_prompt=strict_prompt,
                    video_title=video_title,
                    visual_style=visual_style,
                    prev_text=items[it["index"] - 1]["text"] if it["index"] > 0 else "",
                    model=model,
                    temperature=0.4,
                    previous_errors=last_errors.get(it["shotId"]),
                ): it
                for it in missing
            }
            for fut in as_completed(regen_futs):
                it = regen_futs[fut]
                try:
                    code_by_shot[it["shotId"]] = fut.result()
                except Exception:
                    pass
        ordered, last_errors = _converge_healthy(items, code_by_shot)

    return {
        "generatedCount": len(ordered),
        "totalShots": len(items),
        "usedAi": True,
    }
