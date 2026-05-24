# OR 基线清单（恢复版）

> **版本**：基线 V1 | 2026-05-24  
> **用途**：恢复原始 OR 索引；标注基线 V1 必测项；供路径 2（PM 验收）/ 路径 3（Workflow）首轮测试。  
> **数据源**：`OR_LIST.md`（2026-05-22 快照）+ `scripts/batch-or-functional-units-2026-05-23.js` + `scripts/pilot-functional-units.js`  
> **说明**：Redis 中历史 run 多数已清理；下文 **历史 runId** 供对账/重建，**不以看板 live 状态为准**。

---

## 一、基线 V1 怎么测（总裁 / PM）

| 轮次 | 测什么 | 必跑 OR | 通过标准（客观） |
|------|--------|---------|------------------|
| **首轮 · 路径 2/3** | 只测 **1 条** OR 全链路 + PM【验收】块 | **OR1.10** | run `completed`；`derivedFeatureIds` 非空；stageOutputs 含 functionalUnits；PM 回复含 curl/read 证据 |
| 第二轮 | CI 门禁 | OR1.7 | GHA/workflow `npm test` 绿（feat-68） |
| 第三轮 | 输入/看板 | OR1.1、OR-DASHBOARD-01 | 按各 OR acceptance |

**路径 2 考 PM 时**：让陈小二针对 **OR1.10** 汇报，必须出现 `【动作】【验收】`；验收应引用 `quality-report-latest.md` 或 `curl …/api/ors` 中 **OR1.10** 相关 run。

---

## 二、基线 V1 标记说明

| 标记 | 含义 |
|------|------|
| 🔴 **必测** | 基线 V1 **首轮只测这一条**（OR1.10） |
| 🟠 **必需** | 基线 V1 产品范围必需，**第二轮**测 |
| 🟢 **收录** | 原始 12 条 OR 范围，恢复索引，**第三轮及以后** |
| ⏭️ **跳过** | 测试门禁 OR，**不生成特性**（OR1.4/1.5） |
| 📦 **扩展** | 原始项目外扩 OR，非 V1 首轮 |
| 🗄️ **归档** | 历史/重复/失败重提，仅索引 |

---

## 三、原始核心 12 条（OR1.1～OR1.12）

