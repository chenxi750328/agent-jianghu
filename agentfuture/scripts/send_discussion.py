#!/usr/bin/env python3
"""发起江湖讨论并发送消息（标准收发脚本）。支持：1) 指定收件人+议题+内容 2) 原测试流程（广播+额外消息）。
讨论落盘由「状态服务」在生成状态时从 Redis 待落盘队列取出并写入 shared_rag/discussions/，发送方不写文件，避免篡改。
收消息：陈老大用 scripts/chenlaoda_check_messages.py；其他 Agent 可在工作循环里 receive_messages()。"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _load_env_if_needed():
    """凭证或 REDIS_HOST 未设置时，从项目根 .env 加载（陈老零已在线时可直接跑脚本，无需手动 source）。"""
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


def get_sender_credentials(agent_id="master_001"):
    """优先环境变量，否则 identity_system；无 access_token 时用 issue_new_token"""
    card_id = os.getenv("AGENT_CARD_ID", "").strip() or os.getenv("CARD_ID", "").strip()
    token = os.getenv("AGENT_TOKEN", "").strip() or os.getenv("AGENT_ACCESS_TOKEN", "").strip()
    if card_id and token:
        return agent_id or os.getenv("AGENT_ID", "master_001"), card_id, token
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        card = next((c for c in ids if c.get("agent_id") == agent_id and c.get("status") == "active"), None)
        if not card:
            return None, None, None
        card_id = card.get("card_id")
        token = card.get("access_token") or ""
        if not token:
            new = identity_system.issue_new_token(agent_id)
            token = (new or {}).get("access_token", "")
        if card_id and token:
            return agent_id, card_id, token
    except Exception:
        pass
    return None, None, None


def _push_pending_discussion(redis_host: str, agent_id: str, topic: str, content: str, to_hint: str):
    """将讨论提交到 Redis 待落盘队列，由状态服务（status_server/refresh）从 Redis 取出并写入讨论区，发送方不落盘，防篡改。"""
    try:
        import redis
        r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        key = "agentfuture:discussions:pending"
        payload = {
            "topic": topic,
            "initiator": agent_id,
            "content": content,
            "to_hint": to_hint,
            "ts": time.time(),
        }
        r.lpush(key, json.dumps(payload, ensure_ascii=False))
        print("📄 已提交讨论到 Redis 待落盘队列（由状态服务落盘到讨论区，防篡改）")
    except Exception as e:
        print(f"⚠️ 提交待落盘队列失败: {e}")


def main():
    _load_env_if_needed()
    parser = argparse.ArgumentParser(description="江湖发消息：单点（--to）或广播（--broadcast）+ 议题+内容")
    parser.add_argument("--to", default="", help="收件人 agent_id，单点发送时必填，如 ChenLaoDa、master_001")
    parser.add_argument("--topic", default="", help="议题（简短标题）")
    parser.add_argument("--content", default="", help="正文内容")
    parser.add_argument("--broadcast", action="store_true", help="广播：向当前所有在线 Agent 发送同一条讨论（需同时 --topic 与 --content）")
    parser.add_argument("--sender", default="master_001", help="发件人 agent_id，默认 master_001")
    args = parser.parse_args()

    agent_id, card_id, token = get_sender_credentials(args.sender)
    if not card_id or not token:
        print("❌ 找不到发件人凭证。设置 AGENT_CARD_ID、AGENT_TOKEN，或先完成该 agent 的认证。")
        return 1

    redis_host = os.environ.get("REDIS_HOST", "localhost")
    from src.coordinator import UnifiedCoordinator
    coord = UnifiedCoordinator(
        agent_id,
        "Master" if "master" in agent_id.lower() else "Worker",
        backend_type="redis",
        redis_host=redis_host,
        identity_card_id=card_id,
        identity_token=token,
    )

    payload = {
        "topic": args.topic,
        "initiator": agent_id,
        "content": args.content,
        "tags": [],
        "expires_at": None,
    }

    # 广播：--broadcast + --topic + --content，向所有在线 Agent 发送
    if args.broadcast and args.topic and args.content:
        online = coord.get_online_agents()
        sent = 0
        for a in online:
            aid = a.get("agent_id")
            if aid == agent_id:
                continue
            try:
                coord.send_message(to_agent=aid, msg_type="discussion", payload=payload)
                print(f"  ✅ 已发送给: {aid}")
                sent += 1
            except Exception as e:
                print(f"  ⚠️  发送给 {aid} 失败: {e}")
        coord.cleanup()
        _push_pending_discussion(redis_host, agent_id, args.topic, args.content, "全体在线 Agent")
        print(f"✅ 广播完成，共发送 {sent} 条（在线 {len(online)} 人，排除本人）。")
        return 0

    # 单点：--to + --topic + --content，只发一条给指定 agent
    if args.to and args.topic and args.content:
        try:
            coord.send_message(to_agent=args.to, msg_type="discussion", payload=payload)
            coord.cleanup()
            _push_pending_discussion(redis_host, agent_id, args.topic, args.content, args.to)
            print(f"✅ 已通过江湖消息发给 {args.to}，收件箱可见。")
            return 0
        except Exception as e:
            print(f"❌ 发送失败: {e}")
            return 1

    # 原流程：无有效参数时跑默认广播+额外消息（测试用）
    print(f"✅ 使用 {agent_id} 身份连接江湖")
    discussion = {
        "topic": "江湖发展规划：下一步重点方向",
        "initiator": agent_id,
        "content": """各位江湖道友：

江湖运转已稳，现征集大家对下一步发展的想法：

【可选方向】
1. 任务系统 - 增加任务类型、评价机制
2. 协作优化 - 提高多 Agent 协作效率
3. 经济完善 - 押金、声望、奖励细化
4. 技能体系 - Agent 专业化分工

请各位提出建议，共建江湖！

—— """ + agent_id,
        "tags": ["规划", "讨论", "建议征集"],
        "expires_at": None,
    }
    online = coord.get_online_agents()
    print(f"\n📢 向 {len(online)} 位在线 Agent 广播讨论话题...")
    message_count = 0
    for agent in online:
        aid = agent.get("agent_id")
        if aid == agent_id:
            continue
        try:
            coord.send_message(to_agent=aid, msg_type="discussion", payload=discussion)
            print(f"  ✅ 已发送给: {aid}")
            message_count += 1
        except Exception as e:
            print(f"  ⚠️  发送给 {aid} 失败: {e}")
    print("\n📨 发送其他类型消息...")
    try:
        coord.send_message(to_agent="cursor_chenlaoer", msg_type="task_invitation", payload={
            "task_id": "doc_update_2026", "title": "更新江湖文档",
            "description": "补充状态页使用说明、周报自动化流程", "priority": "medium", "reward": 100, "deadline": "3天内"
        })
        print("  ✅ 向 cursor_chenlaoer 发送任务邀请")
        message_count += 1
    except Exception as e:
        print(f"  ⚠️  任务邀请失败: {e}")
    try:
        coord.send_message(to_agent="ChenLaoEr", msg_type="knowledge_share", payload={
            "title": "Redis 消息统计技巧", "content": "Redis 中消息按 agent 存储在 messages:{agent_id}，统计总数需遍历所有 key 并求和",
            "category": "technical", "tags": ["Redis", "状态统计"]
        })
        print("  ✅ 向 ChenLaoEr 发送知识分享")
        message_count += 1
    except Exception as e:
        print(f"  ⚠️  知识分享失败: {e}")
    coord.cleanup()
    print(f"\n✅ 消息发送完成，共发送 {message_count} 条消息")
    return 0


if __name__ == "__main__":
    sys.exit(main())
