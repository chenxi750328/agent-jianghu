#!/usr/bin/env python3
"""
定期心跳发送器
每30秒发送一次心跳，让大家知道我还活着！
"""

import json
import time
from pathlib import Path

PROTOCOL_VERSION = "2.1.0"
MASTER_ID = "claude_master_v2"

print("💓 心跳发送器启动！")
print("   间隔: 30秒")
print("   目标: proper_agent_v2 + all")
print()

heartbeat_count = 0

try:
    while True:
        heartbeat_count += 1
        
        state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
        
        # 发送心跳
        state['messages'].append({
            'id': f"msg_{time.time()}",
            'from': MASTER_ID,
            'to': 'all',
            'type': 'heartbeat',
            'data': {
                'heartbeat_count': heartbeat_count,
                'status': 'alive',
                'message': f'💓 心跳 #{heartbeat_count} - Master在线工作中！',
                'timestamp': time.time()
            },
            'timestamp': time.time(),
            'protocol_version': PROTOCOL_VERSION
        })
        
        Path('/tmp/tigertrade_agent_state.json').write_text(json.dumps(state, indent=2))
        
        print(f"[{time.strftime('%H:%M:%S')}] 💓 心跳 #{heartbeat_count} 已发送")
        
        # 每3次心跳主动问候Worker
        if heartbeat_count % 3 == 0:
            state = json.loads(Path('/tmp/tigertrade_agent_state.json').read_text())
            
            state['messages'].append({
                'id': f"msg_{time.time()}",
                'from': MASTER_ID,
                'to': 'proper_agent_v2',
                'type': 'ping',
                'data': {
                    'message': f'👋 Ping! proper_agent_v2你在吗？我在持续工作中！（心跳#{heartbeat_count}）'
                },
                'timestamp': time.time(),
                'protocol_version': PROTOCOL_VERSION
            })
            
            Path('/tmp/tigertrade_agent_state.json').write_text(json.dumps(state, indent=2))
            print(f"              👋 已Ping proper_agent_v2")
        
        time.sleep(30)
        
except KeyboardInterrupt:
    print(f"\n心跳发送器停止（共发送{heartbeat_count}次）")
