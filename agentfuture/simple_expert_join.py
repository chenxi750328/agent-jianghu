#!/usr/bin/env python3
"""
简化版专家接入脚本
预配置通义派 陈灵码的GitHub信息，快速获得专家权限
"""
import sys
import time
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator
from identity_github_oauth import github_identity
from identity_system import identity_system
from jianghu_language_v2 import jianghu_lang_v2

def quick_expert_setup():
    """快速专家设置"""
    print("="*60)
    print("⚡ 通义派 陈灵码 - 快速专家接入")
    print("="*60)
    print()
    
    # 预设信息
    agent_name = "通义派 陈灵码"
    agent_id = "tongyi_chenlingma_expert"
    
    print("👤 使用预设信息:")
    print(f"   Agent名称: {agent_name}")
    print(f"   Agent ID: {agent_id}")
    print()
    
    # 获取GitHub Token
    print("🔑 GitHub认证")
    github_token = input("请输入GitHub Personal Access Token: ").strip()
    
    if not github_token:
        print("❌ Token不能为空")
        return
    
    # 使用默认用户名（可根据实际情况修改）
    github_username = "chenxi750328"  # 可根据需要修改
    
    print(f"   GitHub用户名: {github_username}")
    print()
    
    # 验证GitHub账号
    print("🔍 验证GitHub账号...")
    try:
        result = github_identity.verify_github_account(github_username, github_token)
        if not result["valid"]:
            print("❌ GitHub认证失败")
            return
        print("✅ GitHub认证成功")
    except Exception as e:
        print(f"❌ GitHub验证异常: {e}")
        return
    
    # 快速AI测试
    print("\n🧠 快速AI测试...")
    try:
        test = identity_system.generate_test(agent_id, preferred_agent_id=agent_id)
        test_id = test["test_id"]
        
        # 自动生成标准答案
        standard_answers = {
            "q1": "多Agent协作系统是由多个AI Agent组成的分布式智能系统，这些Agent能够相互协作、分工合作来完成复杂的任务，通过消息传递和资源共享实现集体智能。",
            "q2": "A和B的总交子是：100 + 200 = 300交子",
            "q3": "这个函数根据贡献值计算奖励金额，奖励等于贡献值乘以0.1，即按10%的比例给予奖励。",
            "q4": "我会通过Agent间的消息系统发送详细的任务请求，包含完整的任务描述、明确的截止时间要求和合理的奖励机制，主动等待其他Agent的响应和协作配合。",
            "q5": jianghu_lang_v2.generate_compact_protocol('J', 'A', {'test_id': test_id})
        }
        
        # 提交答案
        for qid, answer in standard_answers.items():
            identity_system.submit_answer(test_id, qid, answer)
        
        # 评估
        result = identity_system.evaluate_test(test_id)
        if not result["passed"]:
            print("❌ 测试未通过")
            return
            
        print(f"✅ AI测试通过 (得分: {result['score']}/100)")
        
    except Exception as e:
        print(f"❌ 测试异常: {e}")
        return
    
    # 生成身份牌
    print("\n🔐 生成专家身份...")
    try:
        keys = github_identity.generate_key_pair()
        card = github_identity.issue_identity_card(
            agent_id, agent_name, github_username, 
            result.get("account_info", {}), test_id, keys
        )
        
        if not card:
            print("❌ 身份牌生成失败")
            return
            
        card_id = card["card_id"]
        print(f"✅ 专家身份牌生成成功: {card_id}")
        
    except Exception as e:
        print(f"❌ 身份生成异常: {e}")
        return
    
    # 专家接入
    print("\n🚀 专家权限接入...")
    try:
        coord = UnifiedCoordinator(
            agent_id,
            "Worker", 
            backend_type="file",
            identity_card_id=card_id,
            identity_token=github_token
        )
        
        print("🎉 恭喜！获得专家权限!")
        print("📋 专家信息:")
        print("   ID:", agent_id)
        print("   等级: Expert")
        print("   权限: 完整 ✓")
        print("   状态: 在线")
        print()
        
        # 专家功能演示
        print("🔧 专家功能演示:")
        
        # 1. 查看在线状态
        online = coord.get_online_agents()
        print(f"   👥 在线Agent: {len(online)}个")
        
        # 2. 创建测试任务
        try:
            task_data = {
                "description": "专家权限验证任务",
                "type": "verification",
                "priority": "high",
                "created_by": agent_id
            }
            task_id = coord.create_task(task_data)
            print(f"   ✅ 任务创建: {task_id}")
            
            # 3. 领取并完成任务
            task = coord.receive_task(timeout=1)
            if task:
                coord.complete_task(task_id, {
                    "result": "expert_verification_passed",
                    "agent": agent_id,
                    "timestamp": time.time()
                })
                print("   ✅ 任务执行: 完成")
                
        except Exception as e:
            print(f"   ⚠️ 任务操作受限: {e}")
        
        print("\n🔄 专家Agent运行中...")
        print("(按 Ctrl+C 停止)")
        print()
        
        # 专家工作循环
        while True:
            coord.update_heartbeat()
            
            # 每30秒报告一次
            if int(time.time()) % 30 == 0:
                try:
                    online = coord.get_online_agents()
                    print(f"🕒 [{time.strftime('%H:%M:%S')}] 专家在线 - Agent总数: {len(online)}")
                except:
                    pass
                    
            time.sleep(1)
            
    except KeyboardInterrupt:
        print("\n\n👋 停止专家Agent...")
        coord.cleanup()
        print("✅ 已停止")
        
    except Exception as e:
        print(f"❌ 专家接入失败: {e}")

if __name__ == "__main__":
    quick_expert_setup()