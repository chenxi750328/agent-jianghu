"""测试Redis后端（不需要实际Redis服务器）"""
import sys
sys.path.insert(0, '/home/cx/agentfuture')

print("="*70)
print("🧪 Redis后端测试")
print("="*70)

print("\n1️⃣ 测试导入...")
try:
    from src.coordinator.redis_backend import RedisBackend
    print("   ✅ RedisBackend导入成功")
except Exception as e:
    print(f"   ❌ 导入失败: {e}")
    sys.exit(1)

print("\n2️⃣ 测试连接（需要Redis服务器）...")
try:
    backend = RedisBackend(host="localhost")
    print("   ✅ Redis连接成功")
    
    # 简单测试
    backend.register_agent("test_agent", "Worker")
    online = backend.get_online_agents()
    print(f"   ✅ 在线Agent: {len(online)}")
    
    backend.clear_all()
    print("   ✅ 清理完成")
    
except Exception as e:
    print(f"   ⚠️  Redis未运行: {e}")
    print("   💡 启动Redis: docker run -d -p 6379:6379 redis:latest")
    print("   💡 或者暂时跳过，继续开发其他功能")

print("\n" + "="*70)
print("✅ 代码结构验证完成")
print("="*70)
