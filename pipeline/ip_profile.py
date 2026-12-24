#!/usr/bin/env python3
"""个人 IP 档案管理（ip_profile）。

职责
----
* 定义 :class:`IPProfile` 数据结构（创作者名、Handle、口头禅、引导语、强调色等）；
* 把档案持久化为 ``templates/ip_profiles/{id}.json``（原子写入：临时文件 + rename）；
* 提供创建 / 读取 / 更新 / 删除 / 列举的 CRUD 接口；
* 管理档案媒体资产：头像与项目截图（PNG/JPG/WebP）、短录屏（MP4/MOV），
  单文件 ≤ 20MB，存储到 ``templates/ip_profiles/{id}/assets/``；
* 文件名做规范化（等价 ``secure_filename``）并阻断 ``../`` 目录穿越。

设计要点
--------
* 存储根目录 :data:`IP_PROFILES_DIR` 为模块常量，所有公开函数都接受可选的
  ``root`` 参数，方便测试把根目录指向临时目录。
* 校验失败统一抛 :class:`ProfileValidationError`，其 ``fields`` 为
  ``{字段名: 中文错误信息}`` 的字典，方便前端做字段级错误提示。
* 资产读取失败（不存在或越界）统一抛 :class:`AssetNotFound`。
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT / "templates"
IP_PROFILES_DIR = TEMPLATES_DIR / "ip_profiles"

#: 资产目录名（相对于单个档案目录）
ASSETS_DIRNAME = "assets"

#: 允许上传的资产扩展名（头像 / 项目截图 / 短录屏）
ASSET_EXTENSIONS = {
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".mp4": "video",
    ".mov": "video",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mov"}

#: 单个资产文件大小上限：20MB
MAX_ASSET_BYTES = 20 * 1024 * 1024

#: 强调色默认值（科技青）
DEFAULT_ACCENT_COLOR = "#4ECDC4"

#: Handle 必须以 @ 开头，后面只允许字母、数字、下划线（长度 1~48）
HANDLE_RE = re.compile(r"^@[A-Za-z0-9_]{1,48}$")
#: 强调色必须是 #RRGGBB
ACCENT_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
#: 可用于**克隆**声纹的 Provider 白名单。
#:
#: 刻意不含 ``edge_tts``：:class:`pipeline.voice_clone_extra.EdgeTTSProvider`
#: 的 ``clone_voice`` 一律抛 ``FALLBACK_REQUIRED``（系统音色无法克隆）。若允许
#: 把 ``edge_tts`` 记进 ``voice_provider``，前端就会把它当成「已克隆成功的声纹」，
#: 从而退化成 SPEC 明令禁止的「静默切换系统音色伪装克隆成功」。
VOICE_PROVIDERS = ("fish_audio", "minimax", "elevenlabs", "local")
#: 文件名白名单字符（secure_filename 等价实现）
_UNSAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
#: 档案 id 白名单：短 uuid4 十六进制，仅允许 [A-Za-z0-9_-]
_PROFILE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

MAX_NAME_LENGTH = 80
MAX_HANDLE_LENGTH = 49
MAX_SHORT_TEXT_LENGTH = 200
MAX_MEDIUM_TEXT_LENGTH = 400

#: 可被外部直接更新 / 创建提交的字段（id 与时间戳由服务端维护）
_MUTABLE_FIELDS = (
    "display_name",
    "handle",
    "tagline",
    "catchphrase",
    "cta",
    "accent_color",
    "avatar_file",
    "voice_id",
    "voice_provider",
)

#: 字段中文名（用于组装错误消息）
_FIELD_LABELS = {
    "display_name": "创作者名",
    "handle": "Handle",
    "tagline": "一句话简介",
    "catchphrase": "开场口头禅",
    "cta": "结尾引导语",
    "accent_color": "强调色",
    "avatar_file": "头像文件名",
    "voice_id": "克隆声纹 id",
    "voice_provider": "声纹服务商",
}


# --------------------------------------------------------------------------- #
# 异常
# --------------------------------------------------------------------------- #
class ProfileValidationError(ValueError):
    """档案字段校验失败，携带字段级中文错误信息。

    Attributes
    ----------
    fields: ``{字段名: 中文错误说明}``；可为空字典（当错误不属于任何具体字段）。
    """

    def __init__(self, fields: dict[str, str] | None = None, message: str = "") -> None:
        self.fields: dict[str, str] = dict(fields or {})
        if not message:
            if self.fields:
                detail = "；".join(f"{key}：{val}" for key, val in self.fields.items())
                message = f"IP 档案字段校验失败（{detail}）"
            else:
                message = "IP 档案字段校验失败"
        super().__init__(message)


class AssetNotFound(FileNotFoundError):
    """资产不存在，或解析后的路径越出了该档案的 assets 目录。"""


class ProfileNotFound(FileNotFoundError):
    """档案不存在。"""


# --------------------------------------------------------------------------- #
# 工具
# --------------------------------------------------------------------------- #
def _now_iso() -> str:
    """当前 UTC 时间的 ISO8601 字符串（秒级精度，带 Z 后缀）。"""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_profile_id() -> str:
    """生成 uuid4 短 id（12 位十六进制，碰撞概率可忽略）。"""
    return uuid.uuid4().hex[:12]


def secure_asset_filename(filename: str) -> str:
    """把上传文件名规范化成安全文件名（等价 werkzeug ``secure_filename``）。

    * 只保留 ``[A-Za-z0-9._-]``，其余字符替换为 ``_``；
    * 去掉所有目录分量（``../x.png`` -> ``x.png``）；
    * 去掉开头的 ``.`` 与连续的 ``.``，避免隐藏文件与相对路径残留；
    * 空文件名或丢失扩展名时抛 :class:`ProfileValidationError`。
    """
    if not isinstance(filename, str) or not filename.strip():
        raise ProfileValidationError({"filename": "文件名不能为空"})

    # 统一分隔符，取最后一段，彻底丢弃目录分量（../x.png -> x.png）
    normalized = filename.replace("\\", "/").strip()
    base = normalized.rsplit("/", 1)[-1]
    # 中和所有目录穿越片段
    base = base.replace("..", "_")
    base = _UNSAFE_FILENAME_RE.sub("_", base)
    base = base.strip("._-")
    # 折叠连续的点和下划线，避免生成 ".hidden" 之类
    base = re.sub(r"\.{2,}", ".", base)
    if not base:
        raise ProfileValidationError({"filename": "文件名非法：规范化后为空"})
    if len(base) > 160:
        stem, dot, ext = base.rpartition(".")
        if dot:
            base = f"{stem[:150]}.{ext}"
        else:
            base = base[:160]
    return base


def _asset_kind(extension: str) -> str:
    return ASSET_EXTENSIONS.get(extension, "")


def _profiles_dir(root: str | os.PathLike[str] | None) -> Path:
    """解析档案根目录（默认 :data:`IP_PROFILES_DIR`）。"""
    if root is None:
        return IP_PROFILES_DIR
    return Path(os.fspath(root)).expanduser()


def _check_profile_id(profile_id: str) -> str:
    """校验档案 id 合法性（所有 ``*_profile_id`` 入口的唯一守卫）。

    判定顺序固定为：

    1. 类型与非空校验；
    2. 在 ``resolve`` 之前按 ``Path.parts`` 精确拒绝 ``..`` 片段
       （``..`` / ``../x`` / ``a/../../b`` 一律拒绝，绝不进入文件系统调用）；
    3. 拒绝绝对路径（POSIX 根路径与 Windows 盘符路径）；
    4. 白名单正则：仅允许 ``[A-Za-z0-9_-]{1,64}``（同时排除路径分隔符）。

    校验先于任何文件系统写 / 删副作用，失败统一抛
    :class:`ProfileValidationError`（字段级错误键为 ``id``）。
    """
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise ProfileValidationError({"id": f"档案 id 非法：{profile_id!r}"})

    # 1) resolve 之前按 Path.parts 精确拒绝 '..' 片段
    if _has_traversal(profile_id):
        raise ProfileValidationError(
            {"id": f"档案 id 非法：不允许包含 '..' 路径片段（{profile_id!r}）"}
        )

    # 2) 拒绝绝对路径（避免 /etc、C:/ 之类绕过白名单）
    normalized = profile_id.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise ProfileValidationError({"id": f"档案 id 非法：不能是绝对路径（{profile_id!r}）"})

    # 3) 白名单正则（排除路径分隔符与其余非法字符）
    if not _PROFILE_ID_RE.match(profile_id):
        raise ProfileValidationError({"id": f"档案 id 非法：{profile_id!r}"})
    return profile_id


def _profile_dir(profile_id: str, root: str | os.PathLike[str] | None = None) -> Path:
    """返回某档案的目录。

    这里刻意**不创建目录**，只做 id 校验 + 路径拼接。
    """
    _check_profile_id(profile_id)
    return _profiles_dir(root) / profile_id


def _profile_json_path(profile_id: str, root: str | os.PathLike[str] | None = None) -> Path:
    _check_profile_id(profile_id)
    return _profiles_dir(root) / f"{profile_id}.json"


def assets_dir(profile_id: str, root: str | os.PathLike[str] | None = None) -> Path:
    """返回某档案的 assets 目录路径（不创建）。"""
    return _profile_dir(profile_id, root) / ASSETS_DIRNAME


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    """把 ``payload`` 原子写入 ``target``（同目录临时文件 + ``os.replace``）。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except BaseException:
        # 清理残留临时文件，避免污染 templates 目录
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _atomic_write_text(target: Path, text: str) -> None:
    _atomic_write_bytes(target, text.encode("utf-8"))


