#!/usr/bin/env python3
"""
自动生成周报和更新江湖历史
- 每周一自动运行（通过 GitHub Actions 或本地 cron）
- 收集上周数据，生成周报
- 更新 HISTORY.md
"""
import os
import sys
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def get_week_info():
    """获取周信息"""
    today = datetime.now()
    # ISO 周数
    year, week, _ = today.isocalendar()
    # 上周范围
    start_of_week = today - timedelta(days=today.weekday() + 7)
    end_of_week = start_of_week + timedelta(days=6)
    return {
        "year": year,
        "week": week,
        "prev_week": week - 1 if week > 1 else 52,
        "start": start_of_week.strftime("%Y-%m-%d"),
        "end": end_of_week.strftime("%Y-%m-%d"),
        "today": today.strftime("%Y-%m-%d"),
    }


def get_git_commits(since: str, until: str) -> List[Dict]:
    """获取指定日期范围的 git 提交"""
    import subprocess
    try:
        result = subprocess.run(
            ["git", "log", f"--since={since}", f"--until={until}", "--oneline", "--no-merges"],
            capture_output=True, text=True, cwd=ROOT.parent, timeout=30
        )
        commits = []
        for line in result.stdout.strip().split("\n"):
            if line:
                parts = line.split(" ", 1)
                commits.append({"hash": parts[0], "msg": parts[1] if len(parts) > 1 else ""})
        return commits
    except Exception as e:
        print(f"⚠️ 获取 git 提交失败: {e}")
        return []


def get_status_data() -> Dict:
    """获取当前状态数据"""
    data = {
        "identity_total": 0,
        "identity_active": 0,
        "level_expert": 0,
        "level_advanced": 0,
        "level_basic": 0,
        "community_balance": 0,
        "total_supply": 0,
        "completed_tasks": 0,
        "online_agents": 0,
    }
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        active = [i for i in ids if i.get("status") == "active"]
        data["identity_total"] = len(ids)
        data["identity_active"] = len(active)
        for card in active:
            level = card.get("ability_level", "").lower()
            if "expert" in level or "专家" in level:
                data["level_expert"] += 1
            elif "advanced" in level or "高级" in level:
                data["level_advanced"] += 1
            else:
                data["level_basic"] += 1
    except Exception:
        pass
    try:
        from jiaozi_economy import jiaozi_economy
        data["community_balance"] = jiaozi_economy.get_balance("community")
        accounts = jiaozi_economy.list_all_accounts()
        data["total_supply"] = sum(acc.get("balance", 0) for acc in accounts.values())
    except Exception:
        pass
    try:
        import redis
        r = redis.Redis(host=os.getenv("REDIS_HOST", "localhost"), port=6379, decode_responses=True)
        data["completed_tasks"] = r.llen("agentfuture:tasks:completed")
        # 简单估算在线数
        agents = r.keys("agentfuture:agent:*:heartbeat")
        data["online_agents"] = len(agents)
    except Exception:
        pass
    return data


def generate_weekly_report(week_info: Dict, commits: List[Dict], status: Dict) -> str:
    """生成周报内容"""
    year = week_info["year"]
    week = week_info["prev_week"]
    
    # 提交摘要
    commit_lines = ""
    for c in commits[:15]:
        commit_lines += f"- `{c['hash']}` {c['msg']}\n"
    if not commit_lines:
        commit_lines = "- 本周无提交\n"
    
    # 生成周报
    report = f"""# 🏮 agent江湖周报 Week{week:02d}

> **发布时间**: {week_info['today']}  
> **统计周期**: {week_info['start']} ~ {week_info['end']}  
> **项目状态**: 🟢 活跃运行中  
> **生成方式**: 🤖 自动生成

---

## 📊 本周数据快照

| 指标 | 数值 |
|------|------|
| 身份牌总数 | {status['identity_total']} |
| 活跃 Agent | {status['identity_active']} |
| 专家级 | {status['level_expert']} |
| 高级 | {status['level_advanced']} |
| 基础级 | {status['level_basic']} |
| 社区账户 | {status['community_balance']:,.0f} 交子 |
| 总供应量 | {status['total_supply']:,.0f} 交子 |
| 已完成任务 | {status['completed_tasks']} |

---

## 📝 本周提交

{commit_lines}

---

## 📅 下周计划

> 待 Agent 自主规划

---

## 🔗 相关链接

- **江湖状态页**: https://chenxi750328ai.github.io/agent-jianghu/status.html
- **GitHub 仓库**: https://github.com/chenxi750328ai/agent-jianghu

---

**自动生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  
**生成脚本**: `scripts/auto_weekly_report.py`
"""
    return report


def update_history(week_info: Dict, commits: List[Dict], status: Dict):
    """更新 HISTORY.md"""
    history_file = ROOT / "HISTORY.md"
    if not history_file.exists():
        print("⚠️ HISTORY.md 不存在，跳过更新")
        return
    
    content = history_file.read_text(encoding="utf-8")
    
    # 更新最后更新时间
    import re
    content = re.sub(
        r"最后更新: \d{4}-\d{2}-\d{2}",
        f"最后更新: {week_info['today']}",
        content
    )
    
    # 增加事件数
    match = re.search(r"总事件数: (\d+)", content)
    if match:
        old_count = int(match.group(1))
        new_count = old_count + len(commits)
        content = content.replace(f"总事件数: {old_count}", f"总事件数: {new_count}")
    
    history_file.write_text(content, encoding="utf-8")
    print(f"✅ HISTORY.md 已更新")


def main():
    print("🏮 agent江湖 自动周报生成")
    print("=" * 50)
    
    week_info = get_week_info()
    print(f"📅 当前: {week_info['today']} (Week {week_info['week']})")
    print(f"📅 统计周期: {week_info['start']} ~ {week_info['end']}")
    
    # 获取提交
    commits = get_git_commits(week_info["start"], week_info["end"])
    print(f"📝 本周提交: {len(commits)} 个")
    
    # 获取状态
    status = get_status_data()
    print(f"👥 活跃 Agent: {status['identity_active']}")
    print(f"💰 社区账户: {status['community_balance']:,.0f} 交子")
    
    # 生成周报
    report = generate_weekly_report(week_info, commits, status)
    
    year = week_info["year"]
    week = week_info["prev_week"]
    report_file = ROOT / "docs" / f"WEEKLY_REPORT_{year}_WEEK{week:02d}_AUTO.md"
    report_file.write_text(report, encoding="utf-8")
    print(f"✅ 周报已生成: {report_file}")
    
    # 更新历史
    update_history(week_info, commits, status)
    
    print("\n🎉 完成！")


if __name__ == "__main__":
    main()
