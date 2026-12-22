#!/usr/bin/env python3
"""Anything2Explainer 音乐模版工作室本地 Web 服务（基于 aiohttp）。"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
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
from music_library import ensure_preset_bgms, get_bgm, list_bgms, save_uploaded_bgm, separate_existing_bgm  # noqa: E402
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

STATIC_DIR = ROOT / "web" / "static"
OUT_DIR = REMOTION_DIR / "out"
JOBS_FILE = ROOT / "templates" / "jobs.json"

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
        ip_profile_store.update_profile(profile_id, {"voice_id": voice_id})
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
    path = Path(bgm["path"])
    if not path.exists():
        raise web.HTTPNotFound(text="BGM file missing")
    return web.FileResponse(path)


async def handle_bgm_original_audio(request: web.Request) -> web.StreamResponse:
    bgm_id = request.match_info["bgm_id"]
    bgm = get_bgm(bgm_id)
    if not bgm or not bgm.get("originalPath"):
        raise web.HTTPNotFound(text="Original audio not found")
    path = Path(bgm["originalPath"])
    if not path.exists():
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


async def handle_output_video(request: web.Request) -> web.StreamResponse:
    filename = request.match_info["filename"]
    if "/" in filename or "\\" in filename or ".." in filename:
        raise web.HTTPBadRequest(text="Invalid filename")
    path = (OUT_DIR / filename).resolve()
    if path.parent != OUT_DIR.resolve() or not path.exists():
        raise web.HTTPNotFound(text="Video not found")
    return web.FileResponse(path)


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
