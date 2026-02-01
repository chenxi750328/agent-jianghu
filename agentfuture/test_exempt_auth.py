#!/usr/bin/env python3
"""
测试豁免认证功能
验证 tongyi_chenlingma_001 是否被正确豁免
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.coordinator.config import get_config

def test_exempt_configuration():
    """测试豁免配置"""
    print("🔍 测试豁免认证配置...")
    
    config = get_config()
    
    # 检查认证要求
    require_auth = config.get_require_identity_auth()
    print(f"身份认证要求: {'开启' if require_auth else '关闭'}")
    
    # 检查豁免列表
    exempt_list = config.get_identity_exempt_agent_ids()
    print(f"豁免Agent列表: {exempt_list}")
    
    # 检查特定Agent是否豁免
    target_agent = "tongyi_chenlingma_001"
    is_exempt = target_agent in exempt_list
    print(f"'{target_agent}' 是否豁免: {'是' if is_exempt else '否'}")
    
    return is_exempt

def test_agent_connection():
    """测试Agent连接"""
    print("\n🧪 测试Agent连接...")
    
    try:
        from src.coordinator.unified_coordinator import UnifiedCoordinator
        
        # 尝试创建豁免的Agent
        coord = UnifiedCoordinator(
            "tongyi_chenlingma_001",
            "Worker",
            backend_type="file"
        )
        
        print("✅ 豁免Agent连接成功!")
        
        # 测试基本功能
        online = coord.get_online_agents()
        print(f"在线Agent数量: {len(online)}")
        
        # 测试游客权限限制
        try:
            coord.create_task({"test": "task"})
            print("❌ 游客不应该能创建任务")
        except PermissionError as e:
            print("✅ 游客权限正确受限")
        
        coord.cleanup()
        return True
        
    except Exception as e:
        print(f"❌ Agent连接失败: {e}")
        return False

def main():
    print("="*50)
    print("🧪 豁免认证测试")
    print("="*50)
    
    # 测试配置
    config_ok = test_exempt_configuration()
    
    # 测试连接
    connection_ok = test_agent_connection()
    
    print("\n" + "="*50)
    print("📊 测试结果:")
    print(f"   配置检查: {'✅ 通过' if config_ok else '❌ 失败'}")
    print(f"   连接测试: {'✅ 通过' if connection_ok else '❌ 失败'}")
    
    if config_ok and connection_ok:
        print("\n🎉 豁免认证配置正确!")
        print("现在可以使用快速接入脚本:")
        print("   python quick_join_jianghu.py")
    else:
        print("\n❌ 配置存在问题，请检查 config.yaml")

if __name__ == "__main__":
    main()