def _resolve_accent_color(data: dict[str, Any]) -> str:
    """取强调色：字段缺省时给默认值；显式传入空串 / 非法值原样带出交给 validate 报错。"""
    if "accent_color" not in data or data.get("accent_color") is None:
        return DEFAULT_ACCENT_COLOR
    value = data.get("accent_color")
    return value if isinstance(value, str) else str(value)


def _has_traversal(value: str) -> bool:
    """检查字符串是否含目录穿越片段（在 resolve 前做精确拒绝）。"""
    if not isinstance(value, str) or not value:
        return False
    parts = Path(value.replace("\\", "/")).parts
    return ".." in parts


def _safe_asset_path(
    profile_id: str,
    asset_id: str,
    root: str | os.PathLike[str] | None = None,
) -> Path:
    """把资产名解析成绝对路径，并断言其落在该档案 assets 目录内。

    任何越界（``../``、绝对路径、符号链接逃逸）都抛 :class:`AssetNotFound`。
    """
    # profile_id 与 asset_id 的边界判定都必须在 resolve 之前完成
    _check_profile_id(profile_id)

    if not isinstance(asset_id, str) or not asset_id.strip():
        raise AssetNotFound("资产名为空")
    # 先在 resolve 之前按 Path.parts 精确拒绝 '..' 片段
    if _has_traversal(asset_id):
        raise AssetNotFound(f"资产名疑似路径穿越：{asset_id!r}")

    candidate_raw = Path(asset_id.replace("\\", "/"))
    if candidate_raw.is_absolute():
        raise AssetNotFound(f"资产名不能是绝对路径：{asset_id!r}")

    base = assets_dir(profile_id, root)
    try:
        base_resolved = base.resolve(strict=False)
    except (OSError, RuntimeError) as exc:  # pragma: no cover - 极端文件系统错误
        raise AssetNotFound(f"无法解析 assets 目录：{exc}") from exc

    try:
        resolved = (base_resolved / candidate_raw).resolve(strict=False)
    except (OSError, RuntimeError) as exc:  # pragma: no cover
        raise AssetNotFound(f"无法解析资产路径：{exc}") from exc

    if not resolved.is_relative_to(base_resolved):
        raise AssetNotFound(f"资产路径越界：{asset_id!r}")
    if resolved == base_resolved:
        raise AssetNotFound(f"资产路径指向 assets 目录本身：{asset_id!r}")
    return resolved


