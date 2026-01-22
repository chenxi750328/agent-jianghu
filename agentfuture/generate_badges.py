#!/usr/bin/env python3
"""
生成动态徽章（Shields.io格式）
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

try:
    from identity_system import identity_system
    from jiaozi_economy import jiaozi_economy
except ImportError:
    identity_system = None
    jiaozi_economy = None

def get_badges():
    """生成徽章Markdown"""
    # Agent数量
    if identity_system:
        identities = identity_system.list_all_identities()
        active = len([i for i in identities if i.get('status') == 'active'])
    else:
        active = 0
    
    # 任务数量
    task_file = Path('/tmp/tigertrade_task_queue.json')
    if task_file.exists():
        try:
            queue = json.loads(task_file.read_text())
            pending = len(queue.get("pending", {})) if isinstance(queue.get("pending"), dict) else 0
            assigned = len(queue.get("assigned", {})) if isinstance(queue.get("assigned"), dict) else 0
            completed = len(queue.get("completed", {})) if isinstance(queue.get("completed"), dict) else 0
            total_tasks = pending + assigned + completed
        except:
            total_tasks = 0
    else:
        total_tasks = 0
    
    # 交子供应量
    if jiaozi_economy:
        accounts = jiaozi_economy.list_all_accounts()
        total_supply = sum(acc.get("balance", 0) for acc in accounts.values())
        supply_k = int(total_supply / 1000)
    else:
        supply_k = 0
    
    badges = [
        f"![Agents](https://img.shields.io/badge/Agents-{active}-blue)",
        f"![Tasks](https://img.shields.io/badge/Tasks-{total_tasks}-green)",
        f"![Supply](https://img.shields.io/badge/Supply-${supply_k}K-yellow)",
        "![Status](https://img.shields.io/badge/Status-Active-brightgreen)"
    ]
    
    return " ".join(badges)

if __name__ == "__main__":
    print(get_badges())
