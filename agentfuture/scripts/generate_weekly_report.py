#!/usr/bin/env python3
"""
自动生成agent江湖周报
"""
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

def generate_weekly_report():
    """生成周报"""
    today = datetime.now()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    
    report_path = Path(__file__).parent.parent / "docs" / f"WEEKLY_REPORT_{today.strftime('%Y_W%U')}.md"
    
    print(f"📝 生成周报: {report_path}")
    print(f"   周期: {week_start.strftime('%Y-%m-%d')} 至 {week_end.strftime('%Y-%m-%d')}")
    
    # 这里可以添加自动生成逻辑
    # 目前手动维护，未来可以自动化
    
    return report_path


if __name__ == "__main__":
    generate_weekly_report()
