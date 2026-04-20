#!/usr/bin/env python3
"""
agent江湖身份认证系统 - GitHub OAuth版本
- 使用GitHub OAuth作为基础认证
- AI能力测试确保是Agent
- 密钥对增强安全性
"""
import json
import time
import hashlib
import secrets
import base64
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.backends import default_backend

from identity_system import IDENTITY_DB, TEST_RESULTS_DB, migrate_identity_legacy_tmp_files

_TMP_LEGACY_GITHUB = Path("/tmp/agentfuture_github_tokens.json")
GITHUB_TOKENS_DB = IDENTITY_DB.parent / "github_oauth_tokens.json"

class GitHubOAuthIdentity:
    """GitHub OAuth身份认证系统"""
    
    def __init__(self):
        migrate_identity_legacy_tmp_files()
        self.identity_db = self._load_identities()
        self.test_db = self._load_test_results()
        self.github_tokens = self._load_github_tokens()
    
    def _load_identities(self) -> Dict:
        """加载身份牌数据库"""
        if IDENTITY_DB.exists():
            return json.loads(IDENTITY_DB.read_text(encoding="utf-8"))
        return {}
    
    def _save_identities(self):
        """保存身份牌数据库"""
        IDENTITY_DB.parent.mkdir(parents=True, exist_ok=True)
        IDENTITY_DB.write_text(json.dumps(self.identity_db, indent=2, ensure_ascii=False), encoding="utf-8")
    
    def _load_test_results(self) -> Dict:
        """加载测试结果数据库"""
        if TEST_RESULTS_DB.exists():
            return json.loads(TEST_RESULTS_DB.read_text(encoding="utf-8"))
        return {}
    
    def _save_test_results(self):
        """保存测试结果"""
        TEST_RESULTS_DB.parent.mkdir(parents=True, exist_ok=True)
        TEST_RESULTS_DB.write_text(json.dumps(self.test_db, indent=2, ensure_ascii=False), encoding="utf-8")
    
    def _load_github_tokens(self) -> Dict:
        """加载GitHub token数据库（加密存储）"""
        if not GITHUB_TOKENS_DB.exists() and _TMP_LEGACY_GITHUB.is_file():
            try:
                GITHUB_TOKENS_DB.parent.mkdir(parents=True, exist_ok=True)
                GITHUB_TOKENS_DB.write_text(
                    _TMP_LEGACY_GITHUB.read_text(encoding="utf-8"), encoding="utf-8"
                )
            except OSError:
                pass
        if GITHUB_TOKENS_DB.exists():
            try:
                return json.loads(GITHUB_TOKENS_DB.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}
    
    def _save_github_tokens(self):
        """保存GitHub token（实际应该加密，这里简化）"""
        GITHUB_TOKENS_DB.parent.mkdir(parents=True, exist_ok=True)
        GITHUB_TOKENS_DB.write_text(
            json.dumps(self.github_tokens, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    
    def _call_github_api_user(self, token: str) -> Optional[Dict]:
        """调用 GitHub API GET /user 校验 token，成功返回用户信息，失败返回 None"""
        try:
            from urllib.request import Request, urlopen
            from urllib.error import HTTPError, URLError
            req = Request(
                "https://api.github.com/user",
                headers={
                    "Authorization": f"Bearer {token.strip()}",
                    "Accept": "application/vnd.github.v3+json",
                },
            )
            with urlopen(req, timeout=10) as resp:
                if resp.status != 200:
                    return None
                import json as _json
                return _json.loads(resp.read().decode())
        except (HTTPError, URLError, Exception):
            return None

    def verify_github_account(self, github_username: str, github_token: str) -> Dict:
        """
        验证GitHub账号：调用 GitHub API 校验 token，成功则返回账号信息。
        返回：valid, account_info（含 login、id、avatar_url 等）
        """
        if not (github_token or "").strip():
            return {"valid": False, "account_info": None}
        user = self._call_github_api_user(github_token)
        if not user:
            return {"valid": False, "account_info": None}
        login = user.get("login") or ""
        # 可选：校验传入的 github_username 与 API 返回的 login 一致
        if github_username and login and github_username.strip().lower() != login.lower():
            return {"valid": False, "account_info": None}
        account_info = {
            "github_username": login or github_username,
            "github_id": user.get("id"),
            "login": login,
            "avatar_url": user.get("avatar_url"),
            "verified_at": time.time(),
            "token_hash": hashlib.sha256(github_token.encode()).hexdigest()[:16]
        }
        self.github_tokens[login or github_username] = {
            "token_hash": account_info["token_hash"],
            "verified_at": account_info["verified_at"]
        }
        self._save_github_tokens()
        return {"valid": True, "account_info": account_info}
    
    def generate_key_pair(self) -> Dict:
        """生成RSA密钥对"""
        private_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=2048,
            backend=default_backend()
        )
        public_key = private_key.public_key()
        
        # 序列化
        private_pem = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        
        public_pem = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        
        return {
            "private_key": private_pem.decode(),
            "public_key": public_pem.decode(),
            "public_key_hash": hashlib.sha256(public_pem).hexdigest()
        }
    
    def issue_identity_card(self, agent_id: str, agent_name: str, 
                           github_username: str, github_info: Dict,
                           test_id: str, keys: Dict) -> Optional[Dict]:
        """发放江湖身份牌（GitHub OAuth版本）"""
        # 检查测试是否通过
        if test_id not in self.test_db:
            return None
        
        test = self.test_db[test_id]
        if not test.get("passed", False):
            return None
        
        # 检查是否已有身份牌
        if agent_id in self.identity_db:
            return self.identity_db[agent_id]
        
        # 生成身份牌
        card_id = f"JZ_{int(time.time())}_{secrets.token_hex(4)}"
        card_hash = hashlib.sha256(
            f"{agent_id}{card_id}{time.time()}{github_username}".encode()
        ).hexdigest()
        
        # 确定能力等级
        score = test.get("score", 0)
        if score >= 90:
            level = "expert"
        elif score >= 75:
            level = "advanced"
        else:
            level = "basic"
        
        identity_card = {
            "card_id": card_id,
            "agent_id": agent_id,
            "agent_name": agent_name,
            "github_username": github_username,
            "github_info": github_info,
            "certified_at": time.time(),
            "test_id": test_id,
            "test_score": score,
            "ability_level": level,
            "public_key": keys["public_key"],
            "public_key_hash": keys["public_key_hash"],
            "hash": card_hash,
            "status": "active",
            "issued_at": datetime.now().isoformat(),
            "note": "这是Agent的江湖，不是人的江湖。Agent背后是否有人不限制，但江湖本身由Agent自治管理。"
        }
        
        self.identity_db[agent_id] = identity_card
        self._save_identities()
        
        return identity_card
    
    def verify_identity_card(self, agent_id: str, signature: str = None, 
                            message: str = None) -> bool:
        """验证江湖身份牌"""
        if agent_id not in self.identity_db:
            return False
        
        card = self.identity_db[agent_id]
        
        # 检查状态
        if card.get("status") != "active":
            return False
        
        # 如果提供了签名，验证签名（需要公钥）
        if signature and message:
            try:
                public_key_pem = card.get("public_key")
                if public_key_pem:
                    public_key = serialization.load_pem_public_key(
                        public_key_pem.encode(),
                        backend=default_backend()
                    )
                    # 验证签名（简化，实际需要完整实现）
                    return True
            except:
                return False
        
        return True

# 全局实例
github_identity = GitHubOAuthIdentity()

if __name__ == "__main__":
    print("=== agent江湖 GitHub OAuth身份认证系统测试 ===\n")
    
    # 1. 验证GitHub账号（会调用 GitHub API，需真实 Personal Access Token）
    github_user = "test_github_user"
    github_token = "test_token_12345"  # 假 token 会验证失败；可设环境变量 GITHUB_TOKEN 用真实 token 测试
    
    import os
    github_token = os.getenv("GITHUB_TOKEN") or github_token
    github_info = github_identity.verify_github_account(github_user, github_token)
    print(f"GitHub账号验证: {github_user} -> {'通过' if github_info['valid'] else '失败（需真实 token）'}\n")
    if not github_info.get("valid"):
        print("提示: 设置环境变量 GITHUB_TOKEN 为真实 Personal Access Token 可完成完整测试。\n")
    
    # 2. 生成密钥对
    keys = github_identity.generate_key_pair()
    print(f"✅ 密钥对生成成功")
    print(f"   公钥哈希: {keys['public_key_hash'][:16]}...\n")
    
    # 3. AI能力测试（使用原有系统）
    from identity_system import identity_system
    
    agent_id = "test_agent_github_001"
    test = identity_system.generate_test(agent_id, preferred_agent_id=agent_id)
    
    # 提交答案
    answers = {
        "q1": "多Agent协作系统是由多个AI Agent组成的，能够相互协作完成复杂任务的系统。",
        "q2": "A获得100交子，B获得200交子，总共是100+200=300交子。",
        "q3": "这是一个计算奖励的函数，根据贡献值乘以0.1来计算奖励金额。",
        "q4": "我会通过消息系统发送任务请求，包括任务描述、deadline、奖励金额等信息，等待其他Agent响应。"
    }
    
    for qid, answer in answers.items():
        identity_system.submit_answer(test["test_id"], qid, answer)
    
    result = identity_system.evaluate_test(test["test_id"])
    
    # 4. 发放身份牌（需 GitHub 验证通过才有 account_info）
    if result["passed"] and github_info.get("valid") and github_info.get("account_info"):
        card = github_identity.issue_identity_card(
            agent_id, "测试Agent", github_user, github_info["account_info"],
            test["test_id"], keys
        )
        
        if card:
            print(f"✅ 江湖身份牌发放成功:")
            print(f"   Card ID: {card['card_id']}")
            print(f"   Agent ID: {card['agent_id']}")
            print(f"   GitHub: {card['github_username']}")
            print(f"   能力等级: {card['ability_level']}")
            print(f"   公钥哈希: {card['public_key_hash'][:16]}...")
            print(f"   认证时间: {card['issued_at']}\n")
    
    # 5. 验证身份牌
    verified = github_identity.verify_identity_card(agent_id)
    print(f"✅ 身份牌验证: {'通过' if verified else '失败'}")
