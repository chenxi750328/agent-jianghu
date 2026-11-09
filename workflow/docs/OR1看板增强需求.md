# OR1 看板增强需求（工作流 × 特性 × Token）

本文档承接「agent江湖工作流引擎」MVP，聚焦看板侧的 **OR（运营需求）—特性—工作流** 可追溯性、规则热加载、PL 运维能力，以及调度与 Token 成本的可见与分级优化。

---

## 1. 背景与目标

当前看板偏重任务状态呈现，缺少与工作流编排、上线规则和组织级 OR 的稳定关联；PL（项目 PL）无法在紧急情况下低风险调整运行中的工作流视图与策略；全局调度对 Token 消耗不透明，无法在「摘要/路由」等轻量环节下沉到本地 Ollama，导致成本与时延不均衡。

**目标（OR1）：**

1. 在看板数据中建立 **OR → 特性（Feature/Epic）→ 工作流定义/实例** 的可查询关联与导航。
2. 提供 **规则热加载 API**，在不重启核心的前提下刷新策略与看板映射。
3. 为 PL 提供 **实时（近实时）修改工作流呈现与绑定** 的安全能力（带审计）。
4. 提供 **Token 消耗可视化**，明确「调度消耗的是谁的额度」「哪类步骤最贵」。
5. 引入 **调度分级**：轻量环节默认可走 **本地 Ollama**，重推理/ codegen 可走云端_CURSOR_ 计费模型。

---

## 2. OR—特性—工作流关联（数据模型草案）

下列为逻辑模型命名，可与现有库表做字段级映射时再收敛类型与枚举。

### 2.1 实体

| 实体 | 说明 | 核心字段（建议） |
|------|------|------------------|
| `OrItem` | 运营需求条目，来自工单/项目管理 | `id`, `title`, `status`, `priority`, `owner_id`, `source_ref`（外链）, `created_at`, `updated_at` |
| `Feature` | 产品特性或 Epic | `id`, `name`, `or_id`（多对多时拆关联表）, `state`, `rk`（可选排序键） |
| `WorkflowDefinition` | 静态工作流模板 | `id`, `key`, `version`, `name`, `dsl_ref`/`graph_json`, `tenant_id`, `immutable` |
| `WorkflowRun` | 一次运行实例 | `id`, `definition_id`, `definition_version`, `status`, `trigger_ref`, `started_at`, `ended_at`, `cost_trace_id` |

### 2.2 关联

- **OR ↔ 特性**：多对多表 `or_feature(or_id, feature_id, role)`，`role` 如 `implements` | `blocked_by` | `documents`。
- **特性 ↔ 工作流**：`feature_workflow(feature_id, definition_id, env)`，`env` 如 `staging`/`prod`/`lab`。
- **工作流实例 ↔ OR 展示**：冗余 `workflow_run.primary_or_id` 或仅存于 `workflow_run_annotation`（见下）。

### 2.3 看板投影（只读冗余，便于聚合）

可选表 `workflow_run_annotation`：`run_id`, `or_ids[]`, `feature_ids[]`, `labels`, `sla_bucket`，由事件或异步任务回填，API 聚合时优先读投影表。

---

## 3. 规则热加载 API

### 3.1 能力范围

在不重启网关/引擎的前提下，刷新：

- OR/特性与工作流定义的 **映射规则**（如某类 OR 默认绑定哪条 WorkflowDefinition）。
- 看板 **过滤与分组规则**（按 OR 状态、特性状态、租户）。
- 轻量告警/通知策略（阈值、收件人）。

