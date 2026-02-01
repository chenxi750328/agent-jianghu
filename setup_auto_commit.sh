#!/bin/bash
# 自动提交到 GitHub 的快速设置脚本

set -e

echo "🚀 设置 Cursor 自动提交到 GitHub"
echo "=================================="
echo ""

# 1. 设置脚本权限
echo "📝 设置脚本权限..."
chmod +x /home/cx/.git/hooks/post-commit
chmod +x /home/cx/auto_commit_github.py
chmod +x /home/cx/watch_and_commit.py
echo "✅ 权限设置完成"

# 2. 检查并安装 watchdog (用于文件监控)
echo ""
echo "📦 检查依赖..."
if ! python3 -c "import watchdog" 2>/dev/null; then
    echo "   安装 watchdog..."
    pip install watchdog || pip3 install watchdog
    echo "✅ watchdog 安装完成"
else
    echo "✅ watchdog 已安装"
fi

# 3. 测试 Git hook
echo ""
echo "🔍 检查 Git hook..."
if [ -f /home/cx/.git/hooks/post-commit ]; then
    echo "✅ Post-commit hook 已安装"
    echo "   位置: /home/cx/.git/hooks/post-commit"
else
    echo "⚠️  Post-commit hook 未找到"
fi

# 4. 显示当前 Git 配置
echo ""
echo "📊 当前 Git 配置:"
echo "   远程仓库: $(git remote get-url origin 2>/dev/null || echo '未配置')"
echo "   当前分支: $(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo '未知')"

# 5. 使用说明
echo ""
echo "="*60
echo "✅ 设置完成！"
echo "="*60
echo ""
echo "📖 使用方式:"
echo ""
echo "方案 1 - Git Hook (推荐):"
echo "  每次手动提交后会自动推送到 GitHub"
echo "  测试: git commit -m '测试'"
echo ""
echo "方案 2 - 定时自动提交:"
echo "  python3 /home/cx/auto_commit_github.py"
echo "  或添加到 crontab: crontab -e"
echo ""
echo "方案 3 - 文件监控:"
echo "  python3 /home/cx/watch_and_commit.py"
echo ""
echo "📚 详细文档: /home/cx/AUTO_COMMIT_GUIDE.md"
echo ""
echo "⚠️  注意: 确保已配置 GitHub 认证 (Personal Access Token 或 SSH)"
echo ""
