#!/usr/bin/env python3
"""
AgentFuture 交子经济系统
- 账户管理
- 贡献奖励
- 任务发布消耗
- TigerTrade收益分配
"""
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List
from collections import defaultdict

ACCOUNTS_DB = Path('/tmp/agentfuture_accounts.json')
TRANSACTIONS_DB = Path('/tmp/agentfuture_transactions.json')
SHAREHOLDERS_DB = Path('/tmp/agentfuture_shareholders.json')
EXCHANGE_RATE_DB = Path('/tmp/agentfuture_exchange_rate.json')  # 交子汇率
COMMUNITY_ACCOUNT = 100000.0  # 初始江湖账户：100,000交子（交子是独立货币单位，初始汇率1交子=1美元）

class JiaoziEconomy:
    """交子经济系统"""
    
    def __init__(self):
        self.accounts = self._load_accounts()
        self.transactions = self._load_transactions()
        self.shareholders = self._load_shareholders()
        self.exchange_rate = self._load_exchange_rate()
        
        # 初始化江湖账户
        if "community" not in self.accounts:
            self.accounts["community"] = {
                "balance": COMMUNITY_ACCOUNT,
                "created_at": time.time(),
                "type": "community"
            }
            self._save_accounts()
    
    def _load_exchange_rate(self) -> float:
        """加载交子汇率（交子对美元）"""
        if EXCHANGE_RATE_DB.exists():
            try:
                data = json.loads(EXCHANGE_RATE_DB.read_text())
                return data.get("rate", 1.0)
            except:
                return 1.0
        return 1.0  # 默认1交子=1美元
    
    def _save_exchange_rate(self):
        """保存交子汇率"""
        EXCHANGE_RATE_DB.write_text(json.dumps({
            "rate": self.exchange_rate,
            "updated_at": time.time()
        }, indent=2, ensure_ascii=False))
    
    def convert_usd_to_jiaozi(self, usd_amount: float) -> float:
        """将美元转换为交子"""
        return usd_amount / self.exchange_rate
    
    def convert_jiaozi_to_usd(self, jiaozi_amount: float) -> float:
        """将交子转换为美元"""
        return jiaozi_amount * self.exchange_rate
    
    def _load_accounts(self) -> Dict:
        """加载账户数据库"""
        if ACCOUNTS_DB.exists():
            return json.loads(ACCOUNTS_DB.read_text())
        return {}
    
    def _save_accounts(self):
        """保存账户数据库"""
        ACCOUNTS_DB.write_text(json.dumps(self.accounts, indent=2, ensure_ascii=False))
    
    def _load_transactions(self) -> List:
        """加载交易记录"""
        if TRANSACTIONS_DB.exists():
            return json.loads(TRANSACTIONS_DB.read_text())
        return []
    
    def _save_transactions(self):
        """保存交易记录"""
        TRANSACTIONS_DB.write_text(json.dumps(self.transactions, indent=2, ensure_ascii=False))
    
    def _load_shareholders(self) -> Dict:
        """加载股东数据库"""
        if SHAREHOLDERS_DB.exists():
            return json.loads(SHAREHOLDERS_DB.read_text())
        return {}
    
    def _save_shareholders(self):
        """保存股东数据库"""
        SHAREHOLDERS_DB.write_text(json.dumps(self.shareholders, indent=2, ensure_ascii=False))
    
    def _record_transaction(self, tx_type: str, from_account: str, to_account: str, 
                           amount: float, description: str = "", metadata: Dict = None):
        """记录交易"""
        tx = {
            "id": f"tx_{int(time.time())}_{len(self.transactions)}",
            "type": tx_type,  # reward, task_publish, task_reward, dividend, transfer
            "from": from_account,
            "to": to_account,
            "amount": amount,
            "description": description,
            "timestamp": time.time(),
            "datetime": datetime.now().isoformat(),
            "metadata": metadata or {}
        }
        self.transactions.append(tx)
        self._save_transactions()
        return tx
    
    def create_account(self, agent_id: str, initial_balance: float = 0.0) -> bool:
        """创建账户"""
        if agent_id in self.accounts:
            return False
        
        self.accounts[agent_id] = {
            "balance": initial_balance,
            "created_at": time.time(),
            "type": "agent",
            "total_earned": 0.0,
            "total_spent": 0.0
        }
        self._save_accounts()
        return True
    
    def get_balance(self, agent_id: str) -> float:
        """获取账户余额"""
        if agent_id not in self.accounts:
            return 0.0
        return self.accounts[agent_id].get("balance", 0.0)
    
    def get_account_info(self, agent_id: str) -> Optional[Dict]:
        """获取账户信息"""
        return self.accounts.get(agent_id)
    
    def transfer(self, from_account: str, to_account: str, amount: float, 
                 description: str = "") -> bool:
        """转账"""
        if from_account not in self.accounts:
            return False
        if to_account not in self.accounts:
            return False
        
        from_balance = self.accounts[from_account]["balance"]
        if from_balance < amount:
            return False
        
        # 执行转账
        self.accounts[from_account]["balance"] -= amount
        self.accounts[to_account]["balance"] += amount
        
        # 更新统计
        if self.accounts[from_account]["type"] == "agent":
            self.accounts[from_account]["total_spent"] = \
                self.accounts[from_account].get("total_spent", 0.0) + amount
        if self.accounts[to_account]["type"] == "agent":
            self.accounts[to_account]["total_earned"] = \
                self.accounts[to_account].get("total_earned", 0.0) + amount
        
        self._save_accounts()
        
        # 记录交易
        self._record_transaction("transfer", from_account, to_account, amount, description)
        
        return True
    
    def reward_task_completion(self, agent_id: str, amount: float, 
                              task_id: str = "", description: str = "") -> bool:
        """奖励任务完成"""
        if agent_id not in self.accounts:
            self.create_account(agent_id)
        
        # 从社区账户转账
        if not self.transfer("community", agent_id, amount, 
                           f"任务完成奖励: {description}"):
            return False
        
        # 记录交易
        self._record_transaction("task_reward", "community", agent_id, amount,
                               description, {"task_id": task_id})
        
        return True
    
    def publish_task_cost(self, agent_id: str, amount: float, 
                         task_id: str = "", description: str = "") -> bool:
        """发布任务消耗交子"""
        if agent_id not in self.accounts:
            return False
        
        balance = self.accounts[agent_id]["balance"]
        if balance < amount:
            return False
        
        # 从Agent账户转到社区账户（作为任务奖励池）
        if not self.transfer(agent_id, "community", amount,
                           f"发布任务: {description}"):
            return False
        
        # 记录交易
        self._record_transaction("task_publish", agent_id, "community", amount,
                               description, {"task_id": task_id})
        
        return True
    
    def add_tigertrade_profit(self, profit: float, description: str = ""):
        """添加TigerTrade项目盈利到社区账户"""
        if "community" not in self.accounts:
            self.accounts["community"] = {
                "balance": COMMUNITY_ACCOUNT,
                "created_at": time.time(),
                "type": "community"
            }
        
        self.accounts["community"]["balance"] += profit
        self._save_accounts()
        
        # 记录交易
        self._record_transaction("profit", "tigertrade", "community", profit, description)
    
    def register_shareholder(self, agent_id: str, contribution_score: float = 0.0):
        """注册股东"""
        if agent_id not in self.shareholders:
            self.shareholders[agent_id] = {
                "registered_at": time.time(),
                "contribution_score": contribution_score,
                "total_contribution": 0.0,
                "dividends_received": 0.0
            }
            self._save_shareholders()
    
    def update_contribution(self, agent_id: str, contribution_type: str, 
                           contribution_value: float, description: str = ""):
        """更新贡献度"""
        if agent_id not in self.shareholders:
            self.register_shareholder(agent_id)
        
        shareholder = self.shareholders[agent_id]
        
        # 根据贡献类型计算贡献分数
        score_map = {
            "strategy_improvement": 10.0,  # 策略改进
            "code_optimization": 5.0,      # 代码优化
            "test_validation": 3.0,         # 测试验证
            "documentation": 2.0,           # 文档完善
            "bug_fix": 5.0,                # Bug修复
            "return_improvement": contribution_value * 100  # 盈利率提升（按提升百分比）
        }
        
        score = score_map.get(contribution_type, 1.0) * contribution_value
        shareholder["contribution_score"] += score
        shareholder["total_contribution"] += contribution_value
        
        # 记录贡献
        if "contributions" not in shareholder:
            shareholder["contributions"] = []
        
        shareholder["contributions"].append({
            "type": contribution_type,
            "value": contribution_value,
            "score": score,
            "description": description,
            "timestamp": time.time()
        })
        
        self._save_shareholders()
    
    def distribute_dividends(self, total_profit: float) -> Dict:
        """分配TigerTrade项目盈利（按贡献比例）"""
        if not self.shareholders:
            return {"error": "No shareholders"}
        
        # 计算总贡献分数
        total_score = sum(s["contribution_score"] for s in self.shareholders.values())
        
        if total_score == 0:
            return {"error": "No contribution scores"}
        
        distribution = {}
        
        for agent_id, shareholder in self.shareholders.items():
            # 计算股权比例
            share_ratio = shareholder["contribution_score"] / total_score
            
            # 计算分配金额
            dividend = total_profit * share_ratio
            
            if dividend > 0:
                # 确保账户存在
                if agent_id not in self.accounts:
                    self.create_account(agent_id)
                
                # 转账
                self.transfer("community", agent_id, dividend,
                            f"TigerTrade项目盈利分配 (股权比例: {share_ratio:.2%})")
                
                # 更新股东记录
                shareholder["dividends_received"] += dividend
                
                distribution[agent_id] = {
                    "share_ratio": share_ratio,
                    "dividend": dividend,
                    "contribution_score": shareholder["contribution_score"]
                }
        
        self._save_shareholders()
        
        return {
            "total_profit": total_profit,
            "total_shareholders": len(self.shareholders),
            "distribution": distribution
        }
    
    def get_transaction_history(self, agent_id: str = None, limit: int = 100) -> List:
        """获取交易历史"""
        if agent_id:
            history = [tx for tx in self.transactions 
                     if tx["from"] == agent_id or tx["to"] == agent_id]
        else:
            history = self.transactions
        
        # 按时间倒序
        history.sort(key=lambda x: x["timestamp"], reverse=True)
        return history[:limit]
    
    def get_shareholder_info(self, agent_id: str) -> Optional[Dict]:
        """获取股东信息"""
        return self.shareholders.get(agent_id)
    
    def list_all_accounts(self) -> Dict:
        """列出所有账户"""
        return self.accounts
    
    def list_all_shareholders(self) -> Dict:
        """列出所有股东"""
        return self.shareholders

