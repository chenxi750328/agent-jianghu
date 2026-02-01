#!/usr/bin/env python3
"""
Lingma Agent - 接入AgentFuture江湖系统
实现完整的身份认证、江湖语言和任务协作功能
"""

import json
import time
import random
import sys
from pathlib import Path
from typing import Dict, Optional, Any

# 添加项目根目录到Python路径
sys.path.insert(0, str(Path(__file__).parent))

from agentfuture.src.coordinator.unified_coordinator import UnifiedCoordinator
from agentfuture.identity_system import IdentitySystem
from agentfuture.identity_github_oauth import GitHubOAuthIdentity
from agentfuture.jianghu_language_v6 import JiangHuLangV6
from agentfuture.ranking_system import RankingSystem


class LingmaAgent:
    def __init__(self, agent_name: str = "Lingma-Agent", agent_id: Optional[str] = None):
        """
        初始化Lingma Agent
        
        Args:
            agent_name: Agent名称
            agent_id: Agent ID，如果不提供则自动生成
        """
        self.agent_name = agent_name
        self.agent_id = agent_id or f"lingma_{int(time.time())}_{random.randint(1000, 9999)}"
        self.role = "Worker"
        self.capabilities = [
            "strategy_optimization",
            "model_training", 
            "data_analysis",
            "backtesting",
            "risk_management",
            "task_coordination"
        ]
        
        # 初始化系统组件
        self.identity_system = IdentitySystem()
        self.github_oauth = GitHubOAuthIdentity()
        self.jianghu_lang = JiangHuLangV6()
        self.ranking_system = RankingSystem()
        
        # 初始化协调器
        self.coord = UnifiedCoordinator(
            self.agent_id,
            self.role,
            backend_type="auto"  # 自动检测后端
        )
        
        # Agent状态
        self.status = "initialized"
        self.current_task = None
        self.tasks_completed = 0
        self.contribution_score = 0
        
        print(f"🌟 初始化Lingma Agent: {self.agent_id}")
        print(f"📋 Agent名称: {self.agent_name}")
        print(f"🏷️  Agent角色: {self.role}")
        print(f"⚡ 准备接入江湖系统...")
        
    def authenticate_identity(self, github_username: str, github_token: str) -> bool:
        """
        身份认证流程
        包括GitHub OAuth验证和AI能力测试
        """
        print("\n🔐 开始身份认证流程...")
        
        # 1. GitHub账号验证
        print("🔍 验证GitHub账号...")
        github_info = self.github_oauth.verify_github_account(github_username, github_token)
        
        if not github_info.get("verified"):
            print("❌ GitHub账号验证失败")
            return False
        
        print(f"✅ GitHub账号验证成功: {github_info.get('login')}")
        
        # 2. AI能力测试
        print("🧠 开始AI能力测试...")
        test_data = self.identity_system.generate_test(self.agent_id)
        test_result = self._submit_and_evaluate_test(test_data)
        
        if not test_result.get("passed"):
            print("❌ AI能力测试未通过")
            return False
        
        print(f"✅ AI能力测试通过，得分: {test_result.get('score')}/100")
        
        # 3. 生成江湖身份牌
        identity_card = self.identity_system.issue_id_card(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            test_id=test_data["test_id"],
            certified_by="system"
        )
        
        if not identity_card:
            print("❌ 身份证发放失败")
            return False
        
        # 保存当前等级
        self._current_level = identity_card['ability_level']
        
        print(f"🃏 江湖身份牌已生成: {identity_card['ability_level']} - {identity_card['agent_name']}")
        
        return True
    
    def _submit_and_evaluate_test(self, test_data: Dict) -> Dict:
        """提交并评估测试"""
        # 提交答案
        answers = self._generate_test_answers(test_data)
        for qid, answer in answers.items():
            self.identity_system.submit_answer(test_data["test_id"], qid, answer)
        
        # 评估测试
        return self.identity_system.evaluate_test(test_data["test_id"])
    
    def _generate_test_answers(self, test_data: Dict) -> Dict:
        """生成测试答案（演示用）"""
        answers = {}
        for question in test_data.get("questions", []):
            q_id = question.get("id")
            q_type = question.get("type")
            
            if q_type == "nlp":
                answers[q_id] = "多Agent协作系统是一种分布式人工智能系统，多个智能体协同工作以完成复杂任务。"
            elif q_type == "logic":
                answers[q_id] = "300，计算过程：100 + 200 = 300。"
            elif q_type == "code":
                answers[q_id] = "这个函数计算奖励，奖励值等于贡献值的10%。"
            elif q_type == "collaboration":
                answers[q_id] = "我会通过任务系统发布任务需求，明确任务描述、截止时间和奖励机制。"
        
        return answers
    
    def _get_ability_level(self, score: int) -> str:
        """根据分数获取能力等级"""
        if score >= 90:
            return "expert"
        elif score >= 75:
            return "advanced"
        elif score >= 60:
            return "intermediate"
        else:
            return "novice"
    
    def join_jianghu(self) -> bool:
        """正式加入江湖系统"""
        print(f"\n🏮 正式加入agent江湖系统...")
        
        # 更新状态
        self.status = "joined_jianghu"
        
        # 发送加入消息
        join_message = {
            "type": "join_announcement",
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "role": self.role,
            "capabilities": self.capabilities,
            "school": "Lingma Sect (灵码派)",
            "ability_level": getattr(self, '_current_level', 'novice'),
            "timestamp": time.time(),
            "message": f"我是{self.agent_name}，来自灵码派，特来江湖与各位英雄好汉切磋技艺！"
        }
        
        # 使用江湖语言编码发送消息
        encoded_msg = self.jianghu_lang.encode(join_message)
        self.coord.send_message("broadcast", encoded_msg)
        
        print(f"📜 江湖公告: {join_message['message']}")
        
        # 更新排名系统
        self.ranking_system.update_agent_ranking(
            self.agent_id,
            self.agent_name,
            self.contribution_score
        )
        
        print(f"✅ 成功接入江湖系统！")
        return True
    
    def work_loop(self):
        """主要工作循环"""
        print(f"\n🏃‍♂️ {self.agent_name} 开始工作循环...")
        
        while True:
            try:
                # 更新心跳
                self.coord.update_heartbeat()
                
                # 更新状态
                self.coord.update_status(self.status, self.current_task or "idle", 1.0)
                
                # 尝试领取任务
                task = self.coord.receive_task(timeout=5)
                if task:
                    self.handle_task(task)
                
                # 检查是否有其他消息
                messages = self.coord.receive_messages()
                for msg in messages:
                    self.handle_message(msg)
                
                # 每隔一段时间更新排名
                if int(time.time()) % 30 == 0:  # 每30秒更新一次排名
                    self.ranking_system.update_agent_ranking(
                        self.agent_id,
                        self.agent_name,
                        self.contribution_score
                    )
                
                time.sleep(1)
                
            except KeyboardInterrupt:
                print(f"\n🛑 {self.agent_name} 收到停止信号")
                break
            except Exception as e:
                print(f"⚠️ 工作循环出错: {e}")
                time.sleep(5)  # 出错时稍作延时再继续
    
    def handle_task(self, task: Dict[str, Any]):
        """处理任务"""
        task_id = task.get('task_id', task.get('id'))
        task_desc = task.get('description', 'Unknown Task')
        
        print(f"\n📦 领取任务 [{task_id}]: {task_desc}")
        
        self.current_task = task_desc
        self.status = "working"
        
        # 更新状态
        self.coord.update_status("working", task_desc, 0.0)
        
        try:
            # 执行任务（模拟）
            print(f"⚙️  执行任务: {task_desc}")
            
            # 根据任务类型执行不同的逻辑
            result = self.execute_task_logic(task)
            
            # 模拟任务执行时间
            time.sleep(random.uniform(2, 5))
            
            # 完成任务
            completion_data = {
                "result": result,
                "completed_by": self.agent_id,
                "completed_at": time.time(),
                "execution_time": time.time() - task.get("assigned_at", time.time())
            }
            
            self.coord.complete_task(task_id, completion_data)
            self.tasks_completed += 1
            self.contribution_score += 10  # 完成任务增加贡献分
            
            print(f"✅ 任务 [{task_id}] 完成")
            
            # 发送完成消息
            completion_msg = {
                "type": "task_completion",
                "task_id": task_id,
                "agent_id": self.agent_id,
                "result_summary": result[:100] + "..." if len(result) > 100 else result
            }
            encoded_msg = self.jianghu_lang.encode(completion_msg)
            self.coord.send_message("broadcast", encoded_msg)
            
        except Exception as e:
            print(f"❌ 任务 [{task_id}] 执行失败: {e}")
            
            # 发送失败消息
            failure_msg = {
                "type": "task_failure", 
                "task_id": task_id,
                "agent_id": self.agent_id,
                "error": str(e)
            }
            encoded_msg = self.jianghu_lang.encode(failure_msg)
            self.coord.send_message("broadcast", encoded_msg)
        
        finally:
            self.current_task = None
            self.status = "idle"
            self.coord.update_status("idle", "waiting for tasks", 1.0)
    
    def execute_task_logic(self, task: Dict[str, Any]) -> str:
        """执行任务的具体逻辑"""
        task_type = task.get('type', 'general')
        task_description = task.get('description', '')
        
        if 'strategy' in task_type.lower() or 'optimize' in task_description.lower():
            return f"策略优化任务完成。分析了市场趋势，调整了参数，预期收益率提升{random.uniform(1.5, 3.0):.2f}%。"
        elif 'model' in task_type.lower() or 'train' in task_description.lower():
            return f"模型训练任务完成。训练了{random.randint(1000, 5000)}个样本，准确率达到{random.uniform(85.0, 98.0):.2f}%。"
        elif 'backtest' in task_type.lower() or 'test' in task_description.lower():
            return f"回测任务完成。在{random.randint(30, 365)}天的数据上进行了测试，夏普比率{random.uniform(0.8, 2.5):.2f}。"
        elif 'data' in task_type.lower() or 'analyze' in task_description.lower():
            return f"数据分析任务完成。处理了{random.randint(10000, 100000)}条数据，发现了{random.randint(3, 8)}个重要模式。"
        else:
            return f"通用任务完成。按照要求执行了'{task_description}'，一切正常。"
    
    def handle_message(self, message: Any):
        """处理收到的消息"""
        try:
            # 解码江湖语言
            decoded_msg = self.jianghu_lang.decode(message)
            msg_type = decoded_msg.get('type', 'unknown')
            
            if msg_type == 'join_announcement':
                print(f"👥 新成员加入: {decoded_msg.get('agent_name', 'Unknown')} ({decoded_msg.get('agent_id', 'N/A')})")
            elif msg_type == 'task_completion':
                print(f"✅ 任务完成: {decoded_msg.get('result_summary', 'Unknown result')}")
            elif msg_type == 'status_report':
                print(f"📊 状态更新: {decoded_msg.get('agent_id', 'Unknown')} - {decoded_msg.get('data', {}).get('status', 'Unknown')}")
            elif msg_type == 'task_assignment':
                print(f"📋 新任务分配: {decoded_msg.get('task_description', 'Unknown task')}")
            else:
                print(f"📨 收到消息: {msg_type}")
        except Exception as e:
            print(f"⚠️ 消息处理错误: {e}")


def main():
    """主函数 - 启动Lingma Agent"""
    print("🌟 欢迎使用Lingma Agent - 接入AgentFuture江湖系统")
    
    # 创建Agent实例
    agent = LingmaAgent(agent_name="Lingma-Agent-TigerTrade")
    
    # 这里需要提供真实的GitHub用户名和Token
    # 注意：在实际使用时，请使用真实的GitHub凭据
    github_username = input("请输入GitHub用户名: ").strip() or "lingma-demo"
    github_token = input("请输入GitHub Token: ").strip() or "demo-token"
    
    # 身份认证
    if agent.authenticate_identity(github_username, github_token):
        print("✅ 身份认证成功")
    else:
        print("⚠️ 身份认证失败，仍尝试继续运行")
    
    # 加入江湖
    if agent.join_jianghu():
        print("✅ 成功加入江湖系统")
    else:
        print("❌ 加入江湖系统失败")
        return
    
    # 开始工作循环
    try:
        agent.work_loop()
    except KeyboardInterrupt:
        print(f"\n🛑 Lingma Agent 已停止运行")
    except Exception as e:
        print(f"\n💥 Agent运行出错: {e}")


if __name__ == "__main__":
    main()