#!/usr/bin/env python3
"""仓库扫描与项目洞察引擎：把本地仓库压缩成结构化的 ProjectBrief。

纯标准库实现，不依赖任何第三方包。核心入口为 ``analyze_repo``。
安全边界：
* 路径必须 resolve 后仍位于调用方显式给定的目录内（拒绝 ``..`` 穿越）；
* 忽略 .git / node_modules / .venv / 隐藏文件 / 密钥文件 / 超大文件；
* 绝不把 .env 等敏感文件的内容写入 ProjectBrief。
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

try:  # 允许作为包导入（pipeline.repo_analyzer）或以脚本方式直接运行
    from ._errors import AnalyzerError  # type: ignore
except Exception:  # pragma: no cover - 无共享模块时走本地定义

    class AnalyzerError(Exception):
        """带稳定 error_code 与中文修复提示的分析异常。"""

        def __init__(self, code: str, message: str, hint: str = "") -> None:
            self.code = code
            self.error_code = code
            self.message = message
            self.hint = hint
            super().__init__(f"[{code}] {message}" if not hint else f"[{code}] {message}（{hint}）")

# --------------------------------------------------------------------------- #
# 常量与消息模板
# --------------------------------------------------------------------------- #
MAX_FILE_BYTES = 1 * 1024 * 1024  # 单文件 > 1MB 直接跳过
MAX_SCAN_DEPTH = 3                # 目录拓扑最大深度
MAX_README_CHARS = 500            # readme_excerpt 上限
MAX_TAGLINE_CHARS = 60            # tagline 上限
MAX_SNIPPET_LINES = 30            # 单段代码片段最大行数
MAX_SNIPPETS = 3                  # 代码片段数量上限

IGNORED_DIRS = frozenset({
    ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
    ".next", ".nuxt", ".cache", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    "target", "coverage", "htmlcov", ".idea", ".vscode", ".tox", ".eggs",
    "site-packages", ".DS_Store",
})
IGNORED_FILE_NAMES = frozenset({".DS_Store", "Thumbs.db", ".env", ".env.local"})
# 密钥 / 私钥类文件名的兜底匹配（避免 .env.*、id_rsa、*_rsa 漏网）
SECRET_NAME_TOKENS = (
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
    "secret", "credential", "private_key", "privatekey",
)
SECRET_SUFFIX_TOKENS = ("_rsa", "_dsa", "_ecdsa", "_ed25519")
IGNORED_FILE_SUFFIXES = (
    ".pem", ".key", ".p12", ".pfx", ".crt", ".csr", ".jks", ".keystore",
    ".pyc", ".pyo", ".so", ".dylib", ".dll", ".exe", ".bin", ".class",
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar",
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".tiff", ".svg",
    ".mp4", ".mov", ".avi", ".mkv", ".webm", ".mp3", ".wav", ".flac", ".ogg", ".m4a",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".sqlite", ".sqlite3", ".db",
)
# 文本源码 / 文档后缀 -> 语言标签
SOURCE_SUFFIX_LANGUAGE = {
    ".py": "python", ".pyi": "python",
    ".ts": "typescript", ".tsx": "tsx", ".mts": "typescript", ".cts": "typescript",
    ".js": "javascript", ".jsx": "jsx", ".mjs": "javascript", ".cjs": "javascript",
    ".java": "java", ".kt": "kotlin", ".kts": "kotlin", ".scala": "scala",
    ".go": "go", ".rs": "rust", ".rb": "ruby", ".php": "php",
    ".c": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".h": "c", ".hpp": "cpp",
    ".cs": "csharp", ".swift": "swift", ".m": "objective-c", ".mm": "objective-c",
    ".sh": "bash", ".bash": "bash", ".zsh": "bash", ".ps1": "powershell",
    ".sql": "sql", ".lua": "lua", ".r": "r", ".pl": "perl", ".dart": "dart",
    ".ex": "elixir", ".exs": "elixir", ".erl": "erlang", ".clj": "clojure",
    ".vue": "vue", ".svelte": "svelte", ".html": "html", ".htm": "html",
    ".css": "css", ".scss": "scss", ".sass": "sass", ".less": "less",
    ".json": "json", ".yaml": "yaml", ".yml": "yaml", ".toml": "toml",
    ".ini": "ini", ".cfg": "ini", ".xml": "xml", ".md": "markdown", ".rst": "rst",
    ".txt": "text", ".tex": "latex", ".proto": "protobuf", ".graphql": "graphql",
}
DOC_SUFFIXES = (".md", ".markdown", ".rst", ".txt", ".adoc")
# 清单/配置类文件名，不应作为「源码片段」入选
MANIFEST_FILENAMES = frozenset({
    "package.json", "pyproject.toml", "requirements.txt", "cargo.toml", "go.mod",
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "tsconfig.json", "composer.json", "gemfile", "pipfile", "setup.py", "setup.cfg",
})
# 纯数据/文档后缀，不进入代码片段候选
NON_CODE_SUFFIXES = frozenset({
    ".json", ".jsonc", ".lock", ".toml", ".ini", ".cfg", ".xml",
    ".yaml", ".yml", ".md", ".markdown", ".rst", ".txt", ".adoc",
    ".env", ".snap", ".csv", ".tsv",
})
# 入口文件 / 高信号文件（小写文件名或中间名片段）
ENTRY_BASENAMES = {
    "main.py", "app.py", "cli.py", "manage.py", "server.py", "__main__.py",
    "index.ts", "index.tsx", "index.js", "index.jsx", "main.ts", "main.jsx",
    "main.go", "main.rs", "lib.rs", "program.cs", "main.java", "app.ts",
    "app.js", "app.tsx", "entry.py", "run.py", "wsgi.py", "asgi.py",
}
HIGH_SIGNAL_NAMES = (
    "cli", "director", "engine", "core", "runner", "pipeline", "scheduler",
    "generator", "builder", "analyzer", "service", "controller", "router",
    "handler", "agent", "orchestrator", "manager", "processor",
)

MESSAGES: dict[str, tuple[str, str]] = {
    "PATH_TRAVERSAL": (
        "检测到路径穿越，已拒绝",
        "请传入仓库根目录的绝对路径，不要用 '..' 访问仓库之外的目录",
    ),
    "PATH_NOT_FOUND": (
        "路径不存在，请检查是否为绝对路径",
        "请确认传入的是本机已存在的绝对路径，例如 /Users/you/projects/demo",
    ),
    "NOT_A_DIRECTORY": (
        "路径不是目录，无法作为仓库扫描",
        "请传入仓库根目录，而不是单个文件",
    ),
    "PERMISSION_DENIED": (
        "路径不可读（权限不足）",
        "请检查该目录的读权限，或改用有权限访问的仓库路径",
    ),
    "NO_READABLE_CONTENT": (
        "未找到可读的 README 或源码文件",
        "请确认仓库中包含 README.md 或至少一个源码文件，且未被忽略名单全部过滤",
    ),
}


def _raise(code: str, *, detail: str = "", hint: str = "") -> "AnalyzerError":
    message, default_hint = MESSAGES.get(
        code, (f"未登记的错误码（{code}）", "请联系维护者登记该错误码的中文诊断")
    )
    if detail:
        message = f"{message}：{detail}"
    return AnalyzerError(code, message, hint or default_hint)


# --------------------------------------------------------------------------- #
# 数据结构
# --------------------------------------------------------------------------- #
@dataclass
class ProjectBrief:
    """仓库洞察结果（可 JSON 序列化）。"""

    name: str
    tagline: str
    tech_stack: list[str] = field(default_factory=list)
    directory_tree: str = ""
    code_snippets: list[dict[str, Any]] = field(default_factory=list)
    readme_excerpt: str = ""
    root: str = ""
    stats: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "tagline": self.tagline,
            "tech_stack": list(self.tech_stack),
            "directory_tree": self.directory_tree,
            "code_snippets": [dict(s) for s in self.code_snippets],
            "readme_excerpt": self.readme_excerpt,
            "root": self.root,
            "stats": dict(self.stats),
        }


# --------------------------------------------------------------------------- #
# 忽略规则与路径安全
# --------------------------------------------------------------------------- #
def _is_ignored(name: str) -> bool:
    """判断文件或目录名是否应被忽略（隐藏文件、密钥、构建产物等）。"""
    if not name:
        return True
    if name in IGNORED_DIRS or name in IGNORED_FILE_NAMES:
        return True
    if name.startswith("."):  # 隐藏文件/目录（.env、.git、.DS_Store、.ssh ...）
        return True
    lower = name.lower()
    if lower in IGNORED_DIRS or lower in IGNORED_FILE_NAMES:
        return True
    if lower.startswith(".env"):  # .env / .env.prod / .env.local ...
        return True
    if lower.endswith(IGNORED_FILE_SUFFIXES):
        return True
    stem = lower.rsplit(".", 1)[0] if "." in lower else lower
    if any(token in lower for token in SECRET_NAME_TOKENS):
        return True
    if stem.endswith(SECRET_SUFFIX_TOKENS):
        return True
    return False


def _is_within(resolved: Path, root: Path) -> bool:
    """判断 ``resolved`` 是否仍落在 ``root`` 之内（含 root 自身）。"""
    try:
        resolved.relative_to(root)
        return True
    except ValueError:
        return False


def _missing_tail(path: Path) -> str:
    """返回路径中第一个不存在的后缀片段，用于错误诊断。"""
    parts = []
    current = path
    while current.name:
        if current.exists():
            break
        parts.append(current.name)
        if current.parent == current:
            break
        current = current.parent
    # parts 是自内向外收集的，逆序还原为路径顺序
    return "/".join(reversed(parts))


def _safe_resolve(path: str, root: "str | Path | None" = None) -> Path:
    """把输入路径解析为绝对路径，并做严格的目录穿越校验。

    参数
    ----
    path: 待解析的仓库路径（通常为绝对路径）。
    root: 显式的安全边界锚点。为 ``None`` 时不设边界（顶层入口允许扫描
        任意绝对路径）；传入锚点时，解析结果（含符号链接真实目标）必须
        落在该锚点之内，否则拒绝为 PATH_TRAVERSAL。

    与旧实现的关键差异
    ------------------
    * 任何含 ``..`` 片段的输入一律拒绝为 PATH_NOT_FOUND（并附路径穿越
      诊断），包括 ``/tmp/repo/../../etc`` 这类绝对路径；
    * 不再以 ``Path.cwd()`` 为默认锚点误伤锚点之外的合法仓库；
    * 传入 ``root`` 时同时校验 ``resolve(strict=True)`` 的真实目标，
      阻断符号链接逃逸。
    """
    if path is None or (isinstance(path, str) and not path.strip()):
        raise _raise("PATH_NOT_FOUND", detail="传入的路径为空")

    raw = os.fspath(path)
    if not isinstance(raw, str):
        raise _raise("PATH_NOT_FOUND", detail="路径必须是字符串")

    # 显式拒绝任何含 '..' 片段的输入（含绝对路径里的穿越），
    # 统一报 PATH_NOT_FOUND 并给出路径穿越诊断。
    if ".." in Path(raw).expanduser().parts:
        raise _raise("PATH_NOT_FOUND", detail=f"疑似路径穿越（含 '..' 片段）：{raw}")

    try:
        resolved = Path(raw).expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise _raise("PATH_NOT_FOUND", detail=f"无法解析路径（{exc}）") from exc

    # 仅当调用方显式给出边界锚点时才做包含性校验；
    # 顶层入口允许扫描任意绝对路径，不能以 cwd 为锚误伤合法仓库。
    if root is not None:
        try:
            anchor = Path(os.fspath(root)).expanduser().resolve(strict=False)
        except (OSError, RuntimeError):  # pragma: no cover
            anchor = resolved

        if not _is_within(resolved, anchor):
            raise _raise(
                "PATH_TRAVERSAL",
                detail=f"路径越出允许的根目录（{anchor}）：{raw}",
            )

        # 符号链接复核：跟随链接查看真实目标是否仍在边界内
        if resolved.exists():
            try:
                real = resolved.resolve(strict=True)
            except (OSError, RuntimeError):
                real = resolved
            if real != resolved and not _is_within(real, anchor):
                raise _raise(
                    "PATH_TRAVERSAL",
                    detail=f"检测到符号链接逃逸出根目录：{raw} -> {real}",
                )

    if not resolved.exists():
        tail = _missing_tail(Path(raw).expanduser().absolute())
        detail = f"路径不存在：{raw}"
        if tail:
            detail += f"（缺失：{tail}）"
        raise _raise("PATH_NOT_FOUND", detail=detail)

    if not resolved.is_dir():
        raise _raise("NOT_A_DIRECTORY", detail=f"{raw} 不是目录")

    if not os.access(resolved, os.R_OK | os.X_OK):
        raise _raise("PERMISSION_DENIED", detail=f"{raw} 不可读")

    return resolved


# --------------------------------------------------------------------------- #
# 文件读取与 manifest 解析
# --------------------------------------------------------------------------- #
def _read_text(
    path: Path,
    *,
    max_bytes: int = MAX_FILE_BYTES,
    root: Path | None = None,
) -> str | None:
    """安全读取文本文件；二进制 / 超限 / 不可读 / 非法 UTF-8 时返回 None。

    传入 ``root`` 时，读取前先做包含性校验：``resolve`` 之后仍必须落在 root
    之内，防止符号链接把仓库外的文件读进 ProjectBrief。
    ``root`` 统一按 ``resolve(strict=False)`` 归一化后再比较，与
    ``_iter_candidate_files`` / ``_find_readme`` 共用同一基准，避免 root 本身
    是符号链接路径（如 /tmp -> /private/tmp）时的越界误判。
    UTF-8 解码失败时回退 GBK / Latin-1，避免 GBK 编码的 README 被静默跳过
    而导致 NO_READABLE_CONTENT 误报。
    """
    try:
        if root is not None:
            try:
                resolved = path.resolve(strict=False)
                anchor = root.resolve(strict=False)
            except (OSError, RuntimeError):
                return None
            if not _is_within(resolved, anchor):
                return None
        stat = path.stat()
    except OSError:
        return None
    if stat.st_size > max_bytes:
        return None
    try:
        with open(path, "rb") as handle:
            data = handle.read(max_bytes + 1)
    except (OSError, PermissionError):
        return None
    if len(data) > max_bytes:
        return None
    if b"\x00" in data:  # 视为二进制
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    # 回退解码：GBK（中文仓库常见）/ Latin-1（永不失败）。仅在解码结果仍像
    # 文本时接受，否则返回 None，防止把二进制垃圾当文档读入。
    for encoding in ("utf-8-sig", "gbk", "latin-1"):
        try:
            text = data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
        if _looks_like_text(text):
            return text
    return None


def _looks_like_text(text: str) -> bool:
    """粗判解码结果是否仍像文本（抑制 Latin-1 把二进制变成乱码）。"""
    if not text:
        return True
    sample = text[:4096].replace("\ufeff", "")
    bad = sum(1 for ch in sample if ord(ch) < 32 and ch not in "\n\r\t\f\v")
    return bad / max(1, len(sample)) < 0.05


def _iter_candidate_files(root: Path, max_files: int) -> Iterable[Path]:
    """按确定顺序遍历仓库内的可读文件，自动跳过忽略名单与超大文件。

    ``os.walk`` 的遍历起点与包含性校验基准统一使用 ``root`` 归一化后的路径，
    保证 root 本身是符号链接时两者同源。
    """
    seen = 0
    visited = 0
    max_visited = max_files * 20  # 防止极端深层目录耗尽预算
    anchor = root.resolve(strict=False)

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        # 原地裁剪目录，阻止进入被忽略目录
        dirnames[:] = sorted(d for d in dirnames if not _is_ignored(d))
        visited += 1
        if visited > max_visited:
            break
        for filename in sorted(filenames):
            if _is_ignored(filename):
                continue
            candidate = current / filename
            try:
                if candidate.is_symlink():
                    # 断链跳过；指向仓库外部的链接同样跳过（防符号链接逃逸）
                    if not candidate.exists():
                        continue
                    if not _is_within(candidate.resolve(strict=True), anchor):
                        continue
                if not candidate.is_file():
                    continue
                size = candidate.stat().st_size
            except (OSError, RuntimeError):
                continue
            if size > MAX_FILE_BYTES:
                continue
            # 先计数再 yield：避免 max_files 上限被突破（off-by-one）
            seen += 1
            yield candidate
            if seen >= max_files:
                return


def _parse_package_json(text: str) -> tuple[str | None, list[str]]:
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return None, []
    if not isinstance(data, dict):
        return None, []
    name = data.get("name") if isinstance(data.get("name"), str) else None
    stack: list[str] = []
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        deps = data.get(key)
        if isinstance(deps, dict):
            for dep in deps.keys():
                if isinstance(dep, str):
                    stack.append(dep)
    return name, stack


def _parse_pyproject_toml(text: str) -> tuple[str | None, list[str]]:
    name = None
    stack: list[str] = []
    try:
        import tomllib  # Python 3.11+
    except Exception:  # pragma: no cover
        tomllib = None
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except Exception:
            data = None
        if isinstance(data, dict):
            project = data.get("project")
            if isinstance(project, dict):
                if isinstance(project.get("name"), str):
                    name = project["name"]
                deps = project.get("dependencies")
                if isinstance(deps, list):
                    stack.extend(_dep_names(deps))
            tool = data.get("tool")
            poetry = tool.get("poetry") if isinstance(tool, dict) else None
            if isinstance(poetry, dict):
                if isinstance(poetry.get("name"), str) and not name:
                    name = poetry["name"]
                deps = poetry.get("dependencies")
                if isinstance(deps, dict):
                    stack.extend(k for k in deps.keys() if k.lower() != "python")
    if name is None:
        match = re.search(r'^\s*name\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if match:
            name = match.group(1)
    return name, stack


def _dep_names(entries: Iterable[Any]) -> list[str]:
    names = []
    for entry in entries:
        if not isinstance(entry, str):
            continue
        match = re.match(r"\s*([A-Za-z0-9_.\-]+)", entry)
        if match:
            names.append(match.group(1))
    return names


def _parse_requirements(text: str) -> list[str]:
    names = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "-")):
            continue
        match = re.match(r"([A-Za-z0-9_.\-]+)", line)
        if match:
            names.append(match.group(1))
    return names


def _parse_cargo_toml(text: str) -> tuple[str | None, list[str]]:
    name = None
    stack: list[str] = []
    try:
        import tomllib
    except Exception:
        tomllib = None
    if tomllib is not None:
        try:
            data = tomllib.loads(text)
        except Exception:
            data = None
        if isinstance(data, dict):
            package = data.get("package")
            if isinstance(package, dict) and isinstance(package.get("name"), str):
                name = package["name"]
            deps = data.get("dependencies")
            if isinstance(deps, dict):
                stack.extend(deps.keys())
    if name is None:
        match = re.search(r'^\s*name\s*=\s*"([^"]+)"', text, re.MULTILINE)
        if match:
            name = match.group(1)
    return name, stack


def _parse_go_mod(text: str) -> tuple[str | None, list[str]]:
    name = None
    stack: list[str] = []
    match = re.search(r"^\s*module\s+(\S+)", text, re.MULTILINE)
    if match:
        name = match.group(1).rstrip("/").split("/")[-1]
    in_require_block = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if in_require_block:
            if line == ")":
                in_require_block = False
                continue
            token = line.split()[0]
            if "/" in token and "." in token.split("/")[0]:
                stack.append(token.rstrip("/").split("/")[-1])
            continue
        if line.startswith("require ("):
            in_require_block = True
            continue
        if line.startswith("require "):
            parts = line.split()
            if len(parts) >= 2:
                stack.append(parts[1].rstrip("/").split("/")[-1])
        elif re.match(r"^[A-Za-z0-9_.\-]+\.[A-Za-z]{2,}/", line):
            token = line.split()[0]
            if "/" in token and "." in token.split("/")[0]:
                stack.append(token.rstrip("/").split("/")[-1])
    return name, stack


def _read_manifest(root: Path) -> dict[str, Any]:
    """解析依赖清单并推断 tech_stack / name / 语言提示。"""
    name: str | None = None
    stack_raw: list[str] = []
    languages: list[str] = []

    anchor = root.resolve(strict=False)

    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not _is_ignored(d))
        current_dir = Path(dirpath)
        try:
            rel_parts = current_dir.resolve(strict=False).relative_to(anchor).parts
        except (ValueError, OSError, RuntimeError):
            # 无法相对化（如 dirpath 与 root 基准不同源）：
            # 整棵子树的读取都会被 _is_within 静默丢弃，此处直接剪枝，避免无声地全树失效
            dirnames[:] = []
            continue
        if len(rel_parts) > 1:
            dirnames[:] = []
        for filename in ("pyproject.toml", "requirements.txt", "package.json",
                         "Cargo.toml", "go.mod"):
            candidate = Path(dirpath) / filename
            if not candidate.is_file():
                continue
            # 传 root 做包含性校验：防止指向仓库外的符号链接 manifest 泄漏仓库外内容
            text = _read_text(candidate, root=root)
            if text is None:
                continue
            stem = candidate.name
            try:
                if stem == "package.json":
                    pkg_name, deps = _parse_package_json(text)
                    name = name or pkg_name
                    stack_raw.extend(deps)
                    languages.append("Node.js")
                elif stem == "pyproject.toml":
                    py_name, deps = _parse_pyproject_toml(text)
                    name = name or py_name
                    stack_raw.extend(deps)
                    languages.append("Python")
                elif stem == "requirements.txt":
                    stack_raw.extend(_parse_requirements(text))
                    languages.append("Python")
                elif stem == "Cargo.toml":
                    rs_name, deps = _parse_cargo_toml(text)
                    name = name or rs_name
                    stack_raw.extend(deps)
                    languages.append("Rust")
                elif stem == "go.mod":
                    go_name, deps = _parse_go_mod(text)
                    name = name or go_name
                    stack_raw.extend(deps)
                    languages.append("Go")
            except Exception:
                continue

    return {"name": name, "deps": stack_raw, "languages": languages}


# --------------------------------------------------------------------------- #
# 文档与代码片段抽取
# --------------------------------------------------------------------------- #
def _first_meaningful_line(text: str) -> str:
    """跳过标题/空行/徽章/代码围栏，取第一行正文作为 tagline 素材。"""
    in_fence = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("#"):  # markdown 标题
            continue
        if line.startswith(("![]", "[![")):  # 徽章
            continue
        if re.match(r"^[\-\*_=]{3,}$", line):
            continue
        if line.startswith(("-", "*", ">")) and len(line) < 4:
            continue
        return line
    return ""


REDACT_PLACEHOLDER = "***REDACTED***"
# 高置信度密钥字面量形态（宁可少脱敏，也不误伤普通代码）
_SECRET_LITERAL_PATTERNS = (
    # OpenAI / Anthropic 等 sk- 前缀密钥
    re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}"),
    # AWS Access Key ID
    re.compile(r"\bAKIA[0-9A-Z]{12,}"),
    # GitHub 个人访问令牌
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}"),
    # Slack token
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    # 私钥块
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
)
# KEY/TOKEN/SECRET/PASSWORD = <长随机值> 形态；值必须有足够熵，避免误伤常量
_SECRET_ASSIGN_RE = re.compile(
    r"""(?ix)
    \b([A-Za-z0-9_]*(?:api[_-]?key|secret|token|password|passwd|pwd|credential)[A-Za-z0-9_]*)
    (\s*[:=]\s*)
    (["']?)([A-Za-z0-9_\-\.\+\/]{16,})\3
    """
)


def _redact_secrets(text: str) -> str:
    """把高置信度密钥字面量替换为占位符，绝不让密钥进入 ProjectBrief。"""
    if not text:
        return text
    for pattern in _SECRET_LITERAL_PATTERNS:
        text = pattern.sub(REDACT_PLACEHOLDER, text)
    text = _SECRET_ASSIGN_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{REDACT_PLACEHOLDER}{m.group(3)}",
        text,
    )
    return text


def _truncate(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


def _tagline_from_readme(text: str) -> str:
    line = _first_meaningful_line(text)
    if not line:
        return ""
    # 去掉行内 markdown 强调标记
    line = re.sub(r"[`*_]", "", line)
    return _truncate(_redact_secrets(line), MAX_TAGLINE_CHARS)


def _readme_excerpt(text: str) -> str:
    # 先脱敏再截断：README 里可能写了示例密钥
    body = _redact_secrets(text).strip()
    if len(body) <= MAX_README_CHARS:
        return body
    return body[: MAX_README_CHARS - 1].rstrip() + "…"


def _is_snippet_candidate(path: Path) -> bool:
    """判断文件是否可作为代码片段候选（排除文档、数据、清单与被忽略文件）。"""
    suffix = path.suffix.lower()
    if suffix not in SOURCE_SUFFIX_LANGUAGE:
        return False
    if suffix in DOC_SUFFIXES:  # 文档不是代码片段
        return False
    if suffix in NON_CODE_SUFFIXES:  # 纯数据/配置不是代码片段
        return False
    if path.name.lower() in MANIFEST_FILENAMES:
        return False
    if _is_ignored(path.name):
        return False
    return True


def _extract_snippets(root: Path, files: list[Path]) -> list[dict[str, Any]]:
    """按启发式打分挑选 1~3 个高信号源码文件并截取片段。"""
    scored: list[tuple[int, str, Path]] = []
    for path in files:
        if not _is_snippet_candidate(path):
            continue
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            continue
        suffix = path.suffix.lower()
        depth = len(rel_parts)
        lower_name = path.name.lower()
        stem = path.stem.lower()
        score = 0
        if lower_name in ENTRY_BASENAMES:
            score += 100
        if stem in ("cli", "main", "app", "index"):
            score += 60
        if any(token in stem for token in HIGH_SIGNAL_NAMES):
            score += 30
        if suffix in (".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs"):
            score += 10
        # 越靠近根的入口文件信号越强
        score += max(0, 20 - depth * 5)
        scored.append((-score, str(path), path))

    scored.sort()
    snippets: list[dict[str, Any]] = []
    for _, _, path in scored:
        if len(snippets) >= MAX_SNIPPETS:
            break
        text = _read_text(path, root=root)
        if text is None:
            continue
        lines = text.splitlines()
        if not lines:
            continue
        snippet_text = _redact_secrets("\n".join(lines[:MAX_SNIPPET_LINES]))
        try:
            filepath = path.relative_to(root).as_posix()
        except ValueError:
            continue
        snippets.append({
            "filepath": filepath,
            "language": SOURCE_SUFFIX_LANGUAGE.get(path.suffix.lower(), "text"),
            "content": snippet_text,
            "line_count": min(len(lines), MAX_SNIPPET_LINES),
        })
    return snippets


def _find_readme(root: Path) -> Path | None:
    """在仓库根查找 README；兜底分支同样受忽略名单、大小与边界校验约束。"""
    candidates = ["README.md", "readme.md", "README.MD", "Readme.md",
                  "README.rst", "README.txt", "README", "readme.txt"]
    anchor = root.resolve(strict=False)
    for name in candidates:
        if _is_ignored(name):
            continue
        candidate = root / name
        try:
            if candidate.is_file() and _is_within(candidate.resolve(strict=True), anchor):
                return candidate
        except (OSError, RuntimeError):
            continue
    # 兜底：小写匹配任意 README*，必须过滤忽略/临时文件/超大文件/越界符号链接
    try:
        entries = sorted(root.iterdir())
    except OSError:
        return None
    for entry in entries:
        if not entry.name.lower().startswith("readme"):
            continue
        if _is_ignored(entry.name):
            continue
        try:
            if not entry.is_file():
                continue
            if not _is_within(entry.resolve(strict=True), anchor):
                continue
            if entry.stat().st_size > MAX_FILE_BYTES:
                continue
        except (OSError, RuntimeError):
            continue
        return entry
    return None


def _build_directory_tree(root: Path, max_depth: int = MAX_SCAN_DEPTH, max_entries: int = 200) -> str:
    """生成深度 ≤ 3 的目录拓扑字符串（跳过忽略名单与超大产物）。"""
    lines: list[str] = [f"{root.name or root}/"]
    count = 0
    visited: set[tuple[int, int]] = set()

    def _identity(path: Path) -> tuple[int, int] | None:
        try:
            stat = path.stat()
        except OSError:
            return None
        return (stat.st_dev, stat.st_ino)

    root_id = _identity(root)
    if root_id is not None:
        visited.add(root_id)

    def walk(current: Path, depth: int, prefix: str) -> None:
        nonlocal count
        if depth > max_depth or count >= max_entries:
            return
        try:
            entries = sorted(current.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except OSError:
            return
        kept: list[Path] = []
        for entry in entries:
            if _is_ignored(entry.name):
                continue
            try:
                if entry.is_file() and entry.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            kept.append(entry)
        for index, entry in enumerate(kept):
            if count >= max_entries:
                return
            is_last = index == len(kept) - 1
            connector = "└── " if is_last else "├── "
            label = entry.name + ("/" if entry.is_dir() else "")
            lines.append(f"{prefix}{connector}{label}")
            count += 1
            if entry.is_dir() and depth < max_depth:
                # 符号链接回环防护：同一真实目录只展开一次
                entry_id = _identity(entry)
                if entry_id is not None and entry_id in visited:
                    continue
                if entry_id is not None:
                    visited.add(entry_id)
                child_prefix = prefix + ("    " if is_last else "│   ")
                walk(entry, depth + 1, child_prefix)

    walk(root, 1, "")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 主函数
# --------------------------------------------------------------------------- #
def _infer_languages_from_files(root: Path, files: list[Path]) -> list[str]:
    """无依赖清单时，按已扫描源码文件的后缀回退推断技术栈标签。

    仅统计忽略名单之外、可作为代码/配置源码的文件（.env、密钥、二进制、
    超大文件早已被 ``_iter_candidate_files`` 过滤）。返回按出现频次降序的
    语言标签列表，最多 5 个。
    """
    counts: dict[str, int] = {}
    for path in files:
        if _is_ignored(path.name):
            continue
        suffix = path.suffix.lower()
        language = SOURCE_SUFFIX_LANGUAGE.get(suffix)
        if not language or language in ("text", "markdown", "rst"):
            continue
        counts[language] = counts.get(language, 0) + 1
    if not counts:
        return []
    ordered = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return [language for language, _ in ordered[:5]]


def _dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if not item:
            continue
        key = item.strip()
        if not key:
            continue
        if key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    return ordered


def analyze_repo(path: str, max_files: int = 200) -> ProjectBrief:
    """扫描本地仓库并返回结构化的 ProjectBrief。

    参数
    ----
    path: 仓库根目录的绝对路径（拒绝 ``..`` 穿越）。
    max_files: 最多扫描的文件数量，超出后停止。

    异常
    ----
    AnalyzerError: 携带 ``code`` / ``error_code`` 与中文诊断。
    """
    if not isinstance(max_files, int) or max_files <= 0:
        raise ValueError("max_files 必须是正整数")

    root = _safe_resolve(path)

    files = list(_iter_candidate_files(root, max_files))

    manifest = _read_manifest(root)
    readme_path = _find_readme(root)
    # 传 root 双保险：即便 _find_readme 已校验，读取时再确认仍在仓库内
    readme_text = _read_text(readme_path, root=root) if readme_path is not None else None

    if readme_text is not None and readme_text.strip():
        tagline = _tagline_from_readme(readme_text)
        excerpt = _readme_excerpt(readme_text)
    else:
        tagline = ""
        excerpt = ""

    snippets = _extract_snippets(root, files)

    if not excerpt and not snippets:
        raise _raise("NO_READABLE_CONTENT", detail=f"目录 {root} 中未发现 README 或可读源码")

    name = manifest.get("name") or root.name or "未命名仓库"

    manifest_stack = _dedupe(manifest.get("languages", []) + manifest.get("deps", []))
    tech_stack = manifest_stack
    # 清单缺失或推断不足（<2 个标签，如仅 go.mod 的仓库）时，用已扫描源码文件
    # 的后缀补足语言标签，避免「有源码但 tech_stack 为空/单薄」的静默降级。
    if sum(1 for item in manifest_stack if item[:1].isalpha()) < 2:
        tech_stack = _dedupe(manifest_stack + _infer_languages_from_files(root, files))
    if not tagline:
        # 无 README 时退化为项目名
        tagline = _truncate(name, MAX_TAGLINE_CHARS)

    return ProjectBrief(
        name=name,
        tagline=tagline,
        tech_stack=tech_stack,
        directory_tree=_build_directory_tree(root),
        code_snippets=snippets,
        readme_excerpt=excerpt,
        root=str(root),
        stats={
            "scanned_files": len(files),
            "max_files": max_files,
            "snippet_count": len(snippets),
            "has_readme": bool(excerpt),
        },
    )


__all__ = ["AnalyzerError", "ProjectBrief", "analyze_repo"]
