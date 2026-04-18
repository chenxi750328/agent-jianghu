# OpenClaw 对接与推广协作

> **职责归属**：由当前负责 **OpenClaw 对接** 的助手执行与维护；**协助 [陈正落](../../docs/恢复记忆_陈正落.md)**（江湖 Leader、认证与推广项目 Leader）落实 [自动推广计划](项目计划_自动推广.md) 中「可自动化」与「需浏览器/人机配合」的部分。  
> **陈正落**仍对推广目标、节奏、合规与对外口径负总责；OpenClaw 侧负责**技术链路与执行落地**。

---

## 一、分工

| 事项 | 主责 | OpenClaw 侧可做什么 |
|------|------|---------------------|
| GitHub About / Issue / 自动评论 | 推广脚本 + `GITHUB_TOKEN` | 不替代；可提醒运行 `promote_github_auto.py`（见 [promotion/README](../README.md)） |
| 掘金/知乎等**站外发文** | 陈正落定稿与合规 | Gateway + 浏览器：在**本机已装 Chromium、模型不拒执行**前提下，用 SDK 或控制台驱动 agent 打开编辑器、粘贴 [技术文章](技术文章_多Agent协作如何落地_agent江湖.md) 等；敏感操作需人工确认 |
| 定时节奏 / 提醒 | 陈正落 / 盟主 | OpenClaw **cron** 可配置周期性任务（若已启用）；或配合本机 crontab 调用脚本 |
| 状态页 / promotion_status | 陈正落体系 | 推广脚本跑完后照常更新 `docs/promotion_status.html`，与 OpenClaw 无冲突 |

---

## 二、OpenClaw 在本机（工作区根目录）的文档索引

以下路径相对于 **仓库根** `/home/cx`（与 `agentfuture` 并列）：

| 文档 | 说明 |
|------|------|
| `OpenClaw安装使用与问题解决总结.md` | 安装、Gateway、通义、浏览器、常见问题 |
| `OpenClaw访问说明.md` | Windows / WSL / SDK 访问方式 |
| `tools/juejin/juejin_publish_via_openclaw.py` | 经 SDK 下发掘金类任务（受模型安全策略与浏览器环境影响） |
| `tools/juejin/juejin_publish_article.py` | 不经过 OpenClaw 的 Playwright 发文（有显示器时备用） |

---

## 三、协作例行（建议）

1. **与陈正落对齐**：每月目标见 [项目计划_自动推广](项目计划_自动推广.md)（如 2026-03 站外 1 篇 + 自动脚本节奏）。  
2. **自动推广脚本**：在具备 `GITHUB_TOKEN` 时按 [promotion/README](../README.md) 执行 `--about-only` 或完整参数，并确认状态页链接可访问。  
3. **OpenClaw**：保持 Gateway 可启动；浏览器使用 Playwright Chromium 路径见总结文档；控制台若报 token，在 Control UI 填入 `gateway.auth.token`。  
4. **站外发文**：优先使用已备好的 [技术文章](技术文章_多Agent协作如何落地_agent江湖.md) 与 `/home/cx/AG江湖介绍_掘金文章.md`；账号凭证不入库，仅用 `.env` 或本地安全输入。  
5. **记录**：重要进展可记入 `shared_rag/private/陈正落/近期记忆.md` 或推广计划文档的「进展」列。

---

## 四、风险与边界

- **模型安全**：部分模型会拒绝「代用户登录第三方并发文」；此时改用 **人工发布** 或 **Playwright 本机脚本**，不强行绕过安全策略。  
- **合规**：推广须遵守 [推广执行参考_渠道节奏与避坑](推广执行参考_渠道节奏与避坑.md)，避免硬广与刷屏。

---

*创建日期：2026-03-29 · 随推广计划与陈正落约定更新。*
