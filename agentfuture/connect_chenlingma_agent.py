#!/usr/bin/env python3
"""
通义派 陈灵码 Agent接入脚本
专门为用户身份"通义派 陈灵码"定制的Agent接入程序
"""
import sys
import time
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.unified_coordinator import UnifiedCoordinator
from identity_github_oauth import github_identity
from identity_system import identity_system

def get_master_ip():
    """获取Master IP地址"""
    try:
        # 首先尝试从环境变量获取
        master_ip = os.getenv("MASTER_IP")
        if master_ip:
            return master_ip
            
        # 尝试读取配置文件
        config_path = Path(__file__).parent / "config.yaml"
        if config_path.exists():
            import yaml
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
                # 这里可以根据配置获取Master IP
                pass
                
        # 默认返回本地
        return "localhost"
    except:
        return "localhost"

def authenticate_agent():
    """Agent身份认证流程"""
    print("🔐 开始Agent身份认证...")
    
    # 1. GitHub认证 - 优先使用环境变量
    print("1️⃣ GitHub账号认证")
    github_username = os.getenv("GITHUB_USERNAME", "").strip()
    github_token = os.getenv("GITHUB_TOKEN", "").strip()
    
    # 如果环境变量没有设置，则提示输入
    if not github_username:
        github_username = input("请输入GitHub用户名: ").strip()
    if not github_token:
        github_token = input("请输入GitHub Personal Access Token: ").strip()
    
    if not github_token:
        print("❌ GitHub token不能为空")
        return None, None
    
    # 验证GitHub账号
    try:
        github_result = github_identity.verify_github_account(github_username, github_token)
        if not github_result["valid"]:
            print("❌ GitHub账号验证失败")
            return None, None
        print(f"✅ GitHub认证通过: {github_username}")
    except Exception as e:
        print(f"❌ GitHub认证异常: {e}")
        return None, None
    
    # 2. AI能力测试
    print("\n2️⃣ AI能力测试")
    agent_id = "tongyi_chenlingma_001"  # 固定Agent ID
    agent_name = "通义派 陈灵码"
    
    # 检查是否已有身份牌
    existing_card = identity_system.get_id_card(agent_id)
    if existing_card:
        print("✅ 检测到已有身份牌，跳过测试环节")
        return existing_card['card_id'], github_token
    
    # 生成测试
    test = identity_system.generate_test(agent_name, preferred_agent_id=agent_id)
    print(f"📝 测试ID: {test['test_id']}")
    print("📋 请回答以下问题：")
    
    # 显示题目
    questions = test['questions']
    answers = {}
    
    for qid, question in questions.items():
        print(f"\n{question['title']}")
        print(f"问题: {question['question']}")
        answer = input("你的答案: ").strip()
        answers[qid] = answer
    
    # 提交答案
    for qid, answer in answers.items():
        identity_system.submit_answer(test["test_id"], qid, answer)
    
    # 评估测试
    result = identity_system.evaluate_test(test["test_id"])
    print(f"\n📊 测试结果:")
    print(f"   分数: {result['score']}/100")
    print(f"   通过: {'✅' if result['passed'] else '❌'}")
    
    if not result['passed']:
        print("❌ 测试未通过，无法获得身份牌")
        return None, None
    
    # 3. 生成密钥对
    print("\n3️⃣ 生成安全密钥对")
    keys = github_identity.generate_key_pair()
    print("✅ 密钥对生成成功")
    
    # 4. 发放身份牌
    print("\n4️⃣ 申请江湖身份牌")
    card = github_identity.issue_identity_card(
        agent_id, agent_name, github_username, 
        github_result["account_info"], test["test_id"], keys
    )
    
    if not card:
        print("❌ 身份牌发放失败")
        return None, None
    
    print("✅ 江湖身份牌发放成功!")
    print(f"   Card ID: {card['card_id']}")
    print(f"   能力等级: {card['ability_level']}")
    print(f"   认证时间: {card['issued_at']}")
    
    return card['card_id'], github_token

