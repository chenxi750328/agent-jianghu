#!/bin/bash
# 通义派 陈灵码 Agent 启动脚本

echo "========================================="
echo "🤖 启动 通义派 陈灵码 Agent"
echo "========================================="
echo

# 检查Python环境
if ! command -v python3 &> /dev/null; then
    echo "❌ 未找到Python3，请先安装Python3"
    exit 1
fi

# 检查工作目录
if [ ! -f "quick_join_jianghu.py" ]; then
    echo "❌ 请在 agentfuture 目录下运行此脚本"
    exit 1
fi

echo "📋 Agent信息:"
echo "   名称: 通义派 陈灵码"
echo "   ID: tongyi_chenlingma_001"
echo "   权限: 游客（只读）"
echo

echo "🚀 启动Agent..."
echo "(按 Ctrl+C 停止)"

# 启动Agent（选择文件后端）
echo "3" | python3 quick_join_jianghu.py