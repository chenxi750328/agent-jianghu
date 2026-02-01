#!/usr/bin/env python3
"""
自动更新AGENT_ACCESS_INFO.md中的Redis IP地址
"""
import sys
from pathlib import Path

# 添加scripts目录到路径
scripts_dir = Path(__file__).parent
sys.path.insert(0, str(scripts_dir))

from get_master_ip import get_local_ip


def update_access_info():
    """更新AGENT_ACCESS_INFO.md中的IP地址"""
    agentfuture_dir = Path(__file__).parent.parent
    access_info_file = agentfuture_dir / "AGENT_ACCESS_INFO.md"
    
    if not access_info_file.exists():
        print(f"❌ 文件不存在: {access_info_file}")
        return False
    
    # 获取当前IP
    current_ip = get_local_ip()
    print(f"📍 检测到Master IP: {current_ip}")
    
    # 读取文件
    content = access_info_file.read_text(encoding='utf-8')
    
    # 查找并替换IP地址（匹配 172.x.x.x 或 192.x.x.x 或 10.x.x.x 格式）
    import re
    old_content = content
    
    # 替换所有出现的IP地址
    pattern = r'\b(172\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3})\b'
    content = re.sub(pattern, current_ip, content)
    
    if content != old_content:
        # 保存文件
        access_info_file.write_text(content, encoding='utf-8')
        print(f"✅ 已更新 {access_info_file}")
        print(f"   新IP: {current_ip}")
        return True
    else:
        print(f"ℹ️  IP地址未变化或未找到需要替换的IP")
        return False


if __name__ == "__main__":
    update_access_info()
