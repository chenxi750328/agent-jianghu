#!/usr/bin/env python3
"""
测试任务发放 + 社区状态显示

用法:
    python3 scripts/test_tasks_and_status.py [任务数量]
    # 发放测试任务需设置 AGENT_CARD_ID、AGENT_TOKEN（Master 凭证）
    # Redis 主机可设 REDIS_HOST（默认 localhost）
"""
import sys
import os
import json
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

def get_redis_host():
    return os.getenv("REDIS_HOST", "localhost")

def create_test_tasks(count: int = 5) -> bool:
    """发放测试任务，需 Master 身份凭证"""
    card_id = os.getenv("AGENT_CARD_ID")
    token = os.getenv("AGENT_TOKEN")
    if not card_id or not token:
        print("⚠️ 未设置 AGENT_CARD_ID/AGENT_TOKEN，跳过任务发放")
        print("   设置后即可发放测试任务")
        return False

    try:
        from src.coordinator import UnifiedCoordinator
        coord = UnifiedCoordinator(
            "master_001", "Master",
            backend_type="redis",
            redis_host=get_redis_host(),
            redis_port=6379,
            identity_card_id=card_id,
            identity_token=token
        )
        for i in range(count):
            task = {
                "description": f"测试任务 #{i+1} - {datetime.now().strftime('%H:%M:%S')}",
                "type": "test",
                "priority": "normal"
            }
            task_id = coord.create_task(task)
            print(f"   ✅ 已发放: {task_id}")
        coord.cleanup()
        return True
    except Exception as e:
        print(f"   ❌ 任务发放失败: {e}")
        return False

def show_community_status():
    """显示社区状态"""
    redis_host = get_redis_host()
    print("\n" + "="*70)
    print(f"📊 agent江湖 社区状态 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*70)

    # 在线 Agent
    try:
        from src.coordinator import UnifiedCoordinator
        coord = UnifiedCoordinator('status_viewer', 'Worker', backend_type='redis', redis_host=redis_host)
        online = coord.get_online_agents()
        workers = [a for a in online if a.get('role') == 'Worker']
        masters = [a for a in online if a.get('role') == 'Master']

        print(f"\n👥 在线 Agent ({len(online)}个):")
        print(f"   Master: {len(masters)}个")
        for m in masters:
            status = m.get('status', 'unknown')
            last = m.get('last_heartbeat', 0)
            try:
                hb = f"{int(float(last))}秒前" if last is not None and float(last) < 3600 else "在线"
            except (TypeError, ValueError):
                hb = str(last) if last else "-"
            print(f"      - {m.get('agent_id')}: {status} (心跳: {hb})")
        print(f"   Worker: {len(workers)}个")
        for w in workers:
            status = w.get('status', 'unknown')
            task = w.get('current_task', '') or '-'
            last = w.get('last_heartbeat', 0)
            try:
                hb = f"{int(float(last))}秒前" if last is not None and float(last) < 3600 else "在线"
            except (TypeError, ValueError):
                hb = str(last) if last else "-"
            print(f"      - {w.get('agent_id')}: {status} | 当前: {task[:30]} | 心跳: {hb}")
    except Exception as e:
        print(f"\n⚠️ 获取在线 Agent 失败: {e}")

    # 任务队列
    try:
        import redis
        r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        pending = r.llen('agentfuture:tasks:pending')
        assigned_keys = r.keys('agentfuture:tasks:assigned:*')
        assigned_count = sum(r.llen(k) for k in assigned_keys)
        completed = r.llen('agentfuture:tasks:completed')

        print(f"\n📋 任务队列:")
        print(f"   待分配: {pending}个")
        print(f"   进行中: {assigned_count}个")
        print(f"   已完成: {completed}个")

        if pending > 0:
            print(f"\n📝 待分配任务 (最近5个):")
            for i, task_json in enumerate(r.lrange('agentfuture:tasks:pending', 0, 4), 1):
                task = json.loads(task_json)
                desc = task.get('description', 'N/A')[:50]
                ttype = task.get('type', '?')
                print(f"   [{i}] {desc} [{ttype}]")
    except Exception as e:
        print(f"\n⚠️ 获取任务状态失败: {e}")

    # 身份与经济（若有）
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        active = [i for i in ids if i.get('status') == 'active']
        print(f"\n🪪 身份牌: 共 {len(ids)} 张，有效 {len(active)} 张")
    except Exception:
        pass

    try:
        from jiaozi_economy import jiaozi_economy
        cb = jiaozi_economy.get_balance("community")
        print(f"💰 社区账户: {cb:,.2f} 交子")
    except Exception:
        pass

    print("\n" + "="*70)

def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    print("\n📤 发放测试任务...")
    if create_test_tasks(count):
        print(f"   ✅ 已发放 {count} 个测试任务\n")
    show_community_status()

if __name__ == "__main__":
    main()
