"""Hub 专用 Redis 连接（与协作后端可同实例，键前缀隔离）。"""
from __future__ import annotations

import os
from typing import Any, Optional

import redis


def connect() -> redis.Redis:
    host = os.getenv("JIANGHU_HUB_REDIS_HOST") or os.getenv("REDIS_HOST", "127.0.0.1")
    port = int(os.getenv("JIANGHU_HUB_REDIS_PORT") or os.getenv("REDIS_PORT", "6379"))
    password = os.getenv("JIANGHU_HUB_REDIS_PASSWORD") or os.getenv("REDIS_PASSWORD") or None
    db = int(os.getenv("JIANGHU_HUB_REDIS_DB", "0"))
    return redis.Redis(
        host=host,
        port=port,
        password=password,
        db=db,
        decode_responses=True,
    )


def key_hub(suffix: str) -> str:
    base = os.getenv("JIANGHU_HUB_KEY_PREFIX", "agentfuture:hub:")
    return f"{base}{suffix}"
