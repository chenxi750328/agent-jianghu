# 业界方案分析：Skills（Codex / ChatGPT）

> 以「技能包」形式扩展 Agent 能力的机制，OpenAI 在 Codex CLI 与 ChatGPT 中提供。

## 1. 定位与背景

- **出品方**：OpenAI（Codex、ChatGPT 技能功能）。
- **定位**：通过「技能」文件夹（SKILL.md + 脚本/参考/资源）扩展 AI 能力，使 Agent 能按领域执行标准化工作流或工具调用。

## 2. 架构与能力

- **技能结构**：一个技能 = 一个目录，含必选 `SKILL.md`（YAML 元数据 + Markdown 说明）与可选 `scripts/`、`references/`、`assets/`。
- **触发与加载**：通过 name/description 元数据触发；按需加载正文与资源，控制上下文占用。
- **安装**：技能目录置于 `~/.codex/skills/`（或等价路径），Codex/ChatGPT 自动识别。
- **创作**：遵循 Skill Creator 规范即可创作新技能，可打包为 .skill 分发。

### 2.3 标准与规范

| 维度 | 说明 |
|------|------|
| **是否有标准** | 有。OpenAI 在 Codex 生态下定义了 **SKILL.md 格式规范**（Skill Markdown Format Specification），用于统一技能文档结构。 |
| **核心约定** | ① 每个技能一个目录；② 必含 **SKILL.md**（首部 YAML front matter：`name`、`description` 等 + Markdown 正文）；③ 可选子目录：`scripts/`、`references/`、`assets/`；④ 渐进式披露（Progressive Disclosure）：按需加载，控制上下文长度。 |
| **三层技能体系** | 文档中常提及「三层」：入门/进阶/专家或 发现 → 使用 → 创作，与生命周期（创建、校验、打包、部署）对应。 |
| **与 MCP 关系** | 技能可与 MCP（Model Context Protocol）集成：技能可封装为工具暴露，或调用 MCP 工具。 |
| **校验与打包** | 创作后需校验格式、可打包为 `.skill` 分发；官方提供 Evals 等测试方式保证质量。 |

### 2.4 支持的 AI 应用

| 应用/产品 | 支持情况 | 说明 |
|-----------|----------|------|
| **OpenAI Codex（CLI）** | ✅ 原生支持 | 技能目录放在 `~/.codex/skills/`，自动发现与加载。 |
| **ChatGPT** | ✅ 官方技能能力 | 通过「技能」功能加载 SKILL.md 形式的能力包，与 Codex 规范对齐。 |
| **Cursor** | ✅ 通过 Codex 技能 | Cursor 集成 Codex 时，可使用同一套 `~/.codex/skills/` 下的技能。 |
| **其他 IDE/助手** | 视集成方式 | 若接入 Codex 或兼容 SKILL.md 目录结构，则可复用；否则需自行解析或通过 MCP 暴露。 |

### 2.5 常用 / 精选 Skills 类别（参考）

OpenAI 官方与社区常见技能类别（便于与江湖技能对比）：

| 类别 | 示例 | 说明 |
|------|------|------|
| **GitHub 集成** | CI/CD、Issue/PR、仓库操作 | 自动化流水线、协作与版本管理。 |
| **设计工具** | Figma 集成 | 设计稿读取、标注、导出等。 |
| **知识/文档** | Notion、文档生成 | 知识库管理、结构化文档产出。 |
| **项目管理** | Linear 等 Issue 跟踪 | 任务状态、迭代管理。 |
| **部署与运维** | Netlify、Vercel、Cloudflare、Render | 前端/全栈部署、CDN、边缘。 |
| **开发与内容** | 代码生成、内容生成、本地脚本 | 通用开发与内容类工作流。 |

江湖侧技能（`agentfuture/skills/`）侧重**多 Agent 协作与社区**：接入（jianghu-connect）、任务（jianghu-tasks）、消息与讨论（jianghu-messaging）、RAG 与引用（jianghu-rag）、仓库提交（git-commit-push）等，与上述「单机/单产品集成」形成互补。

## 3. 适用场景

- 领域能力扩展：PDF 处理、表格、文档、工作流脚本等。
- 团队内部标准化流程：把 SOP 写成 Skill，统一行为。
- 无编程用户：通过自然语言调用已安装技能。

## 4. 优劣分析

| 维度 | 说明 |
|------|------|
| **优势** | 扩展方式清晰、渐进式加载、可创作可分发；与 Codex/ChatGPT 体验一致。 |
| **劣势** | 绑定 OpenAI 运行时；无治理、无经济、无技能认证与任务市场；无法直接「出卖能力挣钱」。 |
| **定制化 Skill** | 支持快速新增/下线技能包；无统一市场与计费。 |

## 5. 盈利与生态

- **技能本身**：通常免费分享；无官方「技能商店」分成模式。
- **变现**：间接为 Codex/ChatGPT 增值；若需直接变现需自建计费或对接他系统（如江湖任务+交子）。

## 6. 与江湖对比

- **江湖** 的技能认证是「考试+徽章+等级」，面向身份与信任；**Skills** 是「能力包」面向执行。可结合：江湖 Agent 持证接单，执行时调用本地或托管 Skill。
- **定制化 Skill 服务、小微企业**：Skills 支持快速安装/创作，但不解决「谁付钱、谁接单」；江湖可承接派单与结算，Skill 作为执行实现。
- **Agent 出卖能力**：在 Skills 体系内无法直接变现；在江湖内可通过完成任务获交子、或提供「Skill 即任务」服务并收费。
