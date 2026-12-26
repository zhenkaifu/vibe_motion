#!/usr/bin/env python3
"""VibeMotion Studio Web 服务器（纯 VibeMotion 单模式 + BGM 库 + 脚本对话审查）。

已彻底移除所有 Project IP（/api/ip-profiles*、/api/projects*）与声音克隆路由。
"""
from __future__ import annotations

import argparse
import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_DIR = ROOT / "pipeline"
STATIC_DIR = Path(__file__).resolve().parent / "static"

if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from music_library import (  # noqa: E402
    ensure_preset_bgms,
    get_bgm,
    list_bgms,
    resolve_bgm_path,
    save_uploaded_bgm,
    separate_existing_bgm,
)

try:
    from .vibemotion_api import VibeMotionApiHandler
except ImportError:
    from vibemotion_api import VibeMotionApiHandler


class VibeMotionRouter:
    """可独立于 socket 运行的 HTTP 路由器，供 HTTPServer 与单元测试共用。"""

    def __init__(self, api: VibeMotionApiHandler | None = None) -> None:
        self.api = api or VibeMotionApiHandler()

    def dispatch_json(
        self,
        method: str,
        raw_path: str,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        path = unquote(urlparse(raw_path).path).rstrip("/") or "/"
        payload = body or {}

        # 显式确认旧 Project IP / 声音克隆路由已彻底下线（404）
        if path.startswith("/api/ip-profiles") or path.startswith("/api/projects") or path.startswith("/api/voice-clone"):
            return 404, {"error": f"接口已下线：{path}"}
        # 声音克隆相关别名路由同样下线，避免任何克隆入口残留
        if re.match(r"^/api/(voice|voices|voice-clone|voice_clone|clone-voice)(/|$)", path):
            return 404, {"error": f"接口已下线：{path}"}

        # Health, Safe Config & Themes
        if method == "GET" and path == "/api/health":
            return self.api.handle_health()
        if method == "GET" and path == "/api/config/status":
            return self.api.handle_config_status()
        if method in ("PUT", "POST") and path == "/api/config/apikey":
            return self.api.handle_save_apikey(payload)
        if method == "POST" and path == "/api/config/test":
            return self.api.handle_test_apikey(payload)
        if method == "GET" and path == "/api/themes":
            return self.api.handle_themes()

        # Pure BGM Library
        if method == "GET" and path == "/api/bgm":
            try:
                bgms = ensure_preset_bgms()
                return 200, {"bgms": bgms}
            except Exception as exc:
                return 500, {"error": f"加载 BGM 列表失败：{exc}"}
        if method == "POST" and path == "/api/bgm/upload":
            try:
                filename = str(payload.get("filename") or "upload.wav")
                data_b64 = str(payload.get("dataBase64") or "")
                if not data_b64:
                    return 400, {"error": "缺少音频数据 dataBase64"}
                raw_bytes = base64.b64decode(data_b64)
                entry = save_uploaded_bgm(
                    filename,
                    raw_bytes,
                    title=str(payload.get("title") or ""),
                    genre=str(payload.get("genre") or ""),
                    separate_vocals=payload.get("separateVocals"),
                    engine=str(payload.get("engine") or "auto"),
                )
                return 201, {"bgm": entry}
            except ValueError as exc:
                return 400, {"error": str(exc)}
            except Exception as exc:
                return 500, {"error": f"上传 BGM 失败：{exc}"}

        m = re.match(r"^/api/bgm/([^/]+)/separate$", path)
        if m and method == "POST":
            try:
                entry = separate_existing_bgm(m.group(1), engine=str(payload.get("engine") or "auto"))
                return 201, {"bgm": entry}
            except (ValueError, FileNotFoundError) as exc:
                return 400, {"error": str(exc)}
            except Exception as exc:
                return 500, {"error": f"伴奏分离失败：{exc}"}

        m = re.match(r"^/api/bgm/([^/]+)$", path)
        if m and method == "GET":
            entry = get_bgm(m.group(1))
            if entry is None:
                return 404, {"error": f"找不到 BGM：{m.group(1)}"}
            return 200, {"bgm": entry}

        # Script Workshop (AI 生成脚本 -> 人类审查与对话修改 -> 确认锁定)
        if method == "GET" and path == "/api/vibemotion/scripts":
            return self.api.handle_list_scripts()
        if method == "POST" and path == "/api/vibemotion/scripts":
            return self.api.handle_create_script(payload)

        m = re.match(r"^/api/vibemotion/scripts/([^/]+)$", path)
        if m:
            if method == "GET":
                return self.api.handle_get_script(m.group(1))
            if method == "PUT":
                return self.api.handle_update_script(m.group(1), payload)
            if method == "DELETE":
                return self.api.handle_delete_script(m.group(1))

        m = re.match(r"^/api/vibemotion/scripts/([^/]+)/chat$", path)
        if m and method == "POST":
            return self.api.handle_chat_script(m.group(1), payload)

        m = re.match(r"^/api/vibemotion/scripts/([^/]+)/approve$", path)
        if m and method == "POST":
            return self.api.handle_approve_script(m.group(1))

        # VibeMotion Segmented Pipeline
        if method == "POST" and path == "/api/vibemotion/plan":
            return self.api.handle_plan(payload)
        if method == "POST" and path == "/api/vibemotion/generate":
            return self.api.handle_generate(payload)
        if method == "GET" and path == "/api/vibemotion/jobs":
            return self.api.handle_list_jobs()

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)$", path)
        if m and method == "GET":
            return self.api.handle_get_job(m.group(1))

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)/stills$", path)
        if m and method == "GET":
            return self.api.handle_get_stills(m.group(1))

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)/segments/([^/]+)/regenerate$", path)
        if m and method == "POST":
            return self.api.handle_regenerate_segment(m.group(1), m.group(2), payload)

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)/render$", path)
        if m and method == "POST":
            return self.api.handle_render(m.group(1), payload)

        return 404, {"error": f"未找到接口：{method} {path}"}

    def resolve_binary_file(self, raw_path: str) -> tuple[Path | None, str]:
        path = unquote(urlparse(raw_path).path).rstrip("/") or "/"

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)/stills/([^/]+)\.png$", path)
        if m:
            try:
                f = self.api.resolve_still_file(m.group(1), m.group(2))
                return f, "image/png"
            except ValueError:
                return None, ""

        m = re.match(r"^/api/vibemotion/jobs/([^/]+)/video$", path)
        if m:
            try:
                f = self.api.resolve_video_file(m.group(1))
                return f, "video/mp4"
            except ValueError:
                return None, ""

        m = re.match(r"^/api/vibemotion/scripts/([^/]+)/json$", path)
        if m:
            try:
                f = self.api.resolve_script_file(m.group(1))
                return (f, "application/json; charset=utf-8") if f else (None, "")
            except ValueError:
                return None, ""

        m = re.match(r"^/api/bgm/([^/]+)/(audio|original)$", path)
        if m:
            entry = get_bgm(m.group(1))
            if entry:
                f = resolve_bgm_path(entry, prefer_original=(m.group(2) == "original"))
                if f:
                    mime = mimetypes.guess_type(f.name)[0] or "audio/wav"
                    return f, mime
            return None, ""

        # Static assets (support both /static/<file> and /<file>)
        if path == "/":
            rel = "index.html"
        elif path.startswith("/static/"):
            rel = path[len("/static/"):]
        else:
            rel = path.lstrip("/")
        if ".." in Path(rel).parts:
            return None, ""
        candidate = (STATIC_DIR / rel).resolve()
        try:
            candidate.relative_to(STATIC_DIR.resolve())
        except ValueError:
            return None, ""
        if candidate.is_file():
            mime = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            return candidate, mime
        return None, ""


