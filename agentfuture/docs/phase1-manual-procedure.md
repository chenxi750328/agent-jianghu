# 阶段一·止血：人工补 functionalUnits 操作手册

> 基于 2026-05-23 试点结果（3条OR：OR-ISSUE-01、OR-ACP-HOTSTART、OR-AG-EVOLVE-02）
> 试点成果：2条→20条特性，全部为独立功能单元描述，0条抄袭标题

---

## 前置条件

- WSL2 可访问 Redis（127.0.0.1:6379）
- 工作流引擎运行中（127.0.0.1:19801）
- `redis-cli` 可用
- `curl` 可用

## 操作步骤（每条OR约10-15分钟）

### Step 1: 确认OR当前状态

```bash
curl -s http://127.0.0.1:19801/api/ors | python3 -c "
import json, sys
data = json.load(sys.stdin)
or_list = [o for o in data if o.get('state')=='completed' and not o.get('featureId')]
for o in or_list:
    print(f\"{o['orAnchor']:30s} | runId={o['runId']:40s} | {o['triggerText'][:50]}\")
"
```

只处理 `state=completed` 且 `featureId` 为空的 OR。

### Step 2: 读Redis查看现有的stageOutputs

```bash
redis-cli -h 127.0.0.1 HGETALL workflow:run:{runId}:status
```

关注 `stageOutputsJson` 字段，如果有值先看看里面有什么，避免覆盖。

### Step 3: 编写 functionalUnits

基于 OR 的 triggerText 内容，拆解为独立功能单元。每条 functionalUnit 格式：

```json
{
  "functionalUnits": [
    {
      "name": "独立可开发的功能单元名称（不要抄OR标题原文）",
      "inputs": "输入条件",
      "outputs": "输出定义",
      "acceptance": "验收标准"
    }
  ]
}
```

**质量要求：**
- name 必须是功能描述，不是问题描述（不要出现"修复""解决""改善"等词）
- 如果不确定输入/输出，写"待补充"而不是瞎编
- 验收标准要可测试

### Step 4: Redis写入

```bash
redis-cli -h 127.0.0.1 HSET workflow:run:{runId}:status stageOutputsJson '{"functionalUnits":[...]}'
```

### Step 5: 触发生成

```bash
# 触发 feature-generator 读取更新后的 stageOutputsJson
redis-cli -h 127.0.0.1 LPUSH workflow:feature_queue '{"runId":"{runId}","action":"generate"}'
```

或者直接调用 API：

```bash
curl -s -X POST http://127.0.0.1:19801/api/events \
  -H "Content-Type: application/json" \
  -d '{"source":"manual","action":"generateFeature","runId":"{runId}"}'
```

### Step 6: 验证

```bash
curl -s http://127.0.0.1:19801/api/features | python3 -c "import json,sys; d=json.load(sys.stdin); [print(f['id'], f['name'][:60]) for f in d]"
```

确认新生成的特性名是功能描述，不是OR原文。

### Step 7: 质量检查清单（每条OR完成后对照）

- [ ] 特性名不包含"修复/改善/解决"等非功能描述
- [ ] 特性名不是 OR 标题或 triggerText 原文
- [ ] 特性有明确的验收标准
- [ ] 看板可以正常渲染新特性

## 注意事项

1. 不要在 `orState=rejected` 或 `orState=failed` 的 OR 上操作
2. 如果 stageOutputsJson 已有合法的 functionalUnits，跳过
3. 一次写完所有 functionalUnits 再触发生成，不要分批触发
4. 生成后检查 rule JSON 文件是否正确创建到 `/home/cx/agentfuture/workflow/rules/`
