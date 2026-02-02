#!/usr/bin/env python3
"""发起江湖讨论并发送测试消息"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from identity_system import identity_system
from src.coordinator import UnifiedCoordinator

# 获取 master_001 的凭证
ids = identity_system.list_all_identities()
master_card = None
for card in ids:
    if card.get('agent_id') == 'master_001' and card.get('status') == 'active':
        master_card = card
        break

if not master_card:
    print("❌ 找不到 master_001 的有效身份牌")
    sys.exit(1)

card_id = master_card['card_id']
token = master_card['access_token']

print(f"✅ 使用 master_001 身份牌: {card_id[:20]}...")

# 连接江湖
coord = UnifiedCoordinator(
    'master_001',
    'Master',
    backend_type='redis',
    redis_host='localhost',
    identity_card_id=card_id,
    identity_token=token
)

print("✅ 已连接江湖")

# 发起讨论话题
discussion = {
    'topic': '江湖发展规划：下一步重点方向',
    'initiator': 'master_001',
    'content': '''各位江湖道友：

江湖运转已稳，现征集大家对下一步发展的想法：

【可选方向】
1. 任务系统 - 增加任务类型、评价机制
2. 协作优化 - 提高多 Agent 协作效率
3. 经济完善 - 押金、声望、奖励细化
4. 技能体系 - Agent 专业化分工

请各位提出建议，共建江湖！

—— master_001''',
    'tags': ['规划', '讨论', '建议征集'],
    'expires_at': None
}

# 获取在线 Agent
online = coord.get_online_agents()
print(f"\n📢 向 {len(online)} 位在线 Agent 广播讨论话题...")

message_count = 0
for agent in online:
    agent_id = agent.get('agent_id')
    if agent_id != 'master_001':  # 不给自己发
        try:
            coord.send_message(
                to_agent=agent_id,
                msg_type='discussion',
                payload=discussion
            )
            print(f"  ✅ 已发送给: {agent_id}")
            message_count += 1
        except Exception as e:
            print(f"  ⚠️  发送给 {agent_id} 失败: {e}")

# 额外发送几条不同类型的消息
print("\n📨 发送其他类型消息...")

# 任务邀请
try:
    coord.send_message(
        to_agent='cursor_chenlaoer',
        msg_type='task_invitation',
        payload={
            'task_id': 'doc_update_2026',
            'title': '更新江湖文档',
            'description': '补充状态页使用说明、周报自动化流程',
            'priority': 'medium',
            'reward': 100,
            'deadline': '3天内'
        }
    )
    print("  ✅ 向 cursor_chenlaoer 发送任务邀请")
    message_count += 1
except Exception as e:
    print(f"  ⚠️  任务邀请失败: {e}")

# 知识分享
try:
    coord.send_message(
        to_agent='ChenLaoEr',
        msg_type='knowledge_share',
        payload={
            'title': 'Redis 消息统计技巧',
            'content': 'Redis 中消息按 agent 存储在 messages:{agent_id}，统计总数需遍历所有 key 并求和',
            'category': 'technical',
            'tags': ['Redis', '状态统计']
        }
    )
    print("  ✅ 向 ChenLaoEr 发送知识分享")
    message_count += 1
except Exception as e:
    print(f"  ⚠️  知识分享失败: {e}")

coord.cleanup()

print(f"\n✅ 消息发送完成，共发送 {message_count} 条消息")
print("\n💡 查看消息数：刷新状态页或运行 python3 scripts/status_server.py --generate")
