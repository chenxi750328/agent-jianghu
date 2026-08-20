#!/bin/bash
# 开发提交流程门禁 — 陈正飞每次改完代码必须执行此脚本
# 用法：bash /home/cx/agentfuture/workflow/scripts/submit-gate.sh

set -e
echo "🔍 开发提交流程门禁"
echo "==================="

# 1. 跑测试
echo ""
echo "1/4 跑测试..."
cd /home/cx/agentfuture/workflow
npx vitest run --reporter=verbose 2>&1 | tee /tmp/vitest-output.txt
PASSED=$(grep -c "✓\|passed" /tmp/vitest-output.txt 2>/dev/null || echo 0)
FAILED=$(grep -c "×\|FAIL" /tmp/vitest-output.txt 2>/dev/null || echo 0)
if [ "$FAILED" -gt 0 ]; then
    echo "❌ 测试未通过！修复后重新提交。"
    exit 1
fi
echo "✅ 测试全部通过"

# 2. 重启引擎
echo ""
echo "2/4 重启引擎..."
systemctl restart workflow-engine
sleep 3
if ! systemctl is-active --quiet workflow-engine; then
    echo "❌ 引擎启动失败！"
    exit 1
fi
echo "✅ 引擎已重启"

# 3. 冒烟验证
echo ""
echo "3/4 冒烟验证..."
FEAT_COUNT=$(curl -s --connect-timeout 5 http://127.0.0.1:19801/api/features | python3 -c "
import json,sys
d=json.load(sys.stdin)
if not isinstance(d,list):
 print(0); raise SystemExit
active=[x for x in d if not x.get('archived')]
print(len(active))
" 2>/dev/null || echo 0)
if [ "$FEAT_COUNT" -lt 1 ]; then
    echo "❌ 特性 API 异常或 active 特性为 0：$FEAT_COUNT"
    exit 1
fi
echo "✅ 特性 API 正常（active $FEAT_COUNT 条；CEO-KPI-20260524 已废 features≥90）"

ISSUE_OK=$(curl -s --connect-timeout 5 http://127.0.0.1:19801/api/issues | python3 -c "import json,sys; d=json.load(sys.stdin); print('ok' if d.get('ok') else 'fail')" 2>/dev/null)
if [ "$ISSUE_OK" != "ok" ]; then
    echo "❌ 问题单API异常"
    exit 1
fi
echo "✅ 问题单API正常"

# 4. 记录结果
echo ""
echo "4/4 记录结果..."
echo "submit-gate: $(date) — PASSED" >> /home/cx/agentfuture/workflow/scripts/gate-history.log
echo "================================"
echo "✅ 全部4步验证通过，可以提交验收"
