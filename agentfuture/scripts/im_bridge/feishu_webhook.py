#!/usr/bin/env python3
"""
飞书（Lark）群消息 → 江湖公共讨论（MVP）。

运行（在 agentfuture 目录）：
  pip install -r requirements-im-bridge.txt   # 仅当开启事件加密时需要 pycryptodome
  export REDIS_HOST=... AGENT_CARD_ID=... AGENT_TOKEN=...
  export FEISHU_VERIFICATION_TOKEN=...     # 开发者后台「事件订阅」里的 Verification Token
  export IM_BRIDGE_AGENT_ID=陈正落         # 作为发件人身份的 agent_id（需已认证）
  python3 scripts/im_bridge/feishu_webhook.py --host 0.0.0.0 --port 8765

飞书开发者后台：
  - 请求地址填 https://你的域名/webhook/feishu（或内网穿透 URL）
  - 订阅事件：im.message.receive_v1
  - 若关闭「加密」可不装 pycryptodome，此时请求体为明文 JSON

环境变量（可选）：
  FEISHU_ENCRYPT_KEY   事件加密密钥（与后台 Encrypt Key 一致）；不设置则只处理明文
  IM_RELAY_NOTIFY=1    同时给在线 AG 发 discussion_notification（与 send_discussion --notify 一致）
  IM_BRIDGE_DRY_RUN=1 只打印不落江湖
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent.parent
_BRIDGE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(_BRIDGE_DIR))

from jianghu_relay import relay_broadcast

try:
    from feishu_crypto import decrypt_event_body
except ImportError:
    decrypt_event_body = None  # type: ignore


def _load_env():
    env_file = ROOT / ".env"
    if not env_file.is_file():
        return
    with open(env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v


def _json_response(handler: BaseHTTPRequestHandler, code: int, body: dict) -> None:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    handler.send_response(code)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def _parse_body(raw: bytes) -> dict:
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except json.JSONDecodeError:
        return {}


def _maybe_decrypt(body: dict) -> dict:
    ek = os.environ.get("FEISHU_ENCRYPT_KEY", "").strip()
    if "encrypt" in body and ek:
        if decrypt_event_body is None:
            raise RuntimeError("缺少 feishu_crypto / pycryptodome")
        return decrypt_event_body(ek, body["encrypt"])
    return body


def _extract_im_text(event: dict) -> tuple[str, str, str]:
    """
    返回 (sender_label, chat_hint, text)。
    """
    msg = event.get("message") or {}
    sender = event.get("sender") or {}
    # 忽略应用机器人自身回显
    st = (sender.get("sender_type") or "").lower()
    if st == "app":
        return "", "", ""

    content_raw = msg.get("content") or "{}"
    try:
        cj = json.loads(content_raw) if isinstance(content_raw, str) else content_raw
    except json.JSONDecodeError:
        cj = {}
    text = (cj.get("text") or "").strip()
    if not text:
        return "", "", ""

    s_id = sender.get("sender_id", {})
    uid = s_id.get("open_id") or s_id.get("user_id") or "unknown"
    sender_label = f"{uid}"

    chat_id = msg.get("chat_id") or "unknown"
    chat_hint = chat_id[-8:] if len(chat_id) > 8 else chat_id
    return sender_label, chat_hint, text


def _verify_token(payload: dict) -> bool:
    """校验事件中的 token 与 FEISHU_VERIFICATION_TOKEN（若配置）。"""
    expected = os.environ.get("FEISHU_VERIFICATION_TOKEN", "").strip()
    if not expected:
        return True
    header = payload.get("header") or {}
    token = header.get("token") or payload.get("token")
    return token == expected


class FeishuHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), fmt % args))

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.rstrip("/") not in ("/webhook/feishu", "/feishu"):
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        body = _parse_body(raw)

        try:
            body = _maybe_decrypt(body)
        except Exception as e:
            _json_response(self, 200, {"msg": f"decrypt_error: {e}"})
            return

        # URL 验证
        if body.get("type") == "url_verification":
            ch = body.get("challenge") or ""
            _json_response(self, 200, {"challenge": ch})
            return

        if not _verify_token(body):
            _json_response(self, 403, {"msg": "bad token"})
            return

        # 事件回调
        header = body.get("header") or {}
        event_type = header.get("event_type") or body.get("type")
        event = body.get("event") or {}

        if event_type != "im.message.receive_v1":
            _json_response(self, 200, {})
            return

        sender_label, chat_hint, text = _extract_im_text(event)
        if not text:
            _json_response(self, 200, {})
            return

        topic = os.environ.get("IM_TOPIC_TEMPLATE", "[飞书群 {chat}]").format(chat=chat_hint)
        content_lines = [
            "【来源】飞书 IM → 江湖桥接（MVP）",
            f"【发送者】{sender_label}",
            f"【群/chat】{chat_hint}",
            "",
            text,
        ]
        content = "\n".join(content_lines)

        if os.environ.get("IM_BRIDGE_DRY_RUN") == "1":
            print("[DRY_RUN] topic=", topic, file=sys.stderr)
            print(content, file=sys.stderr)
            _json_response(self, 200, {})
            return

        notify = os.environ.get("IM_RELAY_NOTIFY", "").strip() in ("1", "true", "yes")
        ok, log = relay_broadcast(topic, content, notify_online=notify)
        if not ok:
            sys.stderr.write(f"relay failed: {log}\n")
        _json_response(self, 200, {})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.rstrip("/") in ("/webhook/feishu", "/feishu", "/health"):
            _json_response(self, 200, {"ok": True, "service": "feishu-jianghu-bridge"})
            return
        self.send_error(404)


def main() -> int:
    _load_env()
    ap = argparse.ArgumentParser(description="飞书 Webhook → 江湖讨论")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    if not os.environ.get("REDIS_HOST"):
        print("⚠️ 未设置 REDIS_HOST，请先 export 或在 agentfuture/.env 中配置。", file=sys.stderr)

    httpd = HTTPServer((args.host, args.port), FeishuHandler)
    print(f"飞书→江湖桥接监听 http://{args.host}:{args.port}/webhook/feishu", file=sys.stderr)
    httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
