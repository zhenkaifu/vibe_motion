#!/usr/bin/env python3
"""VibeMotion 关键帧静帧审美预览服务模块（T23a1）。

职责：
1. 严格校验预览请求（``frames`` 为 1~6 个非负整数；``theme`` 为合法画风 ID；``plan`` 为对象）；
2. 管理受控预览缓存目录，并以白名单 + 路径归一化双重防护拦截目录穿越；
3. 调用 Remotion ``still`` 子进程渲染 ``DirectedVideo`` 关键帧 PNG（带超时保护），
   返回 ``[{"url", "frame", "archetype", "filename"}, ...]``；
4. 参数非法、路径越界、子进程非零退出、超时或未产出有效文件时抛出明确语义化异常，
   绝不静默伪造成功结果。
"""
from __future__ import annotations

from collections.abc import Mapping
import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any
from urllib.parse import unquote
import uuid

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
for _entry in (str(ROOT), str(PIPELINE_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from visual_themes import VALID_THEME_IDS, canonical_theme_id  # noqa: E402

# 受控缓存目录：放在 remotion/out 下（已被 gitignore），与正式成片区分隔离。
PREVIEW_CACHE_DIR = ROOT / "remotion" / "out" / "vibemotion_preview"
DEFAULT_REMOTION_DIR = ROOT / "remotion"
COMPOSITION_ID = "DirectedVideo"

MIN_FRAMES = 1
MAX_FRAMES = 6
MAX_FRAME_NUMBER = 10_000_000
DEFAULT_TIMEOUT_SECONDS = 120
MAX_THEME_LENGTH = 64

# 文件名严格白名单：仅允许我们自身生成的格式，天然杜绝分隔符与 ``..``。
FILENAME_PATTERN = re.compile(r"^vm-preview-[0-9a-f]{12}-f\d+\.png$")

# 与 ShotStage LEGACY_ROTATION 保持一致，用于未标注 archetype 的旧分镜兜底标注。
LEGACY_ARCHETYPE_ROTATION: tuple[str, ...] = (
    "kinetic_hero",
    "split_compare",
    "metric_spotlight",
    "bento_showcase",
    "timeline_flow",
    "quote_cinema",
    "isometric_diagram",
    "visual_metaphor",
)


class PreviewError(Exception):
    """VibeMotion 静帧预览基础异常。"""


class PreviewValidationError(PreviewError, ValueError):
    """请求参数非法（对应 HTTP 400）。"""


class PreviewNotFoundError(PreviewError, FileNotFoundError):
    """请求的预览文件不存在（对应 HTTP 404）。"""


class PreviewRenderError(PreviewError, RuntimeError):
    """Remotion 子进程渲染失败、超时或产物缺失（对应 HTTP 500）。"""


def _is_plain_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_preview_request(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    """校验并规范化预览请求体。

    支持字段：
    - ``frames``：可选，1~6 个非负整数组成的数组（重复帧自动去重并保持顺序）；
    - ``theme`` / ``visualStyle``：可选，已注册的画风 ID 或兼容别名；
    - ``plan``：可选，导演分镜对象（若带 ``shots`` 必须是列表）。
    """
    if payload is None:
        payload = {}
    if not isinstance(payload, Mapping):
        raise PreviewValidationError("请求体必须是 JSON 对象。")

    raw_frames = payload.get("frames")
    frames: list[int] | None = None
    if raw_frames is not None:
        if isinstance(raw_frames, (str, bytes)) or not isinstance(raw_frames, (list, tuple)):
            raise PreviewValidationError("frames 必须是 1~6 个非负整数组成的数组。")
        if not (MIN_FRAMES <= len(raw_frames) <= MAX_FRAMES):
            raise PreviewValidationError(f"frames 数量必须在 {MIN_FRAMES}~{MAX_FRAMES} 之间，当前为 {len(raw_frames)}。")
        normalized_frames: list[int] = []
        for item in raw_frames:
            if not _is_plain_int(item):
                raise PreviewValidationError(f"frames 元素必须是非负整数，收到非法值：{item!r}。")
            if item < 0 or item > MAX_FRAME_NUMBER:
                raise PreviewValidationError(f"frame 数值超出合法范围（0~{MAX_FRAME_NUMBER}）：{item}。")
            if item not in normalized_frames:
                normalized_frames.append(item)
        frames = normalized_frames

    theme_raw = payload.get("theme", payload.get("visualStyle"))
    theme: str | None = None
    if theme_raw is not None:
        if not isinstance(theme_raw, str) or not theme_raw.strip():
            raise PreviewValidationError("theme 必须是非空字符串。")
        theme_id = theme_raw.strip()
        if len(theme_id) > MAX_THEME_LENGTH or not re.fullmatch(r"[a-zA-Z0-9_-]+", theme_id):
            raise PreviewValidationError(f"theme 标识格式不合法：{theme_id[:40]!r}。")
        if theme_id not in VALID_THEME_IDS:
            raise PreviewValidationError(f"不支持的画风主题：{theme_id}。可选四套高审美画风或 auto。")
        theme = canonical_theme_id(theme_id) or theme_id

    raw_plan = payload.get("plan")
    plan: dict[str, Any] | None = None
    if raw_plan is not None:
        if not isinstance(raw_plan, Mapping):
            raise PreviewValidationError("plan 必须是 JSON 对象（导演分镜结构）。")
        shots = raw_plan.get("shots")
        if shots is not None and not isinstance(shots, list):
            raise PreviewValidationError("plan.shots 必须是数组。")
        plan = copy.deepcopy(dict(raw_plan))

    return {"frames": frames, "theme": theme, "plan": plan}


def _cache_base(cache_dir: Path | None = None) -> Path:
    return Path(cache_dir) if cache_dir is not None else Path(PREVIEW_CACHE_DIR)


def resolve_preview_still_path(filename: str, cache_dir: Path | None = None) -> Path:
    """安全解析预览文件名：双重 URL 解码 + 白名单正则 + 父目录一致性校验。

    拦截绝对路径、``../``、反斜杠、空字节与编码后的穿越字符；非法时抛
    ``PreviewValidationError``（HTTP 400）。本函数只解析路径，不假定文件必然存在。
    """
    if not isinstance(filename, str) or not filename:
        raise PreviewValidationError("文件名不能为空。")
    decoded = unquote(unquote(filename))
    if (
        "\x00" in decoded
        or "/" in decoded
        or "\\" in decoded
        or ".." in decoded
        or decoded.startswith("~")
        or Path(decoded).is_absolute()
    ):
        raise PreviewValidationError("非法文件名：检测到目录穿越或路径分隔符。")
    if not FILENAME_PATTERN.fullmatch(decoded):
        raise PreviewValidationError("非法文件名：仅允许访问本接口生成的预览 PNG 文件。")

    base = _cache_base(cache_dir).resolve()
    resolved = (base / decoded).resolve()
    if resolved.parent != base:
        raise PreviewValidationError("非法文件路径：越出受控预览目录。")
    return resolved


def _default_preview_frames(plan: Mapping[str, Any]) -> list[int]:
    """从导演计划中挑选覆盖不同原型的代表帧（每镜取中后段，避开转场瞬间）。"""
    shots = plan.get("shots") if isinstance(plan, Mapping) else None
    if not isinstance(shots, list) or not shots:
        return [25, 180]
    picked: list[int] = []
    seen_archetypes: set[str] = set()
    for idx, shot in enumerate(shots):
        if not isinstance(shot, Mapping):
            continue
        start = shot.get("startFrame")
        dur = shot.get("durationInFrames")
        if not _is_plain_int(start) or start < 0:
            continue
        dur_val = dur if _is_plain_int(dur) and dur > 0 else 120
        archetype = shot.get("archetype") or LEGACY_ARCHETYPE_ROTATION[idx % len(LEGACY_ARCHETYPE_ROTATION)]
        # 优先每个原型取一镜，超过 6 帧或原型重复时跳过后续重复原型
        if archetype in seen_archetypes and len(picked) < 6:
            continue
        offset = min(max(20, dur_val // 2), max(1, dur_val - 10))
        frame = int(start) + int(offset)
        if frame not in picked:
            picked.append(frame)
            seen_archetypes.add(archetype)
        if len(picked) >= MAX_FRAMES:
            break
    return picked or [25, 180]


def _locate_shot_archetype(plan: Mapping[str, Any], frame: int) -> str:
    shots = plan.get("shots") if isinstance(plan, Mapping) else None
    if not isinstance(shots, list):
        return "kinetic_hero"
    fallback_index = 0
    for idx, shot in enumerate(shots):
        if not isinstance(shot, Mapping):
            continue
        start = shot.get("startFrame")
        dur = shot.get("durationInFrames")
        start_val = start if _is_plain_int(start) else 0
        dur_val = dur if _is_plain_int(dur) and dur > 0 else 0
        if start_val <= frame < start_val + dur_val:
            arche = shot.get("archetype")
            if isinstance(arche, str) and arche:
                return arche
            return LEGACY_ARCHETYPE_ROTATION[idx % len(LEGACY_ARCHETYPE_ROTATION)]
        fallback_index = idx
    return LEGACY_ARCHETYPE_ROTATION[fallback_index % len(LEGACY_ARCHETYPE_ROTATION)]


def _load_json_file(path: Path, label: str) -> dict[str, Any]:
    if not path.is_file():
        raise PreviewRenderError(f"缺少基础{label}文件：{path}。请先生成一次分镜与时间轴后再预览。")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PreviewRenderError(f"读取{label}文件失败（{path.name}）：{exc}") from exc
    if not isinstance(data, dict):
        raise PreviewRenderError(f"{label}文件内容不是有效的 JSON 对象：{path.name}。")
    return data


def _tail(text: str, limit: int = 500) -> str:
    cleaned = (text or "").strip()
    return cleaned[-limit:] if cleaned else "（子进程无输出）"


def render_preview_stills(
    payload: Mapping[str, Any] | None,
    *,
    cache_dir: Path | None = None,
    remotion_dir: Path | None = None,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> list[dict[str, Any]]:
    """渲染一组 VibeMotion 关键帧静帧并返回元信息列表（同步阻塞，Web 层应放到线程执行）。

    每张静帧均经 ``npx remotion still`` 真实渲染并核验 PNG 非空落盘；任何一帧失败即抛出
    ``PreviewRenderError``，绝不返回伪造的 URL 或空成功列表。
    """
    if not _is_plain_int(timeout) and not isinstance(timeout, float):
        raise PreviewValidationError("timeout 必须是正数秒数。")
    if timeout <= 0:
        raise PreviewValidationError("timeout 必须大于 0。")

    req = validate_preview_request(payload)
    remotion_path = Path(remotion_dir) if remotion_dir is not None else DEFAULT_REMOTION_DIR
    npx_bin = shutil.which("npx")
    if not npx_bin:
        raise PreviewRenderError("未找到 npx / Node.js 环境，无法调用 Remotion 渲染关键帧。")
    if not (remotion_path / "src" / "index.ts").is_file():
        raise PreviewRenderError(f"Remotion 工程入口不存在：{remotion_path / 'src' / 'index.ts'}")
    if not (remotion_path / "node_modules").is_dir():
        raise PreviewRenderError("Remotion 依赖尚未安装（缺少 node_modules），请先在 remotion 目录执行 npm install。")

    public_dir = remotion_path / "public"
    base_plan = _load_json_file(public_dir / "director_plan.json", "导演分镜")
    base_timeline = _load_json_file(public_dir / "timeline.json", "时间轴")

    plan: dict[str, Any] = copy.deepcopy(base_plan)
    timeline: dict[str, Any] = copy.deepcopy(base_timeline)

    if req["plan"]:
        custom_plan = req["plan"]
        for key, value in custom_plan.items():
            if key == "metadata" and isinstance(value, Mapping):
                merged_meta = dict(plan.get("metadata") or {})
                merged_meta.update(value)
                plan["metadata"] = merged_meta
            else:
                plan[key] = value

    if req["theme"]:
        meta = dict(plan.get("metadata") or {})
        meta["visualStyle"] = req["theme"]
        plan["metadata"] = meta

    frames = req["frames"] if req["frames"] is not None else _default_preview_frames(plan)

    base_dir = _cache_base(cache_dir).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)

    batch_id = uuid.uuid4().hex[:12]
    props_path = base_dir / f"vm-preview-props-{batch_id}.json"
    props_payload = {"plan": plan, "timeline": timeline}
    props_path.write_text(json.dumps(props_payload, ensure_ascii=False), encoding="utf-8")

    results: list[dict[str, Any]] = []
    try:
        for frame in frames:
            filename = f"vm-preview-{batch_id}-f{frame}.png"
            out_path = base_dir / filename
            command = [
                npx_bin,
                "remotion",
                "still",
                "src/index.ts",
                COMPOSITION_ID,
                str(out_path),
                f"--frame={frame}",
                f"--props={props_path}",
            ]
            try:
                completed = subprocess.run(
                    command,
                    cwd=str(remotion_path),
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                out_path.unlink(missing_ok=True)
                raise PreviewRenderError(
                    f"第 {frame} 帧静帧渲染超时（超过 {int(timeout)} 秒）。请减少预览帧数或稍后重试。"
                ) from exc
            except OSError as exc:
                raise PreviewRenderError(f"启动 Remotion 渲染进程失败：{exc}") from exc

            if completed.returncode != 0:
                out_path.unlink(missing_ok=True)
                detail = _tail(completed.stderr or completed.stdout)
                raise PreviewRenderError(f"第 {frame} 帧 Remotion 渲染失败（退出码 {completed.returncode}）：{detail}")

            if not out_path.is_file() or out_path.stat().st_size <= 0:
                raise PreviewRenderError(f"第 {frame} 帧渲染结束但未产出有效 PNG 文件（{filename}）。")

            results.append(
                {
                    "url": f"/api/vibemotion/preview-stills/{filename}",
                    "frame": int(frame),
                    "archetype": _locate_shot_archetype(plan, int(frame)),
                    "filename": filename,
                }
            )
    finally:
        props_path.unlink(missing_ok=True)

    return results
