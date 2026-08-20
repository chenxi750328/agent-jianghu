#!/bin/bash
# 集成测试：真实 OR → workflow 全链路验证
set -e

echo "🔍 集成测试：OR→Feature 全链路"
echo "================================"
BASE="http://127.0.0.1:19801"

# 1. 提交一条真实 OR
echo ""
echo "1/5 提交真实 OR..."
OR_ID="or-integration-$(date +%s)"
RESP=$(curl -s -X POST "$BASE/api/events" \
  -H "Content-Type: application/json" \
  -d "{
    \"orId\": \"$OR_ID\",
    \"triggerText\": \"# 看板需要展示 Feature/SR 类型标签\n\n## 需求\n看板特性卡片需要按类型（Feature/SR）用不同颜色和标签区分，方便团队快速辨别需求层级。\n\n## 验收标准\n1. Feature 卡片蓝色标签\n2. SR 卡片灰色标签\n3. 鼠标悬停显示归属 Feature\"}")

echo "   POST 响应: $(echo $RESP | python3 -c "import json,sys;d=json.load(sys.stdin);print(d.get('runId','?'))" 2>/dev/null || echo 'parse error')"

# 2. 等 engine 消费
echo ""
echo "2/5 等待引擎消费（最多30s）..."
for i in $(seq 1 10); do
    sleep 3
    STATE=$(curl -s "$BASE/api/ors" 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for o in d:
    if o.get('orAnchor','').startswith('or-integration'):
        print(o.get('state','?'))
        break
" 2>/dev/null)
    echo "   尝试$i: state=$STATE"
    if [ "$STATE" = "completed" ]; then
        echo "✅ OR 已完成"
        break
    fi
    if [ "$STATE" = "failed" ]; then
        echo "❌ OR 失败"
        exit 1
    fi
done

# 3. 查 featureId
echo ""
echo "3/5 查 featureId..."
FID=$(curl -s "$BASE/api/ors" 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for o in d:
    if o.get('orAnchor','').startswith('or-integration'):
        print(o.get('featureId',''))
        break
" 2>/dev/null)

if [ -z "$FID" ]; then
    echo "❌ featureId 为空 — OR→Feature 链路断裂"
    exit 1
fi
echo "✅ featureId: $FID"

# 4. 验证特性是否存在
echo ""
echo "4/5 验证特性..."
FEAT=$(curl -s "$BASE/api/features" 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for f in d:
    if f.get('id') == '$FID':
        print(f.get('name',''))
" 2>/dev/null)

if [ -z "$FEAT" ]; then
    echo "❌ 特性 $FID 不在列表中"
    exit 1
fi
echo "✅ 特性存在: $FEAT"

# 5. 写入结果
echo ""
echo "5/5 结果..."
CLEANUP=$(curl -s -X DELETE "$BASE/api/ors/$OR_ID" 2>/dev/null || true)
echo "================================"
echo "✅ 集成测试 PASSED"
echo "   OR: $OR_ID"
echo "   Feature: $FID ($FEAT)"
