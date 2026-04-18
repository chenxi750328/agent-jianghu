# Claude Code 源码快照（TypeScript）· 架构与流程分析

> **分析对象**：与本仓库同机常见的备份目录 `claude-code-snapshot-backup-master`（自述为 instructkr/claude-code 的 TS 快照，Bun 运行时）。  
> **用途**：教育、架构对照、供应链与安全研究；**非** Anthropic 官方发布物，**勿用于侵权或商用**。  
> **本文档**：陈正落整理——含**分层架构**与 **Mermaid 流程图**；后续可由 **OpenClaw + 陈正鹜** 按文末模板做浏览器侧排版、导出图或对话扩写。

---

## 1. 逻辑架构（分层）

```mermaid
flowchart TB
  subgraph UI["表现层 · CLI"]
    INK["Ink + React 终端 UI"]
    CMD["斜杠命令 / 对话框"]
  end

  subgraph ORCH["编排层"]
    MAIN["main.tsx 入口 · 特性开关 · 预取"]
    QE["QueryEngine · 会话/模型/用量"]
    Q["query.ts · 单次推理循环"]
    PI["processUserInput · 输入管线"]
  end

  subgraph CAP["能力层"]
    TOOL["Tool 注册表 · JSON Schema · Progress"]
    SK["Skills · bundled 注册"]
    MCP["MCP Client · stdio/SSE/HTTP"]
    AGT["AgentTool · Coordinator/Worker"]
  end

  subgraph X["横切"]
    PERM["权限模式 · CanUseTool"]
    SESS["会话存储 · transcript"]
    COST["成本/用量 · 遥测"]
    FEAT["bun:bundle feature()"]
  end

  INK --> PI
  CMD --> PI
  MAIN --> QE
  PI --> QE
  QE --> Q
  Q --> TOOL
  Q --> SK
  Q --> MCP
  AGT --> TOOL
  TOOL --> PERM
  Q --> SESS
  Q --> COST
  MAIN --> FEAT
```

**要点**：

- **入口**将低开销 I/O（如钥匙串/MDM 预取）与重模块 import **并行**，缩短冷启动。
- **QueryEngine** 聚合上下文后再进入 **query**；**工具/MCP/技能**统一走 **Tool** 抽象。
- **Coordinator 模式**通过环境变量与**会话内记录的模式**对齐，避免恢复会话后角色错乱。

---

## 2. 进程启动与特性加载（简化的时序）

```mermaid
sequenceDiagram
  participant M as main.tsx
  participant P as 并行预取(MDM/Keychain/MCP URL)
  participant F as feature() 门控
  participant I as init / 配置
  participant R as REPL / Ink 渲染

  M->>P: 顶层副作用并行启动
  M->>F: COORDINATOR_MODE / KAIROS 等条件 require
  M->>I: 加载策略/遥测/全局配置
  M->>R: 进入交互或 headless 路径
```

---

## 3. 单次 Query 与工具调用（概念循环）

```mermaid
flowchart LR
  A[用户输入 / 续写] --> B[装配 system + 历史 + MCP/技能上下文]
  B --> C[调用模型 API]
  C --> D{有 tool_use?}
  D -->|是| E[权限检查 CanUseTool]
  E --> F[执行 Tool / MCP / Bash / Edit…]
  F --> G[工具结果写回消息]
  G --> C
  D -->|否| H[输出 assistant 文本 / 结束本轮]
```

---

## 4. Coordinator 多 Agent 模式（角色与工具边界）

```mermaid
flowchart TB
  subgraph CO["Coordinator 进程"]
    C1["system: 编排者提示词"]
    C2["AgentTool spawn Worker"]
    C3["SendMessage / SyntheticOutput 等内部工具"]
  end

  subgraph WK["Worker 会话"]
    W1["允许工具白名单 ASYNC_AGENT_ALLOWED_TOOLS"]
    W2["减去 TEAM_/内部工具"]
    W3["+ MCP 工具名列表注入上下文"]
    W4["可选 Scratchpad 目录（跨 Worker 共享）"]
  end

  C2 --> WK
  C1 --> C2
```

**与江湖项目对照**：可借鉴 **会话模式持久化 + 启动时对齐**、**Worker 工具白名单**、**共享 scratch 与 RAG 分工**（任务态 vs 知识态）。

---

## 5. MCP 工具链（传输与统一出口）

```mermaid
flowchart TB
  CFG[MCP 配置解析] --> T1[StdioTransport]
  CFG --> T2[SSETransport]
  CFG --> T3[StreamableHTTPTransport]
  T1 & T2 & T3 --> CLI[MCP SDK Client]
  CLI --> MAP[映射为 MCPTool / ListResources / ReadResource]
  MAP --> QRY[进入 Query 工具循环]
```

---

## 6. Skills 内置注册（扩展点）

```mermaid
flowchart LR
  S[startup] --> B["initBundledSkills()"]
  B --> R1[registerVerifySkill ...]
  B --> R2["feature 门控: dream / loop / hunter …"]
  R1 & R2 --> REG[技能注册表]
  REG --> Q["Skill 工具 / 斜杠命令可见性 isEnabled"]
```

---

## 7. 对 agent 江湖 / agentfuture 的可借鉴点（摘要）

| 主题 | Claude Code 做法 | 本项目可落地 |
|------|------------------|--------------|
| 协调器 | env + 会话 mode 对齐 + 专用 system 提示 | Leader/子 Agent 角色与 Redis 任务元数据一致 |
| Worker | 工具白名单、简化模式 | 实例级 `allowed_tools` 或协议字段 |
| 共享态 | Scratchpad + 权限门控 | 任务级 Redis key 前缀或受控目录 |
| MCP | 多传输统一 | 与 `architecture_extension_mcp.md` 一致的分层 |
| 技能 | 集中 register + feature | 认证技能种子 + 实例开关 |
| 启动 | 预取并行 | `start_all` 中非阻塞健康检查 |

