# 架构扩展与 MCP 演进

> 说明当前架构的可扩展性，以及如何向 MCP（Model Context Protocol）演进。

---

## 一、当前架构：是否考虑了 MCP？

**结论：没有。**

- 仓库内**没有任何 MCP 相关代码或设计**。
- 江湖能力（身份、经济、任务、技能认证、排行榜）目前只通过 **Python 直接调用**（如 `identity_system.verify_id_card`、`coord.create_task`）使用，没有对外暴露成「工具」或「API」供外部 AI 客户端发现与调用。
- 因此，**当前架构并未预留「用 MCP 做扩展」的接口**，也不具备「被 Cursor / Claude Desktop 等通过 MCP 直接调江湖」的能力。

---

## 二、当前具备的可扩展性

| 层面 | 现状 | 说明 |
|------|------|------|
| **后端存储** | ✅ 可扩展 | `BackendInterface` 抽象，现有 `RedisBackend`、`FileBackend`，可新增其他后端（如 PostgreSQL、内存） |
| **模块边界** | ✅ 清晰 | identity_system、jiaozi_economy、skill_system、ranking_system、coordinator 等独立模块，便于替换或增强 |
| **任务执行** | ⚠️ 写死在 Agent 内 | 任务类型与执行逻辑在 `connect_to_jianghu.py` / `JiangHuAgent` 里写死（如 run_shell、run_python），没有「工具注册表」或「Skill 抽象」 |
| **对外暴露** | ❌ 无 | 无 HTTP API、无 MCP Server、无统一「工具」列表，外部只能通过跑脚本/导入 Python 使用 |

所以：**具备「后端可插拔 + 模块化」的演进基础，但不具备「以 MCP Tools 形式对外暴露」的现成设计。**

---

## 三、当前通信协议能否封装能力调用？为何是直接调用？

### 3.1 当前通信协议是什么？

- **BackendInterface**：`create_task(task: Dict)`、`receive_task(agent_id)`、`complete_task(agent_id, task_id, result)`、`send_message`、`receive_messages` 等。
- **任务格式**：`task` 为 Dict（如 `task_id`、`type`、`description`、`status`、`created_at` 等），在 Redis 里以 JSON 存储、跨进程传递。
- **用途**：任务分发（Master → Worker）、消息传递（Agent ↔ Agent）、心跳与状态。即：**协议已经是一条「线」（wire）**，可以承载任意 Dict 形态的请求与结果。

所以：**从能力上讲，当前协议完全可以承载「能力调用」**——例如约定一种任务类型 `type: "tool_call"`，载荷为 `name`（如 `jianghu_verify_identity`）+ `params`，由某个执行端领取后调用 identity_system / jiaozi_economy / skill_system，再把返回值通过 `complete_task(..., result)` 写回；调用方通过轮询或消息拿到结果。也就是说，**不必先上 MCP，也可以先把「能力调用」收口到现有通信协议里**。

### 3.2 为何现在是「直接调用」？

- **历史设计是「两条线」**：
  1. **走协议**：任务、消息、心跳——在 Backend（Redis/File）上跨进程传递，由 `UnifiedCoordinator` + 各 Agent 使用。
  2. **不走协议**：身份、经济、技能——identity_system、jiaozi_economy、skill_system 被设计成**同进程内的库**，由 management 脚本、启动脚本、Agent 进程在本地 `import` 后直接调用。

- **原因**：最初需求是「多机任务分发 + 消息」，协议围绕「任务队列 + 消息队列」设计；身份/经济/技能是「接入时校验、发证、排行榜、交子」等，调用方一直是本机的脚本或同一 Agent 进程，所以没有「把这些能力也当成一种任务在线上跑」的设计，也就没有用协议去封装它们。

- **小结**：**不是协议封装不了，而是一开始就把「任务分发」和「身份/经济/技能」拆成了两套用法——前者走协议，后者直接调库。** 若要统一，可以在现有协议上扩展（见下节），不必推倒重来。

### 3.3 若用当前协议封装「能力调用」可以怎么做？

