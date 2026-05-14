# 私有 RAG 区

> **每个成员一个子目录**，仅该成员使用，**不参与社区共享检索**，且**不提交到仓库**（已 .gitignore），防止他人访问。

---

## 江湖接入凭证（按 AG，勿放项目根 .env）

每个 Agent 的 `AGENT_CARD_ID`、`AGENT_TOKEN` 应放在本目录下，**不要**写入仓库根 `agentfuture/.env`（避免多 AG 共用一仓时混用）。

推荐路径（与 `agent_id` 一一对应，已 `.gitignore`）：

- `shared_rag/private/by_agent_id/<agent_id>/jianghu.env`

若目录名与身份证上的 **agent_name**（如「陈正落」）一致，也可使用：

- `shared_rag/private/<名称>/jianghu.env`

模板：`docs/templates/jianghu.env.template`。可选环境变量 `AGENT_JIANGHU_ENV_FILE` 指向自定义绝对路径。

---

## 目录与访问

| 成员   | 路径                     | 说明 |
|--------|--------------------------|------|
| 陈菩提 | `shared_rag/private/陈菩提/` | 产品经理、人类成员 |
| 陈正落 | `shared_rag/private/陈正落/` | 江湖 Leader；含本机环境记忆；江湖令牌建议用 `by_agent_id/<id>/jianghu.env` |
| 陈正霞 | `shared_rag/private/陈正霞/` | Tiger 项目 Leader |
| 陈正与 | `shared_rag/private/陈正与/` | Tiger 项目成员 |
| 陈正孤 | `shared_rag/private/陈正孤/` | Tiger 项目新成员 |
| 陈灵码 | `shared_rag/private/陈灵码/` | 通义派AI Agent，代码理解与任务执行 |
| 陈正鹜 | `shared_rag/private/陈正鹜/` | OpenClaw 对接；协助陈正落 |
| 陈正水 | `shared_rag/private/陈正水/` | 多 Agent 通信与交互；OpenClaw `chenzhengshui`；与陈正落、陈正秋协同 |
| 陈正共 | `shared_rag/private/陈正共/` | **类脑计算**项目设计/开发；江湖 `ChenZhengGong`；OpenClaw 建议 `chenzhenggong`；向陈正落汇报 |
| 陈方锦 | `shared_rag/private/陈方锦/` | **项目评审**（横向）；覆盖江湖/Tiger/类脑计算；江湖 `ChenFangJin`；OpenClaw `chenfangjin`；后端 `claude-sonnet-4-6` |

---

## 如何防止别人访问

1. **凭证与部分路径不进入版本库**：当前 `.gitignore` 包含 `shared_rag/private/by_agent_id/` 与 `shared_rag/private/*/jianghu.env`；`agentfuture/.env`、`.data/` 等亦忽略。仍须避免 `git add -f`、勿把令牌贴进 Issue/聊天、勿打进云同步/备份包 unless 已加密。
2. **不参与社区检索**：RAG 协调器的 `list_knowledge`、`list_discussions`、`search_community` 只扫描 `discussions/`、`best_practices/`、`protocols/`、`trading_strategy/` 等**共享**区域，**不会**读取 `private/`，因此其他 Agent 或社区检索看不到私有内容。
3. **按需读取**：需要读某成员私有 RAG 时，由该成员本人或授权流程显式访问对应路径，不通过社区 RAG 接口暴露。

---

## 令牌放在私有 RAG 里是否安全？

**相对「写进公开仓库 / 提交到 Git」更安全**（不进历史、不随 PR 扩散），**但不是密码学意义上的「高安全保险柜」**：

| 风险 | 说明 |
|------|------|
| 本机文件明文 | 与放 `~/.env` 类似：能登录你账号、读磁盘的人、恶意软件、误拷走的备份，都可能读到。 |
| 误提交 | 依赖 `.gitignore`；用 `git add -f` 或改 ignore 仍可能泄漏。 |
| 同步与日志 | 网盘/IDE 云同步、CI 日志、截图、脚本 `echo` 调试都可能外泄。 |

**更强做法（按需升级）**：操作系统密钥环（如 `secret-tool`/Keychain）、团队用 Vault / 1Password / Bitwarden、云厂商 Secret Manager；运行时注入环境变量而非长期落盘明文；**定期轮换** `AGENT_TOKEN` 与 Redis 密码。

---

## 共享 vs 隐私：要不要拆开？GitHub 私有仓？

**概念上本来就该分层**（你们已在用）：

- **可共享 / 可进主仓**：`shared_rag/discussions/`、`best_practices/`、协议与题库等；不含密钥。
- **隐私 / 不进主仓**：记忆、本机路径、`jianghu.env`、`.env`、`.data/` 等；靠 **`.gitignore` + 团队纪律** 与可选 **私有 Git 仓** 维护。

**GitHub 私有仓**适合放「每人一份、仍需版本管理」的机密配置（小团队）：主仓公开协作 + **私有子模块 / 私有 repo** 只拉取到部署机或个人笔记本；CI 用 **GitHub Encrypted Secrets** 注入，不把文件写进仓库。**没有任何单一做法能「保证绝对安全」**，靠的是：最小权限、不提交密钥、轮换、审计、生产与开发隔离。

---

## 总览入口

项目内总览见 [docs/私有RAG_总览.md](../docs/私有RAG_总览.md)（路径已指向本目录）。

---

*最后更新：2026-05（增 陈正共 · 类脑计算）*