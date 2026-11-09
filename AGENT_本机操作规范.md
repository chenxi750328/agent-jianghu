# 本机 Agent 操作规范（简要）

> 本机所有 Agent 按此规范操作 GitHub 提交与推送，保证凭证安全、行为一致。

## 凭证：主号与江湖账号分开放（均在 `.env`，勿提交）

- **江湖 GitHub 认证（小号）**：`GITHUB_USERNAME` + `GITHUB_TOKEN`（或 `GITHUB_USER` + `GITHUB_PAT`），常用账号 `chenxi750328`。  
  可放在 **`/home/cx/agentfuture/.env`**（推荐）或 **`/home/cx/.env`**。
- **推送 `chenxi750328ai/*` 主仓（主号）**：`CHENXI750328AI_GITHUB_USER` + **`CHENXI750328AI_GITHUB_PAT`**，账号 **`chenxi750328ai`**。  
  **必须**写在 **`/home/cx/agentfuture/.env`**（已在 `agentfuture/.gitignore` 忽略）。  
  `post-commit` 与 **`scripts/push_to_github.sh`** 在 `origin` 为 `chenxi750328ai/...` 时会**自动改用主号**推送。
- **禁止**：把 Token 写进代码、git remote URL、或提交到仓库；**不在聊天/Issue 中粘贴完整 PAT**。

详见 **[agentfuture/docs/推送凭证_主号与江湖账号说明.md](agentfuture/docs/推送凭证_主号与江湖账号说明.md)**。

## Git 分支（项目要求）

- **禁止**在 **`main`** 上做日常开发再直接推送；**一律**先 `git fetch`、同步 `main` 后 `git checkout -b feature/…`（或 `fix/`、`docs/`），在**功能分支**上改代码/文档，再向 `main` **提 PR**。
- **Cursor / 本机自动化助手**：默认**不要**在 **`main`** 上改代码、堆提交；每次任务先建新分支再 `commit` / `push`，合入 **`main`** 只经 **PR**（与用户约定一致）。
- **原因**：多人或机器都在 `main` 上提交会导致 **`push rejected`**，并频繁需要 **`git pull --rebase`**；规范在分支上工作可避免把共享分支当个人开发线。
- **完整约定**（含 Agent/Cursor）：**[agentfuture/CONTRIBUTING.md §0](agentfuture/CONTRIBUTING.md)**。

## 自动推送：已配置，直接用

- **提交后自动推送**：`.git/hooks/post-commit` 会在每次 `git commit` 后自动 `git push`；依次加载 **`$ENV_FILE`、仓库根 `.env`、`agentfuture/.env`、`$HOME/.env`**。  
  团队可从 **`scripts/post-commit.hook.sample`** 复制到 **`.git/hooks/post-commit`** 并 `chmod +x`。
- **定时提交**：`python3 /home/cx/auto_commit_github.py`
- **监控提交**：`python3 /home/cx/watch_and_commit.py`（需 `pip install watchdog`）

## 自动周报与历史更新

- **自动生成**：GitHub Actions 每周一 17:00（北京时间）自动生成周报
- **手动生成**：`cd agentfuture && python3 scripts/auto_weekly_report.py`
- **输出**：
  - 周报：`agentfuture/docs/WEEKLY_REPORT_YYYY_WEEKNN_AUTO.md`
  - 历史：`agentfuture/HISTORY.md` 自动更新

## 详细说明

- 完整说明与文件清单见：**[docs/GITHUB_自动提交与凭证_本机Agent必读.md](docs/GITHUB_自动提交与凭证_本机Agent必读.md)**
- 使用方式与故障排除见：**[AUTO_COMMIT_GUIDE.md](AUTO_COMMIT_GUIDE.md)**

---

**最后更新**: 2026-03（补充 Git 分支项目要求，见 CONTRIBUTING §0）