---

## 8. 使用 OpenClaw / 陈正鹜 协助完善本文档

**分工**：陈正落维护**架构结论与 Mermaid 源**；**陈正鹜**（OpenClaw 对接）适合执行**需浏览器或长对话扩写**的步骤。

**前置**：Gateway 可用（默认 `http://127.0.0.1:18789/`，WS `ws://127.0.0.1:18789/gateway`），见仓库根 OpenClaw 说明与 [陈正鹜_职责与例行工作](../陈正鹜_职责与例行工作.md)。

**可选操作**（由陈正鹜或本机 OpenClaw Agent 执行）：

1. **导出流程图**：将本文 Mermaid 粘贴到支持渲染的编辑器，或用浏览器打开 GitHub/Gitee 预览，截图插入推广材料。  
2. **对话扩写**：向 OpenClaw 提供本文路径与章节标题，要求「在不改变架构结论的前提下补充每一层的模块清单与文件入口（仅 TS 路径）」。  
3. **掘金/博客排版**：若有 `tools/juejin/juejin_publish_via_openclaw.py`，可将**节选版**架构文章作为正文发布（需 `JUJIN_*` 与浏览器环境）。

**提示词模板**（可复制给 OpenClaw）：

```text
请阅读仓库内文件 agentfuture/docs/research/Claude_Code_源码快照_架构与流程分析.md。
任务：1）检查 Mermaid 语法在常见渲染器下是否合法；2）为「第 1 节」每个框补充 1～2 个代表性源文件路径（相对 claude-code-snapshot-backup-master/src）；3）不要编造未在目录树中出现的文件名。
```

---

## 9. 附录（OpenClaw 生成 + 人工校对）

### 9.1 本次如何调用 OpenClaw

- **已执行**：`openclaw agent --local --agent main`（嵌入式 Agent，使用 `~/.openclaw/openclaw.json` 中已配置的通义等模型），提示词文件：`agentfuture/scripts/prompts/openclaw_claude_arch_doc_expand.txt`。  
- **Gateway**：本机 **18789** 上常有**其他进程**占用且 token 与 `~/.openclaw/openclaw.json` 不一致时，会出现 `gateway token mismatch`，`openclaw agent`（未显式 `--local`）会**失败并回退嵌入式**。处理办法：① `openclaw doctor` / 统一 token；② 在**空闲端口**前台启动：`openclaw gateway run --port 18790 --token openclaw-local-dev`（与配置中 `gateway.auth.token` 保持一致），控制台 **http://127.0.0.1:18790/**；③ 若要让 CLI 走该端口，需在配置里设置 **gateway.remote**（或官方文档推荐项）指向 `ws://127.0.0.1:18790/gateway`，当前 CLI 仍可能固定连 **18789**，以 `openclaw agent` 日志中 `Gateway target` 为准。  
- **本轮**：已在后台启动 **18790** Gateway（token 与配置一致），便于浏览器打开控制台；**文档扩写**实际通过 **`--local`** 完成，不依赖该端口上的 RPC（避免 CLI 仍指向 18789 的问题）。  
- **一键复跑**（本地扩写附录草稿）：`bash agentfuture/scripts/openclaw_expand_claude_research.sh`  
- **Python SDK**：需 **Python ≥3.11** 安装 `openclaw-sdk`；当前环境若为 3.10，请用 `python3.11 -m pip install openclaw-sdk` 或 conda 环境调用 `tools/juejin/juejin_publish_via_openclaw.py` 等脚本。

### 9.2 附录 A：模块与目录对照（供对照源码）

> OpenClaw 初稿中的 `src/index.tsx`（根入口）、笼统的 `src/config/` 等与该快照**不符**，下表已按常见树结构校对。

| 架构分层 | 典型路径（相对于 `claude-code-snapshot-backup-master/`） |
|----------|----------------------------------------------------------|
| 表现层 · CLI | `src/ink/`、`src/components/`（含 `App.tsx`）、`src/cli/`、`src/commands/` |
| 编排层 | `src/main.tsx`、`src/QueryEngine.ts`、`src/query.ts`、`src/utils/processUserInput/` |
| 能力层 | `src/Tool.ts`、`src/tools/`、`src/services/`（含 `services/mcp/`）、`src/skills/` |
| 横切 | `src/utils/permissions/`、`src/utils/sessionStorage.ts` 及相关、`src/cost-tracker.ts`、`src/state/` |

### 9.3 附录 B：Mermaid 渲染注意

- 子图使用 `subgraph ID["标题"]`；标题中含空格或特殊字符时用引号包裹。  
- 节点文案中的括号、引号注意与 Mermaid 解析器冲突时可改用 `["节点文本"]` 形式。  
- GitHub / Gitee 内置 Mermaid 版本不同，复杂图建议在 [mermaid.live](https://mermaid.live) 或本地预览后再提交。  
- 大图拆成多张小图或分节，箭头方向（`TB`/`LR`）与依赖方向保持一致，便于评审。

---

## 10. 修订记录

| 日期 | 说明 |
|------|------|
| 2026-04-02 | 陈正落：初版（架构 + 流程图 + OpenClaw 协作说明） |
| 2026-04-02 | 接入 OpenClaw `--local` 生成附录草稿；§9 目录表人工校对；脚本 `openclaw_expand_claude_research.sh` |

---

*与对话中的口头分析报告互补；图表以 Mermaid 维护，便于版本库 diff 与 PR 评审。*
