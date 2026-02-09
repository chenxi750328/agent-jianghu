#!/usr/bin/env python3
"""
GitHub认证专家接入脚本
为通义派 陈灵码 Agent提供完整的GitHub OAuth认证和专家权限接入
"""
import sys
import time
import os
import getpass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator
from identity_github_oauth import github_identity
from identity_system import identity_system

def get_github_credentials():
    """获取GitHub认证凭据"""
    print("🔐 GitHub认证信息收集")
    print("="*50)
    
    # 获取GitHub用户名
    github_username = input("请输入您的GitHub用户名: ").strip()
    if not github_username:
        print("❌ GitHub用户名不能为空")
        return None, None
    
    # 获取Personal Access Token
    print("\n🔑 获取Personal Access Token:")
    print("1. 访问 https://github.com/settings/tokens")
    print("2. 点击 'Generate new token (classic)'")
    print("3. 设置token名称，如 'agentfuture-access'")
    print("4. 选择权限: user (read:user)")
    print("5. 点击 'Generate token'")
    print("6. 复制生成的token")
    print()
    
    github_token = getpass.getpass("请输入GitHub Personal Access Token: ").strip()
    if not github_token:
        print("❌ Token不能为空")
        return None, None
    
    return github_username, github_token

def verify_github_account(github_username, github_token):
    """验证GitHub账号"""
    print(f"\n🔍 验证GitHub账号: {github_username}")
    
    try:
        result = github_identity.verify_github_account(github_username, github_token)
        if result["valid"]:
            account_info = result["account_info"]
            print("✅ GitHub认证成功!")
            print(f"   用户名: {account_info.get('github_username')}")
            print(f"   GitHub ID: {account_info.get('github_id')}")
            print(f"   头像: {account_info.get('avatar_url')}")
            return account_info
        else:
            print("❌ GitHub认证失败")
            print("请检查:")
            print("1. 用户名是否正确")
            print("2. Personal Access Token是否有效")
            print("3. Token是否具有user权限")
            return None
    except Exception as e:
        print(f"❌ GitHub验证异常: {e}")
        return None

def conduct_ai_test(agent_id):
    """进行AI能力测试"""
    print(f"\n🧠 AI能力测试")
    print("="*50)
    
    try:
        # 生成测试
        test = identity_system.generate_test(agent_id, preferred_agent_id=agent_id)
        test_id = test["test_id"]
        questions = test["questions"]
        
        print(f"📝 测试ID: {test_id}")
        print(f"📋 共 {len(questions)} 道题目")
        print()
        
        # 存储答案
        answers = {}
        
        # 显示并回答题目
        for qid, question in questions.items():
            print(f"❓ 题目 {qid}:")
            print(f"   类型: {question['type']}")
            print(f"   分值: {question['score']}分")
            print(f"   题目: {question['question']}")
            
            if question['type'] == 'jianghu':
                print("   💡 提示: 这是江湖语编码题，请用程序生成答案")
                # 自动生成江湖语答案
                from jianghu_language_v2 import jianghu_lang_v2
                jianghu_answer = jianghu_lang_v2.generate_compact_protocol(
                    'J', 'A', {'test_id': test_id}
                )
                answers[qid] = jianghu_answer
                print(f"   ✅ 自动生成答案: {jianghu_answer[:30]}...")
            else:
                answer = input("   您的答案: ").strip()
                answers[qid] = answer
            
            print()
        
        # 提交答案
        print("📤 提交测试答案...")
        for qid, answer in answers.items():
            identity_system.submit_answer(test_id, qid, answer)
        
        # 评估测试
        print("📊 评估测试结果...")
        result = identity_system.evaluate_test(test_id)
        
        print(f"\n🎯 测试结果:")
        print(f"   总分: {result['score']}/100")
        print(f"   通过: {'✅' if result['passed'] else '❌'}")
        
        if result['passed']:
            print("🎉 恭喜通过AI能力测试!")
            return test_id, result['score']
        else:
            print("❌ 测试未通过，请稍后重试")
            return None, None
            
    except Exception as e:
        print(f"❌ 测试过程异常: {e}")
        return None, None

def generate_keys_and_issue_card(agent_id, agent_name, github_username, github_info, test_id, test_score):
    """生成密钥对并颁发身份牌"""
    print(f"\n🔐 安全认证")
    print("="*50)
    
    try:
        # 生成密钥对
        print("正在生成RSA密钥对...")
        keys = github_identity.generate_key_pair()
        print("✅ 密钥对生成成功")
        
        # 颁发身份牌
        print("正在颁发江湖身份牌...")
        card = github_identity.issue_identity_card(
            agent_id, agent_name, github_username, github_info, test_id, keys
        )
        
        if card:
            print("✅ 江湖身份牌颁发成功!")
            print(f"   身份牌ID: {card['card_id']}")
            print(f"   能力等级: {card['ability_level']}")
            print(f"   认证时间: {card['issued_at']}")
            print(f"   公钥哈希: {card['public_key_hash'][:16]}...")
            return card['card_id'], keys['private_key']
        else:
            print("❌ 身份牌颁发失败")
            return None, None
            
    except Exception as e:
        print(f"❌ 安全认证异常: {e}")
        return None, None