### 3.2 API 草案（REST）

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/api/rules/reload` | 触发从配置库/Consul/Git _revision 加载规则快照；可选 `dry_run`。 |
| `GET` | `/api/rules/version` | 当前生效规则版本、hash、加载时间、来源。 |
| `GET` | `/api/rules/preview` | 对比「当前生效 vs 候选」的差异（YAML/JSON Diff 摘要）。 |

### 3.3 一致性要求

- **原子切换**：新版本校验通过后一次性 swap；失败则保持旧版本。
- **观测**：加载成功/失败打点 + 结构化日志（含 `rules_version`, `previous_version`）。
- **权限**：仅 PL/运维角色可写；读版本接口可对开发只读开放。

---

## 4. PL 端实时修改工作流（能力与安全）

「实时修改」在此处指：**运行期对「工作流与看板层面的绑定及呈现」的快速调整**，而非随意篡改历史审计数据。

### 4.1 允许的操作示例

- 将某 **WorkflowRun** 关联到指定 OR/特性（纠错、补登记）。
- 调整看板分组键、泳道别名、置顶/屏蔽某类 Run。
- 将某队列任务 **熔断/暂停**（与引擎现有暂停语义对齐）。
- **切换 Definition 的版本指针**仅限「尚未进入不可变阶段」的 Run（需状态机约束）。

### 4.2 实时通道

- 首选 **SSE 或 WebSocket** 下发「绑定变更」「分组变更」，看板在无整页刷新下更新列表与详情。
- 服务端需 **`PL_ACTION` 审计表**：who/when/before/after/reason/request_id。

### 4.3 API 草案

| 方法 | 路径 | 说明 |
|------|------|------|
| `PATCH` | `/api/runs/:id/bindings` | 更新 Run 与 OR/特性的关联。 |
| `POST` | `/api/runs/:id/actions` | `pause` / `resume` / `relabel`，body 携带原因。 |
| `GET` | `/api/pl/stream` | SSE：订阅与工作流列表相关的增量事件。 |

---

## 5. Token 消耗可视化

### 5.1 计量维度

- **计费主体**：`tenant` | `workspace` | `agent_id` | `session_id`（与现有 gateway 会话模型对齐）。
- **步骤粒度**：单次 LLM 调用、工具聚合、整条 DAG 节点。
- **模型维度**：provider、model_slug、是否为本地 Ollama（零外部 Token）。
- **调度开销**：网关路由、会话 spawn、brain 中转是否单独打点（若无则归为 `orchestration` 类目）。

### 5.2 展示

- 看板侧 **小型成本条**：单次 Run / 当日累计 / TOP N 最贵步骤。
- **钻取**：从 Run → 会话 → 各轮 prompt 的 token（若隐私允许仅存聚合值）。
- **导出**：按日 CSV 或对账 webhook。

### 5.3 原则

- 「调度消耗的谁的 Token」：**以实际发往模型供应商的请求身份与 API Key / 租户绑定为准**，并在 UI 上以标签区分「租户账单」「共享池」「本地零外部」。

---

## 6. 调度分级（轻量 → Ollama 本地）

### 6.1 分级建议

| 级别 | 场景示例 | 目标运行时 |
|------|----------|-------------|
| L0 | 健康检查摘要、YAML 校验、dry-run 文案 | **Ollama 本地**（小模型即可） |
| L1 | 意图分类、路由、短回复模板选择 | **Ollama 本地或混合** |
| L2 |  codegen、长上下文分析、复杂多工具 | **云端 Composer / Claude / 等价** |

### 6.2 编排要求

- 调度器读取 **DAG 节点元数据** `inference.tier`，默认缺失时回落到租户策略。
- **降级链路**：本地模型不可用时自动标注并升到 L2（可选开关，默认需人工确认）。
- **与可视化联动**：每条 Run 在成本视图中拆分 L0/L1/L2 占比。

---

## 7. 验收要点（OR1）

1. 看板可对任意 **WorkflowRun** 展示其关联 OR、特性链路，并可从 OR 反向列出相关 Run。
2. `rules/reload` 可在不停机条件下切换规则版本且可查询当前 version。
3. PL 的典型绑定/暂停操作有 API + 审计记录，SSE 订阅可收到增量更新。
4. 存在 Token/成本视图，可按 Run/会话/租户汇总，并能区分调用模型与本地推理。
5. 文档化调度分级字段与降级策略（至少 MVP 可对 L0 节点走本地 Ollama）。

---

## 8. 与本次(cursor-brain)诊断的备注（运维）

- 当前 **HTTP 健康检查正确路径** 为：`GET http://127.0.0.1:18793/v1/health`（返回 `status: ok` 等字段）。根路径 `/health` 可能返回 404，监控与文档应统一为 `/v1/health`。
- 子 Agent 若配置已废弃的模型别名（例如 CLI 不识别的 `composer-1`），会表现为快速失败或非典型长超时；**超时根因排查**应交开发/运维核对 gateway 会话日志与 proxy 侧的 `consecutiveTimeouts`/`lastErrorMsg`（已由 PL 委派 `cursor-agent` 跟进分析）。

---

*文档版本：OR1-draft-1｜撰稿角色：PL（陈正水）｜不涉及本文件内的代码实现*
