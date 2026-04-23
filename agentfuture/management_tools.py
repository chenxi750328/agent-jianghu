#!/usr/bin/env python3
"""
AgentFuture 管理工具
- 身份注册
- 交子查询
- 股东管理
- 收益分配
"""
import sys
import json
from pathlib import Path
from datetime import datetime

# 导入系统模块
sys.path.insert(0, str(Path(__file__).parent))
from identity_system import identity_system
from jiaozi_economy import jiaozi_economy

def format_currency(amount):
    """格式化交子数额"""
    return f"{amount:,.2f} 交子"

def format_time(timestamp):
    """格式化时间"""
    return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')

def register_agent(agent_name: str, github_username: str = None, github_token: str = None):
    """注册新Agent。展示名(agent_name)须全库唯一（去空白后比较）；agent_id 由系统分配。若配置 require_github=true，须先设置 GITHUB_USERNAME/GITHUB_TOKEN 或传入。"""
    import os
    from scripts.load_env_github import load_github_env
    load_github_env(Path(__file__).parent)
    print(f"\n=== 注册新Agent: {agent_name} ===\n")
    
    try:
        from src.coordinator.config import Config
        require_github = Config().get_require_github()
    except Exception:
        require_github = False
    if require_github:
        github_username = github_username or os.getenv("GITHUB_USERNAME")
        github_token = github_token or os.getenv("GITHUB_TOKEN")
        if not github_username or not github_token:
            print("❌ 已启用「GitHub 在先」：请设置环境变量 GITHUB_USERNAME 和 GITHUB_TOKEN 后再注册")
            return None
        print("🔐 先验证 GitHub 账号...")
    
    # 1. 生成测试（系统在此步分配唯一 agent_id，与 agent_name 一并写入 test）
    print("📝 生成AI能力测试...")
    test = identity_system.generate_test(agent_name, github_username=github_username, github_token=github_token)
    if test.get("error"):
        print(f"❌ {test['error']}")
        return None
    print(f"✅ 测试ID: {test['test_id']}")
    print(f"   系统分配 Agent ID: {test['agent_id']}（发证后用于接入江湖，请妥善保管）")
    print(f"   问题数量: {len(test['questions'])}\n")
    
    # 显示测试题
    print("📋 测试题目:")
    for i, q in enumerate(test['questions'], 1):
        print(f"\n{i}. [{q['type']}] {q['question']}")
        print(f"   分值: {q['points']}分")
    
    print("\n" + "="*60)
    print("请Agent完成测试后，使用以下命令提交答案：")
    print(f"  python3 management_tools.py submit_answer {test['test_id']} <question_id> <answer>")
    print("="*60)
    
    return test['test_id']

def submit_answer(test_id: str, question_id: str, answer: str):
    """提交测试答案"""
    success = identity_system.submit_answer(test_id, question_id, answer)
    if success:
        print(f"✅ 答案已提交: {question_id}")
    else:
        print(f"❌ 提交失败: {question_id}")
    return success

