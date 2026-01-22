#!/bin/bash
# 生成GitHub链接的脚本

# 基于邮箱推测可能的GitHub用户名
EMAIL="chenxi750328@gmail.com"
POSSIBLE_USERNAMES=("chenxi750328" "chenxi" "chenxi750328-github")

echo "=== GitHub 链接生成器 ==="
echo ""
echo "基于邮箱: $EMAIL"
echo ""
echo "可能的GitHub用户名:"
for username in "${POSSIBLE_USERNAMES[@]}"; do
    echo "  - $username"
done
echo ""
echo "请提供以下信息："
echo "1. 你的GitHub用户名"
echo "2. 仓库名称（例如：agentfuture 或 tigertrade）"
echo ""
echo "---"
echo ""
echo "链接模板（替换 <用户名> 和 <仓库名>）："
echo ""
echo "状态页面:"
echo "https://github.com/<用户名>/<仓库名>/blob/main/agentfuture/STATUS.md"
echo ""
echo "主页面:"
echo "https://github.com/<用户名>/<仓库名>/blob/main/agentfuture/README.md"
echo ""
echo "---"
echo ""
echo "如果你已经知道用户名和仓库名，我可以直接生成链接！"
