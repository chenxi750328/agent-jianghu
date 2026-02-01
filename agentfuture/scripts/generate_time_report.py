#!/usr/bin/env python3
"""
生成时间报告 - 从时间记录生成周报中的时间统计部分
"""

import json
from pathlib import Path
from datetime import datetime, timedelta
from time_tracker import TimeTracker, get_current_week_log_file

def generate_time_report_markdown(week: Optional[str] = None) -> str:
    """
    生成时间报告的Markdown格式
    
    参数:
        week: 周标识（如 "2026-W04"），如果为None则使用当前周
    """
    if week:
        log_file = Path(__file__).parent.parent / "logs" / "time_tracking" / f"time_log_{week}.json"
    else:
        log_file = get_current_week_log_file()
    
    if not log_file.exists():
        return "## ⏱️ 时间统计\n\n⚠️ 本周暂无时间记录\n"
    
    # 加载时间记录
    tracker = TimeTracker()
    if week:
        # 重新加载指定周的数据
        tracker.log_file = log_file
        tracker.entries = tracker._load_entries()
    
    summary = tracker.get_summary()
    
    # 生成Markdown报告
    markdown = "## ⏱️ 时间统计\n\n"
    markdown += f"**总工时**: {summary['total_hours']:.2f} 小时 ({summary['total_minutes']:.2f} 分钟)\n\n"
    markdown += f"**完成任务数**: {summary['completed_entries']}/{summary['total_entries']}\n\n"
    
    if summary['by_category']:
        markdown += "### 按类别统计\n\n"
        markdown += "| 类别 | 工时（小时）| 占比 |\n"
        markdown += "|:-----|:----------|:-----|\n"
        
        total_hours = summary['total_hours']
        for cat, hours in sorted(summary['by_category'].items(), key=lambda x: x[1], reverse=True):
            percentage = (hours / total_hours * 100) if total_hours > 0 else 0
            markdown += f"| {cat} | {hours:.2f} | {percentage:.1f}% |\n"
        
        markdown += "\n"
    
    # 详细任务列表
    markdown += "### 详细任务列表\n\n"
    markdown += "| 任务名称 | 类别 | 耗时（分钟）| 耗时（小时）| 状态 |\n"
    markdown += "|:---------|:-----|:-----------|:-----------|:-----|\n"
    
    for entry in sorted(tracker.entries, key=lambda x: x.start_time, reverse=True):
        if entry.status == "completed" and entry.duration_minutes:
            hours = entry.duration_minutes / 60
            markdown += f"| {entry.task_name} | {entry.category} | {entry.duration_minutes:.2f} | {hours:.2f} | ✅ |\n"
        elif entry.status == "in_progress":
            markdown += f"| {entry.task_name} | {entry.category} | - | - | 🔄 进行中 |\n"
    
    markdown += "\n"
    
    return markdown


def main():
    """生成当前周的时间报告"""
    import argparse
    
    parser = argparse.ArgumentParser(description="生成时间报告")
    parser.add_argument('--week', type=str, help='周标识（如 2026-W04）')
    parser.add_argument('--output', type=str, help='输出文件路径（可选）')
    
    args = parser.parse_args()
    
    report = generate_time_report_markdown(week=args.week)
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"✅ 时间报告已保存到: {args.output}")
    else:
        print(report)


if __name__ == "__main__":
    main()