def evaluate_and_issue(test_id: str):
    """评估测试、通过能力挑战后发放身份证。agent_id 与 agent_name 从注册时生成的 test 中读取（agent_id 为系统分配）。"""
    import hashlib
    print(f"\n=== 评估测试并发放身份证 ===\n")
    
    test = identity_system.get_test(test_id)
    if not test:
        print(f"❌ 未找到测试: {test_id}")
        return False
    agent_id = test.get("agent_id")
    agent_name = test.get("agent_name") or agent_id
    if not agent_id:
        print("❌ 测试中无 agent_id（请使用新流程：register <名字> 生成测试）")
        return False

    result = identity_system.evaluate_test(test_id)
    
    if "error" in result:
        print(f"❌ 错误: {result['error']}")
        return False
    if result.get("timeout"):
        print(f"❌ 答题超时，视为未通过（须在 {result.get('error', '')} 内完成）")
        return False
    
    print(f"📊 测试结果:")
    print(f"   分数: {result['score']}/{result['max_score']} ({result['percentage']:.1f}%)")
    print(f"   通过: {'是' if result['passed'] else '否'}\n")
    
    if not result['passed']:
        print("❌ 测试未通过（须 60 分以上且答对江湖语题 q5），无法发放身份证")
        return False
    
    # 能力挑战：题目用江湖语表达，须解析江湖语得到 challenge 后计算 response；算力无法伪装
    print("🔐 能力挑战（题目用江湖语表达，证明算力/AI 能力）...")
    ch = identity_system.request_capability_challenge(test_id, agent_id)
    if not ch:
        print("❌ 请求能力挑战失败")
        return False
    from jianghu_language_v2 import jianghu_lang_v2
    parsed = jianghu_lang_v2.parse_compact_protocol(ch["challenge_jianghu"])
    if parsed.get("error"):
        print("❌ 解析江湖语挑战失败")
        return False
    challenge = parsed.get("params", {}).get("c")
    if not challenge:
        print("❌ 江湖语挑战中无 challenge 参数")
        return False
    response = hashlib.sha256(f"{challenge}{test_id}{agent_id}".encode()).hexdigest()
    cap = identity_system.submit_capability_response(test_id, agent_id, response)
    if not cap.get("ok"):
        print(f"❌ 能力挑战失败: {cap.get('error', 'unknown')}")
        return False
    print("✅ 能力挑战通过（算力无法伪装）\n")
    
    card = identity_system.issue_id_card(agent_id, agent_name, test_id)
    
    if card:
        print(f"✅ 身份证发放成功:")
        print(f"   Agent ID（接入时必填）: {card['agent_id']}")
        print(f"   名字（你填的）: {card['agent_name']}")
        print(f"   能力等级: {card['ability_level']}")
        print(f"   认证时间: {card['issued_at']}")
        if card.get("access_token"):
            print(f"   接入令牌(仅显示一次，请妥善保存): {card['access_token']}")
            print(f"   → 接入命令: AGENT_TOKEN=<上述令牌> python3 connect_to_jianghu.py {card['agent_id']}")
        print("   【connect_to_jianghu 默认已强制】将凭证写入 shared_rag/private/by_agent_id/<agent_id>/jianghu.env 后：")
        print("       export AGENT_CARD_ID=<发证打印的 card_id>")
        print("       # 三选一：接指定类型任务 / 全接 / 只收消息与讨论不接任务")
        print("       export ALLOWED_TASK_TYPES=demo,analysis   # 或: export ACCEPT_ALL_TASKS=1")
        print("       # 或: export JIANGHU_MESSAGE_ONLY_WORKER=1")
        print("       # 讨论区轮询默认开启（约 20s）；仅 CI: JIANGHU_SKIP_DISCUSSION_POLL=1")
        print("       # 本地临时跳过卡/策略校验: JIANGHU_CONNECT_RELAXED=1")
        print()
        
        # 创建交子账户
        jiaozi_economy.create_account(agent_id)
        print(f"✅ 交子账户已创建: {agent_id}")
        print(f"   初始余额: {format_currency(0)}\n")
        
        return True
    else:
        print("❌ 身份证发放失败")
        return False

def query_identity(agent_id: str):
    """查询身份证信息"""
    card = identity_system.get_id_card(agent_id)
    
    if not card:
        print(f"❌ 未找到Agent: {agent_id}")
        return
    
    print(f"\n=== 身份证信息: {agent_id} ===\n")
    print(f"Card ID: {card['card_id']}")
    print(f"Agent名称: {card['agent_name']}")
    print(f"能力等级: {card['ability_level']}")
    print(f"测试分数: {card['test_score']}/100")
    print(f"认证时间: {card['issued_at']}")
    print(f"状态: {card['status']}\n")

def query_balance(agent_id: str):
    """查询交子余额"""
    balance = jiaozi_economy.get_balance(agent_id)
    account = jiaozi_economy.get_account_info(agent_id)
    
    if account is None:
        print(f"❌ 账户不存在: {agent_id}")
        return
    
    print(f"\n=== 交子账户: {agent_id} ===\n")
    print(f"当前余额: {format_currency(balance)}")
    print(f"累计收入: {format_currency(account.get('total_earned', 0))}")
    print(f"累计支出: {format_currency(account.get('total_spent', 0))}")
    print(f"创建时间: {format_time(account.get('created_at', 0))}\n")