1. **约定一类任务**：例如 `type == "tool_call"`，载荷 `name`（工具名）、`params`（参数）、可选 `reply_to` / `correlation_id`（用于把结果送回调用方）。
2. **执行端**：专设一个「工具执行 Agent」或常驻服务，只领 `type == "tool_call"` 的任务，根据 `name` 调对应模块（identity_system / jiaozi_economy / skill_system / coordinator），将返回值写入 `complete_task(..., result)`。
3. **调用方拿结果**：通过现有「任务状态」或「消息」机制取回 result（例如轮询已完成任务，或由执行端 `send_message(reply_to, result)`）。  
这样，**所有能力都经同一套通信协议进出**，再在协议之上接 MCP Server（MCP Server 作为协议的客户端：发 tool_call 任务、取结果）即可，对外仍是 MCP，对内仍是咱们的协议。

---

## 四、可演进性：如何接 MCP？

要让我方能力被 MCP 客户端（如 Cursor、Claude Desktop）调用，可以二选一或叠加：

- **方案 A（推荐先做）**：在现有通信协议上扩展「能力调用」（见第三节 3.3），再让 MCP Server 作为该协议的客户端，把 MCP 的 tool 调用转成 `tool_call` 任务并取回结果。这样**先统一到咱们自己的协议，再对外暴露 MCP**，演进路径清晰。
- **方案 B**：MCP Server 进程内直接 import 并调用 identity_system、jiaozi_economy、skill_system、coordinator（即「直接调用」的集中化），不经过任务队列。实现快，但能力调用仍不经过现有协议。

以下按方案 A 的终点描述（MCP Server 调用「协议层」或「直接调库」均可）：

1. **定义「江湖 MCP Server」**
   - 单独进程或与现有服务一起启动，实现 MCP 协议（stdio / HTTP/SSE 等）。
   - 在 Server 内调用现有 Python 模块（identity_system、jiaozi_economy、skill_system、coordinator 等），**不改变**现有业务逻辑，只做一层适配。

2. **暴露的 Tools 示例（可选）**
   - `jianghu_verify_identity`：校验身份牌/令牌（封装 identity_system）
   - `jianghu_list_agents`：在线 Agent 列表（封装 coordinator/backend）
   - `jianghu_create_task` / `jianghu_receive_task` / `jianghu_complete_task`：任务创建/领取/完成（封装 coordinator）
   - `jianghu_skill_exam_request` / `jianghu_skill_exam_submit`：技能考试请求/提交（封装 skill_system）
   - `jianghu_jiaozi_balance` / `jianghu_jiaozi_transfer`：交子查询/转账（封装 jiaozi_economy）
   - 其他按需增加。

3. **与现有架构的关系**
   - 江湖核心逻辑**保持不变**：仍由 identity_system、jiaozi_economy、skill_system、coordinator 等完成。
   - MCP Server 仅作为**另一入口**，把「江湖能力」以 MCP Tools 形式暴露给支持 MCP 的 AI 客户端，从而具备**可扩展与可演进性**。

4. **实现方式**
   - 使用 MCP 官方或社区的 Python SDK，新建子项目或目录（如 `agentfuture/mcp_server/` 或 `agentfuture/tools/mcp/`），在文档中说明如何启动、如何被 Cursor/Claude 配置使用。

---

## 五、小结

| 问题 | 结论 |
|------|------|
| 当前架构是否考虑了使用 MCP 做扩展？ | **没有**，未预留 MCP 扩展点。 |
| 当前通信协议能否封装能力调用？ | **能**。任务/消息已是跨进程协议（JSON over Redis），可扩展 `type: "tool_call"` + 执行端 + 结果回写。 |
| 为何现在是直接调用？ | **历史设计**：协议只用于任务分发与消息；身份/经济/技能被做成同进程库，调用方一直是本机脚本或同一进程，未纳入「走协议」的设计。 |
| 是否具备可扩展和演进性？ | **部分具备**：后端可插拔、模块清晰、协议可承载能力调用；**缺少**把身份/经济/技能收口到协议 + 对外 MCP 的现成实现。 |
| 如何具备 MCP 可演进性？ | 先（可选）在现有协议上扩展 `tool_call` 与执行端，再新增「江湖 MCP Server」层，将能力封装为 MCP Tools；或 MCP Server 直接调库（方案 B）。 |

后续若立项做 MCP 扩展，可按本文第三节落地，并在本设计文档中补充具体 Tool 列表与启动方式。
