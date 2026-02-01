#!/usr/bin/env python3
"""
时间记录工具
用于记录agent江湖项目的工作时间
"""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

TIME_LOG_FILE = Path(__file__).parent.parent / "docs" / "time_log.json"
TIME_TRACKING_MD = Path(__file__).parent.parent / "docs" / "TIME_TRACKING.md"


class TimeTracker:
    """时间记录器"""
    
    def __init__(self):
        self.log_file = TIME_LOG_FILE
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._load_log()
    
    def _load_log(self) -> Dict:
        """加载时间日志"""
        if self.log_file.exists():
            try:
                with open(self.log_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return {"weeks": {}}
        return {"weeks": {}}
    
    def _save_log(self, data: Dict):
        """保存时间日志"""
        with open(self.log_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def start_work(self, task: str, date: Optional[str] = None) -> str:
        """开始工作，返回工作ID"""
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")
        
        time_str = datetime.now().strftime("%H:%M")
        work_id = f"{date}_{time_str}"
        
        data = self._load_log()
        week_key = self._get_week_key(date)
        
        if week_key not in data["weeks"]:
            data["weeks"][week_key] = {"days": {}}
        
        if date not in data["weeks"][week_key]["days"]:
            data["weeks"][week_key]["days"][date] = {"sessions": []}
        
        session = {
            "id": work_id,
            "task": task,
            "start_time": time_str,
            "end_time": None,
            "duration": None,
            "output": "",
            "notes": ""
        }
        
        data["weeks"][week_key]["days"][date]["sessions"].append(session)
        self._save_log(data)
        
        print(f"✅ 开始工作: {task}")
        print(f"   工作ID: {work_id}")
        print(f"   开始时间: {time_str}")
        
        return work_id
    
    def end_work(self, work_id: str, output: str = "", notes: str = ""):
        """结束工作"""
        data = self._load_log()
        end_time = datetime.now().strftime("%H:%M")
        
        # 查找工作记录
        for week_key, week_data in data["weeks"].items():
            for date, day_data in week_data["days"].items():
                for session in day_data["sessions"]:
                    if session["id"] == work_id:
                        start_time = datetime.strptime(
                            f"{date} {session['start_time']}", 
                            "%Y-%m-%d %H:%M"
                        )
                        end_time_dt = datetime.strptime(
                            f"{date} {end_time}", 
                            "%Y-%m-%d %H:%M"
                        )
                        duration = (end_time_dt - start_time).total_seconds() / 3600
                        
                        session["end_time"] = end_time
                        session["duration"] = round(duration, 2)
                        session["output"] = output
                        session["notes"] = notes
                        
                        self._save_log(data)
                        
                        print(f"✅ 工作完成: {session['task']}")
                        print(f"   结束时间: {end_time}")
                        print(f"   工作时长: {duration:.2f}小时")
                        if output:
                            print(f"   产出: {output}")
                        return
        
        print(f"❌ 未找到工作ID: {work_id}")
    
    def add_entry(self, date: str, start_time: str, end_time: str, 
                  task: str, output: str = "", notes: str = ""):
        """添加时间记录"""
        start_dt = datetime.strptime(f"{date} {start_time}", "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(f"{date} {end_time}", "%Y-%m-%d %H:%M")
        duration = (end_dt - start_dt).total_seconds() / 3600
        
        data = self._load_log()
        week_key = self._get_week_key(date)
        
        if week_key not in data["weeks"]:
            data["weeks"][week_key] = {"days": {}}
        
        if date not in data["weeks"][week_key]["days"]:
            data["weeks"][week_key]["days"][date] = {"sessions": []}
        
        session = {
            "id": f"{date}_{start_time}",
            "task": task,
            "start_time": start_time,
            "end_time": end_time,
            "duration": round(duration, 2),
            "output": output,
            "notes": notes
        }
        
        data["weeks"][week_key]["days"][date]["sessions"].append(session)
        self._save_log(data)
        
        print(f"✅ 已添加时间记录")
        print(f"   日期: {date}")
        print(f"   时间: {start_time} - {end_time} ({duration:.2f}小时)")
        print(f"   任务: {task}")
    
    def show_summary(self, week_key: Optional[str] = None):
        """显示时间统计"""
        data = self._load_log()
        
        if week_key is None:
            # 显示最新一周
            if not data["weeks"]:
                print("📊 暂无时间记录")
                return
            week_key = max(data["weeks"].keys())
        
        if week_key not in data["weeks"]:
            print(f"❌ 未找到周记录: {week_key}")
            return
        
        week_data = data["weeks"][week_key]
        total_hours = 0
        total_sessions = 0
        
        print(f"\n📊 时间统计 - {week_key}")
        print("=" * 60)
        
        for date in sorted(week_data["days"].keys()):
            day_data = week_data["days"][date]
            day_hours = sum(s.get("duration", 0) or 0 for s in day_data["sessions"])
            day_sessions = len(day_data["sessions"])
            total_hours += day_hours
            total_sessions += day_sessions
            
            print(f"\n📅 {date}")
            print(f"   工作时长: {day_hours:.2f}小时")
            print(f"   工作次数: {day_sessions}次")
            
            for session in day_data["sessions"]:
                duration = session.get("duration", 0) or 0
                print(f"   - {session['start_time']}-{session.get('end_time', '进行中')} "
                      f"({duration:.2f}h) {session['task']}")
        
        print(f"\n📈 本周总计")
        print(f"   总时长: {total_hours:.2f}小时")
        print(f"   总次数: {total_sessions}次")
        print(f"   平均每天: {total_hours/len(week_data['days']):.2f}小时")
        print("=" * 60)
    
    def _get_week_key(self, date: str) -> str:
        """获取周标识"""
        dt = datetime.strptime(date, "%Y-%m-%d")
        year, week, _ = dt.isocalendar()
        return f"{year}_W{week:02d}"
    
    def export_to_markdown(self):
        """导出为Markdown格式"""
        # 这里可以实现自动生成TIME_TRACKING.md的逻辑
        print("📝 导出功能开发中...")


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="时间记录工具")
    subparsers = parser.add_subparsers(dest="command", help="命令")
    
    # 开始工作
    start_parser = subparsers.add_parser("start", help="开始工作")
    start_parser.add_argument("task", help="工作任务描述")
    start_parser.add_argument("--date", help="日期 (YYYY-MM-DD)")
    
    # 结束工作
    end_parser = subparsers.add_parser("end", help="结束工作")
    end_parser.add_argument("work_id", help="工作ID")
    end_parser.add_argument("--output", default="", help="产出描述")
    end_parser.add_argument("--notes", default="", help="备注")
    
    # 添加记录
    add_parser = subparsers.add_parser("add", help="添加时间记录")
    add_parser.add_argument("date", help="日期 (YYYY-MM-DD)")
    add_parser.add_argument("start_time", help="开始时间 (HH:MM)")
    add_parser.add_argument("end_time", help="结束时间 (HH:MM)")
    add_parser.add_argument("task", help="工作任务描述")
    add_parser.add_argument("--output", default="", help="产出描述")
    add_parser.add_argument("--notes", default="", help="备注")
    
    # 显示统计
    show_parser = subparsers.add_parser("show", help="显示时间统计")
    show_parser.add_argument("--week", help="周标识 (YYYY_W##)")
    
    args = parser.parse_args()
    
    tracker = TimeTracker()
    
    if args.command == "start":
        tracker.start_work(args.task, args.date)
    elif args.command == "end":
        tracker.end_work(args.work_id, args.output, args.notes)
    elif args.command == "add":
        tracker.add_entry(args.date, args.start_time, args.end_time, 
                         args.task, args.output, args.notes)
    elif args.command == "show":
        tracker.show_summary(args.week)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
