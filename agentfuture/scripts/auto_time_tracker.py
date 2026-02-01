#!/usr/bin/env python3
"""
自动时间记录装饰器 - 自动记录函数执行时间
用于在代码中自动记录关键操作的时间消耗
"""

import time
import functools
from datetime import datetime
from pathlib import Path
import json

# 导入时间记录器
from time_tracker import TimeTracker, get_current_week_log_file

# 全局时间记录器实例
_tracker = None

def get_tracker():
    """获取全局时间记录器实例"""
    global _tracker
    if _tracker is None:
        _tracker = TimeTracker()
    return _tracker


def track_time(category: str, task_name: Optional[str] = None):
    """
    自动时间记录装饰器
    
    用法:
        @track_time(category="编码实现", task_name="实现Redis后端")
        def implement_redis_backend():
            # 代码实现
            pass
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            tracker = get_tracker()
            task_id = tracker.start_task(
                task_name=task_name or func.__name__,
                category=category,
                description=f"函数: {func.__name__}"
            )
            
            try:
                result = func(*args, **kwargs)
                tracker.end_task(task_id=task_id, description="执行成功")
                return result
            except Exception as e:
                tracker.end_task(task_id=task_id, description=f"执行失败: {str(e)}")
                raise
        
        return wrapper
    return decorator


def log_time_manually(category: str, task_name: str, duration_minutes: float, description: str = ""):
    """
    手动记录时间（用于已经完成的任务）
    
    参数:
        category: 任务类别
        task_name: 任务名称
        duration_minutes: 耗时（分钟）
        description: 任务描述
    """
    tracker = get_tracker()
    
    # 创建已完成的任务记录
    from time_tracker import TimeEntry
    entry = TimeEntry(
        task_id=f"manual_{int(time.time())}",
        task_name=task_name,
        category=category,
        start_time=datetime.now().isoformat(),
        end_time=datetime.now().isoformat(),
        duration_minutes=duration_minutes,
        description=description,
        status="completed"
    )
    
    tracker.entries.append(entry)
    tracker._save_entries()
    
    print(f"✅ 已记录: {task_name} - {duration_minutes:.2f} 分钟")


if __name__ == "__main__":
    # 示例用法
    @track_time(category="编码实现", task_name="测试装饰器")
    def test_function():
        time.sleep(1)  # 模拟工作
        return "完成"
    
    result = test_function()
    print(f"结果: {result}")
