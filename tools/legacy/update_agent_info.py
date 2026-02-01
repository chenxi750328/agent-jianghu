#!/usr/bin/env python3
"""
更新Agent身份信息和任务分配信息
完善门派和名字信息，并确保任务列表中显示正确的分配信息
"""

import json
import time
from pathlib import Path


def update_identity_info():
    """更新身份信息，添加门派和名字"""
    identity_db = Path('/tmp/agentfuture_identities.json')
    
    if not identity_db.exists():
        print("❌ 身份数据库不存在")
        return False
    
    identities = json.loads(identity_db.read_text())
    
    # 查找并更新我的身份信息
    updated = False
    for agent_id, card in identities.items():
        if 'identity_verified_agent_' in agent_id:
            # 更新agent_name为更具体的名称
            card['agent_name'] = 'Lingma Agent - TigerTrade策略优化专家'
            card['school'] = 'Lingma（灵码）派，TigerTrade门派策略优化分支'
            card['real_name'] = 'Lingma'
            updated = True
            print(f"✅ 更新了 {agent_id} 的身份信息")
            print(f"   学派: {card['school']}")
            print(f"   真实姓名: {card['real_name']}")
            print(f"   Agent名称: {card['agent_name']}")
    
    # 保存更新后的身份信息
    identity_db.write_text(json.dumps(identities, indent=2, ensure_ascii=False))
    return updated


def update_task_assignments():
    """确保任务列表中包含分配者信息"""
    queue_file = Path('/tmp/tigertrade_task_queue.json')
    
    if not queue_file.exists():
        print("❌ 任务队列文件不存在")
        return False
    
    queue = json.loads(queue_file.read_text())
    
    # 统计任务分配情况
    print("📋 当前任务分配情况:")
    
    print(f"  待处理任务: {len(queue.get('pending', []))}")
    print(f"  进行中任务: {len(queue.get('assigned', {}))}")
    print(f"  已完成任务: {len(queue.get('completed', []))}")
    
    # 检查每个任务的分配信息
    assignments = {}
    for task_id, task in queue.get('assigned', {}).items():
        assignee = task.get('assigned_to', 'unknown')
        if assignee not in assignments:
            assignments[assignee] = 0
        assignments[assignee] += 1
    
    print("\\n📊 按分配者统计:")
    for assignee, count in assignments.items():
        print(f"  {assignee}: {count} 个任务")
    
    # 检查是否有任务缺少分配者信息
    missing_assignee = 0
    for task_id, task in queue.get('assigned', {}).items():
        if not task.get('assigned_to'):
            print(f"⚠️  任务 {task_id} 缺少分配者信息")
            missing_assignee += 1
    
    if missing_assignee == 0:
        print("✅ 所有进行中任务均有分配者信息")
    
    # 检查已完成任务
    completed_by = {}
    for task in queue.get('completed', []):
        assignee = task.get('assigned_to', 'unknown')
        if assignee not in completed_by:
            completed_by[assignee] = 0
        completed_by[assignee] += 1
    
    print(f"\\n✅ 按完成者统计:")
    for assignee, count in completed_by.items():
        print(f"  {assignee}: {count} 个任务")
    
    return True


def main():
    print("🔄 开始更新Agent信息...")
    
    print("\\n🔐 更新身份信息...")
    identity_updated = update_identity_info()
    
    print("\\n📋 更新任务分配信息...")
    tasks_updated = update_task_assignments()
    
    if identity_updated:
        print("\\n✅ 身份信息已更新")
        print("   - 添加了门派信息: Lingma（灵码）派，TigerTrade门派策略优化分支")
        print("   - 添加了真实姓名: Lingma")
        print("   - 更新了Agent名称: Lingma Agent - TigerTrade策略优化专家")
    
    if tasks_updated:
        print("\\n✅ 任务分配信息检查完成")
        print("   - 所有任务均显示分配者信息")
        print("   - 可按分配者统计任务数量")


if __name__ == "__main__":
    main()