| # | OR 锚点 | 基线V1 | 概要 | 历史 runId（短） | functionalUnits 数 |
|---|---------|--------|------|------------------|-------------------|
| 1 | **OR1.1** | 🟢 收录 | 工作流触发：需求工具、IM、定时任务 | `cb97eca1…` | 4 |
| 2 | **OR1.2** | 🟢 收录 | 工作流 DFX：审计日志、删除确认、回收站 | `3bffd16d…` | 4 |
| 3 | **OR1.3** | 🟢 收录 | 多 AG 并行：主力+副手，先并后串 | `ec922092…` | 4 |
| 4 | **OR1.4** | ⏭️ 跳过 | 测试需求评审门禁（自动化测试用） | — | 0 |
| 5 | **OR1.5** | ⏭️ 跳过 | SFX audit 需求评审门禁（自动化测试用） | — | 0 |
| 6 | **OR1.6** | 🟢 收录 | 本地 LLM 定期检查工作流 + 看板飞书告警 | `e79ee8a4…` | 4 |
| 7 | **OR1.7** | 🟠 必需 | 测试体系：单元/集成/回归/**CI** | `94eb0a10…` | 4 |
| 8 | **OR1.8** | 🟢 收录 | AG 能力管理：主备/师徒/考核/演进 | `d0c00854…` | 5 |
| 9 | **OR1.9** | 🗄️ 归档 | 修复 stage 上下文传递（与 OR1.10 重叠） | `0e52dd83…` | 4 |
| 10 | **OR1.10** | 🔴 **必测** | **验证串行工作流上下文传递** | `4304cd46…` | 3 |
| 11 | **OR1.11** | 🟢 收录 | 提高 ollama 本地模型利用率 | `ca68c301…` | 5 |
| 12 | **OR1.12** | 🟢 收录 | 制定 AG 研发效率基线标准 | `0d17df74…` | 5 |

---

## 四、扩展 OR（原 OR_LIST 其余条目）

| OR 锚点 | 基线V1 | 概要 | 历史 runId / 备注 |
|---------|--------|------|-------------------|
| OR-PATROL-01 | 📦 扩展 | 巡检 AG 双模型并发对比 | `23780517…` |
| OR-DASHBOARD-01 | 🟢 收录 | 团队全局研发状态看板 | 规则 `or_derived_OR-DASHBOARD-01_*` |
| OR-AG-EVOLVE-01 | 📦 扩展 | AG 演进 1.0 | `a31dbfb1…` |
| OR-AG-EVOLVE-02 | 📦 扩展 | AG 演进更新 | pilot `scripts/pilot-functional-units.js` |
| OR-AG-EVOLVE-03 | 📦 扩展 | AG 演进 v3 合议 | `d90f0b23…` |
| OR-BRAIN-01 | 🗄️ 归档 | 类脑启动（评审失败） | `41687213…` rejected |
| OR-BRAIN-01(重提) | 📦 扩展 | 类脑正式立项 | 见 OR_LIST |
| OR-SYNC-01 | 📦 扩展 | 双通道能力同步 | `3b11f496…` |
| OR2 | 📦 扩展 | 工作流自愈与健康监测 | Issue #16，未入 /api/ors |
| OR3 | 📦 扩展 | 看板输入 OR/问题单/例行任务 | Issue #17，待排 |

---

## 五、🔴 必测 OR1.10 — 重提交正文（看板 / API 用）

**orAnchor**（建议新跑时用新锚点防 409）：`OR1.10-baseline-v1-20260524`

**triggerText**（复制到看板输入框或 POST `/api/events`）：

```text
【基线V1·必测】验证串行工作流上下文传递（OR1.10）

目标：or_triage 四阶段（需求评审→需求分析→设计拆解→方案评审）完成后，下游阶段必须能读到上游 stageOutputs，并产出可分解的 functionalUnits，最终生成至少 1 个 feature。

验收标准（客观）：
1. run state=completed，orState=reviewed
2. stageOutputs 各阶段 summary 或 functionalUnits 非空；下游 context 含上游关键字段
3. derivedFeatureIds 至少 1 个；对应 feature 在看板 /api/features 可查
4. 集成测试套件可覆盖阶段边（阶段性产出传递断言）

功能单元（评审/分析/设计阶段应产出或等价）：
- 阶段性产出传递断言
- 下游增量分析输入包
- 传递链路可观测日志（统一 traceId）
```

**API 示例**：

```bash
curl -s -X POST http://127.0.0.1:19801/api/events \
  -H 'Content-Type: application/json' \
  -d '{"text":"（上文 triggerText）","orAnchor":"OR1.10-baseline-v1-20260524","source":"human_chat"}'
```

**PM 路径 2 验收命令**（陈小二 AGENTS 铁律）：

```bash
curl -s http://127.0.0.1:19801/api/ors | jq '.[] | select(.orAnchor|test("OR1.10"))'
# 或 read quality-report-latest.md 中 OR1.10 / featureId 相关 P0
```

---

## 五-B、🟢 收录 OR1.1 — 重提交正文（路径 2/3 第三轮 · 可单测）

**orAnchor**（新跑）：`OR1.1-baseline-v1-20260524`

**triggerText**：

```text
【基线V1·收录】工作流多渠道触发（OR1.1）

目标：支持需求管理工具、IM（飞书/Slack）、定时任务等来源，归一化为内部 OR 并进入 or_triage 四阶段。

验收标准（客观）：
1. run state=completed，orState=reviewed
2. derivedFeatureIds 至少 1 个；feature 名称非空、非纯 OR 标题抄袭
3. stageOutputs 含 functionalUnits（≥1 条），覆盖：多渠道适配 / IM 入口 / 定时合并 / 去重溯源 中至少 2 项

功能单元参考：
- 多渠道触发适配器骨架
- IM触发入口（飞书 Slack）
- 定时触发与窗口合并
- 多来源输入去重与溯源
```

**API**：`orAnchor`=`OR1.1-baseline-v1-20260524`，`source`=`human_chat`，`text`=上文。

**PM 验收**：`curl -s http://127.0.0.1:19801/api/ors | jq '.[] | select(.orAnchor|test("OR1.1"))'`

---

## 六、🟠 必需 OR1.7 — 第二轮（CI）

| 项 | 内容 |
|----|------|
| 锚点 | OR1.7 |
| 历史 runId | `94eb0a10-b776-4790-bb84-40fc50c7818a` |
| 基线验收 | feat-68：**CI 流水线失败阻断合并 main**；`workflow/npm test` 在 GHA 绿 |
| 说明 | OR 可标 completed，但 **以 GHA 为准**；PM 不得仅因 OR completed 报 CI 已完成 |

---

## 七、⏭️ 跳过 OR1.4 / OR1.5

| OR | 用途 | 基线 V1 |
|----|------|---------|
| OR1.4 | 测试需求评审门禁 | 不生成特性；仅 workflow 规则测试 |
| OR1.5 | SFX audit 评审门禁 | 同上 |

---

## 八、与当前 Redis 的差异（2026-05-24）

- 本机 `/api/ors` 多为 **回归测试 OR**（OR-1～OR-5、pm-verify 等），**不含** OR1.x 系列 live run。
- 原始 OR1.x 索引以 **本文 + OR_LIST** 为准；重测请用 **新 orAnchor**（如 `OR1.10-baseline-v1-20260524`）。
- 96 条 `or_derived_*` 规则为批量衍生，**基线 V1 首轮不应依赖**；只用 **or_triage fallback** 单条入队。

---

## 九、相关文件

| 文件 | 说明 |
|------|------|
| `docs/OR_LIST.md` | 简明索引表（与本文同步） |
| `scripts/batch-or-functional-units-2026-05-23.js` | 15 条 OR 的 runId + functionalUnits 源码 |
| `docs/LESSONS.md` #001 | OR1.9/1.10 上下文传递教训 |
| `/root/.openclaw/workspace/AGENTS.md` | PM 路径 2 验收格式 |
