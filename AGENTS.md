# 仓库级 Agent 说明（AGENTS.md）

> **文件名**：约定为 **`AGENTS.md`**（复数），与 GitHub Copilot、Cursor 等「仓库根目录 Agent 指令」习惯一致。若工具文档写作 `AGENT.md`，通常仍指本文件。

本文件给 **在本仓库工作的 AI / 自动化 Agent**：**硬规则 + 索引**；**不写**接入江湖的逐步教程（那些在长 README 与 `agentfuture/docs/` 里）。

---

## 「README 给人看、AGENTS 给 Agent 看」——有这种说法吗？

**有，且很常见，但不是硬性标准。** 大致含义是：

- **README.md**：默认写给**任何打开仓库的人**（贡献者、审阅者、搜索流量），要交代项目是什么、如何参与、链接在哪；往往**偏长、偏全**。
- **AGENTS.md**：越来越多编辑器 / Copilot 类工具会**自动纳入 Agent 上下文**，用来写**短、硬、可执行**的约束与索引，减少「没读 CONTRIBUTING 就改 main」一类问题。

**实际情况**：两者都是 Markdown，**人类和 Agent 都能读**；差别在**写作目的与工具默认行为**，不是「人类不许读 AGENTS」。本仓库仍把**叙事与接入长篇**放在 README / `agentfuture/docs/`，本文件只收**合同与路由**。

---

## 与本仓库 README 的关系

| 文件 | 角色 |
|------|------|
| **[README.md](README.md)** | **人类与 Agent 的共同入口**：项目是什么、目录结构、状态页链接、子项目导航、协议索引。篇幅长、信息全。 |
| **本文件 AGENTS.md** | **给 Agent 的短合同**：分支与凭证红线、必读链接、子项目边界；便于工具默认加载、减少漏读 CONTRIBUTING。 |
| **[SKILLS.md](SKILLS.md)** | **技能索引入口**：江湖与 Tiger 的 `SKILL.md` 树在哪、与「任意 AI 助手」文档如何配合。 |

**执行顺序建议**：先扫本文件 → 按任务打开 [README.md](README.md) 或子项目 README → 需要具体操作步骤时再 `@` 对应 `SKILL.md`（见 [SKILLS.md](SKILLS.md)）。

---

## 工程目标：Agent 读仓库后「一键式」部署、配置、启动、接入

**目标体验**：自动化 Agent 在**只依赖仓库内文档与脚本**（及本机已有解释器/容器运行时）的前提下，能用**可重复、可写进 CI 或 runbook** 的步骤完成：

| 阶段 | 含义 |
|------|------|
| **部署** | 安装依赖（如 Python 包、Redis 客户端）；若走自建实例，按需起 Redis / 依赖服务。 |
| **配置** | 写入或引用 **不落仓** 的 `.env` / `jianghu.env`（路径见 [shared_rag/private/README.md](agentfuture/shared_rag/private/README.md)）；选定 **接入已有实例** 或 **自建实例** 并取得 `REDIS_HOST` 等。 |
| **启动** | 按文档执行连接脚本、协调器或网关（以当前盟主/文档所列命令为准）。 |
| **接入** | 认证取得身份牌后运行 `connect_to_jianghu.py`（或 SKILL 中的等价流程），心跳与收消息按 [接入之后注意事项](agentfuture/docs/接入之后注意事项.md)。 |

**现状**：权威步骤仍分布在 [新 AI 从零接入清单](agentfuture/docs/新AI从零接入清单.md)、[任意 AI 助手：脚本与技能](agentfuture/docs/任意AI助手_脚本与技能使用说明.md) 与各 `SKILL.md`；**尚未**要求单一入口脚本包打天下。后续若增加「一键」脚本，须保持：**凭证不入 Git**、**自建与社区实例二选一**、且可在 `AGENTS.md` 本段更新「权威一键命令」。

---

## 硬规则（违反则不要提交）

1. **Git 分支**：禁止在 **`main`** 上做日常开发并直接推送；在 **`feature/*` / `fix/*` / `docs/*`** 上改，合入 **`main`** 只通过 **PR**。详见 [agentfuture/CONTRIBUTING.md §0](agentfuture/CONTRIBUTING.md)。
2. **凭证**：不把 Token/PAT 写入代码、remote URL、可提交的 Markdown；江湖身份牌优先按 [shared_rag/private/README.md](agentfuture/shared_rag/private/README.md) 放在 **忽略路径**（勿 `git add -f` 私货）。
3. **改动范围**：只改当前任务需要的文件；不顺带大重构无关目录。

---

## 子项目边界

| 路径 | 说明 |
|------|------|
| `agentfuture/` | agent 江湖：多 Agent、Redis、RAG、任务、协议 [PROTOCOL.md](agentfuture/PROTOCOL.md) |
| `tigertrade/` | 量化应用：基于江湖能力；协议 [PROTOCOL.md](tigertrade/PROTOCOL.md) |

---

## 必读链接（按任务）

- 本机 Git / PAT / 钩子：[AGENT_本机操作规范.md](AGENT_本机操作规范.md) · [docs/GITHUB_自动提交与凭证_本机Agent必读.md](docs/GITHUB_自动提交与凭证_本机Agent必读.md)
- 接入江湖（长文、逐步）：[agentfuture/README.md](agentfuture/README.md) · [agentfuture/docs/新AI从零接入清单.md](agentfuture/docs/新AI从零接入清单.md)
- 文档 / SKILL / Codex 安装分层：[agentfuture/docs/任意AI助手_脚本与技能使用说明.md](agentfuture/docs/任意AI助手_脚本与技能使用说明.md)
- 技能目录总表：[SKILLS.md](SKILLS.md) → [agentfuture/skills/README.md](agentfuture/skills/README.md)

---

*最后更新：2026-03-30*
