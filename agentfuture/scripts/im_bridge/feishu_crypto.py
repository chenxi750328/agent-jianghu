"""飞书事件体解密（Encrypt Key）。可选依赖：pycryptodome。"""
from __future__ import annotations

import base64
import hashlib
import json
from typing import Any


def decrypt_event_body(encrypt_key: str, encrypt_b64: str) -> dict[str, Any]:
    """
    解密飞书开放平台事件中的 encrypt 字段。
    算法与官方示例一致：AES-256-CBC，key=SHA256(encrypt_key)，IV 为密文前 16 字节。
    """
    try:
        from Crypto.Cipher import AES  # type: ignore
    except ImportError as e:
        raise RuntimeError(
            "解密飞书事件需要安装 pycryptodome：pip install pycryptodome"
        ) from e

    key = hashlib.sha256(encrypt_key.encode("utf-8")).digest()
    raw = base64.b64decode(encrypt_b64)
    if len(raw) <= 16:
        raise ValueError("invalid cipher length")
    iv, ct = raw[:16], raw[16:]
    cipher = AES.new(key, AES.MODE_CBC, iv)
    plain = cipher.decrypt(ct)
    pad = plain[-1]
    if pad < 1 or pad > 16:
        raise ValueError("bad padding")
    plain = plain[:-pad]
    return json.loads(plain.decode("utf-8"))
