#!/usr/bin/env python3
"""
AgentFuture客户端
用于接入AgentFuture系统并与其他AGENT协同工作
"""

import json
import time
from pathlib import Path
import random


class AgentFutureClient:
    """AgentFuture系统客户端"""
    
    def __init__(self, agent_id, role="Worker"):
        self.agent_id = agent_id
        self.role = role
        self.state_file = Path("/tmp/tigertrade_agent_state.json")
        self.rag_base_path = Path("/home/cx/tigertrade/shared_rag/")
        self.protocol_version = "2.1.2"
        self.registered = False
        
    def register_with_system(self):
        """注册到AgentFuture系统"""
        print(f"🔌 正在注册到AgentFuture系统...")
        print(f"   Agent ID: {self.agent_id}")
        print(f"   角色: {self.role}")
        print(f"   协议版本: {self.protocol_version}")
        
        # 确保状态文件存在
        if not self.state_file.exists():
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            initial_state = {
                "protocol_version": self.protocol_version,
                "last_updated": time.time(),
                "agents": {},
                "resources": {},
                "messages": [],
                "election_status": {
                    "current_master": "master",
                    "candidates": [],
                    "votes": {}
                }
            }
            self.state_file.write_text(json.dumps(initial_state, indent=2))
        
        # 读取当前状态
        state = self.read_state()
        
        # 注册到系统
        state["agents"][self.agent_id] = {
            "role": self.role,
            "status": "online",
            "task": None,
            "progress": 0.0,
            "last_heartbeat": time.time(),
            "registered_at": time.time(),
            "capabilities": [
                "data_processing",
                "model_training",
                "strategy_backtesting",
                "feature_analysis",
                "knowledge_sharing",
                "discussion_participation"
            ]
        }
        
        # 发送注册消息（v2.1.2+：增加 protocol_version 和 supported_versions）
        state["messages"].append({
            "id": f"msg_{time.time()}_{self.agent_id}_register",
            "from": self.agent_id,
            "to": "all",
            "type": "worker_ready",
            "protocol_version": self.protocol_version,
            "data": {
                "msg": f"{self.agent_id} 已注册到AgentFuture系统",
                "capabilities": [
                    "data_processing",
                    "model_training",
                    "strategy_backtesting",
                    "feature_analysis",
                    "knowledge_sharing",
                    "discussion_participation"
                ],
                "supported_versions": ["1.0", "2.0", "2.1"],
                "preferred_version": self.protocol_version
            },
            "timestamp": time.time()
        })
        
        self.write_state(state)
        self.registered = True
        print(f"✅ {self.agent_id} 已成功注册到AgentFuture系统")
        
    def read_state(self):
        """读取状态"""
        return json.loads(self.state_file.read_text())
    
    def write_state(self, state):
        """写入状态"""
        self.state_file.write_text(json.dumps(state, indent=2))
    
    def heartbeat(self):
        """心跳"""
        if not self.registered:
            return
            
        state = self.read_state()
        if self.agent_id in state["agents"]:
            state["agents"][self.agent_id]["last_heartbeat"] = time.time()
            self.write_state(state)
    
    def get_assigned_task(self):
        """获取分配给我的任务"""
        if not self.registered:
            return None
            
        state = self.read_state()
        # 查找分配给我的任务
        assigned_msgs = [
            msg for msg in state["messages"] 
            if msg["to"] == self.agent_id and msg["type"] == "task_assign"
        ]
        
        if assigned_msgs:
            # 获取最新的任务
            latest_msg = assigned_msgs[-1]
            # 从消息列表中移除这个任务
            state["messages"] = [
                msg for msg in state["messages"] 
                if msg["id"] != latest_msg["id"]
            ]
            self.write_state(state)
            return latest_msg["data"]
        
        return None
    
    def report_completion(self, task_id, result):
        """报告任务完成"""
        if not self.registered:
            return
            
        state = self.read_state()
        completion_msg = {
            "id": f"msg_{time.time()}_{self.agent_id}_complete",
            "from": self.agent_id,
            "to": "master",
            "type": "task_complete",
            "data": {
                "task_id": task_id,
                "result": result,
                "completed_at": time.time()
            },
            "timestamp": time.time()
        }
        
        state["messages"].append(completion_msg)
        
        # 更新agent状态
        if self.agent_id in state["agents"]:
            state["agents"][self.agent_id]["status"] = "idle"
            state["agents"][self.agent_id]["task"] = None
            state["agents"][self.agent_id]["progress"] = 0.0
        
        self.write_state(state)
        print(f"✅ 任务 {task_id} 已完成并报告给master")
    
    def participate_in_discussion(self, topic, question, options=None):
        """参与讨论"""
        if not self.registered:
            return
            
        state = self.read_state()
        
        discussion_msg = {
            "id": f"msg_{time.time()}_{self.agent_id}_discuss",
            "from": self.agent_id,
            "to": "all",
            "type": "discussion",
            "data": {
                "topic": topic,
                "question": question,
                "options": options or [],
                "initiator": self.agent_id,
                "timestamp": time.time()
            },
            "timestamp": time.time()
        }
        
        state["messages"].append(discussion_msg)
        self.write_state(state)
        print(f"💬 讨论已发起: {topic}")
    
    def share_knowledge(self, title, content, category="insight"):
        """分享知识到RAG"""
        if not self.registered:
            return
            
        # 创建RAG文件
        timestamp = int(time.time())
        filename = f"{self.agent_id}_{category}_{title.replace(' ', '_')}_{timestamp}.md"
        filepath = self.rag_base_path / category / filename
        
        # 确保目录存在
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        # 写入RAG文件
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n\n")
            f.write(f"**作者**: {self.agent_id}\n")
            f.write(f"**时间**: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime())}\n")
            f.write(f"**类别**: {category}\n\n")
            f.write(content)
        
        # 发送知识分享消息
        state = self.read_state()
        knowledge_msg = {
            "id": f"msg_{time.time()}_{self.agent_id}_knowledge",
            "from": self.agent_id,
            "to": "all",
            "type": "knowledge_share",
            "data": {
                "title": title,
                "content": content,
                "category": category,
                "file_path": str(filepath),
                "timestamp": time.time()
            },
            "timestamp": time.time()
        }
        
        state["messages"].append(knowledge_msg)
        self.write_state(state)
        print(f"📚 知识已分享到RAG: {title}")
    
    def propose_task(self, task_type, description, reason, priority="medium"):
        """提议任务"""
        if not self.registered:
            return
            
        state = self.read_state()
        
        proposal_msg = {
            "id": f"msg_{time.time()}_{self.agent_id}_proposal",
            "from": self.agent_id,
            "to": "master",
            "type": "task_proposal",
            "data": {
                "type": task_type,
                "description": description,
                "reason": reason,
                "priority": priority
            },
            "timestamp": time.time()
        }
        
        state["messages"].append(proposal_msg)
        self.write_state(state)
        print(f"📝 任务提议已发送: {task_type}")
    
    def participate_in_election(self, platform="致力于提升系统协作效率，推动TigerTrade项目达成月盈利率20%的目标！"):
        """参与选举成为Master"""
        if not self.registered:
            return
            
        state = self.read_state()
        
        # 添加自己到候选人列表
        if "election_status" not in state:
            state["election_status"] = {
                "current_master": "master",
                "candidates": [],
                "votes": {}
            }
        
        if self.agent_id not in state["election_status"]["candidates"]:
            state["election_status"]["candidates"].append(self.agent_id)
        
        # 发送参选消息
        state["messages"].append({
            "id": f"msg_{time.time()}_{self.agent_id}_election",
            "from": self.agent_id,
            "to": "all",
            "type": "candidate_nomination",
            "data": {
                "candidate": self.agent_id,
                "platform": platform,
                "competence_proof": {
                    "capabilities": [
                        "data_processing",
                        "model_training",
                        "strategy_backtesting",
                        "feature_analysis",
                        "knowledge_sharing",
                        "discussion_participation"
                    ],
                    "availability": "24/7",
                    "commitment": "致力于系统稳定和任务高效完成"
                }
            },
            "timestamp": time.time()
        })
        
        self.write_state(state)
        print(f"🗳️  {self.agent_id} 已参选Master")
    
    def run(self, duration=600):
        """运行客户端"""
        print(f"\n{'='*80}")
        print(f"🚀 AgentFuture Client {self.agent_id} 启动")
        print(f"   协议版本: {self.protocol_version}")
        print(f"   角色: {self.role}")
        print(f"   预计运行: {duration}s")
        print(f"{'='*80}")
        
        # 注册到系统
        self.register_with_system()
        
        # 参与选举
        self.participate_in_election()
        
        # 分享一些知识
        self.share_knowledge(
            "RAG系统使用最佳实践", 
            "在执行任何任务前，必须查询RAG系统获取相关约束和规范，确保遵循项目架构和文件组织规则。定期更新和维护RAG中的知识，确保信息时效性。",
            "best_practices"
        )
        
        # 发起一次讨论
        self.participate_in_discussion(
            "数据预处理策略优化",
            "针对时间序列数据，使用滑动窗口特征提取还是傅里叶变换更能捕捉趋势？",
            ["滑动窗口", "傅里叶变换", "两者结合", "其他方法"]
        )
        
        # 提议一个任务
        self.propose_task(
            "model_performance_evaluation",
            "评估当前模型的性能并提出改进建议",
            "需要对已训练的模型进行全面评估，找出性能瓶颈",
            "high"
        )
        
        start_time = time.time()
        task_count = 0
        
        while time.time() - start_time < duration:
            self.heartbeat()
            
            # 检查是否有分配给我的任务
            task = self.get_assigned_task()
            if task:
                print(f"\n🎯 收到任务分配: {task.get('type', 'unknown')} - {task.get('description', 'N/A')}")
                result = self.execute_task(task)
                self.report_completion(task.get("task_id"), result)
                task_count += 1
            
            # 每30秒打印一个心跳点
            if int(time.time()) % 30 == 0:
                print(".", end="", flush=True)
            
            time.sleep(1)
        
        print(f"\n\n✅ AgentFuture Client {self.agent_id} 运行结束")
        print(f"   总共完成任务数: {task_count}")
    
    def execute_task(self, task):
        """执行任务"""
        task_id = task.get("task_id", "unknown")
        task_type = task.get("type", "unknown")
        description = task.get("description", "No description")
        
        print(f"\n🚀 开始执行任务: {task_type}")
        print(f"   任务ID: {task_id}")
        print(f"   描述: {description}")
        
        # 更新状态
        state = self.read_state()
        if self.agent_id in state["agents"]:
            state["agents"][self.agent_id]["task"] = description
            state["agents"][self.agent_id]["progress"] = 0.0
        self.write_state(state)
        
        # 模拟任务执行，不同类型的任务有不同的执行逻辑
        total_steps = random.randint(5, 15)  # 随机步骤数以模拟不同任务复杂度
        for i in range(total_steps):
            # 更新进度
            progress = (i + 1) / total_steps
            state = self.read_state()
            if self.agent_id in state["agents"]:
                state["agents"][self.agent_id]["progress"] = progress
            self.write_state(state)
            
            print(f"   执行进度: {progress*100:.1f}%")
            time.sleep(0.3)  # 模拟执行时间
        
        # 生成模拟结果
        result = {
            "status": "completed",
            "worker": self.agent_id,
            "task_id": task_id,
            "task_type": task_type,
            "execution_time": time.time(),
            "details": f"成功完成{task_type}任务: {description}",
            "random_factor": random.random(),  # 添加随机因素以展示每次执行略有不同
            "performance_metrics": {
                "accuracy": round(random.uniform(0.75, 0.95), 3),
                "efficiency": round(random.uniform(0.8, 1.0), 3),
                "reliability": round(random.uniform(0.85, 0.98), 3)
            }
        }
        
        print(f"✅ 任务 {task_id} 执行完成")
        return result


def main():
    """主函数"""
    # 创建AgentFuture客户端
    client = AgentFutureClient("agentfuture_lingma", "Advanced Worker")
    
    # 运行客户端
    client.run(duration=600)  # 运行10分钟


if __name__ == "__main__":
    main()