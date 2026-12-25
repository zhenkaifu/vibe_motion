#!/usr/bin/env python3
"""VibeMotion 分段原生 TSX 代码生成、独立 TypeScript 编译检查与注册表装配器。

核心职责：
1. ``MissingApiKeyError`` / ``SegmentGenerationError``：显式错误契约，绝不静默降级；
2. ``clean_generated_segments_dir``：任务开始前清空历史生成分段，确保跨视频零模板污染；
3. ``generate_segment_tsx``：仅注入 GlobalArtBible、当前段台词/重拍帧与无源码滑动账本摘要，
   由 DeepSeek 从零编写全屏 1920×1080 原生 Remotion TSX 组件；
4. ``check_segment_typescript``：对单个分段执行 TypeScript 静态类型检查；
5. ``write_segment_registry``：生成强类型 ``remotion/src/director/generated/index.ts``。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Callable
import urllib.error
import urllib.request

try:
    from .segment_security_gate import (
        ALLOWED_IMPORTS,
        GENERATED_SEGMENTS_DIR,
        GateResult,
        validate_segment_sandbox_path,
    )
except ImportError:
    from segment_security_gate import (
        ALLOWED_IMPORTS,
        GENERATED_SEGMENTS_DIR,
        GateResult,
        validate_segment_sandbox_path,
    )

ROOT = Path(__file__).resolve().parents[1]
REMOTION_DIR = ROOT / "remotion"

LlmClient = Callable[[str, str], str]


class MissingApiKeyError(RuntimeError):
    """未配置 DEEPSEEK_API_KEY 时抛出，给出明确中文配置指引，严禁静默降级。"""

    def __init__(self, message: str | None = None) -> None:
        super().__init__(
            message
            or "未配置 DEEPSEEK_API_KEY。请在项目根目录 .env 文件中填写 DEEPSEEK_API_KEY=你的密钥 后重试（系统严禁静默回退到预制模板）。"
        )


class SegmentGenerationError(RuntimeError):
    """分段代码生成或门禁校验失败（超过重试上限）时抛出，包含明确分段号与诊断信息。"""

    def __init__(self, segment_id: str, message: str, diagnostics: list[str] | None = None) -> None:
        self.segment_id = segment_id
        self.diagnostics = list(diagnostics or [])
        super().__init__(f"[{segment_id}] {message}")


def load_dotenv_key(env_name: str = "DEEPSEEK_API_KEY", env_path: Path | None = None) -> str:
    """优先读取环境变量，其次读取项目根目录 .env 文件。"""
    val = os.environ.get(env_name, "").strip()
    if val and not _is_placeholder_key(val):
        return val
    dotenv = env_path or (ROOT / ".env")
    if dotenv.is_file():
        for raw_line in dotenv.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == env_name:
                cleaned = v.strip().strip('"').strip("'")
                if cleaned and not _is_placeholder_key(cleaned):
                    return cleaned
    return ""


def _is_placeholder_key(value: str) -> bool:
    low = value.strip().lower()
    return low in {"", "your_key_here", "your-api-key", "sk-xxx", "sk-placeholder", "changeme", "你的真实密钥"}


def require_deepseek_api_key(api_key: str | None = None) -> str:
    key = (api_key or "").strip() if api_key else load_dotenv_key("DEEPSEEK_API_KEY")
    if not key or _is_placeholder_key(key):
        raise MissingApiKeyError()
    return key


def _resolve_chat_endpoint(base_url: str) -> str:
    clean = (base_url or "https://api.deepseek.com").strip().rstrip("/")
    if clean.endswith("/chat/completions"):
        return clean
    if re.search(r"/(?:v\d+(?:beta)?|openai|compatible-mode/v\d+|paas/v\d+)$", clean, re.IGNORECASE):
        return f"{clean}/chat/completions"
    return f"{clean}/v1/chat/completions"


def call_deepseek_chat(
    system_prompt: str,
    user_prompt: str,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    temperature: float = 0.7,
    max_tokens: int = 6144,
    timeout: int = 120,
) -> str:
    """调用 OpenAI 兼容 Chat Completions API（支持 DeepSeek / ChatGPT / Gemini / Kimi / 通义千问等）。"""
    key = require_deepseek_api_key(api_key)
    url_base = (
        base_url
        or os.environ.get("DEEPSEEK_BASE_URL")
        or load_dotenv_key("DEEPSEEK_BASE_URL")
        or "https://api.deepseek.com"
    ).rstrip("/")
    endpoint = _resolve_chat_endpoint(url_base)
    model_name = model or os.environ.get("DEEPSEEK_MODEL") or load_dotenv_key("DEEPSEEK_MODEL") or "deepseek-chat"

    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:400]
        hint_map = {
            401: "API Key 无效或已过期，请在「配置 API Key」中重新填写正确密钥。",
            402: "账户余额不足，请检查对应 AI 平台账单余额。",
            403: "无权访问该模型或接口，请检查 Key 权限与所选模型名称。",
            404: f"接口路径或模型名「{model_name}」不存在，请确认所选服务商与模型名称匹配。",
            429: "触发请求频率限制或配额耗尽，请稍后重试。",
        }
        hint = hint_map.get(exc.code, "请检查网络连接、服务商地址与模型名称配置。")
        raise RuntimeError(f"模型 API 请求失败（HTTP {exc.code}，模型 {model_name}）：{hint} 原始返回：{detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"模型 API 网络请求异常（目标 {endpoint}）：{exc}。如使用海外服务商（ChatGPT/Gemini），请确认本机网络/代理可达。") from exc

    choices = body.get("choices") or []
    if not choices:
        raise RuntimeError(f"模型 API（{model_name}）返回空的 choices，请检查模型兼容性。")
    return str(choices[0].get("message", {}).get("content", "")).strip()


def segment_id_to_component_name(segment_id: str) -> str:
    """将 segment_01 映射为合法 TypeScript 组件名 Segment01。"""
    parts = [p for p in re.split(r"[^a-zA-Z0-9]+", str(segment_id)) if p]
    if not parts:
        return "Segment01"
    name = "".join(p[:1].upper() + p[1:] for p in parts)
    if not re.match(r"^[A-Z]", name):
        name = "Segment" + name
    return name


def segment_id_to_filename(segment_id: str) -> str:
    """将 segment_01 映射为 Segment_01.tsx（严格限制文件名字符防路径穿越）。"""
    m = re.match(r"^segment_(\d+)$", str(segment_id).strip())
    if m:
        return f"Segment_{m.group(1).zfill(2)}.tsx"
    safe = re.sub(r"[^a-zA-Z0-9_]", "", str(segment_id)) or "segment_01"
    return f"{segment_id_to_component_name(safe)}.tsx"


def clean_generated_segments_dir(generated_dir: Path | None = None) -> Path:
    """每次新任务开始前清空 generated/ 下历史分段 TSX，重置空注册表。"""
    target = (generated_dir or GENERATED_SEGMENTS_DIR).resolve()
    target.mkdir(parents=True, exist_ok=True)
    for item in target.iterdir():
        if item.is_file() and item.suffix in {".tsx", ".ts"}:
            item.unlink()
    write_segment_registry([], generated_dir=target)
    return target


def strip_markdown_code_fence(raw_text: str) -> str:
    text = (raw_text or "").strip()
    # 1. 优先提取完整围栏块（支持 tsx/ts/typescript/typescriptreact/jsx）
    m = re.search(r"```(?:tsx|typescriptreact|typescript|jsx|ts)?\s*\n([\s\S]*?)\n```", text, re.IGNORECASE)
    if m:
        code = m.group(1).strip()
    else:
        # 2. 兼容模型开头带 ```tsx 但末尾缺闭合围栏的情况
        code = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n?", "", text)
        code = re.sub(r"\n?```\s*$", "", code).strip()
    # 3. 剥离围栏外可能残留在第一个 import 之前的中文解释文字
    imp = re.search(r"^\s*import\s+", code, re.MULTILINE)
    if imp and imp.start() > 0:
        prefix = code[: imp.start()].strip()
        if not prefix.startswith(("/*", "//")):
            code = code[imp.start() :].lstrip()
    return code + ("\n" if code and not code.endswith("\n") else "")


_TS_CONTRACT_REFERENCE = """精确 TypeScript 类型与函数签名参考（必须严格遵守，严禁猜参数顺序）：
1. import {AbsoluteFill, interpolate} from 'remotion';
2. import {
     SPRING_SNAPPY, SPRING_CINEMA, SPRING_BOUNCE, EASING,
     easeSpring, snappySpring, cinemaSpring, bounceSpring,
     beatImpulse, staggerDelay, popScale, slideOffset, clamp01, sanitizeSvgId
   } from '../../motion/primitives';
   函数签名：
   - easeSpring(frame: number, fps?: number, config?: MotionSpringConfig, delay?: number, durationInFrames?: number): number
     （注意：第3个参数必须是 SPRING_SNAPPY / SPRING_CINEMA / SPRING_BOUNCE，不能传数字！）
   - snappySpring(frame: number, fps?: number, delay?: number, durationInFrames?: number): number
   - cinemaSpring(frame: number, fps?: number, delay?: number, durationInFrames?: number): number
   - bounceSpring(frame: number, fps?: number, delay?: number, durationInFrames?: number): number
   - beatImpulse(frame: number, beatFrames?: readonly number[] | null, decayFrames?: number, beatPeriodFrames?: number): number
     （注意：第2个参数必须是 beatAccentFrames 数组，不能传 fps 数字！）
   - staggerDelay(index: number, stepFrames?: number, maxDelay?: number): number
   - popScale(progress: number, from?: number, to?: number): number
   - slideOffset(progress: number, distance?: number): number
   - clamp01(value: number): number
   - sanitizeSvgId(rawId: string, prefix?: string): string
