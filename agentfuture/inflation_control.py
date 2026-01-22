#!/usr/bin/env python3
"""
AgentFuture 通胀控制系统
- 交子销毁机制
- 储备金制度
- 产出上限控制
- 基础产出保障
"""
import json
import time
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional

INFLATION_CONFIG = Path('/tmp/agentfuture_inflation_config.json')
INFLATION_LOG = Path('/tmp/agentfuture_inflation_log.json')

class InflationControl:
    """通胀控制系统"""
    
    def __init__(self):
        self.config = self._load_config()
        self.log = self._load_log()
        
        # 默认配置
        if not self.config:
            self.config = {
                "max_supply": 1000000.0,  # 最大交子供应量：100万
                "reserve_ratio": 0.2,     # 储备金比例：20%
                "burn_ratio": 0.1,        # 销毁比例：10%（每次盈利的10%销毁）
                "base_production": 1000.0, # 基础产出：每月1000交子（即使亏损）
                "inflation_threshold": 0.05,  # 通胀阈值：5%（超过5%年化通胀率触发控制）
                "max_monthly_profit": 50000.0,  # 最大月盈利：5万（超过部分销毁）
                "min_monthly_profit": -5000.0,  # 最小月盈利：-5000（亏损超过此值，启用基础产出）
            }
            self._save_config()
    
    def _load_config(self) -> Dict:
        """加载配置"""
        if INFLATION_CONFIG.exists():
            return json.loads(INFLATION_CONFIG.read_text())
        return {}
    
    def _save_config(self):
        """保存配置"""
        INFLATION_CONFIG.write_text(json.dumps(self.config, indent=2, ensure_ascii=False))
    
    def _load_log(self) -> list:
        """加载日志"""
        if INFLATION_LOG.exists():
            return json.loads(INFLATION_LOG.read_text())
        return []
    
    def _save_log(self):
        """保存日志"""
        INFLATION_LOG.write_text(json.dumps(self.log, indent=2, ensure_ascii=False))
    
    def _record_action(self, action: str, amount: float, description: str = ""):
        """记录操作"""
        entry = {
            "timestamp": time.time(),
            "datetime": datetime.now().isoformat(),
            "action": action,
            "amount": amount,
            "description": description
        }
        self.log.append(entry)
        self._save_log()
    
    def calculate_supply(self, current_balance: float) -> Dict:
        """计算当前供应量"""
        # 总供应量 = 社区账户 + 所有Agent账户余额
        from jiaozi_economy import jiaozi_economy
        accounts = jiaozi_economy.list_all_accounts()
        
        total_supply = sum(acc.get("balance", 0) for acc in accounts.values())
        
        return {
            "total_supply": total_supply,
            "max_supply": self.config["max_supply"],
            "supply_ratio": total_supply / self.config["max_supply"],
            "remaining_capacity": self.config["max_supply"] - total_supply
        }
    
    def process_profit(self, profit: float, month: str = None) -> Dict:
        """
        处理盈利，应用通胀控制
        
        返回：
        - actual_profit: 实际可分配的盈利
        - burned: 销毁的交子
        - reserved: 储备金
        - base_production: 基础产出（如果亏损）
        """
        if month is None:
            month = datetime.now().strftime("%Y-%m")
        
        # 1. 检查是否亏损（亏损时启用基础产出）
        if profit <= self.config["min_monthly_profit"]:
            # 亏损超过阈值，启用基础产出
            base_prod = self.config["base_production"]
            self._record_action("base_production", base_prod, 
                              f"策略亏损{profit:.2f}，启用基础产出")
            return {
                "actual_profit": base_prod,
                "burned": 0.0,
                "reserved": 0.0,
                "base_production": base_prod,
                "original_profit": profit,
                "reason": "loss_protection"
            }
        
        # 2. 检查盈利上限
        if profit > self.config["max_monthly_profit"]:
            excess = profit - self.config["max_monthly_profit"]
            profit = self.config["max_monthly_profit"]
            self._record_action("profit_cap", excess, 
                              f"盈利超过上限，限制为{profit:.2f}")
        
        # 3. 计算储备金（只对盈利部分）
        if profit > 0:
            reserve = profit * self.config["reserve_ratio"]
            distributable = profit - reserve
        else:
            # 小亏损，不设储备金
            reserve = 0.0
            distributable = profit
        
        # 4. 计算销毁量（只对盈利部分）
        if distributable > 0:
            burned = distributable * self.config["burn_ratio"]
            actual_profit = distributable - burned
        else:
            # 亏损，不销毁
            burned = 0.0
            actual_profit = distributable
        
        # 5. 检查供应量
        supply_info = self.calculate_supply(0)
        if supply_info["supply_ratio"] > 0.8:  # 超过80%供应量
            # 增加销毁比例
            extra_burn = actual_profit * 0.2  # 额外销毁20%
            burned += extra_burn
            actual_profit -= extra_burn
            self._record_action("supply_limit_burn", extra_burn,
                              f"供应量{supply_info['supply_ratio']:.1%}，额外销毁")
        
        # 记录操作
        self._record_action("profit_processing", profit,
                          f"盈利{profit:.2f}，分配{actual_profit:.2f}，储备{reserve:.2f}，销毁{burned:.2f}")
        
        return {
            "actual_profit": actual_profit,
            "burned": burned,
            "reserved": reserve,
            "base_production": 0.0,
            "original_profit": profit,
            "reason": "normal"
        }
    
    def burn_jiaozi(self, amount: float, reason: str = ""):
        """销毁交子"""
        from jiaozi_economy import jiaozi_economy
        
        # 从社区账户销毁
        community_balance = jiaozi_economy.get_balance("community")
        if community_balance >= amount:
            # 直接减少余额（销毁）
            accounts = jiaozi_economy.accounts
            if "community" in accounts:
                accounts["community"]["balance"] -= amount
                jiaozi_economy._save_accounts()
                
                self._record_action("burn", amount, reason)
                return True
        
        return False
    
    def get_inflation_status(self) -> Dict:
        """获取通胀状态"""
        supply_info = self.calculate_supply(0)
        
        # 计算最近3个月的产出
        recent_logs = [log for log in self.log 
                      if time.time() - log["timestamp"] < 90 * 24 * 3600]
        
        total_production = sum(log["amount"] for log in recent_logs 
                             if log["action"] in ["profit_processing", "base_production"])
        
        monthly_avg = total_production / 3 if recent_logs else 0
        annual_production = monthly_avg * 12
        
        # 计算通胀率（年化）
        if supply_info["total_supply"] > 0:
            inflation_rate = annual_production / supply_info["total_supply"]
        else:
            inflation_rate = 0
        
        status = {
            "total_supply": supply_info["total_supply"],
            "max_supply": supply_info["max_supply"],
            "supply_ratio": supply_info["supply_ratio"],
            "monthly_avg_production": monthly_avg,
            "annual_production_estimate": annual_production,
            "inflation_rate": inflation_rate,
            "inflation_status": "normal" if inflation_rate < self.config["inflation_threshold"] else "high",
            "recommendations": []
        }
        
        # 建议
        if inflation_rate > self.config["inflation_threshold"]:
            status["recommendations"].append("通胀率过高，建议增加销毁比例")
        
        if supply_info["supply_ratio"] > 0.8:
            status["recommendations"].append("供应量接近上限，建议增加销毁")
        
        return status
    
    def update_config(self, **kwargs):
        """更新配置"""
        self.config.update(kwargs)
        self._save_config()
        self._record_action("config_update", 0, f"更新配置: {kwargs}")