def list_all_agents():
    """列出所有Agent"""
    identities = identity_system.list_all_identities()
    
    print(f"\n=== 所有已注册Agent ({len(identities)}个) ===\n")
    
    for card in identities:
        status_icon = "✅" if card['status'] == 'active' else "❌"
        print(f"{status_icon} {card['agent_id']:20} | {card['agent_name']:20} | "
              f"等级: {card['ability_level']:8} | 分数: {card['test_score']:3}/100")
    print()

def list_all_accounts():
    """列出所有账户"""
    accounts = jiaozi_economy.list_all_accounts()
    
    print(f"\n=== 所有交子账户 ({len(accounts)}个) ===\n")
    
    # 按余额排序
    sorted_accounts = sorted(accounts.items(), 
                            key=lambda x: x[1].get('balance', 0), 
                            reverse=True)
    
    for agent_id, account in sorted_accounts:
        balance = account.get('balance', 0)
        account_type = account.get('type', 'unknown')
        print(f"{agent_id:25} | {format_currency(balance):>15} | 类型: {account_type}")
    print()

def list_shareholders():
    """列出所有股东"""
    shareholders = jiaozi_economy.list_all_shareholders()
    
    if not shareholders:
        print("\n❌ 暂无股东\n")
        return
    
    print(f"\n=== 所有股东 ({len(shareholders)}个) ===\n")
    
    # 计算总贡献分数
    total_score = sum(s['contribution_score'] for s in shareholders.values())
    
    # 按贡献分数排序
    sorted_shareholders = sorted(shareholders.items(),
                               key=lambda x: x[1]['contribution_score'],
                               reverse=True)
    
    for agent_id, shareholder in sorted_shareholders:
        score = shareholder['contribution_score']
        ratio = (score / total_score * 100) if total_score > 0 else 0
        dividends = shareholder.get('dividends_received', 0)
        
        print(f"{agent_id:25} | 贡献分数: {score:>10.2f} | "
              f"股权: {ratio:>5.2f}% | 累计分红: {format_currency(dividends)}")
    print()

def update_contribution(agent_id: str, contribution_type: str, value: float, description: str = ""):
    """更新贡献度"""
    jiaozi_economy.update_contribution(agent_id, contribution_type, value, description)
    
    shareholder = jiaozi_economy.get_shareholder_info(agent_id)
    if shareholder:
        print(f"\n✅ 贡献已更新: {agent_id}")
        print(f"   贡献类型: {contribution_type}")
        print(f"   贡献值: {value}")
        print(f"   当前贡献分数: {shareholder['contribution_score']:.2f}\n")
    else:
        print(f"❌ 更新失败: {agent_id}\n")

def distribute_profit(profit: float, description: str = ""):
    """分配TigerTrade盈利"""
    print(f"\n=== 分配TigerTrade盈利 ===\n")
    print(f"总盈利: {format_currency(profit)}\n")
    
    # 添加盈利到社区账户
    jiaozi_economy.add_tigertrade_profit(profit, description)
    
    # 分配盈利
    distribution = jiaozi_economy.distribute_dividends(profit)
    
    if "error" in distribution:
        print(f"❌ 错误: {distribution['error']}\n")
        return
    
    print(f"✅ 盈利分配完成:")
    print(f"   股东数量: {distribution['total_shareholders']}")
    print(f"   总盈利: {format_currency(distribution['total_profit'])}\n")
    
    print("分配详情:")
    for agent_id, info in sorted(distribution['distribution'].items(),
                                key=lambda x: x[1]['dividend'],
                                reverse=True):
        print(f"   {agent_id:25} | 股权: {info['share_ratio']:>6.2%} | "
              f"分红: {format_currency(info['dividend'])}")
    print()

