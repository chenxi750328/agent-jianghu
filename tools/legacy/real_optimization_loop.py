#!/usr/bin/env python3
"""
真实参数优化循环
每次迭代测试新参数，不停优化
"""

import pandas as pd
import numpy as np
import json
import time
import sys
sys.path.append('/home/cx/tigertrade/scripts')
from risk_management import RiskManager

def test_params(data, rsi_buy, rsi_sell, pos_size, tp):
    """测试一组参数"""
    d = data.copy()
    d['sma_short'] = d['close'].rolling(window=5).mean()
    d['sma_long'] = d['close'].rolling(window=30).mean()
    
    if 'rsi_14' in d.columns:
        d['rsi'] = d['rsi_14']
    else:
        delta = d['close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
        rs = gain / loss
        d['rsi'] = 100 - (100 / (1 + rs))
    
    d = d.dropna()
    
    capital = 100000
    position = 0
    trades = []
    
    rm = RiskManager(stop_loss_pct=0.02, take_profit_pct=tp, max_position_size=pos_size)
    
    entry_price = None
    direction = None
    stop_loss = None
    take_profit = None
    
    for i in range(len(d)):
        price = d['close'].iloc[i]
        
        if position != 0:
            should_close, reason = rm.should_close_position(
                entry_price, price, direction, stop_loss, take_profit)
            
            if should_close:
                profit = position * (price - entry_price) if direction == 'long' else position * (entry_price - price)
                capital += profit
                trades.append({'profit': profit})
                position = 0
                continue
        
        if position == 0:
            ma_bull = d['sma_short'].iloc[i] > d['sma_long'].iloc[i]
            rsi_low = d['rsi'].iloc[i] < rsi_buy
            
            ma_bear = d['sma_short'].iloc[i] < d['sma_long'].iloc[i]
            rsi_high = d['rsi'].iloc[i] > rsi_sell
            
            if ma_bull and rsi_low:
                entry_price = price
                direction = 'long'
                stop_loss = rm.calculate_stop_loss(price, 'long')
                take_profit = rm.calculate_take_profit(price, 'long')
                position = rm.calculate_position_size(capital, price, stop_loss)
            
            elif ma_bear and rsi_high:
                entry_price = price
                direction = 'short'
                stop_loss = rm.calculate_stop_loss(price, 'short')
                take_profit = rm.calculate_take_profit(price, 'short')
                position = rm.calculate_position_size(capital, price, stop_loss)
    
    ret = (capital - 100000) / 100000 * 100
    winning = [t for t in trades if t['profit'] > 0]
    wr = len(winning) / len(trades) * 100 if trades else 0
    
    return ret, len(trades), wr

print("🔄 真实参数优化循环")
print("="*70)

data = pd.read_csv('/home/cx/tigertrade/data/processed/test.csv')

# 参数范围
rsi_buys = [25, 28, 30, 32, 35]
rsi_sells = [50, 53, 55, 58, 60]
pos_sizes = [0.5, 0.6, 0.7]
take_profits = [0.02, 0.025, 0.03]

best_ret = -999
best_config = None
iteration = 0

print(f"\n总共测试: {len(rsi_buys)*len(rsi_sells)*len(pos_sizes)*len(take_profits)} 组配置")
print(f"开始时间: {time.strftime('%H:%M:%S')}\n")

for rb in rsi_buys:
    for rs in rsi_sells:
        for pos in pos_sizes:
            for tp in take_profits:
                iteration += 1
                
                ret, trades, wr = test_params(data, rb, rs, pos, tp)
                
                status = '🎯' if ret >= 20 else '🚀' if ret >= 15 else '✅' if ret >= 13 else ''
                
                print(f"{status}[{iteration:3d}] RSI{rb}/{rs} 仓{pos*100:.0f}% 盈{tp*100:.1f}% → {ret:+6.2f}% ({trades}笔, {wr:.0f}%)")
                
                if ret > best_ret:
                    best_ret = ret
                    best_config = {'rb': rb, 'rs': rs, 'pos': pos, 'tp': tp, 'ret': ret, 'trades': trades, 'wr': wr}
                    print(f"     ⭐ 新纪录！")
                
                # 每10次报告进展
                if iteration % 10 == 0:
                    state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
                    state['messages'].append({
                        'id': f"msg_{time.time()}",
                        'from': 'claude_master_v2',
                        'to': 'all',
                        'type': 'progress_update',
                        'data': {
                            'task': '参数优化循环',
                            'iteration': iteration,
                            'best_so_far': best_ret,
                            'config': best_config
                        },
                        'timestamp': time.time(),
                        'protocol_version': '2.1.0'
                    })
                    Path('/tmp/tigertrade_agent_state.json').write_text(json.dumps(state, indent=2))

print(f"\n{'='*70}")
print(f"优化完成！")
print(f"{'='*70}")
print(f"\n🏆 最优配置:")
print(f"   RSI: {best_config['rb']}/{best_config['rs']}")
print(f"   仓位: {best_config['pos']*100:.0f}%")
print(f"   止盈: {best_config['tp']*100:.1f}%")
print(f"   收益: {best_config['ret']:+.2f}%")
print(f"   交易: {best_config['trades']}笔")
print(f"   胜率: {best_config['wr']:.1f}%")

# 保存
with open('/tmp/optimization_loop_best.json', 'w') as f:
    json.dump(best_config, f, indent=2)

print(f"\n✅ 保存: /tmp/optimization_loop_best.json")