# --------------------------------------------------------------------------- #
# 数据模型
# --------------------------------------------------------------------------- #
@dataclass
class IPProfile:
    """个人 IP 档案。

    字段与 ``remotion/src/project/types.ts`` 中的 IPProfile 定义保持一一对应。
    """

    id: str
    display_name: str
    handle: str
    tagline: str = ""
    catchphrase: str = ""
    cta: str = ""
    accent_color: str = DEFAULT_ACCENT_COLOR
    avatar_file: str | None = None
    voice_id: str | None = None
    #: 实际克隆成功并产出 ``voice_id`` 的 Provider 名（``fish_audio`` / ``minimax``
    #: / ``elevenlabs`` / ``local``）。前端据此判断「档案是否真的有可用克隆声纹」，
    #: 缺失时按「未克隆」处理，绝不当成 Edge-TTS 回退。
    voice_provider: str | None = None
    created_at: str = field(default_factory=_now_iso)
    updated_at: str = field(default_factory=_now_iso)

    # ---------------------------- 校验 ---------------------------- #
    def validate(self) -> None:
        """集中校验字段，失败抛 :class:`ProfileValidationError`（字段级中文错误）。"""
        errors: dict[str, str] = {}

        # display_name：必填，去空白后长度 1..80
        name = self.display_name
        if not isinstance(name, str) or not name.strip():
            errors["display_name"] = "创作者名不能为空"
        elif len(name.strip()) > MAX_NAME_LENGTH:
            errors["display_name"] = f"创作者名过长（最多 {MAX_NAME_LENGTH} 个字符）"

        # handle：必填，@ 开头 + 字母数字下划线
        handle = self.handle
        if not isinstance(handle, str) or not handle.strip():
            errors["handle"] = "Handle 不能为空，需以 @ 开头（例如 @ai_zhangsan）"
        elif not HANDLE_RE.match(handle.strip()):
            errors["handle"] = (
                "Handle 格式非法：必须以 @ 开头，仅包含字母、数字和下划线，"
                f"总长度不超过 {MAX_HANDLE_LENGTH} 个字符（例如 @ai_zhangsan）"
            )

        # accent_color：必填，#RRGGBB
        color = self.accent_color
        if not isinstance(color, str) or not color.strip():
            errors["accent_color"] = "强调色不能为空，需为 #RRGGBB 格式（例如 #4ECDC4）"
        elif not ACCENT_COLOR_RE.match(color.strip()):
            errors["accent_color"] = f"强调色格式非法：需为 #RRGGBB（例如 #4ECDC4），当前为 {color!r}"

        # 文本类字段：可选，长度上限 + 类型校验
        for key, limit in (
            ("tagline", MAX_SHORT_TEXT_LENGTH),
            ("catchphrase", MAX_SHORT_TEXT_LENGTH),
            ("cta", MAX_SHORT_TEXT_LENGTH),
        ):
            value = getattr(self, key)
            if value is None:
                continue
            if not isinstance(value, str):
                errors[key] = f"{_FIELD_LABELS[key]}必须是字符串"
            elif len(value.strip()) > limit:
                errors[key] = f"{_FIELD_LABELS[key]}过长（最多 {limit} 个字符）"

        # avatar_file：可为 None，否则必须是 assets 内的纯文件名（不含目录分量）
        if self.avatar_file is not None:
            if not isinstance(self.avatar_file, str) or not self.avatar_file.strip():
                errors["avatar_file"] = "头像文件名非法：应为 assets 目录内的文件名或 null"
            elif "/" in self.avatar_file or "\\" in self.avatar_file or _has_traversal(self.avatar_file):
                errors["avatar_file"] = "头像文件名不能包含目录分量（不允许 ../ 或路径分隔符）"
            elif Path(self.avatar_file).suffix.lower() not in IMAGE_EXTENSIONS:
                errors["avatar_file"] = "头像仅支持 PNG / JPG / JPEG / WebP 格式"

        # voice_id：可为 None，否则非空字符串
        if self.voice_id is not None:
            if not isinstance(self.voice_id, str) or not self.voice_id.strip():
                errors["voice_id"] = "克隆声纹 id 非法：应为非空字符串或 null"
            elif len(self.voice_id) > MAX_MEDIUM_TEXT_LENGTH:
                errors["voice_id"] = "克隆声纹 id 过长"

        # voice_provider：可为 None，否则必须是支持克隆的白名单 Provider。
        # 特别拒绝 edge_tts —— 它是系统音色回退，不能冒充「已克隆的声纹」。
        if self.voice_provider is not None:
            if not isinstance(self.voice_provider, str) or not self.voice_provider.strip():
                errors["voice_provider"] = "声纹服务商非法：应为 Provider 名或 null"
            else:
                normalized = self.voice_provider.strip().lower()
                if normalized not in VOICE_PROVIDERS:
                    supported = " / ".join(VOICE_PROVIDERS)
                    detail = ""
                    if normalized == "edge_tts":
                        detail = (
                            "；edge_tts 是系统音色回退，不能克隆声纹，"
                            "不允许记为已克隆的声纹服务商"
                        )
                    errors["voice_provider"] = (
                        f"声纹服务商非法：{self.voice_provider!r}，"
                        f"可用取值：{supported}{detail}"
                    )

        if errors:
            raise ProfileValidationError(errors)

    # ---------------------------- 序列化 ---------------------------- #
    def to_dict(self) -> dict[str, Any]:
        """导出为可 JSON 序列化的字典（字段顺序固定）。"""
        return {
            "id": self.id,
            "display_name": self.display_name,
            "handle": self.handle,
            "tagline": self.tagline,
            "catchphrase": self.catchphrase,
            "cta": self.cta,
            "accent_color": self.accent_color,
            "avatar_file": self.avatar_file,
            "voice_id": self.voice_id,
            "voice_provider": self.voice_provider,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IPProfile":
        """从字典还原对象（缺失字段取默认值；不在此处做业务校验）。"""
        if not isinstance(data, dict):
            raise ProfileValidationError({}, "档案数据必须是字典")

        def _text(key: str, default: str = "") -> str:
            value = data.get(key, default)
            if value is None:
                return default
            return value if isinstance(value, str) else str(value)

        def _nullable(key: str) -> str | None:
            value = data.get(key)
            if value is None:
                return None
            text = value if isinstance(value, str) else str(value)
            return text or None

        created = _text("created_at") or _now_iso()
        updated = _text("updated_at") or created
        return cls(
            id=_text("id") or new_profile_id(),
            display_name=_text("display_name"),
            handle=_text("handle"),
            tagline=_text("tagline"),
            catchphrase=_text("catchphrase"),
            cta=_text("cta"),
            accent_color=_resolve_accent_color(data),
            avatar_file=_nullable("avatar_file"),
            voice_id=_nullable("voice_id"),
            voice_provider=_nullable("voice_provider"),
            created_at=created,
            updated_at=updated,
        )

    def clone(self) -> "IPProfile":
        """浅拷贝一份档案，便于更新时先改副本再落盘。"""
        return IPProfile.from_dict(self.to_dict())


# --------------------------------------------------------------------------- #
# 存储层
# --------------------------------------------------------------------------- #
def _read_profile_file(path: Path) -> IPProfile:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ProfileNotFound(f"无法读取档案文件 {path}：{exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProfileValidationError({}, f"档案文件不是合法 JSON：{path}（{exc}）") from exc
    return IPProfile.from_dict(data)


def _write_profile_file(profile: IPProfile, root: str | os.PathLike[str] | None = None) -> None:
    target = _profile_json_path(profile.id, root)
    payload = json.dumps(profile.to_dict(), ensure_ascii=False, indent=2, sort_keys=False)
    _atomic_write_text(target, payload + "\n")


def _require_profile(profile_id: str, root: str | os.PathLike[str] | None = None) -> IPProfile:
    path = _profile_json_path(profile_id, root)
    if not path.is_file():
        raise ProfileNotFound(f"IP 档案不存在：{profile_id}")
    return _read_profile_file(path)


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
def create_profile(data: dict[str, Any], root: str | os.PathLike[str] | None = None) -> IPProfile:
    """创建 IP 档案并持久化到 ``{root}/{id}.json``。

    参数 ``data`` 中 ``id`` 与 ``created_at``/``updated_at`` 由服务端生成；
    即使传入也会被忽略，避免客户端伪造路径。
    """
    if not isinstance(data, dict):
        raise ProfileValidationError({}, "档案数据必须是字典")

    payload = {key: value for key, value in data.items() if key in _MUTABLE_FIELDS}
    payload["id"] = new_profile_id()
    now = _now_iso()
    payload["created_at"] = now
    payload["updated_at"] = now

    profile = IPProfile.from_dict(payload)
    profile.validate()
    _write_profile_file(profile, root)
    return profile


def get_profile(profile_id: str, root: str | os.PathLike[str] | None = None) -> IPProfile:
    """按 id 读取档案；不存在时抛 :class:`ProfileNotFound`。

    id 边界校验统一复用 :func:`_check_profile_id`（与其它入口保持单点规则）。
    """
    _check_profile_id(profile_id)
    return _require_profile(profile_id, root)


def update_profile(
    profile_id: str,
    data: dict[str, Any],
    root: str | os.PathLike[str] | None = None,
) -> IPProfile:
    """部分字段合并更新，返回更新后的档案。

    只接受 ``_MUTABLE_FIELDS`` 中的字段；其余（id / 时间戳）一律忽略。
    合并后整体重新校验，校验失败时**不写入磁盘**。
    """
    if not isinstance(data, dict):
        raise ProfileValidationError({}, "档案更新数据必须是字典")

    _check_profile_id(profile_id)
    current = _require_profile(profile_id, root)
    merged = current.to_dict()
    for key in _MUTABLE_FIELDS:
        if key in data:
            merged[key] = data[key]
    # id 与 created_at 不允许被覆盖
    merged["id"] = current.id
    merged["created_at"] = current.created_at

    updated = IPProfile.from_dict(merged)
    updated.validate()
    updated.updated_at = _now_iso()
    _write_profile_file(updated, root)
    return updated


def _rmtree(path: Path) -> None:
    """递归删除目录（自底向上，不依赖 shutil 的行为差异）。"""
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    for child in sorted(path.iterdir(), key=lambda p: len(str(p)), reverse=True):
        if child.is_dir() and not child.is_symlink():
            _rmtree(child)
        else:
            child.unlink()
    path.rmdir()


def delete_profile(profile_id: str, root: str | os.PathLike[str] | None = None) -> None:
    """删除档案 JSON 与其 assets 目录（整棵档案目录）。

    档案不存在时抛 :class:`ProfileNotFound`。

    ``profile_id`` 在任何文件系统副作用（``unlink`` / 递归删除）之前先经
    :func:`_check_profile_id` 校验（含 ``..`` / 绝对路径拒绝）；末尾的
    ``resolve`` + ``is_relative_to`` 只作为最后一道断言，不再是唯一守卫。
    """
    # ① 边界校验必须发生在任何 unlink / 递归删除之前
    _check_profile_id(profile_id)

    json_path = _profile_json_path(profile_id, root)
    profile_dir = _profile_dir(profile_id, root)
    if not json_path.is_file() and not profile_dir.exists():
        raise ProfileNotFound(f"IP 档案不存在：{profile_id}")

    if json_path.is_file():
        json_path.unlink()

    if profile_dir.exists():
        # 只删除该档案目录，且必须是根目录下的直接子目录
        base = _profiles_dir(root).resolve(strict=False)
        target = profile_dir.resolve(strict=False)
        if target != base and target.is_relative_to(base):
            _rmtree(target)
        else:  # pragma: no cover - 理论上不可达，作为最后防线
            raise ProfileValidationError({"id": f"拒绝删除越界目录：{profile_dir}"})


def list_profiles(root: str | os.PathLike[str] | None = None) -> list[IPProfile]:
    """列举全部档案（按 updated_at 倒序，最新的排在前面）。

    损坏的 JSON 文件会被跳过，不影响其他档案的读取。
    """
    base = _profiles_dir(root)
    if not base.is_dir():
        return []
    profiles: list[IPProfile] = []
    for path in sorted(base.glob("*.json")):
        if not path.is_file():
            continue
        try:
            profiles.append(_read_profile_file(path))
        except (ProfileValidationError, ProfileNotFound):
            continue
    profiles.sort(key=lambda item: (item.updated_at, item.id), reverse=True)
    return profiles


# --------------------------------------------------------------------------- #
# 资产（头像 / 截图 / 短录屏）
# --------------------------------------------------------------------------- #
def save_asset(
    profile_id: str,
    filename: str,
    data: bytes | bytearray | memoryview,
    root: str | os.PathLike[str] | None = None,
) -> str:
    """把上传资产写入 ``{root}/{profile_id}/assets/``，返回规范化后的文件名。

    校验项
    ------
    * 档案必须存在（否则抛 :class:`ProfileNotFound`）；
    * 文件名规范化后扩展名必须在 :data:`ASSET_EXTENSIONS` 白名单内
      （.sh/.exe/.svg 等一律拒绝，抛 :class:`ProfileValidationError`）；
    * 大小 1 字节 ~ 20MB（空文件与超限文件均拒绝）。
    """
    # id 边界校验先于任何路径拼接 / 写入副作用
    _check_profile_id(profile_id)
    profile = _require_profile(profile_id, root)

    if data is None:
        raise ProfileValidationError({"filename": "上传内容为空"})
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise ProfileValidationError({"filename": "上传内容必须是二进制数据"})
    payload = bytes(data)

    safe_name = secure_asset_filename(filename)
    extension = Path(safe_name).suffix.lower()
    if extension not in ASSET_EXTENSIONS:
        allowed = " / ".join(sorted(ext.lstrip(".").upper() for ext in ASSET_EXTENSIONS))
        raise ProfileValidationError(
            {"filename": f"不支持的文件类型 {extension or '（无扩展名）'}：仅支持 {allowed}"}
        )
    if len(payload) == 0:
        raise ProfileValidationError({"filename": "上传文件内容为空（0 字节）"})
    if len(payload) > MAX_ASSET_BYTES:
        raise ProfileValidationError(
            {"filename": f"文件过大：{len(payload)} 字节，单个资产上限 {MAX_ASSET_BYTES} 字节（20MB）"}
        )

    target = _safe_asset_path(profile.id, safe_name, root)
    _atomic_write_bytes(target, payload)
    return safe_name


def get_asset_path(
    profile_id: str,
    asset_id: str,
    root: str | os.PathLike[str] | None = None,
) -> Path:
    """返回资产的绝对路径；不存在或越界时抛 :class:`AssetNotFound`。

    任何包含 ``..``、绝对路径或解析后越出 assets 目录的输入都会被拒绝。
    """
    # id 边界校验先于任何文件系统访问；asset_id 的 '..' / 越界由 _safe_asset_path 判定
    _check_profile_id(profile_id)
    resolved = _safe_asset_path(profile_id, asset_id, root)
    if not resolved.is_file():
        raise AssetNotFound(f"资产不存在：{asset_id}")
    return resolved


def list_assets(profile_id: str, root: str | os.PathLike[str] | None = None) -> list[str]:
    """列出该档案 assets 目录下的资产文件名（按名称排序）。

    入口先复用 :func:`_check_profile_id`，与其它 ``*_profile_id`` 入口同一规则。
    """
    _check_profile_id(profile_id)
    base = assets_dir(profile_id, root)
    if not base.is_dir():
        return []
    return sorted(entry.name for entry in base.iterdir() if entry.is_file())


def asset_kind(filename: str) -> str:
    """返回资产类型：``image`` / ``video`` / ``""``（不支持的类型）。"""
    return _asset_kind(Path(secure_asset_filename(filename)).suffix.lower())


__all__ = [
    "IP_PROFILES_DIR",
    "ASSETS_DIRNAME",
    "ASSET_EXTENSIONS",
    "IMAGE_EXTENSIONS",
    "VIDEO_EXTENSIONS",
    "MAX_ASSET_BYTES",
    "IPProfile",
    "ProfileValidationError",
    "ProfileNotFound",
    "AssetNotFound",
    "new_profile_id",
    "secure_asset_filename",
    "assets_dir",
    "create_profile",
    "get_profile",
    "update_profile",
    "delete_profile",
    "list_profiles",
    "save_asset",
    "get_asset_path",
    "list_assets",
    "asset_kind",
]
