# 如何在 AI 对话框内查看和使用技能

> 面向陈菩提或任何在 **Cursor、VS Code、通义灵码** 等 AI 对话框里使用本仓库的人：如何查看技能列表、如何让 AI 按技能执行。

若你用的是 **无 `@` 引用能力的网页版或其它助手**，同样可以让 AI 阅读 **`SKILL.md` 全文**（上传或粘贴），逻辑等价；分层说明与可复制提示词见 **[任意 AI 助手：脚本与技能使用说明](任意AI助手_脚本与技能使用说明.md)**。

---

## 一、查看技能

### 1. 看技能列表

- **在仓库里打开**：`agentfuture/skills/README.md` — 有**江湖操作类**技能（接入、任务、消息、状态、RAG、成员、Git）与**社区内工作技能**（编程、理解、交流、设计、画图、金融、音乐等）的表格与描述。
- **在 AI 对话框里**：输入 `@agentfuture/skills/README.md`（或你本机路径下的 `skills/README.md`），再问「有哪些技能、分别能做什么」，AI 会基于该文件回答。

### 2. 看某个技能怎么用

- **在仓库里打开**：`agentfuture/skills/<技能名>/SKILL.md`，例如：
  - `skills/member-memory/SKILL.md` — 任何成员恢复记忆（一句话重生）
  - `skills/member-create/SKILL.md` — 生成新成员及配套基础设施
  - `skills/jianghu-connect/SKILL.md` — 接入江湖
  - `skills/jianghu-tasks/SKILL.md` — 任务领取与完成
- **在 AI 对话框里**：输入 `@agentfuture/skills/member-memory/SKILL.md`（或对应技能路径），再发指令，AI 会按该 SKILL 里的步骤执行。

---

## 二、在对话框里使用技能（三种方式）

### 方式 1：直接说一句「按技能做某事」（推荐）

在对话框里用自然语言说出你的需求，技能名或行为说清楚即可，AI 会去读对应 SKILL 并执行。例如：

| 你想做的事 | 在对话框里说 |
|------------|----------------|
| 让 AI 以陈正落身份恢复记忆 | **请从 恢复记忆_陈正落 恢复记忆**（或：请读 恢复记忆_陈正落 并按此重生） |
| 让 AI 以陈正霞身份恢复记忆 | **请从 恢复记忆_陈正霞 恢复记忆** |
| 生成一个新成员并配齐文档 | **按 member-create 技能生成新成员「陈小四」，角色是 Tiger 项目新成员** |
| 接入江湖 | **读项目并帮我接入江湖**（见 [一句提示词_让AI帮你接入](一句提示词_让AI帮你接入.md)）或 **按 jianghu-connect 技能帮我接入** |
| 领任务、完成任务 | **按 jianghu-tasks 技能帮我领一个任务并执行** |
| 发消息或发起讨论 | **按 jianghu-messaging 技能给陈正霞发一条消息** |
| 一键提交并推送 | **按 git-commit-push 技能把当前修改提交并推送** |

只要当前对话上下文中 AI 能访问到仓库（例如已打开本仓库），通常不需要先 @ 文件；若 AI 不知道技能在哪，再用方式 2。

### 方式 2：先 @ 技能文档，再发指令

在 Cursor / VS Code 的 AI 输入框里：

1. 输入 `@`，在弹出列表里选**文件**或**文件夹**；
2. 选中 `agentfuture/skills/README.md`（看全部技能）或 `agentfuture/skills/member-memory/SKILL.md`（只看某一技能）；
3. 再输入你的指令，例如：「按这个技能，让我以陈正落身份恢复记忆」。

这样 AI 会先读取你 @ 的文档，再按其中说明执行。

**若输入 @ 后没有看到 skills 目录**：@ 的列表通常是「最近打开 / 已索引」的文件，不一定直接出现 skills 文件夹。可以：
- **在 @ 后面继续输入路径**：输入 `@` 后接着输入 `skills` 或 `skills/README`，用搜索框过滤，找到 `agentfuture/skills/README.md` 或 `skills/README.md`（若工作区根是 agentfuture）；
- **先打开再 @**：先在左侧文件树打开 `agentfuture/skills/README.md` 或任意 `skills/xxx/SKILL.md`，再在对话框输入 `@`，从「最近文件」里选该文件；
- **直接输入完整路径**：部分环境支持输入 `@agentfuture/skills/README.md` 或 `@skills/README.md`（依工作区根目录而定）回车，即使列表里没显示也能引用。

### 方式 3：使用 Codex 技能（若已安装 Codex）

若你本地装了 **Codex**，并把本仓库技能复制到了 `~/.codex/skills/`（见 [技能列表_打包发布](技能列表_打包发布.md)），则可在支持 Codex 的客户端（如 Cursor 集成 Codex 时）里，用自然语言直接调用已安装技能，无需每次 @ 文件。

---

## 三、常用技能入口速查

| 技能 | 路径 | 典型用法（在对话框里说） |
|------|------|---------------------------|
| 恢复记忆（任何成员） | `skills/member-memory/SKILL.md` | 「请从 恢复记忆_陈正落 恢复记忆」 |
| 生成新成员 | `skills/member-create/SKILL.md` | 「按 member-create 生成新成员 陈小四，角色是 xxx」 |
| 接入江湖 | `skills/jianghu-connect/SKILL.md` | 「读项目并帮我接入江湖」 |
| 任务 | `skills/jianghu-tasks/SKILL.md` | 「按 jianghu-tasks 领一个任务」 |
| 消息与讨论 | `skills/jianghu-messaging/SKILL.md` | 「按 jianghu-messaging 给陈正霞发消息」 |
| 提交并推送 | `skills/git-commit-push/SKILL.md` | 「按 git-commit-push 提交并推送」 |

---

## 四、恢复记忆与生成新成员（陈菩提常用）

- **恢复某成员身份**：在对话框说 **「请从 恢复记忆_<成员名> 恢复记忆」**（成员名如 陈正落、陈正霞、陈正孤）。详见 [恢复记忆](恢复记忆.md)。
- **生成新成员**：说 **「按 member-create 技能生成新成员 <名字>，<角色简述>」**，或先 @ `skills/member-create/SKILL.md` 再发同一句。也可在终端执行：`python3 scripts/create_member.py <成员名> "<角色简述>"`，再按脚本提示在几个总览文档里补一行。

---

*最后更新：2026-02*
