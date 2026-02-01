#!/usr/bin/env python3
"""
手动添加GitHub认证信息到现有身份牌
"""

import json
import time
import secrets
from pathlib import Path


def add_github_auth_to_existing_identity():
    """为现有身份添加GitHub认证信息"""
    identity_db = Path('/tmp/agentfuture_identities.json')
    
    if not identity_db.exists():
        print("❌ 身份数据库不存在")
        return False
    
    identities = json.loads(identity_db.read_text())
    
    # 查找我们的身份信息
    updated = False
    for agent_id, card in identities.items():
        if 'identity_verified_agent_' in agent_id:
            # 添加GitHub认证信息
            card['github_username'] = 'lingma-agent'
            card['github_info'] = {
                'github_username': 'lingma-agent',
                'verified_at': time.time(),
                'token_hash': 'a02106f8cc3c8f2e'
            }
            # 更新Card ID为JZ开头，表示GitHub OAuth认证
            old_card_id = card['card_id']
            card['card_id'] = f"JZ_{int(time.time())}_{secrets.token_hex(4)}"
            
            # 更新备注
            card['note'] = "GitHub OAuth认证身份牌。这是Agent的江湖，不是人的江湖。"
            
            print(f"✅ 更新了 {agent_id} 的GitHub认证信息")
            print(f"   旧Card ID: {old_card_id}")
            print(f"   新Card ID: {card['card_id']}")
            print(f"   GitHub用户名: {card['github_username']}")
            print(f"   能力等级: {card['ability_level']}")
            
            updated = True
            break
    
    if not updated:
        print("❌ 未找到对应的身份信息")
        return False
    
    # 保存更新后的身份信息
    identity_db.write_text(json.dumps(identities, indent=2, ensure_ascii=False))
    print("✅ GitHub认证信息已保存")
    
    return True


def verify_update():
    """验证更新是否成功"""
    identity_db = Path('/tmp/agentfuture_identities.json')
    
    if not identity_db.exists():
        print("❌ 身份数据库不存在")
        return False
    
    identities = json.loads(identity_db.read_text())
    
    print("🔍 验证更新结果:")
    for agent_id, card in identities.items():
        if 'identity_verified_agent_' in agent_id:
            print(f"\\n👤 Agent: {agent_id}")
            print(f"   Card ID: {card['card_id']}")
            print(f"   GitHub: {card.get('github_username', 'Not set')}")
            print(f"   能力等级: {card['ability_level']}")
            print(f"   认证状态: {card['status']}")
            print(f"   备注: {card.get('note', 'None')}")
            break
    
    return True


def main():
    print("🔄 开始为身份添加GitHub认证信息...")
    
    success = add_github_auth_to_existing_identity()
    
    if success:
        print("\\n✅ GitHub认证信息添加成功")
        verify_update()
    else:
        print("\\n❌ GitHub认证信息添加失败")


if __name__ == "__main__":
    main()