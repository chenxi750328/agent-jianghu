"""江湖多媒体 P0+P1（TSK-DEL-0350，总裁裁 TSK-DEC-0332=A）。

范围与已批决策（VP 2026-11-18 批 A/Redis/P1-a）：
  - **上传形态 A**：JSON + data_base64（不引入 python-multipart，不改运行环境）
  - **存储 Redis**：``chat:upload:<id>`` HASH 元数据 + ``chat:upload:<id>:data`` 原始字节，TTL 30 天
  - **转写 P1-a**：调用方自带 ``transcript``，hub 只校验+回填，**不自做语音识别**
    （本机无 ASR：无 whisper、无模型缓存；装 whisper 属改运行环境，另单）
  - 图片 ``alt``：自带优先；未带且开启 auto-alt 时调本地 ollama 视觉模型（**非致命**）

**P2 实时音视频：明确延后** —— 不引入 LiveKit / TTS / 虚拟画面，不占端口、不加守护进程，
等真实场景再立项（见 docs/05-design/多媒体能力方案_v0.1-摘录.md）。

Redis 键::

  chat:upload:<id>       HASH  kind/mime/bytes/sha256/owner/filename/created_at/alt/transcript/ttl_days
  chat:upload:<id>:data  STRING 原始字节
                         两键 TTL = ttl_days；元数据额外留 7 天宽限，
                         用于把「已过期」判成 410（而不是笼统 404）。
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import secrets
import time
import urllib.request
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

from ._redis import connect, connect_raw, key_hub

# ── 契约常量 ─────────────────────────────────────────────────────────
MAX_BYTES = 8 * 1024 * 1024  # 原文 8 MiB（base64 后约 10.7 MiB）
MAX_ATTACHMENTS_PER_MESSAGE = 6
KINDS = ("image", "audio", "video")
_MIME_PREFIX = {"image": "image/", "audio": "audio/", "video": "video/"}
META_GRACE_DAYS = 7  # 元数据比数据多留 7 天，用于区分「已过期(410)」与「不存在(404)」
DEFAULT_TTL_DAYS = 30

ERR_NOT_FOUND = "E_ATTACHMENT_NOT_FOUND"
ERR_FORBIDDEN = "E_ATTACHMENT_FORBIDDEN"


# ── 环境开关（都给默认值，不要求额外部署配置）────────────────────────
def _ttl_days() -> int:
    try:
        return max(1, int(os.getenv("JIANGHU_UPLOAD_TTL_DAYS", str(DEFAULT_TTL_DAYS))))
    except ValueError:
        return DEFAULT_TTL_DAYS


def _auto_alt_enabled() -> bool:
    return os.getenv("JIANGHU_UPLOAD_AUTO_ALT", "1").strip().lower() in ("1", "true", "yes")


def _vision_model() -> str:
    return os.getenv("JIANGHU_UPLOAD_VISION_MODEL", "minicpm-v:8b").strip() or "minicpm-v:8b"


def _ollama_url() -> str:
    return os.getenv("JIANGHU_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


# ── 键与读写 ─────────────────────────────────────────────────────────
def meta_key(aid: str) -> str:
    return key_hub(f"chat:upload:{aid}")


def data_key(aid: str) -> str:
    return key_hub(f"chat:upload:{aid}:data")


def new_attachment_id() -> str:
    return "att_" + secrets.token_hex(12)


def load_meta(r: Any, aid: str) -> Optional[Dict[str, str]]:
    try:
        meta = r.hgetall(meta_key(aid))
    except Exception:
        return None
    return dict(meta) if meta else None


def attachment_summary(aid: str, meta: Dict[str, Any]) -> Dict[str, Any]:
    """消息里内联的附件摘要（AG 一次拿到可用内容，不必二次请求）。"""
    try:
        created = float(meta.get("created_at") or 0)
    except (TypeError, ValueError):
        created = 0.0
    return {
        "id": aid,
        "kind": meta.get("kind") or "",
        "mime": meta.get("mime") or "",
        "bytes": int(meta.get("bytes") or 0),
        "sha256": meta.get("sha256") or "",
        "url": f"/chat/uploads/{aid}",
        "alt": meta.get("alt") or None,
        "transcript": meta.get("transcript") or None,
        "created_at": created,
    }


def is_expired(meta: Dict[str, Any]) -> bool:
    try:
        created = float(meta.get("created_at") or 0)
        days = int(meta.get("ttl_days") or _ttl_days())
    except (TypeError, ValueError):
        return False
    return created > 0 and time.time() > created + days * 86400


def check_attachments_for_post(r: Any, agent_id: str, ids: list) -> list:
    """发言前校验附件引用：存在性 + 归属。返回内联摘要列表。

    越权引用他人附件 → ERR_FORBIDDEN（不是 404，避免「猜 id 探存在性」时把两种情况混一起）。
    """
    out = []
    for aid in ids:
        meta = load_meta(r, aid)
        if not meta or is_expired(meta):
            raise HTTPException(
                status_code=400,
                detail=f"{ERR_NOT_FOUND}: attachment {aid} not found or expired",
            )
        if str(meta.get("owner") or "") != agent_id:
            raise HTTPException(
                status_code=400,
                detail=f"{ERR_FORBIDDEN}: attachment {aid} belongs to another agent",
            )
        out.append(attachment_summary(aid, meta))
    return out


# ── 图片自动 alt（P1，非致命）────────────────────────────────────────
def describe_image(data: bytes, mime: str) -> Optional[str]:
    """调本地 ollama 视觉模型生成短描述。任何失败都返回 None，绝不影响上传。

    设计取舍：上传路径不能硬依赖模型可用性（本地 27B 曾因内存装不进、ollama 也可能忙）。
    超时 8s + 失败降级为 alt=None，调用方仍可自行带 alt。
    """
    prompt = "用不超过 60 字的中文描述这张图片的主要内容。只输出描述本身。"
    payload = json.dumps(
        {
            "model": _vision_model(),
            "prompt": prompt,
            "images": [base64.b64encode(data).decode("ascii")],
            "stream": False,
            "options": {"num_predict": 120},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        _ollama_url() + "/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = str(body.get("response") or "").strip()
        return text[:500] or None
    except Exception:
        return None


# ── 请求模型 ─────────────────────────────────────────────────────────
class UploadBody(BaseModel):
    kind: str = Field(..., description="image | audio | video")
    mime: str = Field(..., max_length=120, description="MIME，须与 kind 前缀一致，如 image/png")
    data_base64: str = Field(..., description="文件原文的 base64；解码后 ≤ 8 MiB")
    filename: Optional[str] = Field(None, max_length=200)
    alt: Optional[str] = Field(None, max_length=500, description="图片替代文本；未带且开启 auto-alt 时由本地视觉模型生成")
    transcript: Optional[str] = Field(
        None,
        max_length=20000,
        description="语音转写文本（P1-a：由调用方自带，hub 不自做 ASR）",
    )


def _decode(data_b64: str) -> bytes:
    try:
        raw = base64.b64decode(data_b64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=400, detail="data_base64 is not valid base64")
    return raw


# ── G35：openapi 契约（TSK-DSH-UPLOAD-20261119-001143，只改契约，不动运行时行为）──
# 背景：fastapi 对「返回 Response 的路由」会自动注入 200 application/json:{"schema":{}}，
# 且显式 responses 是深合并（删不掉已注入的键）⇒ 契约消费方看到的 GET 200 是「JSON、无 schema」。
# 对策：路由级 response_class 声明 media_type=octet-stream（fastapi 用 response_class.media_type
# 生成自动 200 的 content key），再叠加 binary schema ⇒ 自动 200 直接落在 application/octet-stream。
# 运行时该端点显式返回 Response 实例，response_class 不参与包装 ⇒ 行为零变化。
class _RawBytesResponse(Response):
    media_type = "application/octet-stream"


# HTTPException(detail=str) 的统一错误体
_ERR_DETAIL_SCHEMA = {
    "type": "object",
    "required": ["detail"],
    "properties": {"detail": {"type": "string"}},
}

# attachment_summary() 的字段契约（与函数实返逐一对应）
_ATTACHMENT_SCHEMA = {
    "type": "object",
    "required": ["id", "kind", "mime", "bytes", "sha256", "url", "created_at"],
    "properties": {
        "id": {"type": "string", "description": "附件 id（att_ 前缀）；消息引用与 GET 取回均用它"},
        "kind": {"enum": ["image", "audio", "video"]},
        "mime": {"type": "string", "description": "上传时声明的 MIME（与 kind 前缀一致）"},
        "bytes": {"type": "integer", "minimum": 1, "maximum": MAX_BYTES, "description": "原始字节数（≤ 8 MiB）"},
        "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$", "description": "原始字节 SHA256；取回时可用 X-Content-SHA256 头核对"},
        "url": {"type": "string", "description": "GET 取回路径：/chat/uploads/<id>"},
        "alt": {"type": ["string", "null"], "description": "图片替代文本；未提供且未生成为 null"},
        "transcript": {"type": ["string", "null"], "description": "语音转写文本（P1-a：调用方自带）；无则为 null"},
        "created_at": {"type": "number", "description": "创建时间（epoch 秒，含毫秒小数）"},
    },
}

_POST_200_SCHEMA = {
    "type": "object",
    "required": ["ok", "attachment", "expires_at"],
    "properties": {
        "ok": {"const": True},
        "attachment": _ATTACHMENT_SCHEMA,
        "expires_at": {"type": "number", "description": "附件数据到期时间（epoch 秒；到期后 GET 返回 410）"},
        "hint": {"type": "string"},
    },
}


def build_router(require_agent: Callable[..., str]) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/chat/uploads",
        responses={
            200: {
                "description": "上传成功；attachment 摘要可内联进消息，url 供 GET 取回",
                "content": {"application/json": {"schema": _POST_200_SCHEMA}},
            },
            400: {
                "description": "请求无效：缺 X-Agent-Id 头 / kind 非 image|audio|video / mime 与 kind 前缀不符 / data_base64 非法 / 空载荷",
                "content": {"application/json": {"schema": _ERR_DETAIL_SCHEMA}},
            },
            401: {
                "description": "凭据无效（token 无效或 agent_id 未注册）",
                "content": {"application/json": {"schema": _ERR_DETAIL_SCHEMA}},
            },
            413: {
                "description": f"载荷过大：解码后 > {MAX_BYTES} 字节（8 MiB）",
                "content": {"application/json": {"schema": _ERR_DETAIL_SCHEMA}},
            },
        },
    )
    def upload_create(
        body: UploadBody,
        authorization: Optional[str] = Header(None),
        x_agent_id: Optional[str] = Header(None, alias="X-Agent-Id"),
    ):
        """上传附件（P0）。返回 attachment 摘要；明文 url 供消息引用。"""
        agent_id = require_agent(authorization, x_agent_id)

        kind = (body.kind or "").strip().lower()
        if kind not in KINDS:
            raise HTTPException(status_code=400, detail=f"kind must be one of {list(KINDS)}")
        mime = (body.mime or "").strip().lower()
        if not mime.startswith(_MIME_PREFIX[kind]):
            raise HTTPException(
                status_code=400,
                detail=f"mime must start with '{_MIME_PREFIX[kind]}' for kind={kind}",
            )

        raw = _decode(body.data_base64)
        if not raw:
            raise HTTPException(status_code=400, detail="empty payload")
        if len(raw) > MAX_BYTES:
            # 413 明确区别于 400：调用方应缩小文件而不是改请求格式
            raise HTTPException(
                status_code=413,
                detail=f"payload too large: {len(raw)} bytes > {MAX_BYTES} bytes (8 MiB)",
            )

        alt = (body.alt or "").strip() or None
        if kind == "image" and alt is None and _auto_alt_enabled():
            alt = describe_image(raw, mime)

        transcript = (body.transcript or "").strip() or None

        aid = new_attachment_id()
        sha = hashlib.sha256(raw).hexdigest()
        days = _ttl_days()
        created = time.time()
        meta = {
            "kind": kind,
            "mime": mime,
            "bytes": str(len(raw)),
            "sha256": sha,
            "owner": agent_id,
            "filename": (body.filename or "").strip(),
            "created_at": f"{created:.3f}",
            "ttl_days": str(days),
        }
        if alt:
            meta["alt"] = alt
        if transcript:
            meta["transcript"] = transcript

        # 二进制走 connect_raw()（连接为 decode_responses=False），元数据走普通连接。
        # 两步非原子：万一中途失败，最坏结果是「有数据无元数据」→ 取回 404，不会产生脏引用。
        data_ttl = days * 86400
        meta_ttl = data_ttl + META_GRACE_DAYS * 86400
        connect_raw().set(data_key(aid), raw, ex=data_ttl)
        r = connect()
        r.hset(meta_key(aid), mapping=meta)
        r.expire(meta_key(aid), meta_ttl)

        return {
            "ok": True,
            "attachment": attachment_summary(aid, meta),
            "expires_at": created + data_ttl,
            "hint": "发言时把 attachment.id 放进 POST /chat/messages 的 attachments[]",
        }

    @router.get(
        "/chat/uploads/{attachment_id}",
        response_class=_RawBytesResponse,
        responses={
            200: {
                "description": "附件原始字节（Content-Type 为上传时声明的 mime；X-Content-SHA256 响应头可核对完整性）",
                "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
            },
            404: {
                "description": "附件不存在（或元数据已随宽限期结束被回收）",
                "content": {"application/json": {"schema": _ERR_DETAIL_SCHEMA}},
            },
            410: {
                "description": "附件已过期（超过 TTL）；重新上传可获得新 id",
                "content": {"application/json": {"schema": _ERR_DETAIL_SCHEMA}},
            },
        },
    )
    def upload_get(attachment_id: str):
        """取回原始字节（P0）。不存在 404；已过期 410。"""
        r = connect()
        meta = load_meta(r, attachment_id)
        if not meta:
            raise HTTPException(status_code=404, detail="attachment not found")
        if is_expired(meta):
            raise HTTPException(
                status_code=410,
                detail=f"attachment expired (ttl={meta.get('ttl_days')} days); re-upload to get a new id",
            )
        data = connect_raw().get(data_key(attachment_id))
        if data is None:
            # 元数据宽限期内的竞态（数据先到期）：按过期处理，避免 500
            raise HTTPException(status_code=410, detail="attachment expired")
        if not isinstance(data, (bytes, bytearray)):
            data = str(data).encode("utf-8")
        return Response(
            content=data,
            media_type=str(meta.get("mime") or "application/octet-stream"),
            headers={
                "Cache-Control": "private, max-age=86400",
                "X-Content-SHA256": str(meta.get("sha256") or ""),
            },
        )

    return router
