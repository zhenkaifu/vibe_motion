#!/usr/bin/env python3
"""Anything2Explainer 音乐模版工作室本地 Web 服务（基于 aiohttp）。"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from typing import Any

from aiohttp import web

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "pipeline") not in sys.path:
    sys.path.insert(0, str(ROOT / "pipeline"))

# 优先把 pipeline 作为包整体导入：保证 VoiceCloneError 等类型与
# ``pipeline.*`` 内部抛出的异常是同一个类对象（否则 except 匹配不到，
# 可执行错误码会退化成 PROVIDER_ERROR）。
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
try:  # 作为包导入（pipeline.voice_clone）
    from pipeline.voice_clone import (  # noqa: E402
        AUDIO_TOO_SHORT,
        AUTH_FAILED,
        FALLBACK_REQUIRED,
        LOW_SNR,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        VoiceCloneError,
    )
    from pipeline.voice_clone_extra import (  # noqa: E402
        get_provider as get_voice_provider,
    )
except ImportError:  # pragma: no cover - 兜底：作为顶层模块导入
    from voice_clone import (  # type: ignore  # noqa: E402
        AUDIO_TOO_SHORT,
        AUTH_FAILED,
        FALLBACK_REQUIRED,
        LOW_SNR,
        MISSING_API_KEY,
        PROVIDER_ERROR,
        VoiceCloneError,
    )
    from voice_clone_extra import (  # type: ignore  # noqa: E402
        get_provider as get_voice_provider,
    )

from generate import REMOTION_DIR, load_env  # noqa: E402
import ip_profile as ip_profile_store  # noqa: E402
from ip_profile import (  # noqa: E402
    AssetNotFound,
    ProfileNotFound,
    ProfileValidationError,
)
from music_library import (  # noqa: E402
    ensure_preset_bgms,
    get_bgm,
    list_bgms,
    resolve_bgm_path,
    save_uploaded_bgm,
    separate_existing_bgm,
)
from skill_library import (  # noqa: E402
    delete_skill,
    extract_template_and_skill_from_video,
    get_skill,
    get_skill_markdown_path,
    list_skills,
)
from template_engine import (  # noqa: E402
    create_template_from_music,
    delete_template,
    ensure_starter_templates,
    get_template,
    list_templates,
    swap_template_bgm,
)
from template_runner import run_template_generation  # noqa: E402
from video_extractor import REFERENCES_DIR, VIDEO_EXTS, download_reference_video, has_yt_dlp  # noqa: E402
from visual_themes import list_visual_themes  # noqa: E402
from vocal_separator import has_demucs  # noqa: E402

try:  # VibeMotion 关键帧静帧审美预览服务（T23a1）
    import vibemotion_preview
except ImportError:  # pragma: no cover - 兼容包方式导入
    from web import vibemotion_preview  # type: ignore  # noqa: E402

# 项目启动视频（T11）三件套：仓库分析 / 分镜编排 / 渲染编排。
# 与上面同理走「包优先」导入，保证异常类型与 ``pipeline.*`` 内部抛出的完全一致
# （否则 except 匹配不到，可执行错误码会退化成 INTERNAL）。
try:  # 作为包导入
    from pipeline.project_director import build_launch_plan, regenerate_scene  # noqa: E402
    from pipeline.project_runner import RenderError, run_project_render  # noqa: E402
    from pipeline.repo_analyzer import AnalyzerError, analyze_repo  # noqa: E402
except ImportError:  # pragma: no cover - 兜底：作为顶层模块导入
    from project_director import build_launch_plan, regenerate_scene  # type: ignore  # noqa: E402
    from project_runner import RenderError, run_project_render  # type: ignore  # noqa: E402
    from repo_analyzer import AnalyzerError, analyze_repo  # type: ignore  # noqa: E402

STATIC_DIR = ROOT / "web" / "static"
OUT_DIR = REMOTION_DIR / "out"
JOBS_FILE = ROOT / "templates" / "jobs.json"

#: 项目素材落盘根目录（素材落在 ``PROJECTS_DIR/{会话目录}/assets/`` 下）。
#: 单独提成模块级变量，测试可整体指向临时目录，避免污染仓库 ``templates/``。
PROJECTS_DIR = ROOT / "templates" / "projects"

#: ``bgmPath`` 白名单目录之一（模板 / 曲库素材根）。
TEMPLATES_LIBRARY_DIR = ROOT / "templates" / "library"

#: run_project_render 的 workdir 默认值（``remotion/``）；测试可替换为临时目录。
PROJECT_RENDER_WORKDIR = REMOTION_DIR

_JOBS_LOCK = threading.Lock()
_RENDER_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def _load_jobs() -> None:
    if not JOBS_FILE.exists():
        return
    try:
        data = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and item.get("id"):
                    # 服务重启后未完成的任务标记为中断
                    if item.get("status") in {"queued", "running"}:
                        item["status"] = "failed"
                        item["error"] = "服务重启，任务已中断"
                    _JOBS[item["id"]] = item
    except json.JSONDecodeError:
        pass


def _save_jobs() -> None:
    JOBS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _JOBS_LOCK:
        items = sorted(_JOBS.values(), key=lambda x: -int(x.get("createdAt", 0)))[:40]
        # 持久化时剔除过大的完整 directorPlan，保留精简 timeline 场景预览
        compact = []
        for item in items:
            copy = dict(item)
            if isinstance(copy.get("result"), dict):
                res = dict(copy["result"])
                res.pop("directorPlan", None)
                copy["result"] = res
            compact.append(copy)
    JOBS_FILE.write_text(json.dumps(compact, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _update_job(job_id: str, **updates: Any) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        job.update(updates)
        job["updatedAt"] = int(time.time())


def _append_job_log(job_id: str, stage: str, progress: int, message: str) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        job["stage"] = stage
        job["progress"] = progress
        job["message"] = message
        job["updatedAt"] = int(time.time())
        logs = job.setdefault("logs", [])
        logs.append({"time": time.strftime("%H:%M:%S"), "stage": stage, "message": message})
        if len(logs) > 60:
            del logs[:-60]


def _run_job_sync(job_id: str, template: dict[str, Any], payload: dict[str, Any]) -> None:
    _update_job(job_id, status="queued", message="排队等待渲染资源…")
    with _RENDER_LOCK:
        _update_job(job_id, status="running", startedAt=int(time.time()))
        try:
            skill_id = payload.get("skillId")
            skill = None
            if skill_id == "none":
                skill = None
            elif skill_id:
                skill = get_skill(str(skill_id))
            elif template.get("skillId"):
                skill = get_skill(str(template["skillId"]))

            result = run_template_generation(
                template,
                topic=payload["topic"],
                skill=skill,
                visual_style=payload.get("visualStyle") or None,
                language=payload.get("language") or None,
                voice=payload.get("voice") or None,
                rate=payload.get("rate") or None,
                skip_render=bool(payload.get("skipRender", False)),
                no_audio=bool(payload.get("noAudio", False)),
                concurrency=int(payload.get("concurrency", 4)),
                on_progress=lambda stage, pct, msg: _append_job_log(job_id, stage, pct, msg),
            )
            # 精简返回给前端的 timeline（保留每幕节拍信息与旁白）
            compact_scenes = [
                {
                    "id": s["id"],
                    "type": s["type"],
                    "title": s["title"],
                    "subtitle": s.get("subtitle", ""),
                    "narration": s["narration"],
                    "startFrame": s["startFrame"],
                    "durationInFrames": s["durationInFrames"],
                    "beatAlignment": s.get("beatAlignment", {}),
                    "art": {
                        "composition": s.get("art", {}).get("composition", ""),
                        "camera": s.get("art", {}).get("camera", ""),
                        "medium": s.get("art", {}).get("medium", ""),
                    },
                }
                for s in result["timeline"]["scenes"]
            ]
            summary_result = {
                "usedAi": result["usedAi"],
                "title": result["title"],
                "durationSeconds": result["durationSeconds"],
                "bpm": result["bpm"],
                "sceneCount": result["sceneCount"],
                "shotCount": result["shotCount"],
                "outputFilename": result["outputFilename"],
                "videoUrl": f"/api/outputs/{result['outputFilename']}" if result["outputFilename"] else None,
                "scenes": compact_scenes,
            }
            _update_job(
                job_id,
                status="completed",
                stage="done",
                progress=100,
                message="成片已生成，可直接播放或下载！" if result["outputFilename"] else "节拍分镜与时间轴已生成！",
                result=summary_result,
                finishedAt=int(time.time()),
            )
        except Exception as exc:
            _update_job(
                job_id,
                status="failed",
                stage="error",
                error=str(exc),
                message=f"生成失败：{exc}",
                finishedAt=int(time.time()),
            )
            _append_job_log(job_id, "error", 0, f"错误：{exc}")
        finally:
            _save_jobs()


# ── HTTP Handlers ─────────────────────────────────────────────────────────────

async def handle_index(_request: web.Request) -> web.StreamResponse:
    return web.FileResponse(STATIC_DIR / "index.html")


def _decorate_bgm(bgm: dict[str, Any]) -> dict[str, Any]:
    out = {**bgm, "audioUrl": f"/api/bgm/{bgm['id']}/audio"}
    orig = bgm.get("originalPath")
    if orig and Path(orig).exists():
        out["originalAudioUrl"] = f"/api/bgm/{bgm['id']}/original"
    return out


async def handle_list_themes(_request: web.Request) -> web.Response:
    return web.json_response({"items": list_visual_themes()})


#: 云端声纹克隆 Provider 与对应环境变量（health 只回 bool，绝不回传明文 Key）
VOICE_PROVIDER_ENV_KEYS: dict[str, str] = {
    "fish_audio": "FISH_AUDIO_API_KEY",
    "minimax": "MINIMAX_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
}


def _voice_provider_status() -> dict[str, dict[str, Any]]:
    """返回各云端声纹 Provider 的配置状态（仅 ``configured`` 布尔值）。"""
    return {
        name: {"configured": bool((os.environ.get(env_key) or "").strip())}
        for name, env_key in VOICE_PROVIDER_ENV_KEYS.items()
    }


# ── 声音克隆 Key 配置状态回读（T16a）──────────────────────────────────────────
#: ``GET /api/voice-keys`` 允许回读的 Provider 白名单（provider → 环境变量名）。
#: 这是一份**封闭白名单**：接口只按它逐项判断「是否已配置」，绝不接受客户端传入的
#: 环境变量名（否则会退化成任意环境变量的存在性探测器），也绝不回传任何明文 Key。
#: 与上面的 ``VOICE_PROVIDER_ENV_KEYS``（health 用的嵌套 ``{"configured": bool}`` 口径）
#: 是两份独立契约：health 供首屏探活用，voice-keys 供克隆表单做扁平布尔回读。
VOICE_KEY_PROVIDERS: dict[str, str] = {
    "fish_audio": "FISH_AUDIO_API_KEY",
    "minimax": "MINIMAX_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
}

#: 常见占位符写法：照抄 ``.env.example`` 留下的占位值一律视为「未配置」。
_VOICE_KEY_PLACEHOLDERS: frozenset[str] = frozenset({
    "",
    "changeme",
    "change_me",
    "change-me",
    "none",
    "null",
    "todo",
    "your_api_key",
    "your-api-key",
    "your_api_key_here",
    "placeholder",
    "xxx",
    "xxxxxxxx",
})


def _voice_key_configured(env_key: str) -> bool:
    """判断 ``env_key`` 对应的值是否「已配置」（非空、非空白、非占位符）。

    只做布尔判定：**不返回、不记录** Key 内容，调用方拿不到明文。
    """
    raw = os.environ.get(env_key)
    if raw is None:
        return False
    value = raw.strip()
    if not value:
        return False
    return value.lower() not in _VOICE_KEY_PLACEHOLDERS


def _voice_key_status() -> dict[str, bool]:
    """返回白名单内各 Provider 的 Key 配置状态（扁平 ``{provider: bool}`` 映射）。"""
    return {
        name: _voice_key_configured(env_key)
        for name, env_key in VOICE_KEY_PROVIDERS.items()
    }


async def handle_voice_keys(_request: web.Request) -> web.Response:
    """GET /api/voice-keys：声音克隆 Key 配置状态只读回读（T16a）。

    * 响应体固定为 ``{fish_audio: bool, minimax: bool, elevenlabs: bool}``；
    * 只回布尔值，**绝不回传任何明文 Key**，也不回环境变量名；
    * 只读 ``os.environ``：不打开、不解析、不回显 ``.env`` 内容；
    * 不做网络探活 —— Key 是否真的有效由克隆 / 试听接口在使用时显式报错。
    """
    # 与 /api/health 同一口径：先幂等加载 .env（setdefault，进程环境变量优先），
    # 免得前端在 health 之前调本接口时把 .env 里的 Key 误报成未配置。
    load_env(ROOT / ".env")
    return web.json_response(_voice_key_status())


#: ``PUT /api/voice-keys`` 的写入目标（默认项目根 ``.env``；测试可整体替换）。
VOICE_ENV_PATH: Path = ROOT / ".env"



# ── 声音克隆 Key 写入（T16a-2）────────────────────────────────────────────────
#: ``PUT /api/voice-keys`` 每个 Key 的最小长度（strip 之后）。
VOICE_KEY_MIN_LENGTH = 8
#: Key 值里不允许出现的字符：换行 / 引号 / 空白（否则会破坏 .env 行结构或注入新变量）。
_VOICE_KEY_FORBIDDEN_CHARS = "\r\n\t \"'"

#: 对 ``.env`` 的读写串行化，避免并发 PUT 互相覆盖（同进程内单写者）。
_VOICE_ENV_LOCK = threading.Lock()


def _resolve_voice_env_path(target: Path | str | None = None) -> Path:
    """把 ``.env`` 路径规范化为绝对路径，并做越界/形态校验（防目录穿越）。

    * 解析 ``..`` / 符号链接后必须是**仓库根目录下**的直接普通文件（不允许逃到仓库外，
      也不允许落在 ``web/static`` 等对外可读目录里 —— 那等于把 Key 当静态资源发出去）；
    * 目录已被占位（``.env`` 是个目录）等畸形状态 -> 抛 :class:`OSError`；
    * 返回值永远是一个已规范化的绝对路径，调用方才可以安全地读写。
    """
    root = ROOT.resolve()
    raw = Path(target) if target is not None else (root / ".env")
    if not raw.is_absolute():
        raw = root / raw
    resolved = raw.resolve()

    if resolved.parent != root:
        raise OSError(f".env 路径非法（必须位于项目根目录）：{resolved.name}")
    if resolved.name != ".env":
        raise OSError(".env 路径非法（文件名必须为 .env）")
    if resolved.exists() and not resolved.is_file():
        raise OSError(f".env 路径被非普通文件占用：{resolved.name}")
    return resolved


def _upsert_env_assignment(env_path: Path, env_key: str, value: str) -> None:
    """在 ``.env`` 中把 ``env_key`` 的值替换为 ``value``（不存在则追加一行）。

    逐行处理：**其余行原样保留**（注释、空行、其他变量一字不改，换行符风格沿用原文）。
    """
    line_re = re.compile(
        r"^\s*(?:export\s+)?" + re.escape(env_key) + r"\s*="
    )
    new_line = f"{env_key}={value}"

    original = ""
    if env_path.exists():
        original = env_path.read_text(encoding="utf-8")
    newline = "\r\n" if "\r\n" in original else "\n"
    lines = original.splitlines()
    replaced = False
    for index, line in enumerate(lines):
        if line_re.match(line):
            lines[index] = new_line
            replaced = True
    if not replaced:
        if lines and lines[-1].strip() == "":
            lines.insert(len(lines) - 1, new_line)
        else:
            lines.append(new_line)

    payload = newline.join(lines)
    if payload and not payload.endswith(newline):
        payload += newline

    # 原子落盘：先写同目录临时文件再替换，避免半截 .env
    tmp = env_path.with_name(env_path.name + ".writing")
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, env_path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


async def handle_put_voice_key(request: web.Request) -> web.Response:
    """PUT /api/voice-keys：把某个 Provider 的 Key 写入项目根 ``.env`` 并即时生效。

    * ``provider`` 走 :data:`VOICE_KEY_PROVIDERS` **封闭白名单**校验，非法值 400；
    * ``api_key`` strip 后为空或短于 :data:`VOICE_KEY_MIN_LENGTH` -> 400；
    * 校验通过后逐行写入 ``.env``（保持其余内容不变）并同步 ``os.environ``；
    * 响应只回 ``{provider, configured}`` 之类的布尔/白名单信息，
      **绝不回传明文 Key，也不回传 .env 路径或文件内容**。
    """
    try:
        body = await request.json()
    except Exception:
        return _error("INVALID_JSON", "请求体必须是 JSON", 400)
    if not isinstance(body, dict):
        return _error("INVALID_JSON", "请求体必须是 JSON 对象", 400)

    provider = body.get("provider")
    provider_name = provider.strip() if isinstance(provider, str) else ""
    if provider_name not in VOICE_KEY_PROVIDERS:
        allowed = " / ".join(VOICE_KEY_PROVIDERS)
        return _error(
            "INVALID_PROVIDER",
            f"不支持的 provider：仅允许 {allowed}",
            400,
            fields={"provider": f"必须是 {allowed} 之一"},
        )
    env_key = VOICE_KEY_PROVIDERS[provider_name]

    raw_key = body.get("api_key")
    if not isinstance(raw_key, str):
        return _error(
            "INVALID_API_KEY",
            "api_key 必须是字符串",
            400,
            fields={"api_key": "api_key 必须是字符串"},
        )
    api_key = raw_key.strip()
    if not api_key:
        return _error(
            "INVALID_API_KEY",
            "api_key 不能为空",
            400,
            fields={"api_key": "请填写 API Key"},
        )
    if len(api_key) < VOICE_KEY_MIN_LENGTH:
        return _error(
            "INVALID_API_KEY",
            f"api_key 过短：至少 {VOICE_KEY_MIN_LENGTH} 个字符",
            400,
            fields={"api_key": f"至少 {VOICE_KEY_MIN_LENGTH} 个字符"},
        )
    if any(ch in api_key for ch in _VOICE_KEY_FORBIDDEN_CHARS):
        return _error(
            "INVALID_API_KEY",
            "api_key 不能包含空白、引号或换行字符",
            400,
            fields={"api_key": "不允许空白 / 引号 / 换行"},
        )

    try:
        env_path = _resolve_voice_env_path(VOICE_ENV_PATH)
    except OSError as exc:
        return _error("ENV_PATH_INVALID", f".env 路径不可用：{exc}", 500)

    def _write() -> None:
        with _VOICE_ENV_LOCK:
            _upsert_env_assignment(env_path, env_key, api_key)

    try:
        await asyncio.to_thread(_write)
    except OSError as exc:
        # 只回错误码与原因，绝不带出 .env 内容或 Key
        return _error("ENV_WRITE_FAILED", f"写入 .env 失败：{exc.strerror or exc}", 500)

    # 写盘成功后同步进程环境，让当前进程立即读到新 Key
    os.environ[env_key] = api_key
    return web.json_response({
        "provider": provider_name,
        "configured": _voice_key_configured(env_key),
    })


async def handle_health(_request: web.Request) -> web.Response:
    load_env(ROOT / ".env")
    return web.json_response({
        "ok": True,
        "hasDeepSeekKey": bool(os.environ.get("DEEPSEEK_API_KEY")),
        "hasFfmpeg": bool(shutil.which("ffmpeg")),
        "hasRemotion": (REMOTION_DIR / "node_modules").exists(),
        "hasYtDlp": has_yt_dlp(),
        "hasDemucs": has_demucs(),
        "templateCount": len(list_templates()),
        "bgmCount": len(list_bgms()),
        "skillCount": len(list_skills()),
        "voice_providers": _voice_provider_status(),
    })


# ── IP 档案（个人 IP Profile）────────────────────────────────────────────────

#: 头像上传单文件上限 5MB
AVATAR_MAX_BYTES = 5 * 1024 * 1024
#: 头像扩展名白名单（仅 PNG / JPG / JPEG / WebP）
AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
#: 头像魔数 → 归属扩展名（用于拒绝 exe 改名等伪装文件）
_AVATAR_MAGIC_SIGNATURES: tuple[tuple[bytes, str], ...] = (
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpg"),
)


def _error(code: str, message: str, status: int, fields: dict[str, str] | None = None) -> web.Response:
    """统一的 JSON 错误响应：``{error: code, message: 中文提示}``。"""
    body: dict[str, Any] = {"error": code, "message": message}
    if fields:
        body["fields"] = fields
    return web.json_response(body, status=status)


def _detect_avatar_kind(payload: bytes) -> str:
    """按魔数探测图片类型，返回 ``png`` / ``jpg`` / ``webp``，无法识别返回空串。"""
    for signature, kind in _AVATAR_MAGIC_SIGNATURES:
        if payload.startswith(signature):
            return kind
    # WebP: RIFF....WEBP
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "webp"
    return ""


def _validate_avatar_payload(filename: str, payload: bytes) -> str | None:
    """校验头像扩展名 / 大小 / 魔数；通过返回 None，否则返回中文错误提示。"""
    if not filename:
        return "上传文件缺少文件名"
    extension = Path(filename).suffix.lower()
    if extension not in AVATAR_EXTENSIONS:
        return f"头像仅支持 PNG / JPG / WebP 格式，当前文件类型为 {extension or '（无扩展名）'}"
    if len(payload) == 0:
        return "上传的头像文件内容为空（0 字节）"
    if len(payload) > AVATAR_MAX_BYTES:
        return f"头像文件过大：{len(payload)} 字节，上限 {AVATAR_MAX_BYTES} 字节（5MB）"
    detected = _detect_avatar_kind(payload)
    if not detected:
        return "文件内容不是合法的 PNG / JPG / WebP 图片（疑似扩展名伪装）"
    if detected == "jpg" and extension not in {".jpg", ".jpeg"}:
        return "文件扩展名与图片内容不一致（内容为 JPG）"
    if detected != "jpg" and extension.lstrip(".") != detected:
        return f"文件扩展名与图片内容不一致（内容为 {detected.upper()}）"
    return None


def _profile_payload(body: Any) -> dict[str, Any]:
    """从请求体里取出档案字段字典（非字典一律视为空，交给校验报字段级错误）。"""
    if not isinstance(body, dict):
        return {}
    source = body.get("profile") if isinstance(body.get("profile"), dict) else body
    return dict(source)


async def handle_list_ip_profiles(_request: web.Request) -> web.Response:
    profiles = await asyncio.to_thread(ip_profile_store.list_profiles)
    return web.json_response({"profiles": [profile.to_dict() for profile in profiles]})


async def handle_create_ip_profile(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return _error("INVALID_JSON", "请求体必须是 JSON", 400)
    try:
        profile = await asyncio.to_thread(ip_profile_store.create_profile, _profile_payload(body))
    except ProfileValidationError as exc:
        return _error("VALIDATION_FAILED", str(exc), 422, fields=exc.fields)
    return web.json_response({"profile": profile.to_dict()}, status=201)


async def handle_update_ip_profile(request: web.Request) -> web.Response:
    profile_id = request.match_info["profile_id"]
    try:
        body = await request.json()
    except Exception:
        return _error("INVALID_JSON", "请求体必须是 JSON", 400)
    try:
        profile = await asyncio.to_thread(
            ip_profile_store.update_profile, profile_id, _profile_payload(body)
        )
    except ProfileNotFound:
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)
    except ProfileValidationError as exc:
        fields = dict(exc.fields)
        if "id" in fields:
            return _error("INVALID_PROFILE_ID", fields["id"], 400, fields=fields)
        return _error("VALIDATION_FAILED", str(exc), 422, fields=fields)
    return web.json_response({"profile": profile.to_dict()})


async def handle_delete_ip_profile(request: web.Request) -> web.Response:
    profile_id = request.match_info["profile_id"]
    try:
        await asyncio.to_thread(ip_profile_store.delete_profile, profile_id)
    except ProfileNotFound:
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)
    except ProfileValidationError as exc:
        fields = dict(exc.fields)
        if "id" in fields:
            return _error("INVALID_PROFILE_ID", fields["id"], 400, fields=fields)
        return _error("VALIDATION_FAILED", str(exc), 422, fields=fields)
    return web.Response(status=204)


async def handle_upload_ip_profile_avatar(request: web.Request) -> web.Response:
    profile_id = request.match_info["profile_id"]
    try:
        reader = await request.multipart()
    except Exception:
        return _error("INVALID_ASSET", "请使用 multipart/form-data 上传头像（file 字段）", 422)

    filename = ""
    payload = bytearray()
    while True:
        part = await reader.next()
        if part is None:
            break
        if part.name != "file":
            continue
        filename = part.filename or ""
        while True:
            chunk = await part.read_chunk(size=256 * 1024)
            if not chunk:
                break
            payload.extend(chunk)
            if len(payload) > AVATAR_MAX_BYTES:
                return _error(
                    "INVALID_ASSET",
                    f"头像文件过大：超过上限 {AVATAR_MAX_BYTES} 字节（5MB）",
                    422,
                )

    if not filename:
        return _error("INVALID_ASSET", "请上传头像文件（multipart 的 file 字段）", 422)

    problem = _validate_avatar_payload(filename, bytes(payload))
    if problem:
        return _error("INVALID_ASSET", problem, 422)

    try:
        saved_name = await asyncio.to_thread(
            ip_profile_store.save_asset, profile_id, filename, bytes(payload)
        )
    except ProfileNotFound:
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)
    except ProfileValidationError as exc:
        fields = dict(exc.fields)
        if "id" in fields:
            return _error("INVALID_PROFILE_ID", fields["id"], 400, fields=fields)
        message = "；".join(fields.values()) if fields else str(exc)
        return _error("INVALID_ASSET", message or str(exc), 422, fields=fields)
    except AssetNotFound as exc:
        return _error("INVALID_ASSET", str(exc), 422)

    try:
        updated = await asyncio.to_thread(
            ip_profile_store.update_profile, profile_id, {"avatar_file": saved_name}
        )
    except ProfileNotFound:
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)
    except ProfileValidationError as exc:
        return _error("INVALID_ASSET", str(exc), 422, fields=exc.fields)

    return web.json_response({
        "avatar_file": saved_name,
        "avatarFile": saved_name,
        "profile": updated.to_dict(),
    })


# ── 声音克隆 / 试听合成 ───────────────────────────────────────────────────────

#: 声纹克隆干声单文件上限 20MB
VOICE_SAMPLE_MAX_BYTES = 20 * 1024 * 1024
#: 干声扩展名白名单（WAV / MP3 / M4A）
VOICE_SAMPLE_EXTENSIONS = {".wav", ".mp3", ".m4a"}
#: 试听合成文本上限（字符数）
PREVIEW_TEXT_MAX_CHARS = 500
#: 试听音频输出目录名（相对档案目录）
PREVIEWS_DIRNAME = "previews"
#: 允许用于克隆的云端 Provider（edge_tts / local 不支持克隆，不做静默回退）
VOICE_CLONE_PROVIDERS = ("fish_audio", "minimax", "elevenlabs", "edge_tts")
#: 允许用于试听合成的 Provider
VOICE_PREVIEW_PROVIDERS = ("fish_audio", "minimax", "elevenlabs", "edge_tts")
#: VoiceCloneError 错误码 → (HTTP 状态码, 中文修复指引)
VOICE_ERROR_HINTS: dict[str, tuple[int, str]] = {
    MISSING_API_KEY: (
        502,
        "缺少声音克隆 API Key：请在项目根目录 .env 中补全对应 Provider 的 Key"
        "（FISH_AUDIO_API_KEY / MINIMAX_API_KEY / ELEVENLABS_API_KEY）后重启服务并重试",
    ),
    AUTH_FAILED: (
        502,
        "声音克隆 API Key 校验失败：请确认 .env 中的 Key 未过期、未停用，"
        "且拥有声音克隆权限后重试",
    ),
    AUDIO_TOO_SHORT: (
        502,
        "干声时长不足：请重新录制 ≥15 秒、仅你本人清读的干声再上传",
    ),
    LOW_SNR: (
        502,
        "干声信噪比过低（近似静音或底噪过大）：请在安静环境重录，"
        "关闭风扇等设备噪音后再上传",
    ),
    FALLBACK_REQUIRED: (
        502,
        "该 Provider 不支持声音克隆（如 edge_tts 系统音色）：请改选 "
        "fish_audio / minimax / elevenlabs 之一，或改用试听合成接口",
    ),
    PROVIDER_ERROR: (
        502,
        "声音克隆服务调用失败：请检查网络连通性与干声格式（推荐未压缩 WAV）后重试",
    ),
}


def _voice_error_payload(code: str, message: str) -> dict[str, str]:
    """把 Provider 错误码映射成 ``{error, message}``（含中文修复指引，绝不含 voice_id）。"""
    normalized = code if code in VOICE_ERROR_HINTS else PROVIDER_ERROR
    _, hint = VOICE_ERROR_HINTS[normalized]
    detail = str(message or "").strip()
    # 事件字段始终带中文修复指引，避免前端只展示原始英文报错
    return {"error": normalized, "message": f"{hint}（原始错误：{detail}）" if detail else hint}


def _detect_voice_sample_kind(payload: bytes) -> str:
    """按魔数探测干声类型，返回 ``wav`` / ``mp3`` / ``m4a``，无法识别返回空串。"""
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WAVE":
        return "wav"
    if payload[:4] == b"OggS" or payload[:4] == b"fLaC":
        return ""
    if len(payload) >= 8 and payload[4:8] == b"ftyp":
        return "m4a"
    if payload[:3] == b"ID3":
        return "mp3"
    if len(payload) >= 2 and payload[0] == 0xFF and (payload[1] & 0xE0) == 0xE0:
        return "mp3"
    return ""


def _validate_voice_sample_payload(filename: str, size: int, head: bytes) -> str | None:
    """校验干声扩展名 / 大小 / 魔数；通过返回 None，否则返回中文错误提示。

    ``size`` 为流式读取时统计的总字节数，``head`` 为文件前若干字节
    （只读文件头即可判定魔数，避免把 20MB 载荷整块读进内存）。
    """
    if not filename:
        return "上传文件缺少文件名"
    extension = Path(filename).suffix.lower()
    if extension not in VOICE_SAMPLE_EXTENSIONS:
        return (
            f"声音克隆仅支持 WAV / MP3 / M4A 格式，当前文件类型为 "
            f"{extension or '（无扩展名）'}"
        )
    if size <= 0:
        return "上传的干声文件内容为空（0 字节）"
    if size > VOICE_SAMPLE_MAX_BYTES:
        return f"干声文件过大：{size} 字节，上限 {VOICE_SAMPLE_MAX_BYTES} 字节（20MB）"
    detected = _detect_voice_sample_kind(head)
    if not detected:
        return "文件内容不是合法的 WAV / MP3 / M4A 音频（疑似扩展名伪装）"
    if extension.lstrip(".") != detected:
        return f"文件扩展名与音频内容不一致（内容为 {detected.upper()}）"
    return None


def _resolve_voice_provider(name: Any, allowed: tuple[str, ...], action: str) -> tuple[str, Any]:
    """校验并构造 Provider，返回 ``(provider_name, provider)``。

    未知名 / 未注册 Provider 一律抛 :class:`VoiceCloneError`，不做任何静默回退。
    """
    key = str(name or "").strip().lower()
    if key not in allowed:
        supported = " / ".join(allowed)
        raise VoiceCloneError(
            f"不支持的 Provider：{name!r}，{action}可用取值：{supported}",
            code=PROVIDER_ERROR,
        )
    try:
        return key, get_voice_provider(key)
    except ValueError as exc:
        raise VoiceCloneError(str(exc), code=PROVIDER_ERROR) from exc


def _previews_dir(profile_id: str) -> Path:
    """返回某档案的试听音频目录（校验 id 后拼接路径，不做文件系统副作用）。"""
    ip_profile_store._check_profile_id(profile_id)
    return ip_profile_store.IP_PROFILES_DIR / profile_id / PREVIEWS_DIRNAME


def _run_voice_clone_job(
    job_id: str,
    profile_id: str,
    sample_path: str,
    provider_name: str,
    display_name: str,
) -> None:
    """后台执行声音克隆：成功后把 voice_id 写回 profile，失败写 job.error。"""
    _update_job(job_id, status="running", startedAt=int(time.time()))
    _append_job_log(job_id, "clone", 20, f"开始上传干声到 {provider_name} 克隆声纹…")
    try:
        _, provider = _resolve_voice_provider(
            provider_name, VOICE_CLONE_PROVIDERS, "声音克隆"
        )
        voice_id = str(provider.clone_voice(sample_path, display_name=display_name) or "").strip()
        if not voice_id:
            # 绝不写入伪造 / 空 voice_id
            raise VoiceCloneError(
                f"{provider_name} 未返回可用的 voice_id，请稍后重试或更换 Provider",
                code=PROVIDER_ERROR,
            )
        _append_job_log(job_id, "save", 80, f"克隆成功，正在写入档案（voice_id={voice_id}）…")
        # 同时写回「实际克隆成功的 Provider」：前端提交门禁据它判断档案是否有可用
        # 克隆声纹。此前只写 voice_id，导致前端永远认定「未克隆」并把提交全部拦死。
        # 记录前再过一次 ip_profile 的白名单（含 edge_tts 拒绝），避免把无法克隆的
        # Provider 记成已克隆声纹 —— 那正是「静默回退系统音色」的入口。
        recorded_provider: str | None = (
            provider_name if provider_name in ip_profile_store.VOICE_PROVIDERS else None
        )
        if recorded_provider is None:
            _append_job_log(
                job_id,
                "save",
                82,
                f"Provider {provider_name} 不在可克隆白名单内，已跳过 provider 记录",
            )
        update_payload: dict[str, Any] = {"voice_id": voice_id}
        if recorded_provider is not None:
            update_payload["voice_provider"] = recorded_provider
        ip_profile_store.update_profile(profile_id, update_payload)
        _update_job(
            job_id,
            status="completed",
            stage="done",
            progress=100,
            message="声纹克隆完成，已写入 IP 档案！",
            result={"voice_id": voice_id, "provider": provider_name},
            finishedAt=int(time.time()),
        )
    except VoiceCloneError as exc:
        payload = _voice_error_payload(exc.code, str(exc))
        _update_job(
            job_id,
            status="failed",
            stage="error",
            progress=100,
            error=payload["message"],
            errorCode=payload["error"],
            message=payload["message"],
            finishedAt=int(time.time()),
        )
        _append_job_log(job_id, "error", 0, payload["message"])
    except ProfileNotFound:
        message = f"IP 档案不存在：{profile_id}"
        _update_job(
            job_id,
            status="failed",
            stage="error",
            progress=100,
            error=message,
            errorCode="PROFILE_NOT_FOUND",
            message=message,
            finishedAt=int(time.time()),
        )
        _append_job_log(job_id, "error", 0, message)
    except Exception as exc:  # noqa: BLE001 - 兜底：任何异常都要落成可读失败
        payload = _voice_error_payload(PROVIDER_ERROR, str(exc))
        _update_job(
            job_id,
            status="failed",
            stage="error",
            progress=100,
            error=payload["message"],
            errorCode=payload["error"],
            message=payload["message"],
            finishedAt=int(time.time()),
        )
        _append_job_log(job_id, "error", 0, payload["message"])
    finally:
        # 干声临时目录（含 sample.wav）在任务结束后整体清理
        try:
            shutil.rmtree(Path(sample_path).parent, ignore_errors=True)
        except OSError:  # pragma: no cover - 极端权限场景
            pass
        _save_jobs()


def _run_voice_preview_job(
    job_id: str,
    profile_id: str,
    text: str,
    voice_id: str,
    provider_name: str,
) -> None:
    """后台执行试听合成：音频落盘 previews/ 并把 audio_url 写进 job.result。"""
    _update_job(job_id, status="running", startedAt=int(time.time()))
    _append_job_log(job_id, "synthesize", 20, f"开始用 {provider_name} 合成试听音频…")
    try:
        _, provider = _resolve_voice_provider(
            provider_name, VOICE_PREVIEW_PROVIDERS, "试听合成"
        )
        out_dir = _previews_dir(profile_id)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{uuid.uuid4().hex}.wav"
        provider.synthesize(text, voice_id, str(out_path))
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise VoiceCloneError(
                f"{provider_name} 未返回可用的试听音频（输出文件为空），请稍后重试",
                code=PROVIDER_ERROR,
            )
        audio_url = f"/api/ip-profiles/{profile_id}/previews/{out_path.name}"
        _update_job(
            job_id,
            status="completed",
            stage="done",
            progress=100,
            message="试听音频合成完成！",
            result={"audio_url": audio_url, "provider": provider_name},
            finishedAt=int(time.time()),
        )
    except VoiceCloneError as exc:
        payload = _voice_error_payload(exc.code, str(exc))
        _update_job(
            job_id,
            status="failed",
            stage="error",
            progress=100,
            error=payload["message"],
            errorCode=payload["error"],
            message=payload["message"],
            finishedAt=int(time.time()),
        )
        _append_job_log(job_id, "error", 0, payload["message"])
    except Exception as exc:  # noqa: BLE001
        payload = _voice_error_payload(PROVIDER_ERROR, str(exc))
        _update_job(
            job_id,
            status="failed",
            stage="error",
            progress=100,
            error=payload["message"],
            errorCode=payload["error"],
            message=payload["message"],
            finishedAt=int(time.time()),
        )
        _append_job_log(job_id, "error", 0, payload["message"])
    finally:
        _save_jobs()


def _new_voice_job(job_type: str, profile_id: str, provider_name: str) -> dict[str, Any]:
    """创建一条异步任务并登记到 ``_JOBS``。"""
    now = int(time.time())
    job: dict[str, Any] = {
        "id": f"job-{uuid.uuid4().hex[:10]}",
        "type": job_type,
        "profileId": profile_id,
        "provider": provider_name,
        "status": "queued",
        "stage": "queued",
        "progress": 5,
        "message": "任务已创建，准备启动…",
        "logs": [{
            "time": time.strftime("%H:%M:%S"),
            "stage": "queued",
            "message": f"已创建{('声音克隆' if job_type == 'voice_clone' else '试听合成')}任务（{provider_name}）",
        }],
        "createdAt": now,
        "updatedAt": now,
        "result": None,
        "error": None,
    }
    with _JOBS_LOCK:
        _JOBS[job["id"]] = job
    _save_jobs()
    return job


async def handle_clone_voice(request: web.Request) -> web.Response:
    """``POST /api/ip-profiles/{id}/clone-voice``：上传干声，异步克隆声纹。"""
    profile_id = request.match_info["profile_id"]
    try:
        reader = await request.multipart()
    except Exception:
        return _error(
            "INVALID_AUDIO",
            "请使用 multipart/form-data 上传干声（file 字段 + provider 字段）",
            422,
        )

    filename = ""
    provider_name = ""
    head = bytearray()
    total = 0
    # 流式写临时文件：① 不把 20MB 干声整块留在内存；② 超限立即截断，不读完剩余载荷。
    # 目录在通过校验后才按需创建（先写文件，最后检查扩展名 / 魔数）。
    tmp_dir = Path(tempfile.mkdtemp(prefix="voice-clone-"))
    tmp_path = tmp_dir / "sample.bin"
    truncated = False
    try:
        with tmp_path.open("wb") as handle:
            while True:
                part = await reader.next()
                if part is None:
                    break
                if part.name == "provider":
                    provider_name = (await part.text()).strip()
                    continue
                if part.name != "file":
                    continue
                filename = part.filename or ""
                while True:
                    chunk = await part.read_chunk(size=256 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > VOICE_SAMPLE_MAX_BYTES:
                        truncated = True
                        break
                    if len(head) < 64:
                        head.extend(chunk[: 64 - len(head)])
                    handle.write(chunk)
                if truncated:
                    break
    except Exception:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    if truncated:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error(
            "INVALID_AUDIO",
            f"干声文件过大：超过上限 {VOICE_SAMPLE_MAX_BYTES} 字节（20MB）",
            422,
        )

    if not filename:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error("INVALID_AUDIO", "请上传干声文件（multipart 的 file 字段）", 422)

    problem = _validate_voice_sample_payload(filename, total, bytes(head))
    if problem:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error("INVALID_AUDIO", problem, 422)

    if not provider_name:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error(
            "INVALID_PROVIDER",
            "缺少 provider 字段：可用取值 " + " / ".join(VOICE_CLONE_PROVIDERS),
            422,
        )
    if provider_name.strip().lower() not in VOICE_CLONE_PROVIDERS:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error(
            "INVALID_PROVIDER",
            f"不支持的 Provider：{provider_name!r}，声音克隆可用取值："
            + " / ".join(VOICE_CLONE_PROVIDERS),
            422,
        )
    provider_name = provider_name.strip().lower()

    try:
        profile = await asyncio.to_thread(ip_profile_store.get_profile, profile_id)
    except ProfileValidationError as exc:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        fields = dict(exc.fields)
        if "id" in fields:
            return _error("INVALID_PROFILE_ID", fields["id"], 400, fields=fields)
        return _error("VALIDATION_FAILED", str(exc), 422, fields=fields)
    except ProfileNotFound:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)

    # 临时文件名带上真实扩展名（Provider 若按扩展名分流解码，可正确识别）
    suffix = Path(filename).suffix.lower()
    sample_path = tmp_dir / f"sample{suffix}"
    tmp_path.rename(sample_path)

    job = _new_voice_job("voice_clone", profile_id, provider_name)
    asyncio.get_running_loop().run_in_executor(
        None,
        _run_voice_clone_job,
        job["id"],
        profile_id,
        str(sample_path),
        provider_name,
        profile.display_name,
    )
    return web.json_response({"job_id": job["id"], "job": job}, status=202)


async def handle_preview_voice(request: web.Request) -> web.Response:
    """``POST /api/ip-profiles/{id}/preview-voice``：异步合成试听音频。"""
    profile_id = request.match_info["profile_id"]
    try:
        body = await request.json()
    except Exception:
        return _error("INVALID_JSON", "请求体必须是 JSON", 400)
    if not isinstance(body, dict):
        return _error("INVALID_JSON", "请求体必须是 JSON 对象", 400)

    text = body.get("text")
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        return _error("INVALID_TEXT", "试听文本不能为空，请输入要合成的台词", 422)
    if len(text) > PREVIEW_TEXT_MAX_CHARS:
        return _error(
            "INVALID_TEXT",
            f"试听文本过长：{len(text)} 字，上限 {PREVIEW_TEXT_MAX_CHARS} 字，请精简后重试",
            422,
        )

    provider_name = str(body.get("provider") or "").strip().lower()
    if not provider_name:
        return _error(
            "INVALID_PROVIDER",
            "缺少 provider 字段：可用取值 " + " / ".join(VOICE_PREVIEW_PROVIDERS),
            422,
        )
    if provider_name not in VOICE_PREVIEW_PROVIDERS:
        return _error(
            "INVALID_PROVIDER",
            f"不支持的 Provider：{body.get('provider')!r}，试听合成可用取值："
            + " / ".join(VOICE_PREVIEW_PROVIDERS),
            422,
        )

    raw_voice_id = body.get("voice_id")
    voice_id = raw_voice_id.strip() if isinstance(raw_voice_id, str) else ""

    try:
        profile = await asyncio.to_thread(ip_profile_store.get_profile, profile_id)
    except ProfileValidationError as exc:
        fields = dict(exc.fields)
        if "id" in fields:
            return _error("INVALID_PROFILE_ID", fields["id"], 400, fields=fields)
        return _error("VALIDATION_FAILED", str(exc), 422, fields=fields)
    except ProfileNotFound:
        return _error("PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404)

    # 未显式给 voice_id 时回落到档案里已克隆的声纹（仍为空的克隆型 Provider 会明确报错）
    if not voice_id and provider_name != "edge_tts":
        voice_id = (profile.voice_id or "").strip()

    job = _new_voice_job("voice_preview", profile_id, provider_name)
    asyncio.get_running_loop().run_in_executor(
        None,
        _run_voice_preview_job,
        job["id"],
        profile_id,
        text,
        voice_id,
        provider_name,
    )
    return web.json_response({"job_id": job["id"], "job": job}, status=202)


async def handle_ip_profile_preview_audio(request: web.Request) -> web.StreamResponse:
    """``GET /api/ip-profiles/{id}/previews/{filename}``：回放试听音频。"""
    profile_id = request.match_info["profile_id"]
    filename = request.match_info["filename"]
    if "/" in filename or "\\" in filename or ".." in filename:
        raise web.HTTPBadRequest(text="Invalid filename")
    try:
        base_dir = _previews_dir(profile_id).resolve()
    except ProfileValidationError as exc:
        raise web.HTTPBadRequest(text=str(exc)) from exc
    path = (base_dir / filename).resolve()
    if path.parent != base_dir or not path.is_file():
        raise web.HTTPNotFound(text="Preview audio not found")
    return web.FileResponse(path)


async def handle_list_bgms(_request: web.Request) -> web.Response:
    items = [_decorate_bgm(bgm) for bgm in list_bgms()]
    return web.json_response({"items": items})


async def handle_upload_bgm(request: web.Request) -> web.Response:
    reader = await request.multipart()
    filename = ""
    audio_bytes = bytearray()
    title = ""
    genre = ""
    separate_raw = ""
    engine = "auto"
    while True:
        part = await reader.next()
        if part is None:
            break
        if part.name == "file":
            filename = part.filename or "upload.mp3"
            while True:
                chunk = await part.read_chunk(size=1024 * 512)
                if not chunk:
                    break
                audio_bytes.extend(chunk)
                if len(audio_bytes) > 160 * 1024 * 1024:
                    return web.json_response({"error": "上传文件不能超过 160MB"}, status=400)
        elif part.name == "title":
            title = (await part.text()).strip()
        elif part.name == "genre":
            genre = (await part.text()).strip()
        elif part.name == "separateVocals":
            separate_raw = (await part.text()).strip().lower()
        elif part.name == "engine":
            engine = (await part.text()).strip().lower() or "auto"

    if not filename or not audio_bytes:
        return web.json_response({"error": "请上传音频或视频文件（file 字段）"}, status=400)

    separate_vocals: bool | None = None
    if separate_raw in {"true", "1", "yes"}:
        separate_vocals = True
    elif separate_raw in {"false", "0", "no"}:
        separate_vocals = False

    try:
        entry = await asyncio.to_thread(
            save_uploaded_bgm,
            filename,
            bytes(audio_bytes),
            title,
            genre,
            separate_vocals=separate_vocals,
            engine=engine,
        )
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)

    return web.json_response({"item": _decorate_bgm(entry)}, status=201)


async def handle_separate_bgm(request: web.Request) -> web.Response:
    bgm_id = request.match_info["bgm_id"]
    engine = "auto"
    try:
        body = await request.json()
        if isinstance(body, dict) and body.get("engine"):
            engine = str(body["engine"]).strip().lower()
    except Exception:
        pass
    try:
        entry = await asyncio.to_thread(separate_existing_bgm, bgm_id, engine)
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)
    return web.json_response({"item": _decorate_bgm(entry)}, status=201)


async def handle_bgm_audio(request: web.Request) -> web.StreamResponse:
    bgm_id = request.match_info["bgm_id"]
    bgm = get_bgm(bgm_id)
    if not bgm:
        raise web.HTTPNotFound(text="BGM not found")
    path = resolve_bgm_path(bgm)
    if path is None:
        raise web.HTTPNotFound(text="BGM file missing")
    return web.FileResponse(path)


async def handle_bgm_original_audio(request: web.Request) -> web.StreamResponse:
    bgm_id = request.match_info["bgm_id"]
    bgm = get_bgm(bgm_id)
    if not bgm or not bgm.get("originalPath"):
        raise web.HTTPNotFound(text="Original audio not found")
    path = resolve_bgm_path(bgm, prefer_original=True)
    if path is None:
        raise web.HTTPNotFound(text="Original audio file missing")
    return web.FileResponse(path)


async def handle_list_templates(_request: web.Request) -> web.Response:
    items = []
    for tpl in list_templates():
        bgm = dict(tpl.get("bgm", {}))
        bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
        items.append({**tpl, "bgm": bgm})
    return web.json_response({"items": items})


async def handle_get_template(request: web.Request) -> web.Response:
    tpl = get_template(request.match_info["template_id"])
    if not tpl:
        return web.json_response({"error": "模版不存在"}, status=404)
    bgm = dict(tpl.get("bgm", {}))
    bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
    return web.json_response({"item": {**tpl, "bgm": bgm}})


async def handle_create_template(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "请求体必须是 JSON"}, status=400)

    bgm_id = str(body.get("bgmId", "")).strip()
    topic_direction = str(body.get("topicDirection", "")).strip()
    name = str(body.get("name", "")).strip()
    language = str(body.get("language", "zh-CN")).strip() or "zh-CN"
    scene_count = body.get("sceneCount")
    visual_style = str(body.get("visualStyle", "auto")).strip() or "auto"
    use_ai = bool(body.get("useAi", True))

    if not bgm_id:
        return web.json_response({"error": "请选择一首背景音乐"}, status=400)

    try:
        tpl = await asyncio.to_thread(
            create_template_from_music,
            bgm_id=bgm_id,
            topic_direction=topic_direction,
            name=name,
            language=language,
            scene_count=int(scene_count) if scene_count else None,
            visual_style=visual_style,
            use_ai=use_ai,
        )
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)

    bgm = dict(tpl.get("bgm", {}))
    bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
    return web.json_response({"item": {**tpl, "bgm": bgm}}, status=201)


async def handle_delete_template(request: web.Request) -> web.Response:
    tid = request.match_info["template_id"]
    if not delete_template(tid):
        return web.json_response({"error": "模版不存在"}, status=404)
    return web.json_response({"ok": True})


async def handle_swap_template_bgm(request: web.Request) -> web.Response:
    tid = request.match_info["template_id"]
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "请求体必须是 JSON"}, status=400)
    bgm_id = str(body.get("bgmId", "")).strip()
    if not bgm_id:
        return web.json_response({"error": "请选择目标背景音乐"}, status=400)
    try:
        tpl = await asyncio.to_thread(swap_template_bgm, tid, bgm_id)
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)
    bgm = dict(tpl.get("bgm", {}))
    bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
    return web.json_response({"item": {**tpl, "bgm": bgm}})


async def handle_extract_from_upload(request: web.Request) -> web.Response:
    reader = await request.multipart()
    filename = ""
    tmp_dir = REFERENCES_DIR / f"upload-{uuid.uuid4().hex[:10]}"
    video_path: Path | None = None
    title = ""
    user_notes = ""
    bgm_override_id = ""
    separate_vocals = True
    separation_engine = "auto"
    visual_style = "auto"
    language = "zh-CN"
    scene_count: int | None = None

    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "file":
                filename = part.filename or "reference.mp4"
                ext = Path(filename).suffix.lower() or ".mp4"
                if ext not in VIDEO_EXTS:
                    return web.json_response({"error": f"不支持的视频格式：{ext}（请上传 MP4 / MOV / WebM / MKV）"}, status=400)
                tmp_dir.mkdir(parents=True, exist_ok=True)
                video_path = tmp_dir / f"source{ext}"
                total = 0
                with video_path.open("wb") as f:
                    while True:
                        chunk = await part.read_chunk(size=1024 * 512)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > 160 * 1024 * 1024:
                            return web.json_response({"error": "参考视频不能超过 160MB"}, status=400)
                        f.write(chunk)
            elif part.name == "title":
                title = (await part.text()).strip()
            elif part.name == "userNotes":
                user_notes = (await part.text()).strip()
            elif part.name == "bgmOverrideId":
                bgm_override_id = (await part.text()).strip()
            elif part.name == "separateVocals":
                val = (await part.text()).strip().lower()
                if val in {"false", "0", "no"}:
                    separate_vocals = False
            elif part.name == "separationEngine":
                separation_engine = (await part.text()).strip().lower() or "auto"
            elif part.name == "visualStyle":
                visual_style = (await part.text()).strip() or "auto"
            elif part.name == "language":
                language = (await part.text()).strip() or "zh-CN"
            elif part.name == "sceneCount":
                raw_sc = (await part.text()).strip()
                if raw_sc:
                    scene_count = int(raw_sc)

        if not video_path or not video_path.exists():
            return web.json_response({"error": "请上传参考视频文件"}, status=400)

        out = await asyncio.to_thread(
            extract_template_and_skill_from_video,
            video_path,
            title=title or Path(filename).stem[:40],
            user_notes=user_notes,
            bgm_override_id=bgm_override_id,
            separate_vocals=separate_vocals,
            separation_engine=separation_engine,
            visual_style=visual_style,
            language=language,
            scene_count=scene_count,
            use_ai=True,
        )
        bgm = dict(out["template"].get("bgm", {}))
        bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
        out["template"] = {**out["template"], "bgm": bgm}
        return web.json_response(out, status=201)
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)


async def handle_extract_from_url(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "请求体必须是 JSON"}, status=400)

    url = str(body.get("url", "")).strip()
    if not url:
        return web.json_response({"error": "请输入参考视频链接"}, status=400)

    tmp_dir = REFERENCES_DIR / f"url-{uuid.uuid4().hex[:10]}"
    try:
        video_path, detected_title = await asyncio.to_thread(download_reference_video, url, tmp_dir)
        raw_sc = body.get("sceneCount")
        out = await asyncio.to_thread(
            extract_template_and_skill_from_video,
            video_path,
            title=str(body.get("title", "")).strip() or detected_title,
            user_notes=str(body.get("userNotes", "")).strip(),
            bgm_override_id=str(body.get("bgmOverrideId", "")).strip(),
            separate_vocals=bool(body.get("separateVocals", True)),
            separation_engine=str(body.get("separationEngine", "auto")).strip().lower() or "auto",
            visual_style=str(body.get("visualStyle", "auto")).strip() or "auto",
            language=str(body.get("language", "zh-CN")).strip() or "zh-CN",
            scene_count=int(raw_sc) if raw_sc else None,
            use_ai=True,
        )
        bgm = dict(out["template"].get("bgm", {}))
        bgm["audioUrl"] = f"/api/bgm/{bgm.get('id', '')}/audio"
        out["template"] = {**out["template"], "bgm": bgm}
        return web.json_response(out, status=201)
    except Exception as exc:
        return web.json_response({"error": str(exc)}, status=400)
    finally:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)


async def handle_reference_frame(request: web.Request) -> web.StreamResponse:
    ref_id = request.match_info["ref_id"]
    filename = request.match_info["filename"]
    if any(bad in ref_id or bad in filename for bad in ("/", "\\", "..")):
        raise web.HTTPBadRequest(text="Invalid path")
    path = (REFERENCES_DIR / ref_id / "frames" / filename).resolve()
    if not path.exists() or REFERENCES_DIR.resolve() not in path.parents:
        raise web.HTTPNotFound(text="Frame not found")
    return web.FileResponse(path)


async def handle_list_skills(_request: web.Request) -> web.Response:
    return web.json_response({"items": list_skills()})


async def handle_get_skill(request: web.Request) -> web.Response:
    skill = get_skill(request.match_info["skill_id"])
    if not skill:
        return web.json_response({"error": "Skill 不存在"}, status=404)
    return web.json_response({"item": skill})


async def handle_download_skill(request: web.Request) -> web.StreamResponse:
    sid = request.match_info["skill_id"]
    skill = get_skill(sid)
    md_path = get_skill_markdown_path(sid)
    if not skill or not md_path:
        raise web.HTTPNotFound(text="Skill not found")
    fname = f"{skill.get('slug', sid)}-SKILL.md"
    return web.FileResponse(
        md_path,
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


async def handle_delete_skill(request: web.Request) -> web.Response:
    if not delete_skill(request.match_info["skill_id"]):
        return web.json_response({"error": "Skill 不存在"}, status=404)
    return web.json_response({"ok": True})


async def handle_generate_from_template(request: web.Request) -> web.Response:
    tid = request.match_info["template_id"]
    tpl = get_template(tid)
    if not tpl:
        return web.json_response({"error": "模版不存在"}, status=404)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "请求体必须是 JSON"}, status=400)

    topic = str(body.get("topic", "")).strip()
    if len(topic) < 2:
        return web.json_response({"error": "请输入要生成的视频主题（至少 2 个字）"}, status=400)

    job_id = f"job-{uuid.uuid4().hex[:10]}"
    now = int(time.time())
    job = {
        "id": job_id,
        "templateId": tid,
        "templateName": tpl["name"],
        "bgmTitle": tpl["bgm"]["title"],
        "bpm": tpl["bgm"]["analysis"]["bpm"],
        "topic": topic,
        "skipRender": bool(body.get("skipRender", False)),
        "status": "queued",
        "stage": "queued",
        "progress": 5,
        "message": "任务已创建，准备启动…",
        "logs": [{"time": time.strftime("%H:%M:%S"), "stage": "queued", "message": f"套用模版《{tpl['name']}》，主题：{topic}"}],
        "createdAt": now,
        "updatedAt": now,
        "result": None,
        "error": None,
    }
    with _JOBS_LOCK:
        _JOBS[job_id] = job
    _save_jobs()

    asyncio.get_running_loop().run_in_executor(None, _run_job_sync, job_id, tpl, body)
    return web.json_response({"job": job}, status=202)


async def handle_list_jobs(_request: web.Request) -> web.Response:
    with _JOBS_LOCK:
        items = sorted(_JOBS.values(), key=lambda x: -int(x.get("createdAt", 0)))[:30]
    return web.json_response({"items": items})


async def handle_get_job(request: web.Request) -> web.Response:
    job_id = request.match_info["job_id"]
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
    if not job:
        return web.json_response({"error": "任务不存在"}, status=404)
    return web.json_response({"job": job})


# ── 生成记录只读回读（T14b）───────────────────────────────────────────────────
#: 生成记录列表允许回传的扩展名：只读列出成片，绝不读取任何配置 / 密钥文件
RENDER_LIST_EXTENSIONS = (".mp4",)
#: 单次回读的文件条数上限，避免 out 目录被塞爆时把响应撑大
RENDER_LIST_LIMIT = 200


def _format_render_size(size: int) -> str:
    """字节数 → 可读体积（与前端 ``piFormatBytes`` 同一展示口径）。"""
    if size >= 1024 * 1024:
        return f"{size / 1024 / 1024:.1f} MB"
    return f"{max(1, round(size / 1024))} KB"


def _scan_render_outputs() -> list[dict[str, Any]]:
    """只读扫描 ``remotion/out`` 下的成片产物，返回文件名 + 大小。

    只读目录项元数据（``stat``），不打开文件内容、不读取 ``.env`` 或任何密钥
    文件，因此响应里不可能出现配置明文。

    :raises OSError: 目录存在但不可用（不是目录 / 不可读）时抛出，由 handler
        映射成 500 语义化错误，绝不静默返回空数组假装成功。
    """
    out_dir = Path(OUT_DIR)
    # 目录不存在（还没渲染过任何成片）属于「空列表」而不是错误
    if not out_dir.exists():
        return []
    if not out_dir.is_dir():
        raise NotADirectoryError(f"渲染输出路径不是目录：{out_dir}")
    items: list[dict[str, Any]] = []
    for entry in out_dir.iterdir():
        name = entry.name
        # 隐藏文件 / 敏感配置 / 非成片一律跳过（防御式：out 目录也可能被人工写入）
        if name.startswith("."):
            continue
        if not name.lower().endswith(RENDER_LIST_EXTENSIONS):
            continue
        try:
            if not entry.is_file():
                continue
            stat = entry.stat()
        except OSError:
            # 单个坏条目不足以毁掉整份列表：跳过它，但绝不因此伪造结果
            continue
        items.append(
            {
                "filename": name,
                "size": int(stat.st_size),
                "sizeLabel": _format_render_size(int(stat.st_size)),
                "mtime": int(stat.st_mtime),
                # 回放地址复用既有只读输出通道（同样做路径穿越校验）
                "url": f"/api/outputs/{name}",
            }
        )
    items.sort(key=lambda item: (-int(item["mtime"]), item["filename"]))
    return items[:RENDER_LIST_LIMIT]


async def handle_list_renders(_request: web.Request) -> web.Response:
    """GET /api/renders：只读回读 ``remotion/out`` 下的成片列表（T14b）。

    * 空目录 / 目录不存在 → ``{"items": []}``（200），绝不 500；
    * 目录异常（不是目录 / 不可读）→ 500 ``RENDERS_UNAVAILABLE`` + 可执行提示；
    * 只回文件名 / 大小 / 时间 / 回放 URL，不回传任何密钥或 .env 内容。
    """
    try:
        items = _scan_render_outputs()
    except OSError as exc:
        return _project_error(
            "RENDERS_UNAVAILABLE",
            f"读取成片目录失败：{exc}。请检查 remotion/out 目录权限后重试。",
            500,
        )
    return web.json_response({"items": items})


async def handle_output_video(request: web.Request) -> web.StreamResponse:
    filename = request.match_info["filename"]
    if "/" in filename or "\\" in filename or ".." in filename:
        raise web.HTTPBadRequest(text="Invalid filename")
    path = (OUT_DIR / filename).resolve()
    if path.parent != OUT_DIR.resolve() or not path.exists():
        raise web.HTTPNotFound(text="Video not found")
    return web.FileResponse(path)


# ── 项目启动视频（Repo → 分镜 → 渲染）────────────────────────────────────────
#: 项目素材数量上限（0~5 张截图 / 录屏）
PROJECT_ASSET_MAX_COUNT = 5
#: 单张截图 / 单段录屏上限：20MB
PROJECT_ASSET_MAX_BYTES = 20 * 1024 * 1024
#: 截图类素材扩展名（静态文件，配合魔数校验）
PROJECT_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
#: 录屏类素材扩展名（时长 3~15 秒的屏幕录制）
PROJECT_VIDEO_EXTENSIONS = {".mp4", ".mov"}
#: 允许的全部素材扩展名
PROJECT_ASSET_EXTENSIONS = PROJECT_IMAGE_EXTENSIONS | PROJECT_VIDEO_EXTENSIONS
#: 单幕重生成允许的 patch 字段（与 project_director.regenerate_scene 对齐）
PROJECT_PATCH_FIELDS = ("narration", "headline", "code_snippet")
#: 素材文件名里出现这些词一律拒绝（私钥 / 环境配置不允许走素材通道）
_PROJECT_SENSITIVE_NAME_TOKENS = (
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "private_key", "privatekey",
    ".env", "credential", "secret",
)
#: 渲染四阶段的进度刻度（与 project_runner 的 progress_cb 文案一致）
_PROJECT_STAGE_PROGRESS = {"配音": 10, "音效": 35, "渲染": 60, "封包": 95, "done": 100}
#: 不允许经单幕 patch 篡改的帧布局 / 结构字段（仅用于给出更好懂的错误提示）
_PROJECT_LOCKED_PATCH_FIELDS = (
    "id", "kind", "startFrame", "durationInFrames", "events", "payload", "scene",
    "metadata", "scenes",
)


def _new_project_dir() -> str:
    """为一次上传会话生成素材目录名（``"p-" + uuid``，不直接暴露给前端做路径）。"""
    return f"p-{uuid.uuid4().hex[:12]}"


def _project_asset_path(asset_id: Any) -> Path | None:
    """按 ``asset_id`` 还原素材绝对路径（严格边界校验，非法一律返回 None）。

    ``asset_id`` 形如 ``{会话目录}/{basename}``；前端可见的是 id 而不是路径，
    因此这里必须逐段校验：只允许两段、无 ``..`` / 隐藏文件 / 分隔符 / 盘符。
    任何不合法（含路径穿越）都返回 None，由调用方映射成 404。
    """
    if not isinstance(asset_id, str):
        return None
    raw = asset_id.strip()
    if not raw or "\x00" in raw:
        return None
    unified = raw.replace("\\", "/")
    # Windows 盘符 / UNC 前缀：绝不允许出现在 asset_id 里
    if unified.startswith("/") or ":" in unified:
        return None
    parts = unified.split("/")
    if len(parts) != 2:
        return None
    # 会话目录段必须是 _new_project_dir() 生成的 "p-" + hex：任何非 p- 前缀的
    # 第一段都不可能是本服务落盘的素材目录，直接拒绝（收紧边界，不影响既有数据）。
    if not parts[0].startswith("p-"):
        return None
    for part in parts:
        if not part or part in {".", ".."}:
            return None
        if part.startswith("."):
            return None
    extension = Path(parts[1]).suffix.lower()
    if extension not in PROJECT_ASSET_EXTENSIONS:
        return None
    try:
        root = PROJECTS_DIR.resolve()
        target = (root / parts[0] / "assets" / parts[1]).resolve()
    except OSError:  # pragma: no cover - 极端 IO 异常
        return None
    # 双保险：解析后的真实路径必须仍在 PROJECTS_DIR 内
    try:
        target.relative_to(root)
    except ValueError:
        return None
    return target


def _detect_project_asset_kind(payload: bytes) -> str:
    """按魔数探测素材类型，返回 ``png`` / ``jpg`` / ``webp`` / ``mp4`` / ``mov``。"""
    if payload.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if payload.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(payload) >= 12 and payload[:4] == b"RIFF" and payload[8:12] == b"WEBP":
        return "webp"
    if len(payload) >= 12 and payload[4:8] == b"ftyp":
        brand = payload[8:12]
        return "mov" if brand == b"qt  " else "mp4"
    return ""


def _validate_project_asset(filename: str, payload: bytes) -> str | None:
    """校验项目素材的扩展名 / 大小 / 魔数；通过返回 None，否则返回中文提示。"""
    if not filename:
        return "上传文件缺少文件名"
    extension = Path(filename).suffix.lower()
    if extension not in PROJECT_ASSET_EXTENSIONS:
        return (
            "项目素材仅支持 PNG / JPG / WebP 截图或 MP4 / MOV 录屏，"
            f"当前文件类型为 {extension or '（无扩展名）'}"
        )
    if len(payload) == 0:
        return "上传的素材文件内容为空（0 字节）"
    if len(payload) > PROJECT_ASSET_MAX_BYTES:
        return (
            f"素材文件过大：{len(payload)} 字节，"
            f"上限 {PROJECT_ASSET_MAX_BYTES} 字节（20MB）"
        )
    detected = _detect_project_asset_kind(payload)
    if not detected:
        return "文件内容不是合法的 PNG / JPG / WebP / MP4 / MOV 素材（疑似扩展名伪装）"
    if detected == "jpg":
        expected = {".jpg", ".jpeg"}
        if extension not in expected:
            return "文件扩展名与素材内容不一致（内容为 JPG）"
        return None
    if detected in {"mp4", "mov"}:
        if extension not in PROJECT_VIDEO_EXTENSIONS:
            return f"文件扩展名与素材内容不一致（内容为 {detected.upper()} 视频）"
        return None
    if extension.lstrip(".") != detected:
        return f"文件扩展名与素材内容不一致（内容为 {detected.upper()}）"
    return None


def _safe_upload_name(filename: str) -> str | None:
    """把上传文件名归一化成安全 basename（拒绝穿越 / 隐藏文件 / 敏感后缀）。"""
    raw = str(filename or "").replace("\\", "/").strip()
    if not raw or "\x00" in raw:
        return None
    if any(segment == ".." for segment in raw.split("/")):
        return None
    name = raw.split("/")[-1].strip()
    if not name or name.startswith("."):
        return None
    lowered = name.lower()
    if lowered in {".env", ".env.local", "id_rsa", "id_ed25519"}:
        return None
    if lowered.endswith((".pem", ".key", ".p12", ".pfx")):
        return None
    # 敏感词 + 合法扩展名（如 id_rsa.png / .env.png）同样拒绝：
    # 私钥、环境配置绝不允许借素材通道落盘或被回读。
    if any(token in lowered for token in _PROJECT_SENSITIVE_NAME_TOKENS):
        return None
    return name


def _has_path_traversal(value: str) -> bool:
    raw = str(value or "")
    unified = raw.replace("\\", "/")
    if ".." in unified.split("/"):
        return True
    if raw.startswith("/") or ":" in raw:
        return True
    return "\x00" in raw


def _has_repo_path_traversal(value: str) -> bool:
    """仓库根目录路径的穿越校验（允许绝对路径，仅拒绝 '..' 片段与 NUL）。

    与 _has_path_traversal 的区别：仓库分析接口的入参本就是本机绝对路径，
    不能套用「以 / 开头即穿越」的相对路径规则；越界与存在性由 repo_analyzer
    的 _safe_resolve 兜底（拒绝 '..' 片段、存在性校验、符号链接真实目标校验）。
    这样 /repo/../../etc 会被诊断成 PATH_TRAVERSAL，/repo/not-exist 会被诊断成
    PATH_NOT_FOUND，不会把所有绝对路径一刀切拒绝。
    """
    raw = str(value or "")
    unified = raw.replace("\\", "/")
    if ".." in unified.split("/"):
        return True
    # UNC 前缀（//host/share、\\\\host\\share）一律前置拒绝：仓库分析入参只应
    # 是本机单根绝对路径，双斜杠会让路径语义漂移到网络共享上。
    if unified.startswith("//"):
        return True
    return "\x00" in raw


def _project_error(code: str, message: str, status: int, **extra: Any) -> web.Response:
    """项目接口统一错误响应：``{error, message, ...extra}``。"""
    body: dict[str, Any] = {"error": code, "message": message}
    body.update(extra)
    return web.json_response(body, status=status)


async def handle_analyze_project(request: web.Request) -> web.Response:
    """POST /api/projects/analyze：``{path}`` → ProjectBrief。"""
    try:
        body = await request.json()
    except Exception:
        return _project_error("INVALID_BODY", "请求体必须是 JSON：{path: 仓库绝对路径}", 422)
    if not isinstance(body, dict):
        return _project_error("INVALID_BODY", "请求体必须是 JSON 对象：{path: 仓库绝对路径}", 422)
    repo_path = body.get("path")
    if not isinstance(repo_path, str) or not repo_path.strip():
        return _project_error(
            "INVALID_PATH", "仓库路径不能为空：请传入本机已存在的绝对路径", 422
        )
    if _has_repo_path_traversal(repo_path):
        return _project_error(
            "PATH_TRAVERSAL",
            "检测到路径穿越，已拒绝：请传入仓库根目录的绝对路径，不要用 '..' 访问仓库之外的目录",
            422,
        )
    try:
        brief = await asyncio.to_thread(analyze_repo, repo_path.strip())
    except AnalyzerError as exc:
        message = exc.message or str(exc)
        if getattr(exc, "hint", ""):
            message = f"{message}（{exc.hint}）"
        return _project_error(
            getattr(exc, "code", "ANALYZER_ERROR") or "ANALYZER_ERROR", message, 422
        )
    except Exception as exc:  # pragma: no cover - 兜底
        return _project_error("INTERNAL", f"仓库分析失败：{exc}", 500)
    return web.json_response({"brief": brief.to_dict()})


async def handle_upload_project_assets(request: web.Request) -> web.Response:
    """POST /api/projects/assets：multipart 上传 0~5 个素材，返回 asset_id 清单。"""
    try:
        reader = await request.multipart()
    except Exception:
        return _project_error(
            "INVALID_ASSET", "请使用 multipart/form-data 上传素材（files 字段）", 422
        )

    session_dir = _new_project_dir()
    target_dir = PROJECTS_DIR / session_dir / "assets"
    collected: list[tuple[str, bytes]] = []
    try:
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name != "files":
                continue
            if len(collected) >= PROJECT_ASSET_MAX_COUNT:
                return _project_error(
                    "TOO_MANY_ASSETS",
                    f"素材数量超限：最多上传 {PROJECT_ASSET_MAX_COUNT} 个文件",
                    422,
                )
            filename = part.filename or ""
            safe_name = _safe_upload_name(filename)
            if safe_name is None:
                return _project_error(
                    "INVALID_ASSET",
                    f"文件名不合法：{filename!r}（不允许路径穿越 / 隐藏文件 / 私钥文件）",
                    422,
                )
            payload = bytearray()
            oversize = False
            while True:
                chunk = await part.read_chunk(size=256 * 1024)
                if not chunk:
                    break
                payload.extend(chunk)
                if len(payload) > PROJECT_ASSET_MAX_BYTES:
                    # 流式截断：超限立刻停止读取，不把整块载荷读进内存
                    oversize = True
                    break
            if oversize:
                return _project_error(
                    "INVALID_ASSET",
                    f"素材文件过大：{safe_name} 超过上限 "
                    f"{PROJECT_ASSET_MAX_BYTES} 字节（20MB）",
                    422,
                )
            problem = _validate_project_asset(safe_name, bytes(payload))
            if problem:
                return _project_error("INVALID_ASSET", problem, 422)
            collected.append((safe_name, bytes(payload)))
    except Exception as exc:  # pragma: no cover - multipart 解析异常
        return _project_error("INVALID_ASSET", f"解析上传素材失败：{exc}", 422)

    assets: list[dict[str, Any]] = []
    if collected:
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            return _project_error("STORAGE_ERROR", f"创建素材目录失败：{exc}", 500)
        taken: set[str] = set()
        for index, (safe_name, data) in enumerate(collected, start=1):
            # 按「最后一个点」切分：shot.v2.png 去重后是 shot.v2-2.png（扩展名不漂移）；
            # 无扩展名时 dot/suffix 为空，退化成 name-2，仍是合法 basename。
            stem, dot, suffix = safe_name.rpartition(".")
            if not dot:
                stem, suffix = safe_name, ""
            name = safe_name
            offset = 1
            while name.lower() in taken:
                offset += 1
                name = f"{stem}-{offset}{dot}{suffix}"
            taken.add(name.lower())
            destination = target_dir / name
            try:
                destination.write_bytes(data)
            except OSError as exc:
                return _project_error(
                    "STORAGE_ERROR", f"写入素材 {name} 失败：{exc}", 500
                )
            asset_id = f"{session_dir}/{name}"
            assets.append({
                "asset_id": asset_id,
                "filename": safe_name,
                "uploaded_name": safe_name,
                "kind": "video" if Path(name).suffix.lower() in PROJECT_VIDEO_EXTENSIONS else "image",
                "size": len(data),
                "url": f"/api/projects/assets/{asset_id}",
                "index": index,
            })

    return web.json_response({
        "session": session_dir,
        "assets": assets,
        "asset_ids": [item["asset_id"] for item in assets],
    })


def _resolve_profile_for_plan(profile_id: Any) -> tuple[Any, web.Response | None]:
    """按 ``ip_profile_id`` 取 IP 档案；缺失/非法返回 404 或 422 响应。"""
    if not isinstance(profile_id, str) or not profile_id.strip():
        return None, _project_error(
            "PROFILE_NOT_FOUND", "缺少 ip_profile_id：请先创建并选择一个 IP 档案", 404
        )
    try:
        profile = ip_profile_store.get_profile(profile_id.strip())
    except ProfileNotFound:
        return None, _project_error(
            "PROFILE_NOT_FOUND", f"IP 档案不存在：{profile_id}", 404
        )
    except ProfileValidationError as exc:
        fields = dict(getattr(exc, "fields", {}) or {})
        return None, _project_error(
            "INVALID_PROFILE_ID", str(exc) or "IP 档案 id 不合法", 400, fields=fields
        )
    return profile, None


def _normalize_asset_ids(raw: Any) -> tuple[list[str], web.Response | None]:
    """校验 ``asset_ids`` 均为已登记的素材（不合法 → 422）。"""
    if raw is None:
        return [], None
    if not isinstance(raw, list):
        return [], _project_error(
            "INVALID_ASSET", "asset_ids 必须是素材 id 数组，例如 ['p-xxx/a.png']", 422
        )
    if len(raw) > PROJECT_ASSET_MAX_COUNT:
        return [], _project_error(
            "TOO_MANY_ASSETS",
            f"素材数量超限：最多绑定 {PROJECT_ASSET_MAX_COUNT} 个素材",
            422,
        )
    resolved: list[str] = []
    for item in raw:
        path = _project_asset_path(item)
        if path is None or not path.is_file():
            return [], _project_error(
                "ASSET_NOT_FOUND",
                f"素材不存在或 id 非法：{item!r}；请重新上传后再提交分镜",
                422,
            )
        resolved.append(str(item).strip())
    return resolved, None


def _bind_ui_asset(plan: dict[str, Any], asset_urls: list[str]) -> dict[str, Any]:
    """把 ui_showcase 幕的 ``payload.asset`` 绑定为第一张截图的回读 url。

    只有图片素材能上屏（录屏不写进 ui_showcase），没有图片时保持 ``None``，
    由渲染层走占位框分支，绝不假装已有截图。既有 asset 只在本批
    ``asset_urls`` 内才保留，否则一律换成本批第一张——防止旧上传残留或
    外部注入的脏素材借整片编排继续留在 plan 里。
    """
    if not asset_urls:
        return plan
    scenes = plan.get("scenes")
    if not isinstance(scenes, list):
        return plan
    for scene in scenes:
        if not isinstance(scene, dict) or scene.get("kind") != "ui_showcase":
            continue
        payload = scene.get("payload")
        if not isinstance(payload, dict):
            payload = {}
            scene["payload"] = payload
        if payload.get("asset") and payload["asset"] in asset_urls:
            return plan
        payload["asset"] = asset_urls[0]
        return plan
    return plan


def _validate_plan_asset_references(plan: dict[str, Any]) -> web.Response | None:
    """校验 plan 内嵌素材引用（``payload.asset``）均为本服务回读 url 且素材存在。

    前端回传的 plan 不可直接信任：只允许 ``/api/projects/assets/{asset_id}``
    形态的相对回读 url，asset_id 必须逐段通过 _project_asset_path 的边界
    校验（basename + 白名单扩展名 + 禁止 ``..`` / 绝对路径 / 盘符）且文件真实
    存在；外部 URL、``../`` 越界串一律 422，避免绕过 _normalize_asset_ids /
    _project_asset_path 的目录穿越防护。
    """
    scenes = plan.get("scenes")
    if not isinstance(scenes, list):
        return None
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        payload = scene.get("payload")
        if not isinstance(payload, dict):
            continue
        asset = payload.get("asset")
        if asset is None or asset == "":
            continue
        prefix = "/api/projects/assets/"
        if not isinstance(asset, str) or not asset.startswith(prefix):
            return _project_error(
                "INVALID_ASSET",
                f"分镜幕 {scene.get('id')!r} 的素材引用非法：{asset!r}"
                f"（仅允许 {prefix} 形态的站内回读 url）",
                422,
            )
        asset_id = asset[len(prefix):]
        path = _project_asset_path(asset_id)
        if path is None or not path.is_file():
            return _project_error(
                "ASSET_NOT_FOUND",
                f"分镜幕 {scene.get('id')!r} 引用的素材不存在或已过期："
                f"{asset_id!r}；请重新上传后再提交",
                422,
            )
    return None


def _scene_snapshot(plan: dict[str, Any], scene_id: str) -> dict[str, Any] | None:
    """取出单幕的帧布局快照（用于前端确认重生成未改时间轴）。"""
    scenes = plan.get("scenes")
    if not isinstance(scenes, list):
        return None
    for scene in scenes:
        if isinstance(scene, dict) and str(scene.get("id")) == str(scene_id):
            return {
                "id": scene.get("id"),
                "kind": scene.get("kind"),
                "startFrame": scene.get("startFrame"),
                "durationInFrames": scene.get("durationInFrames"),
                "events": scene.get("events") or [],
            }
    return None


async def handle_plan_project(request: web.Request) -> web.Response:
    """POST /api/projects/plan：brief + asset_ids + options → ProjectLaunchPlan。"""
    try:
        body = await request.json()
    except Exception:
        return _project_error("INVALID_BODY", "请求体必须是 JSON 对象", 422)
    if not isinstance(body, dict):
        return _project_error("INVALID_BODY", "请求体必须是 JSON 对象", 422)

    # ── 单幕重建：body 含 scene_id + patch 时只重建该幕 ────────────────────
    scene_id = body.get("scene_id")
    if isinstance(scene_id, str) and scene_id.strip():
        base_plan = body.get("plan")
        if not isinstance(base_plan, dict):
            return _project_error(
                "INVALID_BODY",
                "单幕重生成需要同时传入 plan（完整 ProjectLaunchPlan 字典）与 patch",
                422,
            )
        patch = body.get("patch")
        if patch is None:
            patch = {}
        if not isinstance(patch, dict):
            return _project_error(
                "INVALID_PATCH",
                "patch 必须是对象，例如 {narration: '新旁白'}；可用字段："
                + " / ".join(PROJECT_PATCH_FIELDS),
                422,
            )
        unknown = [key for key in patch if key not in PROJECT_PATCH_FIELDS]
        if unknown:
            locked = [key for key in unknown if key in _PROJECT_LOCKED_PATCH_FIELDS]
            detail = "可用字段：" + " / ".join(PROJECT_PATCH_FIELDS)
            if locked:
                detail = (
                    f"帧布局字段不可经 patch 篡改：{locked}（单幕重生成只改文案，不动时间轴）；"
                    + detail
                )
            return _project_error(
                "INVALID_PATCH",
                f"patch 含未知字段 {unknown}；{detail}",
                422,
            )
        # 前端回传的 base_plan 不可直接信任：先按与 _normalize_asset_ids 同源的
        # 边界规则校验内嵌素材引用（外部 URL / ../ 一律拒绝），再校验随请求传入
        # 的 ip_profile_id，全部通过后才交给 regenerate_scene。
        asset_error = _validate_plan_asset_references(base_plan)
        if asset_error is not None:
            return asset_error
        profile_id = body.get("ip_profile_id")
        if profile_id is not None:
            _profile, profile_error = _resolve_profile_for_plan(profile_id)
            if profile_error is not None:
                return profile_error
        try:
            rebuilt = await asyncio.to_thread(regenerate_scene, base_plan, scene_id.strip(), patch)
        except ValueError as exc:
            return _project_error("INVALID_PATCH", str(exc), 422)
        except Exception as exc:  # pragma: no cover - 兜底
            return _project_error("INTERNAL", f"单幕重生成失败：{exc}", 500)
        return web.json_response({
            "plan": rebuilt,
            "scene_id": scene_id.strip(),
            "scene": _scene_snapshot(rebuilt, scene_id.strip()),
        })

    # ── 整片编排 ───────────────────────────────────────────────────────────
    brief = body.get("brief")
    if not isinstance(brief, dict) or not brief:
        return _project_error(
            "INVALID_BRIEF", "brief 不能为空：请先调用 /api/projects/analyze 获取仓库洞察", 422
        )

    profile, profile_error = _resolve_profile_for_plan(body.get("ip_profile_id"))
    if profile_error is not None:
        return profile_error

    asset_urls: list[str] = []
    ids, ids_error = _normalize_asset_ids(body.get("asset_ids"))
    if ids_error is not None:
        return ids_error
    for asset_id in ids:
        if Path(asset_id).suffix.lower() in PROJECT_IMAGE_EXTENSIONS:
            asset_urls.append(f"/api/projects/assets/{asset_id}")

    options = body.get("options")
    if options is not None and not isinstance(options, dict):
        return _project_error(
            "INVALID_OPTIONS", "options 必须是对象：{aspect_ratio, duration, voice_provider}", 422
        )
    try:
        plan = await asyncio.to_thread(
            build_launch_plan, brief, profile.to_dict(), options or {}
        )
    except ValueError as exc:
        return _project_error("INVALID_OPTIONS", str(exc), 422)
    except Exception as exc:  # pragma: no cover - 兜底
        return _project_error("INTERNAL", f"分镜编排失败：{exc}", 500)

    plan = _bind_ui_asset(plan, asset_urls)
    return web.json_response({"plan": plan, "asset_urls": asset_urls})


def _make_project_job(plan: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    """构造项目渲染 job 记录（复用 _JOBS 结构与前端轮询契约）。"""
    job_id = f"proj-{uuid.uuid4().hex[:10]}"
    now = int(time.time())
    metadata = plan.get("metadata") if isinstance(plan.get("metadata"), dict) else {}
    return {
        "id": job_id,
        "type": "project",
        "status": "queued",
        "stage": "queued",
        "progress": 0,
        "message": "任务已创建，准备启动项目渲染…",
        "logs": [{
            "time": time.strftime("%H:%M:%S"),
            "stage": "queued",
            "message": "项目渲染任务已创建（配音 → 音效 → 渲染 → 封包）",
        }],
        "createdAt": now,
        "updatedAt": now,
        "options": dict(options),
        "scenes": len(plan.get("scenes") or []) if isinstance(plan.get("scenes"), list) else 0,
        "durationSeconds": metadata.get("durationSeconds"),
        "result": None,
        "error": None,
        "retriable": False,
    }


def _project_progress_cb(job_id: str, stage: str, progress: float) -> None:
    """把 ``project_runner`` 的阶段进度写进 ``_JOBS``。"""
    try:
        value = float(progress)
    except (TypeError, ValueError):
        value = 0.0
    # project_runner 的 progress 是 0~1 小数，前端统一按 0~100 展示
    percent = int(round(max(0.0, min(value, 1.0)) * 100))
    label = str(stage or "")
    applied = _PROJECT_STAGE_PROGRESS.get(label, percent)
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        job["stage"] = label
        # 进度只增不减：四阶段回调乱序 / 重发时不会回退，前端轮询看到的进度
        # 单调收敛到 100。终态（completed / failed）由 _run_project_job_sync
        # 在 run_project_render 返回后统一回写，这里不提前改 status。
        job["progress"] = max(int(job.get("progress") or 0), applied)
        job["updatedAt"] = int(time.time())
        logs = job.setdefault("logs", [])
        logs.append({
            "time": time.strftime("%H:%M:%S"),
            "stage": label,
            "message": f"{label} 阶段进度 {percent}%",
        })
        if len(logs) > 60:
            del logs[:-60]


def _run_project_job_sync(
    job_id: str,
    plan: dict[str, Any],
    options: dict[str, Any],
    workdir: Path | None = None,
) -> None:
    """后台线程：跑 ``run_project_render`` 并回写 job 状态（与 VibeMotion 渲染互斥）。"""
    _update_job(job_id, status="queued", message="排队等待渲染资源…")
    with _RENDER_LOCK:
        _update_job(job_id, status="running", startedAt=int(time.time()))
        try:
            result = run_project_render(
                job_id,
                plan,
                workdir if workdir is not None else PROJECT_RENDER_WORKDIR,
                progress_cb=lambda stage, progress: _project_progress_cb(
                    job_id, stage, progress
                ),
                options=options,
            )
        except RenderError as exc:
            _fail_project_job(
                job_id,
                stage=exc.stage or "渲染",
                message=exc.message,
                log_tail=exc.log_tail,
                code="RENDER_ERROR",
            )
            return
        except VoiceCloneError as exc:
            code = _voice_error_code(exc)
            message = _voice_error_message(exc)
            _status, hint = VOICE_ERROR_HINTS.get(code, (502, ""))
            _fail_project_job(
                job_id,
                stage="配音",
                message=f"{message}；{hint}" if hint and hint not in message else message,
                log_tail=str(exc),
                code=code,
            )
            return
        except Exception as exc:  # pragma: no cover - 兜底
            _fail_project_job(
                job_id,
                stage="渲染",
                message=f"项目渲染失败：{exc}",
                log_tail=str(exc),
                code="INTERNAL",
            )
            return

        mp4 = result.get("mp4")
        _update_job(
            job_id,
            status="completed",
            stage="done",
            progress=100,
            message="成片已生成，可直接播放或下载！" if mp4 else "音频与分镜已生成（跳过渲染）",
            result={
                "mp4": mp4,
                "mp4_url": f"/api/outputs/{Path(mp4).name}" if mp4 else None,
                "mp4Url": f"/api/outputs/{Path(mp4).name}" if mp4 else None,
                "duration": result.get("duration"),
                "plan_file": result.get("plan_file"),
                "voiceover": result.get("voiceover"),
                "sfx_track": result.get("sfx_track"),
                "bgm": result.get("bgm"),
                "sceneTimeline": result.get("sceneTimeline"),
            },
            error=None,
            retriable=False,
            finishedAt=int(time.time()),
        )
        _save_jobs()


def _voice_error_message(exc: Any) -> str:
    """取 VoiceCloneError 面向用户的中文消息（优先 ``message`` 属性）。"""
    return str(getattr(exc, "message", "") or str(exc) or "声音克隆失败")


def _voice_error_code(exc: Any) -> str:
    """解析 VoiceCloneError 的稳定错误码（任何构造形态都归一到已知错误码）。"""
    code = getattr(exc, "code", None) or getattr(exc, "error_code", None)
    if isinstance(code, str) and code in VOICE_ERROR_HINTS:
        return code
    # 兼容把消息当第一个参数传入的写法：按提示关键词回推到已知错误码
    message = _voice_error_message(exc)
    if any(token in message for token in ("API Key", "API_KEY", "密钥", "Key", "缺少")):
        return MISSING_API_KEY
    lowered = message.lower()
    if any(token in message for token in ("到期", "时间戳", "无效", "鉴权", "未授权")) or (
        "expired" in lowered or "unauthorized" in lowered
    ):
        return AUTH_FAILED
    # 网络 / 超时类故障统一归到 PROVIDER_ERROR（VOICE_ERROR_HINTS 中的指引
    # 已明确提示「请检查网络连通性」），保证错误码始终落在已知码集合内。
    return PROVIDER_ERROR


def _fail_project_job(
    job_id: str,
    *,
    stage: str,
    message: str,
    log_tail: str,
    code: str,
) -> None:
    """把 job 标成 failed，并带上「阶段 + 日志尾部 + 可重试标记」。"""
    _update_job(
        job_id,
        status="failed",
        stage="error",
        error={
            "code": code,
            "stage": stage,
            "message": message,
            "log_tail": log_tail or "",
            "logTail": log_tail or "",
            "retriable": True,
        },
        errorCode=code,
        failedStage=stage,
        retriable=True,
        message=f"[{stage}] 失败：{message}",
        finishedAt=int(time.time()),
    )
    _append_job_log(job_id, "error", 0, f"[{stage}] 错误：{message}")
    _save_jobs()


def _validate_plan_payload(plan: Any) -> str | None:
    """校验渲染入参 plan 的最小结构；通过返回 None，否则返回中文提示。"""
    if not isinstance(plan, dict):
        return "plan 必须是 ProjectLaunchPlan 字典"
    scenes = plan.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return "plan.scenes 必须是非空数组：请先调用 /api/projects/plan 生成分镜"
    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            return f"plan.scenes[{index}] 必须是对象"
        if not str(scene.get("id") or "").strip():
            return f"plan.scenes[{index}].id 不能为空"
        if not isinstance(scene.get("narration"), str):
            return f"plan.scenes[{index}].narration 必须是字符串"
        duration = scene.get("durationInFrames")
        if not isinstance(duration, int) or isinstance(duration, bool) or duration <= 0:
            return f"plan.scenes[{index}].durationInFrames 必须是正整数"
    metadata = plan.get("metadata")
    if not isinstance(metadata, dict):
        return "plan.metadata 必须是对象（含 fps / width / height / totalFrames）"
    return None


def _validate_render_workdir(raw: Any) -> tuple[Path | None, web.Response | None]:
    """校验客户端传入的渲染输出目录（严格边界：必须位于 PROJECT_RENDER_WORKDIR 内）。

    返回 ``(workdir, None)``（缺省 / 空串显式返回默认 PROJECT_RENDER_WORKDIR，
    调用方无需再对 None 兜底）或 ``(None, 422 响应)``；拒绝时走 _project_error
    结构化错误码，与 handler 内其他校验的错误契约一致。
    """
    def _reject() -> web.Response:
        return _project_error(
            "INVALID_WORKDIR", "渲染输出目录非法：必须位于允许的目录内", 422
        )

    try:
        default_workdir: Path = PROJECT_RENDER_WORKDIR.resolve()
    except OSError:  # pragma: no cover - 默认目录不可解析的极端情况
        default_workdir = PROJECT_RENDER_WORKDIR
    if raw is None:
        return default_workdir, None
    if not isinstance(raw, str):
        return None, _reject()
    cleaned = raw.strip()
    if not cleaned:
        return default_workdir, None
    try:
        allowed = PROJECT_RENDER_WORKDIR.resolve()
        candidate = Path(cleaned)
        if not candidate.is_absolute():
            candidate = PROJECT_RENDER_WORKDIR / candidate
        candidate = candidate.resolve()
    except (OSError, ValueError):
        return None, _reject()
    if candidate != allowed:
        try:
            candidate.relative_to(allowed)
        except ValueError:
            return None, _reject()
    return candidate, None


def _validate_render_options(
    options: Any,
) -> tuple[dict[str, Any] | None, web.Response | None]:
    """白名单校验渲染 options：仅允许 skipRender / bgm / bgmPath / concurrency。

    返回 ``(规范化后的 options, None)`` 或 ``(None, 422 响应)``。
    """
    if options is None:
        return {"bgm": False}, None
    if not isinstance(options, dict):
        return None, _project_error(
            "INVALID_OPTIONS",
            "options 必须是对象：仅允许 skipRender / bgm / bgmPath / concurrency",
            422,
        )
    unknown = sorted(set(options) - {"skipRender", "bgm", "bgmPath", "concurrency"})
    if unknown:
        return None, _project_error(
            "INVALID_OPTIONS",
            "options 含未知字段：" + ", ".join(unknown),
            422,
        )
    normalized: dict[str, Any] = {"bgm": False}
    for flag in ("skipRender", "bgm"):
        if flag in options:
            value = options[flag]
            if not isinstance(value, bool):
                return None, _project_error(
                    "INVALID_OPTIONS", f"options.{flag} 必须是布尔值", 422
                )
            normalized[flag] = value
    if "concurrency" in options:
        value = options["concurrency"]
        if isinstance(value, bool) or not isinstance(value, int):
            return None, _project_error(
                "INVALID_OPTIONS", "options.concurrency 必须是 1~8 的整数", 422
            )
        if value < 1 or value > 8:
            return None, _project_error(
                "INVALID_OPTIONS", "options.concurrency 必须是 1~8 的整数", 422
            )
        normalized["concurrency"] = value
    if "bgmPath" in options:
        value = options["bgmPath"]
        if not isinstance(value, str) or not value.strip():
            return None, _project_error(
                "INVALID_OPTIONS", "options.bgmPath 必须是非空字符串路径", 422
            )
        try:
            target = Path(value)
            if not target.is_absolute():
                target = ROOT / target
            resolved = target.resolve()
        except (OSError, ValueError):
            return None, _project_error(
                "INVALID_OPTIONS", "options.bgmPath 路径非法", 422
            )
        inside = False
        for root in (PROJECTS_DIR.resolve(), TEMPLATES_LIBRARY_DIR.resolve()):
            try:
                resolved.relative_to(root)
            except ValueError:
                continue
            inside = True
            break
        if not inside:
            return None, _project_error(
                "INVALID_OPTIONS", "options.bgmPath 必须位于素材库白名单目录内", 422
            )
        normalized["bgmPath"] = str(resolved)
    return normalized, None


async def handle_render_project(request: web.Request) -> web.Response:
    """POST /api/projects/render：plan → 创建渲染 job（四阶段进度可轮询）。"""
    try:
        body = await request.json()
    except Exception:
        return _project_error("INVALID_BODY", "请求体必须是 JSON 对象", 422)
    if not isinstance(body, dict):
        return _project_error("INVALID_BODY", "请求体必须是 JSON 对象", 422)

    plan = body.get("plan")
    problem = _validate_plan_payload(plan)
    if problem:
        return _project_error("INVALID_PLAN", problem, 422)

    profile_id = body.get("ip_profile_id")
    if profile_id is not None:
        _profile, profile_error = _resolve_profile_for_plan(profile_id)
        if profile_error is not None:
            return profile_error

    # 先校验 options / workdir，全部通过后才创建 job（避免「先落库后校验」）
    render_options, options_error = _validate_render_options(body.get("options"))
    if options_error is not None:
        return options_error

    workdir, workdir_error = _validate_render_workdir(body.get("workdir"))
    if workdir_error is not None:
        return workdir_error

    job = _make_project_job(plan, render_options)
    job_id = job["id"]
    with _JOBS_LOCK:
        _JOBS[job_id] = job
    _save_jobs()

    future = asyncio.get_running_loop().run_in_executor(
        None,
        _run_project_job_sync,
        job_id,
        plan,
        render_options,
        workdir,
    )
    # 保留 Future 引用并挂 done_callback：若 _run_project_job_sync 自身抛出
    # 未消化异常（理论上已全量 try/except，这里防极端情况），显式落 failed，
    # 避免 job 永久卡在 running。
    future.add_done_callback(lambda done: _on_project_job_done(job_id, done))
    return web.json_response({"job": job, "job_id": job_id}, status=202)


def _on_project_job_done(job_id: str, future: Any) -> None:
    """后台渲染任务结束的兜底：未消化异常落 failed，避免 job 卡死在 running。"""
    if future.cancelled():
        _fail_project_job(
            job_id,
            stage="渲染",
            message="项目渲染任务被取消",
            log_tail="",
            code="INTERNAL",
        )
        return
    exc = future.exception()
    if exc is not None:
        _fail_project_job(
            job_id,
            stage="渲染",
            message=f"项目渲染任务异常退出：{exc}",
            log_tail=str(exc),
            code="INTERNAL",
        )


async def handle_project_asset(request: web.Request) -> web.StreamResponse:
    """GET /api/projects/assets/{asset_id}：安全回读素材（穿越 → 404）。"""
    asset_id = request.match_info.get("asset_id", "")
    path = _project_asset_path(asset_id)
    if path is None or not path.is_file():
        return _project_error(
            "ASSET_NOT_FOUND", f"素材不存在或 id 非法：{asset_id!r}", 404
        )
    return web.FileResponse(path)


# ── VibeMotion 关键帧静帧审美预览（薄路由层，委托 vibemotion_preview）──────────────
async def handle_vibemotion_preview_stills(request: web.Request) -> web.Response:
    try:
        body = await request.json()
    except Exception:
        return web.json_response(
            {"error": "请求体必须是合法 JSON 对象。", "code": "PREVIEW_INVALID_JSON"},
            status=400,
        )
    try:
        items = await asyncio.to_thread(vibemotion_preview.render_preview_stills, body)
    except vibemotion_preview.PreviewValidationError as exc:
        return web.json_response({"error": str(exc), "code": "PREVIEW_VALIDATION_FAILED"}, status=400)
    except vibemotion_preview.PreviewRenderError as exc:
        return web.json_response({"error": str(exc), "code": "PREVIEW_RENDER_FAILED"}, status=500)
    except Exception as exc:  # pragma: no cover - 未预期异常同样显式报错，绝不伪装成功
        return web.json_response(
            {"error": f"关键帧预览发生未预期错误：{exc}", "code": "PREVIEW_INTERNAL_ERROR"},
            status=500,
        )
    return web.json_response({"items": items, "count": len(items)})


async def handle_vibemotion_preview_still_file(request: web.Request) -> web.StreamResponse:
    filename = request.match_info.get("filename", "")
    try:
        path = vibemotion_preview.resolve_preview_still_path(filename)
    except vibemotion_preview.PreviewValidationError as exc:
        return web.json_response({"error": str(exc), "code": "PREVIEW_INVALID_FILENAME"}, status=400)
    if not path.is_file():
        return web.json_response(
            {"error": "预览静帧不存在或已被清理，请重新生成关键帧预览。", "code": "PREVIEW_NOT_FOUND"},
            status=404,
        )
    return web.FileResponse(path, headers={"Cache-Control": "no-store"})


@web.middleware
async def no_cache_ui_middleware(request: web.Request, handler: Any) -> web.StreamResponse:
    response = await handler(request)
    if request.path == "/" or request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


def create_app() -> web.Application:
    load_env(ROOT / ".env")
    ensure_preset_bgms()
    ensure_starter_templates()
    _load_jobs()

    app = web.Application(client_max_size=180 * 1024 * 1024, middlewares=[no_cache_ui_middleware])
    app.router.add_get("/", handle_index)
    app.router.add_get("/api/health", handle_health)
    app.router.add_get("/api/voice-keys", handle_voice_keys)
    app.router.add_put("/api/voice-keys", handle_put_voice_key)
    app.router.add_get("/api/themes", handle_list_themes)
    app.router.add_get("/api/bgm", handle_list_bgms)
    app.router.add_post("/api/bgm/upload", handle_upload_bgm)
    app.router.add_post("/api/bgm/{bgm_id}/separate", handle_separate_bgm)
    app.router.add_get("/api/bgm/{bgm_id}/audio", handle_bgm_audio)
    app.router.add_get("/api/bgm/{bgm_id}/original", handle_bgm_original_audio)
    app.router.add_get("/api/templates", handle_list_templates)
    app.router.add_get("/api/templates/{template_id}", handle_get_template)
    app.router.add_post("/api/templates", handle_create_template)
    app.router.add_delete("/api/templates/{template_id}", handle_delete_template)
    app.router.add_post("/api/templates/{template_id}/swap-bgm", handle_swap_template_bgm)
    app.router.add_post("/api/templates/{template_id}/generate", handle_generate_from_template)
    app.router.add_post("/api/extract/upload", handle_extract_from_upload)
    app.router.add_post("/api/extract/url", handle_extract_from_url)
    app.router.add_get("/api/references/{ref_id}/frames/{filename}", handle_reference_frame)
    app.router.add_get("/api/ip-profiles", handle_list_ip_profiles)
    app.router.add_post("/api/ip-profiles", handle_create_ip_profile)
    app.router.add_put("/api/ip-profiles/{profile_id}", handle_update_ip_profile)
    app.router.add_delete("/api/ip-profiles/{profile_id}", handle_delete_ip_profile)
    app.router.add_post("/api/ip-profiles/{profile_id}/avatar", handle_upload_ip_profile_avatar)
    app.router.add_post("/api/ip-profiles/{profile_id}/clone-voice", handle_clone_voice)
    app.router.add_post("/api/ip-profiles/{profile_id}/preview-voice", handle_preview_voice)
    app.router.add_get(
        "/api/ip-profiles/{profile_id}/previews/{filename}",
        handle_ip_profile_preview_audio,
    )
    app.router.add_get("/api/skills", handle_list_skills)
    app.router.add_get("/api/skills/{skill_id}", handle_get_skill)
    app.router.add_get("/api/skills/{skill_id}/download", handle_download_skill)
    app.router.add_delete("/api/skills/{skill_id}", handle_delete_skill)
    app.router.add_get("/api/jobs", handle_list_jobs)
    app.router.add_get("/api/jobs/{job_id}", handle_get_job)
    app.router.add_get("/api/outputs/{filename}", handle_output_video)
    app.router.add_get("/api/renders", handle_list_renders)
    app.router.add_post("/api/vibemotion/preview-stills", handle_vibemotion_preview_stills)
    app.router.add_get("/api/vibemotion/preview-stills/{filename}", handle_vibemotion_preview_still_file)
    app.router.add_post("/api/projects/analyze", handle_analyze_project)
    app.router.add_post("/api/projects/assets", handle_upload_project_assets)
    app.router.add_post("/api/projects/plan", handle_plan_project)
    app.router.add_post("/api/projects/render", handle_render_project)
    app.router.add_get("/api/projects/assets/{asset_id:.+}", handle_project_asset)
    app.router.add_static("/static", STATIC_DIR, show_index=False)
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Anything2Explainer 音乐模版工作室 Web 服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    app = create_app()
    print(f"🎵 Anything2Explainer 音乐模版工作室已启动：http://{args.host}:{args.port}", flush=True)
    web.run_app(app, host=args.host, port=args.port, print=None)


if __name__ == "__main__":
    main()
