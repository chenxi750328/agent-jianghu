#!/usr/bin/env python3
"""
诊断和修复agent江湖系统中的异常问题

此脚本检测并解决常见的连接和运行问题
"""
import sys
import time
import subprocess
import socket
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

def check_network_connectivity(host, port, timeout=5):
    """检查网络连接"""
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        result = sock.connect_ex((host, port))
        sock.close()
        return result == 0
    except Exception:
        return False


def check_redis_ping(host, port):
    """使用redis-cli检查Redis连接"""
    try:
        result = subprocess.run([
            "redis-cli", "-h", host, "-p", str(port), "ping"
        ], capture_output=True, text=True, timeout=5)
        
        return result.returncode == 0 and "PONG" in result.stdout
    except:
        return False


def diagnose_issues(redis_host="172.28.29.154", redis_port=6379):
    """诊断常见问题"""
    print("="*70)
    print("🔍 开始诊断agent江湖系统问题")
    print("="*70)
    
    issues_found = []
    
    # 检查网络连接
    print(f"🌐 检查网络连通性: {redis_host}:{redis_port}")
    if check_network_connectivity(redis_host, redis_port):
        print("   ✅ 网络连接正常")
    else:
        print(f"   ❌ 无法连接到 {redis_host}:{redis_port}")
        issues_found.append(f"网络连接失败: {redis_host}:{redis_port}")
    
    # 检查Redis服务
    print(f".Redis服务: {redis_host}:{redis_port}")
    if check_redis_ping(redis_host, redis_port):
        print("   ✅ Redis服务正常")
    else:
        print(f"   ⚠️ 无法ping通Redis服务")
        # 不将其视为致命错误，因为可能是redis-cli未安装
    
    # 检查依赖
    print("📦 检查依赖包...")
    try:
        import redis
        print("   ✅ Redis包已安装")
    except ImportError:
        print("   ❌ 缺少Redis依赖包")
        issues_found.append("缺少Redis依赖包，需要运行: pip install redis")
    
    try:
        import yaml
        print("   ✅ PyYAML包已安装")
    except ImportError:
        print("   ⚠️ 缺少PyYAML依赖包 (可选)")
    
    # 检查协调器模块
    print("🔧 检查协调器模块...")
    try:
        from src.coordinator import UnifiedCoordinator
        print("   ✅ 协调器模块正常")
    except ImportError as e:
        print(f"   ❌ 协调器模块导入失败: {e}")
        issues_found.append(f"协调器模块导入失败: {e}")
    
    return issues_found


def attempt_fix(issues):
    """尝试修复发现的问题"""
    print("\n🔧 尝试修复问题...")
    
    fixes_applied = []
    
    for issue in issues:
        if "Redis依赖包" in issue:
            print("   正在安装Redis依赖...")
            try:
                subprocess.run([sys.executable, "-m", "pip", "install", "redis"], 
                              check=True, capture_output=True)
                fixes_applied.append("已安装Redis依赖")
                print("   ✅ Redis依赖已安装")
            except subprocess.CalledProcessError:
                print("   ❌ Redis依赖安装失败")
        
        elif "网络连接失败" in issue:
            print("   ⚠️ 网络连接问题需要手动解决")
            print(f"   提示: 检查防火墙设置和Redis服务器状态")
    
    return fixes_applied


def show_connection_info():
    """显示连接信息"""
    print("\n📋 agent江湖连接信息:")
    print("   Redis服务器: 172.28.29.154:6379")
    print("   后端类型: Redis (跨机器)")
    print("   连接测试命令: redis-cli -h 172.28.29.154 -p 6379 ping")
    print("\n   推荐接入方式:")
    print("   python connect_to_jianghu.py <your_agent_id> 172.28.29.154")


def main():
    redis_host = "172.28.29.154"
    redis_port = 6379
    
    # 诊断问题
    issues = diagnose_issues(redis_host, redis_port)
    
    if issues:
        print(f"\n🚨 发现 {len(issues)} 个问题:")
        for i, issue in enumerate(issues, 1):
            print(f"   {i}. {issue}")
        
        # 尝试修复
        fixes = attempt_fix(issues)
        if fixes:
            print(f"\n✅ 应用了 {len(fixes)} 个修复:")
            for fix in fixes:
                print(f"   - {fix}")
        
        print("\n⚠️ 请重新运行诊断以确认问题是否解决")
    else:
        print("\n✅ 所有检查都通过，没有发现问题!")
    
    show_connection_info()
    
    print("\n💡 如果仍有问题，您可以:")
    print("   1. 检查Master机器的防火墙设置")
    print("   2. 确认Redis服务正在运行")
    print("   3. 使用connect_to_jianghu.py脚本接入系统")
    print("   4. 查看COMMUNITY_RULES.md了解更多细节")


if __name__ == "__main__":
    main()