# 本机 Agent 操作规范（简要）

> 本机所有 Agent 按此规范操作 GitHub 提交与推送，保证凭证安全、行为一致。

## 凭证：只放在根目录 `.env`

- **路径**：`/home/cx/.env`
- **内容示例**：`GITHUB_USER=用户名`、`GITHUB_PAT=ghp_xxx`
- **禁止**：把 Token 写进代码、git config 或提交到仓库；不在聊天/日志中暴露 Token

## 自动推送：已配置，直接用

- **提交后自动推送**：`.git/hooks/post-commit` 会在每次 `git commit` 后自动 `git push`，并从「仓库根 .env」或 `$HOME/.env` 读 PAT（或设置 ENV_FILE 指定路径）。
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

**最后更新**: 2026-02-01
