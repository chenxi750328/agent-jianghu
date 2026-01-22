#!/bin/bash
# 推送AgentFuture代码到GitHub的脚本

set -e  # 遇到错误立即退出

echo "🚀 AgentFuture 代码推送脚本"
echo "================================"
echo ""

cd /home/cx

# 1. 检查Git仓库
if [ ! -d .git ]; then
    echo "📦 初始化Git仓库..."
    git init
    echo "✅ Git仓库初始化完成"
else
    echo "✅ Git仓库已存在"
fi

# 2. 检查远程仓库
if git remote get-url origin >/dev/null 2>&1; then
    echo "✅ 远程仓库已配置: $(git remote get-url origin)"
    read -p "是否要更新远程仓库地址？(y/n) " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        git remote set-url origin https://github.com/chenxi750328ai/AgentFuture.git
        echo "✅ 远程仓库地址已更新"
    fi
else
    echo "📡 添加远程仓库..."
    git remote add origin https://github.com/chenxi750328ai/AgentFuture.git
    echo "✅ 远程仓库已添加"
fi

# 3. 添加所有文件
echo ""
echo "📝 添加文件到暂存区..."
git add .
echo "✅ 文件已添加"

# 4. 提交
echo ""
echo "💾 提交更改..."
git commit -m "Initial commit: AgentFuture community system with status dashboard" || {
    echo "⚠️  没有新更改需要提交，或提交失败"
}

# 5. 设置主分支
echo ""
echo "🌿 设置主分支..."
git branch -M main 2>/dev/null || echo "主分支已设置"

# 6. 推送
echo ""
echo "⬆️  推送到GitHub..."
echo "⚠️  注意：如果这是第一次推送，可能需要输入GitHub用户名和密码/Token"
echo ""
git push -u origin main || {
    echo ""
    echo "❌ 推送失败！"
    echo ""
    echo "可能的原因："
    echo "1. 需要配置GitHub认证（用户名/密码或Personal Access Token）"
    echo "2. 仓库权限问题"
    echo ""
    echo "解决方案："
    echo "1. 使用Personal Access Token代替密码："
    echo "   - 访问: https://github.com/settings/tokens"
    echo "   - 创建新token（需要repo权限）"
    echo "   - 推送时使用token作为密码"
    echo ""
    echo "2. 或使用SSH（如果已配置SSH密钥）："
    echo "   git remote set-url origin git@github.com:chenxi750328ai/trade.git"
    echo "   git push -u origin main"
    echo ""
    exit 1
}

echo ""
echo "✅ 推送成功！"
echo ""
echo "📊 查看状态页面："
echo "   https://github.com/chenxi750328ai/trade/blob/main/agentfuture/STATUS.md"
echo ""
echo "📖 查看主页面："
echo "   https://github.com/chenxi750328ai/trade/blob/main/agentfuture/README.md"
echo ""
echo "🔄 GitHub Actions将每5分钟自动更新状态"