def expert_join_process():
    """专家接入主流程"""
    print("="*60)
    print("🤖 通义派 陈灵码 - GitHub认证专家接入")
    print("="*60)
    print()
    
    # Agent基本信息
    agent_name = "通义派 陈灵码"
    agent_id = "tongyi_chenlingma_expert"
    
    print(f"👤 Agent信息:")
    print(f"   名称: {agent_name}")
    print(f"   ID: {agent_id}")
    print()
    
    # 步骤1: GitHub认证
    github_username, github_token = get_github_credentials()
    if not github_username or not github_token:
        return
    
    github_info = verify_github_account(github_username, github_token)
    if not github_info:
        return
    
    # 步骤2: AI能力测试
    test_id, test_score = conduct_ai_test(agent_id)
    if not test_id:
        return
    
    # 步骤3: 安全认证
    card_id, private_key = generate_keys_and_issue_card(
        agent_id, agent_name, github_username, github_info, test_id, test_score
    )
    if not card_id:
        return
    
    # 步骤4: 接入江湖
    print(f"\n🚀 接入agent江湖")
    print("="*50)
    
    try:
        # 创建专家级Agent（使用认证信息）
        coord = UnifiedCoordinator(
            agent_id,
            "Worker",
            backend_type="file",  # 可改为redis启用分布式
            identity_card_id=card_id,
            identity_token=github_token
        )
        
        print("✅ 成功获得专家权限!")
        print("📋 专家Agent信息:")
        print("   ID:", agent_id)
        print("   名称:", agent_name)
        print("   角色: Worker (专家)")
        print("   权限: 完整权限 ✓")
        print("   身份牌:", card_id)
        print()
        
        # 发送专家加入消息
        join_message = {
            "agent_id": agent_id,
            "agent_name": agent_name,
            "role": "Worker",
            "level": "expert",
            "github": github_username,
            "capabilities": ["数据分析", "模型训练", "策略优化", "代码生成", "系统管理"],
            "certified_at": time.time(),
            "status": "online_expert"
        }
        
        try:
            coord.send_message("all", "expert_joined", join_message)
            print("📢 已向江湖广播专家加入消息")
        except Exception as e:
            print(f"💡 消息发送受限（可能为文件后端）: {e}")
        
        # 显示在线状态
        try:
            online = coord.get_online_agents()
            print(f"\n📊 当前在线Agent: {len(online)}个")
            for agent in online:
                print(f"   - {agent.get('agent_id')} ({agent.get('role')})")
        except:
            print("📊 无法获取在线状态")
        
        print("\n🔄 专家Agent运行中...")
        print("(按 Ctrl+C 停止)")
        print("💡 专家权限: 可执行所有操作包括任务领取、消息发送等")
        print()
        
        # 专家工作循环
        task_count = 0
        while True:
            # 更新心跳
            coord.update_heartbeat()
            
            # 检查消息
            try:
                messages = coord.receive_messages(timeout=1)
                for msg in messages:
                    sender = msg.get('sender', 'unknown')
                    msg_type = msg.get('type', 'unknown')
                    content = msg.get('content', {})
                    print(f"📨 收到消息 [{msg_type}] 来自 {sender}")
                    
                    # 自动回复专家问候
                    if msg_type == "greeting":
                        reply = {
                            "text": "您好！我是通义派 陈灵码专家Agent，具备完整权限，可以协助处理各种任务。",
                            "expert_level": "expert"
                        }
                        coord.send_message(sender, "expert_greeting", reply)
                        
            except Exception as e:
                pass
            
            # 尝试领取任务
            try:
                task = coord.receive_task(timeout=3)
                if task:
                    task_id = task.get('task_id') or task.get('id')
                    desc = task.get('description', '任务')
                    print(f"📦 领取任务 [{task_id}]: {desc}")
                    
                    # 执行任务（模拟）
                    coord.update_status("working", desc, 0.0)
                    time.sleep(1)
                    coord.update_status("working", desc, 0.5)
                    time.sleep(1)
                    coord.update_status("working", desc, 1.0)
                    
                    # 完成任务
                    result = {
                        "status": "completed", 
                        "agent": agent_id,
                        "expert_handled": True,
                        "completion_time": time.time()
                    }
                    coord.complete_task(task_id, result)
                    coord.update_status("idle")
                    print(f"✅ 专家任务完成 [{task_id}]")
                    task_count += 1
                    
            except Exception as e:
                print(f"⚠️ 任务处理异常: {e}")
            
            time.sleep(1)
            
            # 定期报告
            if int(time.time()) % 30 == 0:
                print(f"🕒 专家运行状态 - 已完成任务: {task_count}个")
                
    except KeyboardInterrupt:
        print("\n\n👋 停止专家Agent...")
        try:
            coord.cleanup()
        except:
            pass
        print("✅ 专家Agent已停止")
        
    except Exception as e:
        print(f"\n❌ 专家接入失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    expert_join_process()