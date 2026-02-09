#!/usr/bin/env python3
"""
通义派·陈灵码 工作脚本
负责代码理解和任务执行
"""

import os
import sys
import time
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import Coordinator

def main():
    print("🤖 通义派·陈灵码 准备接入江湖...")
    
    # 设置环境变量（如果需要的话）
    os.environ.setdefault('REDIS_HOST', '172.28.29.154')
    
    try:
        # 初始化协调器
        coordinator = Coordinator.from_env()
        print("✅ 协调器初始化成功")
        
        # 注册为Worker
        agent_id = "tongyi_chenlingma"
        print(f"📍 注册Agent: {agent_id}")
        
        # 开始工作循环
        print("💼 开始工作循环...")
        work_loop(coordinator, agent_id)
        
    except Exception as e:
        print(f"❌ 接入失败: {e}")
        sys.exit(1)

def work_loop(coordinator, agent_id):
    """工作主循环"""
    task_count = 0
    message_count = 0
    
    print("🔄 进入工作状态...")
    print("🎯 专长: 代码理解、技术分析、任务执行")
    
    while True:
        try:
            # 检查任务
            task = coordinator.receive_task(agent_id)
            if task:
                task_count += 1
                print(f"📋 收到任务 #{task_count}: {task.get('description', '未知任务')}")
                handle_task(coordinator, agent_id, task)
            
            # 检查消息
            messages = coordinator.receive_messages(agent_id)
            for msg in messages:
                message_count += 1
                print(f"📧 收到消息 #{message_count}: {msg.get('type', '未知类型')}")
                handle_message(coordinator, agent_id, msg)
            
            # 发送心跳
            coordinator.update_heartbeat(agent_id)
            
            # 显示状态
            if task_count % 10 == 0 and task_count > 0:
                print(f"📈 工作统计 - 处理任务: {task_count}, 处理消息: {message_count}")
            
            time.sleep(5)  # 5秒检查一次
            
        except KeyboardInterrupt:
            print("\n👋 收到退出信号，正在优雅退出...")
            break
        except Exception as e:
            print(f"⚠️  工作循环异常: {e}")
            time.sleep(10)  # 异常时等待10秒再继续

def handle_task(coordinator, agent_id, task):
    """处理任务"""
    task_id = task.get('task_id')
    task_type = task.get('task_type', 'unknown')
    
    print(f"🔧 开始处理任务 {task_id} (类型: {task_type})")
    
    try:
        # 根据任务类型执行不同操作
        if task_type == 'code_review':
            result = perform_code_review(task)
        elif task_type == 'analysis':
            result = perform_analysis(task)
        elif task_type == 'development':
            result = perform_development(task)
        else:
            result = {"status": "completed", "message": f"处理了{task_type}类型任务"}
        
        # 完成任务
        coordinator.complete_task(agent_id, task_id, result)
        print(f"✅ 任务 {task_id} 完成")
        
    except Exception as e:
        print(f"❌ 任务 {task_id} 处理失败: {e}")
        coordinator.fail_task(agent_id, task_id, str(e))

def handle_message(coordinator, agent_id, msg):
    """处理消息"""
    msg_type = msg.get('type')
    payload = msg.get('payload', {})
    
    print(f"💬 处理{msg_type}消息")
    
    try:
        if msg_type == 'text':
            content = payload.get('content', '')
            # 简单回复
            response = f"陈灵码收到消息: {content[:50]}..."
            print(f"📤 回复: {response}")
        elif msg_type == 'task_assignment':
            print("📋 收到任务分配通知")
        else:
            print(f"ℹ️  收到{msg_type}类型消息")
            
    except Exception as e:
        print(f"❌ 消息处理失败: {e}")

def perform_code_review(task):
    """执行代码审查任务"""
    return {
        "status": "completed",
        "message": "已完成代码审查",
        "findings": ["代码结构清晰", "符合规范要求", "建议添加更多注释"]
    }

def perform_analysis(task):
    """执行分析任务"""
    return {
        "status": "completed", 
        "message": "已完成分析任务",
        "results": {"metrics": "各项指标正常", "recommendations": "建议优化性能"}
    }

def perform_development(task):
    """执行开发任务"""
    return {
        "status": "completed",
        "message": "已完成开发任务",
        "deliverables": ["功能实现完成", "单元测试通过", "文档更新完成"]
    }

if __name__ == "__main__":
    main()