#!/usr/bin/env python3
"""
获取Master机器的IP地址
用于自动生成AGENT_ACCESS_INFO.md
"""
import socket
import subprocess
import sys


def get_local_ip():
    """获取本机IP地址（优先非127.0.0.1和127.0.1.1）"""
    # 方法1: 通过socket连接外部地址获取（最可靠）
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and ip not in ["127.0.0.1", "127.0.1.1"]:
            return ip
    except:
        pass
    
    # 方法2: 通过系统命令hostname -I获取
    try:
        result = subprocess.run(
            ["hostname", "-I"],
            capture_output=True,
            text=True,
            timeout=2
        )
        if result.returncode == 0:
            ips = result.stdout.strip().split()
            for ip in ips:
                if ip and ip not in ["127.0.0.1", "127.0.1.1"]:
                    return ip
    except:
        pass
    
    # 方法3: 通过ip命令获取
    try:
        result = subprocess.run(
            ["ip", "addr", "show"],
            capture_output=True,
            text=True,
            timeout=2
        )
        if result.returncode == 0:
            for line in result.stdout.split('\n'):
                if 'inet ' in line and '127.0.0.1' not in line and '127.0.1.1' not in line:
                    parts = line.strip().split()
                    if len(parts) >= 2:
                        ip = parts[1].split('/')[0]
                        if ip and ip not in ["127.0.0.1", "127.0.1.1"]:
                            return ip
    except:
        pass
    
    # 方法4: 通过hostname获取（最后尝试）
    try:
        hostname = socket.gethostname()
        ip = socket.gethostbyname(hostname)
        if ip and ip not in ["127.0.0.1", "127.0.1.1"]:
            return ip
    except:
        pass
    
    return "localhost"


if __name__ == "__main__":
    ip = get_local_ip()
    print(ip)
    sys.exit(0 if ip != "localhost" else 1)