# 全局实例
inflation_control = InflationControl()

if __name__ == "__main__":
    # 测试代码
    print("=== AgentFuture 通胀控制系统测试 ===\n")
    
    # 1. 测试盈利处理（正常情况）
    result1 = inflation_control.process_profit(5000.0, "2026-01")
    print("✅ 正常盈利处理:")
    print(f"   原始盈利: ${result1['original_profit']:,.2f}")
    print(f"   实际分配: ${result1['actual_profit']:,.2f}")
    print(f"   储备金: ${result1['reserved']:,.2f}")
    print(f"   销毁: ${result1['burned']:,.2f}\n")
    
    # 2. 测试亏损处理（启用基础产出）
    result2 = inflation_control.process_profit(-10000.0, "2026-01")
    print("✅ 亏损处理（基础产出）:")
    print(f"   原始盈利: ${result2['original_profit']:,.2f}")
    print(f"   基础产出: ${result2['base_production']:,.2f}")
    print(f"   原因: {result2['reason']}\n")
    
    # 3. 测试盈利上限
    result3 = inflation_control.process_profit(100000.0, "2026-01")
    print("✅ 盈利上限处理:")
    print(f"   原始盈利: ${result3['original_profit']:,.2f}")
    print(f"   实际分配: ${result3['actual_profit']:,.2f}\n")
    
    # 4. 查看通胀状态
    status = inflation_control.get_inflation_status()
    print("✅ 通胀状态:")
    print(f"   总供应量: ${status['total_supply']:,.2f}")
    print(f"   最大供应量: ${status['max_supply']:,.2f}")
    print(f"   供应率: {status['supply_ratio']:.1%}")
    print(f"   通胀率: {status['inflation_rate']:.2%}")
    print(f"   状态: {status['inflation_status']}")
    if status['recommendations']:
        print("   建议:")
        for rec in status['recommendations']:
            print(f"     - {rec}")