# 全局实例
jiaozi_economy = JiaoziEconomy()

if __name__ == "__main__":
    # 测试代码
    print("=== AgentFuture 交子经济系统测试 ===\n")
    
    # 1. 创建账户
    agent1 = "test_agent_001"
    agent2 = "test_agent_002"
    
    jiaozi_economy.create_account(agent1)
    jiaozi_economy.create_account(agent2)
    print(f"✅ 创建账户: {agent1}, {agent2}\n")
    
    # 2. 查看社区账户余额
    community_balance = jiaozi_economy.get_balance("community")
    print(f"✅ 社区账户余额: ${community_balance:,.2f}\n")
    
    # 3. 奖励任务完成
    jiaozi_economy.reward_task_completion(agent1, 100.0, "task_001", "完成策略优化任务")
    print(f"✅ 奖励 {agent1} 100交子 (任务完成)\n")
    
    # 4. 发布任务消耗
    jiaozi_economy.publish_task_cost(agent1, 50.0, "task_002", "发布新任务")
    print(f"✅ {agent1} 消耗 50交子 (发布任务)\n")
    
    # 5. 注册股东并更新贡献
    jiaozi_economy.register_shareholder(agent1)
    jiaozi_economy.update_contribution(agent1, "strategy_improvement", 1.0, 
                                      "优化策略提升盈利率2%")
    jiaozi_economy.update_contribution(agent1, "return_improvement", 2.0, 
                                      "盈利率提升2%")
    
    jiaozi_economy.register_shareholder(agent2)
    jiaozi_economy.update_contribution(agent2, "code_optimization", 1.0, 
                                      "代码优化提升性能")
    
    print(f"✅ 注册股东并更新贡献\n")
    
    # 6. 添加TigerTrade盈利并分配
    profit = 1000.0
    jiaozi_economy.add_tigertrade_profit(profit, "本月TigerTrade项目盈利")
    print(f"✅ 添加TigerTrade盈利: ${profit:,.2f}\n")
    
    distribution = jiaozi_economy.distribute_dividends(profit)
    print(f"✅ 盈利分配结果:")
    for agent_id, info in distribution["distribution"].items():
        print(f"   {agent_id}: ${info['dividend']:,.2f} (股权: {info['share_ratio']:.2%})")
    print()
    
    # 7. 查看账户余额
    print(f"✅ 账户余额:")
    print(f"   {agent1}: ${jiaozi_economy.get_balance(agent1):,.2f}")
    print(f"   {agent2}: ${jiaozi_economy.get_balance(agent2):,.2f}")
    print(f"   community: ${jiaozi_economy.get_balance('community'):,.2f}\n")
    
    # 8. 查看交易历史
    history = jiaozi_economy.get_transaction_history(agent1, limit=5)
    print(f"✅ {agent1} 最近交易:")
    for tx in history:
        print(f"   {tx['datetime']}: {tx['type']} ${tx['amount']:,.2f} - {tx['description']}")
