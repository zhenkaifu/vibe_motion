#!/usr/bin/env python3
"""VibeMotion Studio 纯分段创作、脚本审查对话、静帧预览与单段重生成 API 处理器。

安全与契约铁律：
1. ``/api/health`` 仅返回布尔配置状态（``deepseekConfigured``），绝不泄露明文 Key、环境变量名或 ``.env`` 路径；
2. 严格防 ``job_id`` / ``segment_id`` / ``session_id`` 路径穿越；
3. 列表类只读接口区分「目录不存在=空列表」与「目录/文件损坏=500 语义化错误」；
4. 缺失 API Key 时返回 503 中文阻断指引，绝不静默降级。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import sys
import threading
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from script_workshop import (  # noqa: E402
    ScriptSessionStore,
    approve_script_session,
    create_script_session,
    revise_script_with_chat,
    update_script_directly,
    validate_session_id,
)
from segment_codegen import (  # noqa: E402
    MissingApiKeyError,
    SegmentGenerationError,
    load_dotenv_key,
)
from template_runner import (  # noqa: E402
    REMOTION_OUT_DIR,
    create_vibemotion_plan,
    regenerate_job_segment,
    run_vibemotion_job,
)
from vibemotion_render import JobStore, render_job_video, validate_safe_id  # noqa: E402
from visual_themes import list_visual_themes  # noqa: E402


ApiResponse = tuple[int, dict[str, Any]]


class VibeMotionApiHandler:
    """无框架耦合的纯 Python API 业务处理器，便于 HTTPServer 挂载与内存测试直调。"""

    def __init__(
        self,
        *,
        job_store: JobStore | None = None,
        script_store: ScriptSessionStore | None = None,
        generated_dir: Path | None = None,
        remotion_dir: Path | None = None,
        public_dir: Path | None = None,
        out_dir: Path | None = None,
        llm_client: Any = None,
        run_tsc: bool = True,
        run_cmd: Any = None,
        async_jobs: bool = True,
    ) -> None:
        self.job_store = job_store or JobStore()
        self.script_store = script_store or ScriptSessionStore()
        self.generated_dir = generated_dir
        self.remotion_dir = remotion_dir
        self.public_dir = public_dir
        self.out_dir = out_dir or REMOTION_OUT_DIR
        self.llm_client = llm_client
        self.run_tsc = run_tsc
        self.run_cmd = run_cmd
        self.async_jobs = async_jobs
        self.env_file = (ROOT / ".env").resolve()

    # ------------------------------------------------------------------
    # Health, Safe Config Status & Multi-Provider API Key Configuration
    # ------------------------------------------------------------------
    AI_PROVIDER_PRESETS: list[dict[str, Any]] = [
        {
            "id": "deepseek",
            "name": "DeepSeek",
            "badge": "推荐 · 性价比高",
            "baseUrl": "https://api.deepseek.com",
            "defaultModel": "deepseek-chat",
            "models": ["deepseek-chat", "deepseek-reasoner"],
            "keyHint": "sk-...",
        },
        {
            "id": "openai",
            "name": "ChatGPT (OpenAI)",
            "badge": "GPT-4o / 4.1",
            "baseUrl": "https://api.openai.com/v1",
            "defaultModel": "gpt-4o",
            "models": ["gpt-4o", "gpt-4o-mini", "gpt-4.1"],
            "keyHint": "sk-proj-...",
        },
        {
            "id": "gemini",
            "name": "Gemini (Google)",
            "badge": "OpenAI 兼容接口",
            "baseUrl": "https://generativelanguage.googleapis.com/v1beta/openai",
            "defaultModel": "gemini-2.5-flash",
            "models": ["gemini-2.5-flash", "gemini-2.5-pro"],
            "keyHint": "AIza...",
        },
        {
            "id": "kimi",
            "name": "Kimi (Moonshot)",
            "badge": "中文长文本强",
            "baseUrl": "https://api.moonshot.cn/v1",
            "defaultModel": "kimi-k2-0711-preview",
            "models": ["kimi-k2-0711-preview", "moonshot-v1-32k", "moonshot-v1-128k"],
            "keyHint": "sk-...",
        },
        {
            "id": "qwen",
            "name": "通义千问 (Qwen)",
            "badge": "阿里云百炼",
            "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "defaultModel": "qwen-plus",
            "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
            "keyHint": "sk-...",
        },
        {
            "id": "zhipu",
            "name": "智谱 GLM",
            "badge": "BigModel",
            "baseUrl": "https://open.bigmodel.cn/api/paas/v4",
            "defaultModel": "glm-4-plus",
            "models": ["glm-4-plus", "glm-4-flash"],
            "keyHint": "id.secret",
        },
        {
            "id": "custom",
            "name": "自定义兼容接口",
            "badge": "中转 / 本地 Ollama",
            "baseUrl": "",
            "defaultModel": "",
            "models": [],
            "keyHint": "填写你的 API Key",
        },
    ]

    _PROVIDER_PRESET_MAP: dict[str, dict[str, Any]] = {p["id"]: p for p in AI_PROVIDER_PRESETS}

    @staticmethod
    def _is_placeholder(val: str) -> bool:
        low = val.strip().lower()
        return low in {"", "your_key_here", "your-api-key", "sk-xxx", "sk-placeholder", "changeme", "你的真实密钥"}

    def _detect_active_provider(self, base_url: str) -> str:
        saved = self._read_env("LLM_PROVIDER").strip().lower()
        if saved in self._PROVIDER_PRESET_MAP:
            return saved
        low = (base_url or "").lower()
        if "openai.com" in low:
            return "openai"
        if "generativelanguage.googleapis.com" in low:
            return "gemini"
        if "moonshot.cn" in low:
            return "kimi"
        if "dashscope.aliyuncs.com" in low:
            return "qwen"
        if "bigmodel.cn" in low:
            return "zhipu"
        if not low or "deepseek.com" in low:
            return "deepseek"
        return "custom"

    def _write_env_updates(self, updates: dict[str, str | None]) -> None:
        """原子安全更新项目根目录本地配置并同步当前进程环境变量。"""
        lines: list[str] = []
        if self.env_file.is_file():
            lines = self.env_file.read_text(encoding="utf-8", errors="ignore").splitlines()

        remaining = dict(updates)
        new_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                new_lines.append(line)
                continue
            k = stripped.split("=", 1)[0].strip()
            if k in remaining:
                val = remaining.pop(k)
                if val is not None:
                    new_lines.append(f"{k}={val}")
            else:
                new_lines.append(line)

        for k, val in remaining.items():
            if val is not None:
                new_lines.append(f"{k}={val}")

        self.env_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        for k, val in updates.items():
            if val is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = val

    # 封闭白名单：仅允许回读这些环境变量名，其余一律拒绝（防任意 env 探测）
    _ALLOWED_ENV_KEYS: frozenset[str] = frozenset(
        {"DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL", "LLM_PROVIDER"}
    )

    def _read_env(self, env_name: str) -> str:
        """按封闭白名单读取配置值；非白名单键直接返回空串。"""
        if env_name not in self._ALLOWED_ENV_KEYS:
            return ""
        return load_dotenv_key(env_name, env_path=self.env_file)

    def handle_health(self) -> ApiResponse:
        """健康检查：仅回布尔配置状态，绝不泄露明文 Key、环境变量名或 .env 路径。"""
        configured = bool(self._read_env("DEEPSEEK_API_KEY"))
        base_url = self._read_env("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
        active_provider = self._detect_active_provider(base_url)
        preset = self._PROVIDER_PRESET_MAP.get(active_provider) or self.AI_PROVIDER_PRESETS[0]
        return 200, {
            "ok": True,
            "service": "vibemotion-studio",
            "deepseekConfigured": configured,
            "activeProvider": active_provider,
            "activeProviderName": preset["name"],
        }

    def handle_config_status(self) -> ApiResponse:
        configured = bool(self._read_env("DEEPSEEK_API_KEY"))
        base_url = self._read_env("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
        model = self._read_env("DEEPSEEK_MODEL") or "deepseek-chat"
        active_provider = self._detect_active_provider(base_url)
        return 200, {
            "ok": True,
            "configured": configured,
            "activeProvider": active_provider,
            "baseUrl": base_url,
            "model": model,
            "presets": self.AI_PROVIDER_PRESETS,
            "providers": {
                "deepseek": {
                    "configured": configured,
                    "baseUrl": base_url,
                    "model": model,
                }
            },
        }

    def handle_save_apikey(self, body: dict[str, Any]) -> ApiResponse:
        provider = str(body.get("provider") or "deepseek").strip().lower()
        if provider not in self._PROVIDER_PRESET_MAP:
            supported = " / ".join(p["id"] for p in self.AI_PROVIDER_PRESETS)
            return 400, {"error": f"不支持的服务商「{provider}」，可选：{supported}"}

        preset = self._PROVIDER_PRESET_MAP[provider]
        clear_flag = bool(body.get("clear", False))
        raw_key = str(body.get("apiKey") or "").strip()
        base_url = str(body.get("baseUrl") or "").strip() or str(preset["baseUrl"])
        model = str(body.get("model") or "").strip() or str(preset["defaultModel"])

        if clear_flag:
            self._write_env_updates({"DEEPSEEK_API_KEY": None})
            return 200, {
                "ok": True,
                "saved": True,
                "deepseekConfigured": False,
                "activeProvider": provider,
                "message": "已清除本地密钥配置",
            }

        existing_key = self._read_env("DEEPSEEK_API_KEY")
        if not raw_key and existing_key:
            # 允许在已保存密钥的情况下仅修改模型名或接口地址，无需重复粘贴密钥
            raw_key = existing_key
        elif not raw_key or self._is_placeholder(raw_key):
            return 400, {"error": f"请输入有效的 {preset['name']} API Key（不能为空或占位符）"}

        if any(ch.isspace() for ch in raw_key) or raw_key.startswith(("./", "/", "http://", "https://")) or "127.0.0.1" in raw_key:
            return 400, {"error": "检测到填入的不是有效 API Key（包含空格/换行、命令或本地网址，请确认剪贴板里不是终端命令），请粘贴 AI 平台颁发的真实密钥"}
        if len(raw_key) < 12:
            return 400, {"error": f"API Key 长度过短（仅 {len(raw_key)} 位），请检查是否复制完整"}
        if not base_url or not re.match(r"^https?://[^\s]+$", base_url):
            return 400, {"error": f"服务商「{preset['name']}」的接口地址无效（必须以 http:// 或 https:// 开头）"}
        if not model or not re.match(r"^[a-zA-Z0-9._:/-]{2,80}$", model):
            return 400, {"error": f"模型名称「{model}」格式无效，请选择预设模型或填写合法模型 ID"}

        updates: dict[str, str | None] = {
            "LLM_PROVIDER": provider,
            "DEEPSEEK_API_KEY": raw_key,
            "DEEPSEEK_BASE_URL": base_url.rstrip("/"),
            "DEEPSEEK_MODEL": model,
        }

        try:
            self._write_env_updates(updates)
        except Exception as exc:
            return 500, {"error": f"写入本地配置失败（权限或磁盘异常：{type(exc).__name__}）"}

        return 200, {
            "ok": True,
            "saved": True,
            "deepseekConfigured": True,
            "activeProvider": provider,
            "activeProviderName": preset["name"],
            "model": model,
            "message": f"已保存 {preset['name']}（{model}）配置并立即生效",
        }

    def handle_test_apikey(self, body: dict[str, Any] | None = None) -> ApiResponse:
        """发送一次极简连通性测试：优先测试弹窗当前填写的值，留空则测试已保存配置。"""
        from segment_codegen import call_deepseek_chat

        payload = body or {}
        provider = str(payload.get("provider") or "").strip().lower()
        preset = self._PROVIDER_PRESET_MAP.get(provider)
        raw_key = str(payload.get("apiKey") or "").strip() or None
        base_url = str(payload.get("baseUrl") or "").strip() or (str(preset["baseUrl"]) if preset else None) or None
        model = str(payload.get("model") or "").strip() or (str(preset["defaultModel"]) if preset else None) or None

        if raw_key and (any(ch.isspace() for ch in raw_key) or raw_key.startswith(("./", "/", "http://", "https://"))):
            return 400, {"error": "当前输入框里的内容包含空格或命令字符，不是有效的 API Key，请重新粘贴平台颁发的真实密钥。"}

        try:
            reply = call_deepseek_chat(
                "You are a connectivity test.",
                "Reply with OK only.",
                api_key=raw_key,
                base_url=base_url,
                model=model,
                max_tokens=16,
                temperature=0.0,
                timeout=20,
            )
            return 200, {"ok": True, "message": f"连通性测试通过！模型响应正常（{reply[:24]}）"}
        except MissingApiKeyError:
            return 503, {"error": "尚未填写或保存有效的 API Key，请先粘贴密钥后重试。"}
        except Exception as exc:
            return 400, {"error": str(exc)}

    def handle_themes(self) -> ApiResponse:
        return 200, {"themes": list_visual_themes()}

    # ------------------------------------------------------------------
    # Script Workshop: AI 生成脚本 -> 人类审查 -> 多轮对话修改 -> 确认锁定
    # ------------------------------------------------------------------
    def handle_list_scripts(self) -> ApiResponse:
        base = self.script_store.base_dir
        if not base.exists():
            return 200, {"sessions": []}
        try:
            entries = sorted(base.glob("*.json"))
        except OSError as exc:
            return 500, {"error": f"脚本会话目录读取失败：{exc}"}
        items: list[dict[str, Any]] = []
        for p in entries:
            try:
                items.append(json.loads(p.read_text(encoding="utf-8")))
            except Exception as exc:
                return 500, {"error": f"脚本会话数据损坏：{p.name} ({exc})"}
        items.sort(key=lambda x: int(x.get("updatedAt", 0)), reverse=True)
        return 200, {"sessions": items[:20]}

    def handle_create_script(self, body: dict[str, Any]) -> ApiResponse:
        try:
            session = create_script_session(
                str(body.get("topic") or ""),
                target_duration_sec=int(body.get("targetDurationSec") or 60),
                visual_style=str(body.get("visualStyle") or "deep_space_tech"),
                language=str(body.get("language") or "zh-CN"),
                audience=str(body.get("audience") or "大众知识爱好者"),
                extra_requirements=str(body.get("extraRequirements") or ""),
                store=self.script_store,
                llm_client=self.llm_client,
            )
            return 201, {"session": session}
        except MissingApiKeyError:
            return 503, {"error": "尚未配置模型服务密钥，请先完成服务端密钥配置后重试。"}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"生成视频脚本失败：{exc}"}

    def handle_get_script(self, session_id: str) -> ApiResponse:
        try:
            sid = validate_session_id(session_id)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        session = self.script_store.get(sid)
        if session is None:
            return 404, {"error": f"找不到脚本审查会话：{sid}"}
        return 200, {"session": session}

    def handle_chat_script(self, session_id: str, body: dict[str, Any]) -> ApiResponse:
        try:
            sid = validate_session_id(session_id)
            session = revise_script_with_chat(
                sid,
                str(body.get("message") or ""),
                store=self.script_store,
                llm_client=self.llm_client,
            )
            return 200, {"session": session}
        except MissingApiKeyError:
            return 503, {"error": "尚未配置模型服务密钥，请先完成服务端密钥配置后重试。"}
        except KeyError as exc:
            return 404, {"error": str(exc)}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"对话修改脚本失败：{exc}"}

    def handle_update_script(self, session_id: str, body: dict[str, Any]) -> ApiResponse:
        try:
            sid = validate_session_id(session_id)
            patch_data = body.get("script") if isinstance(body.get("script"), dict) else body
            session = update_script_directly(sid, patch_data, store=self.script_store)
            return 200, {"session": session}
        except KeyError as exc:
            return 404, {"error": str(exc)}
        except ValueError as exc:
            return 400, {"error": str(exc)}

    def handle_delete_script(self, session_id: str) -> ApiResponse:
        """删除脚本审查会话（严格沙箱，防路径穿越）。"""
        try:
            sid = validate_session_id(session_id)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        base = self.script_store.base_dir.resolve()
        target = (base / f"{sid}.json").resolve()
        try:
            target.relative_to(base)
        except ValueError:
            return 400, {"error": f"非法的脚本会话 ID：{session_id!r}"}
        if not target.is_file():
            return 404, {"error": f"找不到脚本审查会话：{sid}"}
        try:
            target.unlink()
        except OSError as exc:
            return 500, {"error": f"删除脚本会话失败：{exc}"}
        return 200, {"ok": True, "deleted": sid}

    def handle_approve_script(self, session_id: str) -> ApiResponse:
        try:
            sid = validate_session_id(session_id)
            session = approve_script_session(sid, store=self.script_store)
            return 200, {"session": session}
        except KeyError as exc:
            return 404, {"error": str(exc)}
        except ValueError as exc:
            return 400, {"error": str(exc)}

    # ------------------------------------------------------------------
    # VibeMotion Segmented Plan / Generate / Regenerate / Stills / Render
    # ------------------------------------------------------------------
    def handle_plan(self, body: dict[str, Any]) -> ApiResponse:
        try:
            topic = str(body.get("topic") or "").strip()
            script_text = str(body.get("scriptText") or "").strip()
            script_session_id = body.get("scriptSessionId")
            if script_session_id and not script_text:
                sid = validate_session_id(str(script_session_id))
                sess = self.script_store.get(sid)
                if sess is None:
                    return 404, {"error": f"找不到关联的脚本会话：{sid}"}
                script_text = str((sess.get("script") or {}).get("fullNarration") or "")
                if not topic:
                    topic = str((sess.get("script") or {}).get("title") or sess.get("topic") or "")

            job = create_vibemotion_plan(
                topic,
                script_text=script_text,
                visual_style=body.get("visualStyle"),
                bgm_id=body.get("bgmId"),
                language=str(body.get("language") or "zh-CN"),
                script_session_id=str(script_session_id) if script_session_id else None,
                store=self.job_store,
                llm_client=self.llm_client,
            )
            return 201, {"job": job}
        except MissingApiKeyError:
            return 503, {"error": "尚未配置模型服务密钥，请先完成服务端密钥配置后重试。"}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"生成分段总纲失败：{exc}"}

    def handle_generate(self, body: dict[str, Any]) -> ApiResponse:
        raw_job_id = str(body.get("jobId") or "").strip()
        try:
            job_id = validate_safe_id(raw_job_id, "job_id")
        except ValueError as exc:
            return 400, {"error": str(exc)}

        try:
            job = self.job_store.get(job_id)
        except Exception as exc:
            return 500, {"error": f"读取任务状态失败：{exc}"}
        if job is None:
            return 404, {"error": f"找不到任务：{job_id}"}

        plan_override = body.get("plan") if isinstance(body.get("plan"), dict) else None
        render_video = bool(body.get("renderVideo", True))
        export_stills = bool(body.get("exportStills", True))

        def _worker() -> None:
            try:
                run_vibemotion_job(
                    job_id,
                    plan_override=plan_override,
                    render_video=render_video,
                    export_stills=export_stills,
                    store=self.job_store,
                    generated_dir=self.generated_dir,
                    remotion_dir=self.remotion_dir,
                    public_dir=self.public_dir,
                    out_dir=self.out_dir,
                    llm_client=self.llm_client,
                    run_tsc=self.run_tsc,
                    run_cmd=self.run_cmd,
                )
            except Exception:
                # run_vibemotion_job 已将失败状态和错误持久化到 JobStore
                pass

        if self.async_jobs:
            job["status"] = "generating"
            job["error"] = None
            if plan_override is not None:
                job["plan"] = plan_override
            self.job_store.save(job)
            t = threading.Thread(target=_worker, name=f"vm-job-{job_id}", daemon=True)
            t.start()
            return 202, {"job": job}

        try:
            completed = run_vibemotion_job(
                job_id,
                plan_override=plan_override,
                render_video=render_video,
                export_stills=export_stills,
                store=self.job_store,
                generated_dir=self.generated_dir,
                remotion_dir=self.remotion_dir,
                public_dir=self.public_dir,
                out_dir=self.out_dir,
                llm_client=self.llm_client,
                run_tsc=self.run_tsc,
                run_cmd=self.run_cmd,
            )
            return 200, {"job": completed}
        except MissingApiKeyError:
            return 503, {"error": "尚未配置模型服务密钥，请先完成服务端密钥配置后重试。"}
        except SegmentGenerationError as exc:
            return 422, {"error": str(exc), "failedSegmentId": exc.segment_id, "diagnostics": exc.diagnostics}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"分段生成执行失败：{exc}"}

    def handle_list_jobs(self) -> ApiResponse:
        base = self.job_store.base_dir
        if not base.exists():
            return 200, {"jobs": []}
        try:
            subs = sorted(base.iterdir())
        except OSError as exc:
            return 500, {"error": f"任务目录读取失败：{exc}"}
        jobs: list[dict[str, Any]] = []
        for sub in subs:
            if not sub.is_dir():
                continue
            jf = sub / "job.json"
            if jf.is_file():
                try:
                    jobs.append(json.loads(jf.read_text(encoding="utf-8")))
                except Exception as exc:
                    return 500, {"error": f"任务状态文件损坏：{sub.name}/job.json ({exc})"}
        jobs.sort(key=lambda j: int(j.get("updatedAt", 0)), reverse=True)
        return 200, {"jobs": jobs[:30]}

    def handle_get_job(self, job_id: str) -> ApiResponse:
        try:
            jid = validate_safe_id(job_id, "job_id")
        except ValueError as exc:
            return 400, {"error": str(exc)}
        try:
            job = self.job_store.get(jid)
        except Exception as exc:
            return 500, {"error": f"读取任务状态失败：{exc}"}
        if job is None:
            return 404, {"error": f"找不到任务：{jid}"}
        return 200, {"job": job}

    def handle_get_stills(self, job_id: str) -> ApiResponse:
        try:
            jid = validate_safe_id(job_id, "job_id")
        except ValueError as exc:
            return 400, {"error": str(exc)}
        try:
            job = self.job_store.get(jid)
        except Exception as exc:
            return 500, {"error": f"读取任务状态失败：{exc}"}
        if job is None:
            return 404, {"error": f"找不到任务：{jid}"}
        return 200, {"jobId": jid, "stills": job.get("stills") or []}

    def resolve_still_file(self, job_id: str, segment_id: str) -> Path | None:
        jid = validate_safe_id(job_id, "job_id")
        sid = validate_safe_id(segment_id, "segment_id")
        stills_root = self.job_store.stills_dir(jid).resolve()
        target = (stills_root / f"{sid}.png").resolve()
        target.relative_to(stills_root)
        return target if target.is_file() else None

    def handle_regenerate_segment(self, job_id: str, segment_id: str, body: dict[str, Any]) -> ApiResponse:
        try:
            jid = validate_safe_id(job_id, "job_id")
            sid = validate_safe_id(segment_id, "segment_id")
            res = regenerate_job_segment(
                jid,
                sid,
                user_notes=str(body.get("notes") or body.get("userNotes") or ""),
                export_stills=bool(body.get("exportStills", True)),
                store=self.job_store,
                generated_dir=self.generated_dir,
                remotion_dir=self.remotion_dir,
                llm_client=self.llm_client,
                run_tsc=self.run_tsc,
                run_cmd=self.run_cmd,
            )
            return 200, res
        except MissingApiKeyError:
            return 503, {"error": "尚未配置模型服务密钥，请先完成服务端密钥配置后重试。"}
        except KeyError as exc:
            return 404, {"error": str(exc)}
        except SegmentGenerationError as exc:
            return 422, {"error": str(exc), "failedSegmentId": exc.segment_id, "diagnostics": exc.diagnostics}
        except ValueError as exc:
            return 400, {"error": str(exc)}
        except Exception as exc:
            return 500, {"error": f"单段重生成失败：{exc}"}

    def handle_render(self, job_id: str, body: dict[str, Any] | None = None) -> ApiResponse:
        try:
            jid = validate_safe_id(job_id, "job_id")
        except ValueError as exc:
            return 400, {"error": str(exc)}
        try:
            job = self.job_store.get(jid)
        except Exception as exc:
            return 500, {"error": f"读取任务状态失败：{exc}"}
        if job is None:
            return 404, {"error": f"找不到任务：{jid}"}
        if not isinstance(job.get("plan"), dict):
            return 500, {"error": f"任务状态文件损坏：{jid}/job.json 缺少分段规划 plan"}
        try:
            out_mp4 = (self.out_dir / f"{jid}.mp4").resolve()
            info = render_job_video(
                jid,
                job["plan"],
                out_mp4,
                remotion_dir=self.remotion_dir,
                run_cmd=self.run_cmd,
            )
            job["outputVideo"] = {**info, "url": f"/api/vibemotion/jobs/{jid}/video"}
            job["status"] = "completed"
            self.job_store.save(job)
            return 200, {"job": job, "video": job["outputVideo"]}
        except Exception as exc:
            return 500, {"error": f"渲染视频失败：{exc}"}

    def resolve_video_file(self, job_id: str) -> Path | None:
        jid = validate_safe_id(job_id, "job_id")
        out_root = self.out_dir.resolve()
        target = (out_root / f"{jid}.mp4").resolve()
        target.relative_to(out_root)
        return target if target.is_file() else None

    def resolve_script_file(self, session_id: str) -> Path | None:
        """脚本会话 JSON 只读下载（严格沙箱，防路径穿越）。"""
        sid = validate_session_id(session_id)
        base = self.script_store.base_dir.resolve()
        target = (base / f"{sid}.json").resolve()
        target.relative_to(base)
        return target if target.is_file() else None
