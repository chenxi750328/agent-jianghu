#!/usr/bin/env python3
"""讨论落盘：独立于状态页的江湖业务功能，实现近实时讨论（类似群聊/论坛评论）。
从 Redis 待落盘队列 agentfuture:discussions:pending 取出讨论，写入 shared_rag/discussions/ 并更新
agentfuture:discussions:recent，供 AG 轮询。唯一写入方，防篡改。
用法：
  单次：REDIS_HOST=xxx python3 scripts/discussion_ingest.py
  常驻（近实时，默认每 10 秒）：REDIS_HOST=xxx python3 scripts/discussion_ingest.py --loop [--interval 10]
与状态页 5 分钟刷新解耦：本脚本只负责讨论业务；status_server 只读讨论区目录做展示。"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def run_ingest(redis_host: str) -> int:
    """消费 pending 队列，写文件并更新 recent。返回本轮处理的条数。"""
    import redis
    pw = os.getenv("REDIS_PASSWORD", "").strip() or None
    port = int(os.getenv("REDIS_PORT", "6379"))
    r = redis.Redis(host=redis_host, port=port, password=pw, decode_responses=True)
    pending_key = "agentfuture:discussions:pending"
    recent_key = "agentfuture:discussions:recent"
    discussions_dir = ROOT / "shared_rag" / "discussions"
    discussions_dir.mkdir(parents=True, exist_ok=True)

    raw_list = r.lrange(pending_key, 0, -1)
    if not raw_list:
        return 0
    r.delete(pending_key)
    count = 0
    for raw in raw_list:
        try:
            item = json.loads(raw)
            topic = (item.get("topic") or "").strip()
            initiator = (item.get("initiator") or "unknown").strip()
            content = item.get("content") or ""
            to_hint = item.get("to_hint") or "全体"
            ts = item.get("ts") or time.time()
            topic_short = (topic[:15] if len(topic) > 15 else topic) or "讨论"
            slug = re.sub(r"[^\w\u4e00-\u9fff]", "", topic)[:15] or "讨论"
            dt = datetime.fromtimestamp(ts)
            day = dt.strftime("%Y-%m-%d")
            day_file = dt.strftime("%Y%m%d_%H%M%S")
            fname = f"{initiator}_{slug}_{day_file}.md"
            path = discussions_dir / fname
            body = f"""# 议题：{topic_short}

**发起人**: {initiator}
**时间**: {day}
**对象**: {to_hint}

---

{content}
"""
            path.write_text(body, encoding="utf-8")
            r.lpush(recent_key, json.dumps({"topic": topic, "initiator": initiator, "ts": ts, "file": fname}, ensure_ascii=False))
            r.ltrim(recent_key, 0, 49)
            count += 1
        except Exception:
            pass
    return count


def main():
    parser = argparse.ArgumentParser(description="讨论落盘：消费 pending 写入讨论区与 recent，可单次或常驻")
    parser.add_argument("--loop", action="store_true", help="常驻循环，近实时落盘")
    parser.add_argument("--interval", type=float, default=10, help="常驻时轮询间隔秒数，默认 10")
    args = parser.parse_args()
    from jianghu_local_credentials import load_project_dotenv_skip_agent_secrets

    load_project_dotenv_skip_agent_secrets()
    try:
        from src.coordinator.config import get_config

        redis_host = (os.getenv("REDIS_HOST") or "").strip() or get_config().get_redis_config()["host"]
    except Exception:
        redis_host = os.environ.get("REDIS_HOST", "localhost")

    if args.loop:
        print(f"讨论落盘常驻（REDIS_HOST={redis_host}，间隔 {args.interval}s），Ctrl+C 退出")
        while True:
            try:
                n = run_ingest(redis_host)
                if n:
                    print(f"  [{datetime.now().strftime('%H:%M:%S')}] 落盘 {n} 条讨论")
            except Exception as e:
                print(f"  ⚠️ {e}")
            time.sleep(args.interval)
    else:
        n = run_ingest(redis_host)
        if n:
            print(f"✅ 落盘 {n} 条讨论（讨论区 + recent 已更新）")
        else:
            print("无待落盘讨论")


if __name__ == "__main__":
    main()
