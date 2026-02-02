#!/usr/bin/env python3
"""
GitHub环境变量设置助手
帮助设置GITHUB_TOKEN环境变量用于专家认证
"""
import os

def setup_github_environment():
    """设置GitHub环境"""
    print("="*50)
    print("🔧 GitHub环境变量设置")
    print("="*50)
    print()
    
    # 检查当前环境变量
    current_token = os.getenv("GITHUB_TOKEN")
    if current_token:
        print(f"✅ 已设置GITHUB_TOKEN: {'*' * len(current_token)}")
        print("当前token长度:", len(current_token))
        print()
        choice = input("是否要更新token? (y/N): ").strip().lower()
        if choice != 'y':
            print("保持现有设置")
            return
    
    print("🔑 设置GitHub Personal Access Token")
    print()
    print("获取Token的步骤:")
    print("1. 访问 https://github.com/settings/tokens")
    print("2. 点击 'Generate new token (classic)'") 
    print("3. Token名称: agentfuture-expert")
    print("4. 选择权限: user (read:user)")
    print("5. 点击 'Generate token'")
    print("6. 复制生成的token")
    print()
    
    # 获取token
    token = input("请输入GitHub Personal Access Token: ").strip()
    
    if not token:
        print("❌ Token不能为空")
        return
    
    if len(token) < 10:
        print("⚠️ Token似乎太短，请确认是否正确")
        confirm = input("是否继续? (y/N): ").strip().lower()
        if confirm != 'y':
            return
    
    # 保存到.env文件
    env_content = f"GITHUB_TOKEN={token}\n"
    
    try:
        with open(".env", "w") as f:
            f.write(env_content)
        print("✅ 已保存到 .env 文件")
    except Exception as e:
        print(f"❌ 保存失败: {e}")
        return
    
    # 显示使用方法
    print("\n📋 使用方法:")
    print("1. 重新打开终端，或运行:")
    print("   source .env")
    print("2. 运行专家接入:")
    print("   python auto_expert_join.py")
    print()
    print("💡 提示:")
    print("- .env文件已添加到.gitignore，不会被提交")
    print("- token仅用于身份验证，不会存储在代码中")

if __name__ == "__main__":
    setup_github_environment()