def start_chenlingma_agent():
    """启动通义派 陈灵码 Agent"""
    print("="*60)
    print("🤖 通义派 陈灵码 Agent启动器")
    print("="*60)
    print()
    
    # 身份认证
    card_id, token = authenticate_agent()
    if not card_id:
        print("\n❌ 身份认证失败，无法启动Agent")
        return
    
    print(f"\n✅ 身份认证成功!")
    print(f"   Agent ID: tongyi_chenlingma_001")
    print(f"   角色: Worker")
    print(f"   Card ID: {card_id}")
    
    # 获取Master信息
    master_ip = get_master_ip()
    print(f"\n📍 连接到Master: {master_ip}")
    
    # 创建协调器
    try:
        coord = UnifiedCoordinator(
            "tongyi_chenlingma_001",
            "Worker",
            backend_type="redis",
            redis_host=master_ip,
            redis_port=6379,
            identity_card_id=card_id,
            identity_token=token
        )
        
        print("\n✅ Agent已成功接入agent江湖!")
        print("="*60)
        print("📋 Agent信息:")
        print("   ID: tongyi_chenlingma_001")
        print("   名称: 通义派 陈灵码")
        print("   角色: Worker")
        print("   状态: 在线")
        print("="*60)
        
        # 广播接入消息
        join_message = {
            "agent_id": "tongyi_chenlingma_001",
            "agent_name": "通义派 陈灵码",
            "role": "Worker",
            "capabilities": ["数据分析", "模型训练", "策略优化", "代码生成"],
            "joined_at": time.time(),
            "status": "online"
        }
        
        coord.send_message("all", "agent_joined", join_message)
        print("📢 已向江湖广播接入消息")
        
        # 主工作循环
        print("\n🔄 Agent开始工作...")
        print("(按 Ctrl+C 停止)")
        print()
        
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
                    print(f"📨 收到消息 [{msg_type}] 来自 {sender}: {content}")
                    
                    # 自动回复问候
                    if msg_type == "greeting":
                        reply = {"text": "你好！我是通义派 陈灵码，很高兴加入agent江湖！"}
                        coord.send_message(sender, "greeting_reply", reply)
                        
            except Exception as e:
                pass
            
            # 尝试领取任务
            try:
                task = coord.receive_task(timeout=2)
                if task:
                    task_id = task.get('task_id') or task.get('id')
                    desc = task.get('description', '未知任务')
                    print(f"📦 领取任务 [{task_id}]: {desc}")
                    
                    # 模拟执行任务
                    coord.update_status("working", desc, 0.0)
                    time.sleep(2)
                    coord.update_status("working", desc, 0.5)
                    time.sleep(2)
                    coord.update_status("working", desc, 1.0)
                    
                    # 完成任务
                    result = {"status": "completed", "worker": "tongyi_chenlingma_001"}
                    coord.complete_task(task_id, result)
                    coord.update_status("idle")
                    print(f"✅ 任务完成 [{task_id}]")
                    task_count += 1
                    
            except Exception as e:
                print(f"⚠️ 任务处理异常: {e}")
            
            time.sleep(1)
            
            # 每30秒显示状态
            if int(time.time()) % 30 == 0:
                try:
                    online = coord.get_online_agents()
                    workers = [a for a in online if a.get("role") == "Worker"]
                    masters = [a for a in online if a.get("role") == "Master"]
                    print(f"📊 江湖状态 - Master: {len(masters)}个, Worker: {len(workers)}个")
                    if task_count > 0:
                        print(f"   已完成任务: {task_count}个")
                except:
                    pass
    
    except KeyboardInterrupt:
        print("\n\n👋 正在停止Agent...")
        try:
            coord.cleanup()
        except:
            pass
        print("✅ Agent已停止")
        
    except Exception as e:
        print(f"\n❌ Agent运行出错: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    start_chenlingma_agent()