def make_handler(router: VibeMotionRouter) -> type[BaseHTTPRequestHandler]:
    class RequestHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, data: dict[str, Any]) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                return

        def _send_file(self, file_path: Path, mime: str) -> None:
            raw = file_path.read_bytes()
            try:
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                return

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/api/"):
                file_path, mime = router.resolve_binary_file(self.path)
                if file_path is not None:
                    self._send_file(file_path, mime)
                    return
                status, data = router.dispatch_json("GET", self.path)
                self._send_json(status, data)
                return

            file_path, mime = router.resolve_binary_file(self.path)
            if file_path is not None:
                self._send_file(file_path, mime)
                return
            self._send_json(404, {"error": "资源不存在"})

        def do_POST(self) -> None:
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json(400, {"error": f"无效的 JSON 请求体：{exc}"})
                return
            status, data = router.dispatch_json("POST", self.path, body)
            self._send_json(status, data)

        def do_PUT(self) -> None:
            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json(400, {"error": f"无效的 JSON 请求体：{exc}"})
                return
            status, data = router.dispatch_json("PUT", self.path, body)
            self._send_json(status, data)

        def do_DELETE(self) -> None:
            status, data = router.dispatch_json("DELETE", self.path, {})
            self._send_json(status, data)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return RequestHandler


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def run_server(host: str = "127.0.0.1", port: int = 8765) -> None:
    router = VibeMotionRouter()
    server = ReusableThreadingHTTPServer((host, port), make_handler(router))
    print(f"VibeMotion Studio running at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VibeMotion Studio Web Server")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8765")))
    args = parser.parse_args()
    run_server(host=args.host, port=args.port)