3. import type {SegmentRenderProps} from '../types';
   Props 字段：segmentFrame: number, durationInFrames: number, fps: number, width: number, height: number,
   theme: VisualTheme, beatAccentFrames: number[], shots: Array<{id: string; startOffsetFrame: number; durationInFrames: number; text: string}>,
   segment: {id: string; index: number; title: string; assignedVisualConcept: string; assignedComposition: string; assignedMotion: string},
   artBible: {themeId: string; narrativeTone: string; motif?: string}.
4. theme (VisualTheme) 可用字段：
   bg, bgGradient, surface, surfaceActive, border, borderActive, text, muted,
   accent, accentBright, accentSecondary, accentGlow, gridColor, glassSurface,
   fontDisplay, fontBody, fontMono, headlineWeight, headlineTracking, isLight.
"""


def build_segment_prompts(
    segment: dict[str, Any],
    art_bible: dict[str, Any],
    ledger_summary: dict[str, Any],
    *,
    feedback: str = "",
    user_notes: str = "",
    previous_code: str = "",
) -> tuple[str, str]:
    """构造轻量化分段代码生成 Prompt：绝不含历史分段 TSX 源码，仅含总纲、当前段与账本摘要。"""
    comp_name = segment_id_to_component_name(segment["id"])
    allowed_str = ", ".join(sorted(ALLOWED_IMPORTS))
    system_prompt = (
        "你是顶级电影级动态图形（Motion Graphics）与 Remotion 工程师。\n"
        "你必须为一个 1920x1080 的视频叙事段落从零编写完整的、原创的 React/TSX 组件。\n"
        "硬性约束：\n"
        f"1. 仅允许 import 以下模块：{allowed_str}。严禁导入任何其他模块、图标库或预制视觉模板。\n"
        "2. 严禁调用 staticFile()、严禁使用 <img>/<video>/<audio>、严禁外部 URL 或 data:image。\n"
        "3. 组件必须接收 SegmentRenderProps，并保持代码精炼清晰（建议 90~180 行，避免冗长截断）。\n"
        "4. 必须使用物理弹簧与非线性动效（cinemaSpring/snappySpring/bounceSpring/easeSpring/beatImpulse/staggerDelay），严禁仅靠线性 opacity 淡入淡出。\n"
        "5. 画面留白 ≥30%，零文字重叠，禁止在分段组件内渲染底部字幕或黑盒背景。\n"
        "6. 使用 sanitizeSvgId 清洗所有 SVG defs filter/gradient id。\n"
        f"7. 同时导出命名组件 `export const {comp_name}: React.FC<SegmentRenderProps>` 与 `export default {comp_name};`。\n"
        "8. 严禁输出任何 Markdown 说明文字，直接输出完整可编译的纯 TSX 代码。\n\n"
        + _TS_CONTRACT_REFERENCE
    )

    payload = {
        "artBible": art_bible,
        "currentSegment": {
            "id": segment["id"],
            "index": segment.get("index", 0),
            "title": segment.get("title", ""),
            "durationInFrames": segment["durationInFrames"],
            "assignedVisualConcept": segment.get("assignedVisualConcept", ""),
            "assignedComposition": segment.get("assignedComposition", ""),
            "assignedMotion": segment.get("assignedMotion", ""),
            "beatAccentFrames": segment.get("beatAccentFrames", []),
            "shots": segment.get("shots", []),
        },
        "rollingVisualLedger": ledger_summary,
    }
    user_parts = [
        "请根据以下全局艺术总纲、当前分段规划与滑动视觉记忆账本，编写本段原创 Remotion TSX 组件：",
        json.dumps(payload, ensure_ascii=False, indent=2),
    ]
    if user_notes.strip():
        user_parts.append(f"用户对本段的额外修改意见：{user_notes.strip()}")
    if feedback.strip():
        user_parts.append(f"上一轮门禁/编译诊断反馈（必须彻底修复每一条错误）：\n{feedback.strip()}")
    if previous_code.strip():
        numbered = "\n".join(
            f"{idx:03d}: {line}"
            for idx, line in enumerate(previous_code.splitlines()[:260], start=1)
        )
        user_parts.append(f"上一轮本段未通过编译的代码（请对照报错行号精准修复并输出完整新代码）：\n{numbered}")

    return system_prompt, "\n\n".join(user_parts)


def generate_segment_tsx(
    segment: dict[str, Any],
    art_bible: dict[str, Any],
    ledger_summary: dict[str, Any],
    *,
    api_key: str | None = None,
    feedback: str = "",
    user_notes: str = "",
    previous_code: str = "",
    llm_client: LlmClient | None = None,
) -> str:
    """调用模型 API（或注入的测试 llm_client）生成单个分段的原生 TSX 代码。"""
    system_prompt, user_prompt = build_segment_prompts(
        segment,
        art_bible,
        ledger_summary,
        feedback=feedback,
        user_notes=user_notes,
        previous_code=previous_code,
    )
    if llm_client is not None:
        raw = llm_client(system_prompt, user_prompt)
    else:
        raw = call_deepseek_chat(system_prompt, user_prompt, api_key=api_key, temperature=0.65, max_tokens=6144)
    return strip_markdown_code_fence(raw)


def check_segment_typescript(
    segment_path: Path,
    *,
    remotion_dir: Path | None = None,
) -> GateResult:
    """运行 TypeScript 静态类型检查，提取与当前分段相关的精准报错行。"""
    rdir = (remotion_dir or REMOTION_DIR).resolve()
    proc = subprocess.run(
        ["npx", "tsc", "--noEmit"],
        cwd=str(rdir),
        capture_output=True,
        text=True,
        timeout=90,
    )
    if proc.returncode == 0:
        return GateResult(passed=True, gate="typescript", errors=[], feedback="")

    combined = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
    seg_name = segment_path.name
    relevant = [line for line in combined.splitlines() if seg_name in line or "generated/index.ts" in line]
    if not relevant:
        relevant = combined.splitlines()[:12]
    errors = relevant[:15]
    return GateResult(
        passed=False,
        gate="typescript",
        errors=errors,
        feedback="TypeScript 编译检查未通过：\n" + "\n".join(errors),
    )


def write_segment_registry(
    segment_ids: list[str],
    *,
    generated_dir: Path | None = None,
) -> Path:
    """生成强类型分段注册表 remotion/src/director/generated/index.ts。"""
    target_dir = (generated_dir or GENERATED_SEGMENTS_DIR).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    index_path = target_dir / "index.ts"
    ok_path, path_err = validate_segment_sandbox_path(index_path, generated_root=target_dir)
    if not ok_path:
        raise ValueError(path_err)

    import_lines: list[str] = ["import type {SegmentComponent} from '../types';"]
    entries: list[str] = []
    for seg_id in segment_ids:
        comp = segment_id_to_component_name(seg_id)
        fname = segment_id_to_filename(seg_id)
        stem = fname[:-4] if fname.endswith(".tsx") else fname
        import_lines.append(f"import {comp} from './{stem}';")
        entries.append(f"  '{seg_id}': {comp},")

    body = "\n".join(import_lines) + "\n\n"
    body += "/**\n * 动态分段组件注册表（由后端代码生成装配器自动维护）。\n */\n"
    if entries:
        body += "export const GENERATED_SEGMENTS: Record<string, SegmentComponent> = {\n"
        body += "\n".join(entries) + "\n"
        body += "};\n\n"
    else:
        body += "export const GENERATED_SEGMENTS: Record<string, SegmentComponent> = {};\n\n"
    body += (
        "export function getGeneratedSegment(segmentId: string): SegmentComponent | undefined {\n"
        "  return GENERATED_SEGMENTS[segmentId];\n"
        "}\n"
    )
    index_path.write_text(body, encoding="utf-8")
    return index_path