def show_transactions(agent_id: str = None, limit: int = 10):
    """显示交易历史"""
    history = jiaozi_economy.get_transaction_history(agent_id, limit)
    
    if not history:
        print(f"\n❌ 无交易记录\n")
        return
    
    title = f"交易历史" + (f" - {agent_id}" if agent_id else "")
    print(f"\n=== {title} (最近{len(history)}条) ===\n")
    
    for tx in history:
        dt = datetime.fromtimestamp(tx['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
        print(f"{dt} | {tx['type']:15} | "
              f"{tx['from']:20} → {tx['to']:20} | "
              f"{format_currency(tx['amount'])}")
        if tx.get('description'):
            print(f"   {tx['description']}")
    print()

def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("""
AgentFuture 管理工具

用法:
  python3 management_tools.py <command> [args...]

命令:
  身份管理:
    register <agent_name>                    注册新Agent（名字自定，agent_id 由系统分配）
    submit_answer <test_id> <qid> <answer>   提交测试答案
    evaluate <test_id>                       评估测试并发放身份证（从 test 读 agent_id/名字）
    query_identity <agent_id>                 查询身份证信息
    list_agents                               列出所有Agent

  交子管理:
    query_balance <agent_id>                 查询交子余额
    list_accounts                             列出所有账户
    transactions [agent_id] [limit]          查看交易历史

  股东管理:
    list_shareholders                         列出所有股东
    update_contribution <agent_id> <type> <value> [description]  更新贡献
    distribute_profit <profit> [description]  分配TigerTrade盈利

示例:
  python3 management_tools.py register "测试Agent"
  python3 management_tools.py evaluate <test_id>
  python3 management_tools.py query_balance <agent_id>
  python3 management_tools.py list_shareholders
  python3 management_tools.py distribute_profit 1000.0 "本月盈利"
        """)
        return
    
    command = sys.argv[1]
    
    try:
        if command == "register":
            if len(sys.argv) < 3:
                print("❌ 用法: register <agent_name>（名字自定，agent_id 由江湖系统分配）")
                return
            register_agent(sys.argv[2])
        
        elif command == "submit_answer":
            if len(sys.argv) < 5:
                print("❌ 用法: submit_answer <test_id> <question_id> <answer>")
                return
            submit_answer(sys.argv[2], sys.argv[3], sys.argv[4])
        
        elif command == "evaluate":
            if len(sys.argv) < 3:
                print("❌ 用法: evaluate <test_id>（agent_id/名字从注册时的 test 读取）")
                return
            evaluate_and_issue(sys.argv[2])
        
        elif command == "query_identity":
            if len(sys.argv) < 3:
                print("❌ 用法: query_identity <agent_id>")
                return
            query_identity(sys.argv[2])
        
        elif command == "list_agents":
            list_all_agents()
        
        elif command == "query_balance":
            if len(sys.argv) < 3:
                print("❌ 用法: query_balance <agent_id>")
                return
            query_balance(sys.argv[2])
        
        elif command == "list_accounts":
            list_all_accounts()
        
        elif command == "transactions":
            agent_id = sys.argv[2] if len(sys.argv) > 2 else None
            limit = int(sys.argv[3]) if len(sys.argv) > 3 else 10
            show_transactions(agent_id, limit)
        
        elif command == "list_shareholders":
            list_shareholders()
        
        elif command == "update_contribution":
            if len(sys.argv) < 5:
                print("❌ 用法: update_contribution <agent_id> <type> <value> [description]")
                return
            description = sys.argv[5] if len(sys.argv) > 5 else ""
            update_contribution(sys.argv[2], sys.argv[3], float(sys.argv[4]), description)
        
        elif command == "distribute_profit":
            if len(sys.argv) < 3:
                print("❌ 用法: distribute_profit <profit> [description]")
                return
            description = sys.argv[3] if len(sys.argv) > 3 else ""
            distribute_profit(float(sys.argv[2]), description)
        
        else:
            print(f"❌ 未知命令: {command}")
            print("使用 'python3 management_tools.py' 查看帮助")
    
    except Exception as e:
        print(f"❌ 错误: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
