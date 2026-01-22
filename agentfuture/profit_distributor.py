#!/usr/bin/env python3
"""
TigerTrade盈利分配器
- 自动检测策略盈利/亏损
- 应用通胀控制
- 分配交子给股东
"""
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from jiaozi_economy import jiaozi_economy
from inflation_control import inflation_control

def distribute_tigertrade_profit(profit: float, month: str = None, description: str = ""):
    """
    分配TigerTrade盈利（带通胀控制）
    
    Args:
        profit: 原始盈利（可能为负）
        month: 月份（如 "2026-01"）
        description: 描述
    """
    print(f"\n=== TigerTrade盈利分配 ===\n")
    print(f"原始盈利: ${profit:,.2f}\n")
    
    # 1. 应用通胀控制
    processed = inflation_control.process_profit(profit, month)
    
    print(f"📊 通胀控制处理:")
    print(f"   原始盈利: ${processed['original_profit']:,.2f}")
    
    if processed.get("base_production", 0) > 0:
        print(f"   基础产出: ${processed['base_production']:,.2f} (亏损保护)")
        actual_profit = processed['base_production']
    else:
        print(f"   实际分配: ${processed['actual_profit']:,.2f}")
        print(f"   储备金: ${processed['reserved']:,.2f}")
        print(f"   销毁: ${processed['burned']:,.2f}")
        actual_profit = processed['actual_profit']
    
    print()
    
    # 2. 添加到社区账户（直接使用处理后的盈利）
    if "community" not in jiaozi_economy.accounts:
        jiaozi_economy.accounts["community"] = {
            "balance": 100000.0,
            "created_at": time.time(),
            "type": "community"
        }
    
    # 添加实际盈利（已经过通胀控制处理）
    jiaozi_economy.accounts["community"]["balance"] += actual_profit
    jiaozi_economy._save_accounts()
    
    # 记录交易
    jiaozi_economy._record_transaction("profit", "tigertrade", "community", actual_profit,
                                      f"{description or month} (原始: {processed['original_profit']:.2f}, "
                                      f"销毁: {processed.get('burned', 0):.2f}, "
                                      f"储备: {processed.get('reserved', 0):.2f})")
    
    # 3. 分配盈利给股东
    if actual_profit > 0:
        distribution = jiaozi_economy.distribute_dividends(actual_profit)
        
        if "error" not in distribution:
            print(f"✅ 盈利分配完成:")
            print(f"   股东数量: {distribution['total_shareholders']}")
            print(f"   总分配: ${distribution['total_profit']:,.2f}\n")
            
            print("分配详情:")
            for agent_id, info in sorted(distribution['distribution'].items(),
                                        key=lambda x: x[1]['dividend'],
                                        reverse=True):
                print(f"   {agent_id:25} | 股权: {info['share_ratio']:>6.2%} | "
                      f"分红: ${info['dividend']:,.2f}")
        else:
            print(f"⚠️ {distribution['error']}\n")
    else:
        print("⚠️ 无盈利可分配\n")
    
    # 4. 显示通胀状态
    status = inflation_control.get_inflation_status()
    print(f"📈 通胀状态:")
    print(f"   总供应量: ${status['total_supply']:,.2f}")
    print(f"   供应率: {status['supply_ratio']:.1%}")
    print(f"   通胀率: {status['inflation_rate']:.2%}")
    print(f"   状态: {status['inflation_status']}\n")
    
    return {
        "original_profit": profit,
        "processed": processed,
        "distribution": distribution if actual_profit > 0 else None,
        "inflation_status": status
    }

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("""
用法: python3 profit_distributor.py <profit> [month] [description]

示例:
  python3 profit_distributor.py 5000.0 "2026-01" "本月盈利"
  python3 profit_distributor.py -2000.0 "2026-01" "本月亏损（启用基础产出）"
        """)
        sys.exit(1)
    
    profit = float(sys.argv[1])
    month = sys.argv[2] if len(sys.argv) > 2 else None
    description = sys.argv[3] if len(sys.argv) > 3 else ""
    
    distribute_tigertrade_profit(profit, month, description)
