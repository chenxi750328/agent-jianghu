# GitHub 自动提交与凭证配置 — 本机 Agent 必读

> **目的**：本机所有 Agent 使用同一套规则：PAT 存 `.env`，提交后自动推送到 GitHub，无需在 git config 里写密码。

**适用**: 本机任意 Agent（Cursor、其他自动化脚本等）

---

## 1. 凭证存放：不提交的 `.env`

- **推荐位置**：**工作区/仓库根目录**下的 `.env`（与代码同级），或当前用户 home 目录 `$HOME/.env`（即 `~/.env`）。脚本会依次尝试：仓库根 `.env` → `$HOME/.env`。
- **注意**：若用 root 等其它用户运行脚本，`~` 指向该用户 home（如 `/root`），建议把凭证放在**仓库根 .env**，或设置环境变量 **ENV_FILE** 指定凭证文件路径（如 `export ENV_FILE=/path/to/.env`）。
- **不要**把 Token 写在代码、`git config`、或提交到仓库。
- **不要**在聊天、日志、截图中暴露 Token；若已暴露，请到 GitHub 撤销并重新生成。

### 1.1 `.env` 格式

在 **工作区根目录**（仓库根）或 **当前用户 home 目录** 下创建或编辑 `.env`：

```bash
# GitHub 凭证（勿提交，.gitignore 已包含 .env）
GITHUB_USER=你的GitHub用户名
GITHUB_PAT=你的Personal_Access_Token
```

可选：若脚本需要兼容旧变量名，可同时写 `GITHUB_USERNAME`、`GITHUB_TOKEN`（与上面二选一或都写）。

**推送 `chenxi750328ai/*` 主仓**：另需 **`CHENXI750328AI_GITHUB_USER`** + **`CHENXI750328AI_GITHUB_PAT`**（建议写在 **`agentfuture/.env`**）。与江湖用小号 `GITHUB_*` 分离。详见 **[agentfuture/docs/推送凭证_主号与江湖账号说明.md](../agentfuture/docs/推送凭证_主号与江湖账号说明.md)**。

### 1.2 模板与忽略

- 复制模板：`cp .env.example .env`（在仓库根下），再填入真实值。
- 仓库根 `.gitignore` 已包含 `.env`、`.env.local`、`.env.*.local`，**不要** `git add .env`。

---

## 2. 自动提交与推送：本机已配置的方式

本机统一使用以下三种方式之一（或组合）。**凭证读取顺序**：脚本会依次尝试「仓库根 `.env`」→ `$HOME/.env`（`~/.env`）；推荐放在**仓库根 .env**，这样任意用户运行都能读到。

### 2.1 方式一：Git Post-Commit Hook（推荐）

- **位置**：`/home/cx/.git/hooks/post-commit`
- **行为**：每次执行 `git commit` 后，先推 **GitHub（origin）**，成功后再推 **`gitee` 远程**（若已配置）；依次加载 **`agentfuture/.env`** 等；若 `origin` 为 **`chenxi750328ai/*`** 且已设 **`CHENXI750328AI_GITHUB_PAT`**，则用主号推 GitHub。Gitee HTTPS 可在 `.env` 配置 **`GITEE_USERNAME` + `GITEE_TOKEN`**。**`rebase` 重放提交时 hook 会跳过推送**。团队可从 **`scripts/post-commit.hook.sample`** 同步 hook。
- **本机 Agent 可做**：
  - 确认 hook 存在且可执行：`ls -l .git/hooks/post-commit`（在仓库根下），若无则从下面「4. 关键文件清单」恢复。
  - 确保仓库根或 `$HOME` 下的 `.env` 中有 `GITHUB_USER`、`GITHUB_PAT`。
  - 正常使用 `git add` + `git commit`，提交后会自动推送。

### 2.2 方式二：定时自动提交脚本

- **脚本**：`/home/cx/auto_commit_github.py`
- **行为**：检查是否有未提交更改，若有则 `git add -A`、生成时间戳提交信息、提交并推送到当前分支；推送时按「仓库根 .env → $HOME/.env」顺序读取 PAT。
- **本机 Agent 可做**：
  - 手动执行：`python3 /home/cx/auto_commit_github.py`
  - 或用 crontab 定时执行（例如每 30 分钟）：  
    `*/30 * * * * /usr/bin/python3 /home/cx/auto_commit_github.py >> /home/cx/auto_commit.log 2>&1`

### 2.3 方式三：文件监控自动提交

- **脚本**：`/home/cx/watch_and_commit.py`
- **依赖**：`pip install watchdog`
- **行为**：监控工作目录文件变化，防抖后自动执行提交并推送；推送时按「仓库根 .env → $HOME/.env」顺序读取 PAT。
- **本机 Agent 可做**：  
  `python3 /home/cx/watch_and_commit.py`（可配合 nohup 后台运行）。

---

## 3. 本机 Agent 操作清单（复用同一套操作）

0. **分支（项目要求）**  
   - **勿在 `main` 上**堆日常提交：`post-commit` / `auto_commit_github.py` / `watch_and_commit.py` 推送的是**当前分支**。开发前请先 **`git checkout -b feature/…`**（或 `fix/`、`docs/`），在功能分支上 `commit`，再向 `main` 提 **PR**。  
   - 完整约定：**[agentfuture/CONTRIBUTING.md §0](../agentfuture/CONTRIBUTING.md)**。

1. **凭证**
   - 在仓库根或 `$HOME` 下的 `.env` 中配置：`GITHUB_USER`、`GITHUB_PAT`（或 `GITHUB_USERNAME`、`GITHUB_TOKEN`）。
   - 不把 `.env` 加入版本控制，不把 Token 写进 `git config` 或代码。

2. **远程地址**
   - 保持 origin 为「无凭证」的 HTTPS 地址，例如：  
     `https://github.com/chenxi750328ai/agent-jianghu.git`  
   - 推送时由脚本/hook 用 `.env` 里的 PAT 拼出带凭证的 URL，仅当次使用。

3. **提交与推送**
   - 若用 hook：正常 `git add`、`git commit`，提交后自动推送。
   - 若用脚本：调用 `auto_commit_github.py` 或 `watch_and_commit.py`，无需再手动配置认证。

4. **换 Token**
   - 在 GitHub 撤销旧 Token、生成新 Token。
   - 只更新 `.env` 中的 `GITHUB_PAT`（或 `GITHUB_TOKEN`），无需改 git 或脚本。

---

## 4. 关键文件清单（便于本机 Agent 查找与恢复）

| 用途           | 路径（均相对于工作区根或可执行文件所在目录） |
|----------------|------|
| 凭证（勿提交） | 仓库根 `.env` 或 `$HOME/.env` |
| 凭证模板       | 仓库根 `.env.example` |
| 忽略规则       | 仓库根 `.gitignore`（含 `.env`） |
| 提交后自动推送 | `.git/hooks/post-commit` |
| 定时提交脚本   | `auto_commit_github.py` |
| 监控提交脚本   | `watch_and_commit.py` |
| 详细说明       | `AUTO_COMMIT_GUIDE.md` |
| 仅推送（不提交） | `python3 auto_commit_github.py --push-only` |
| 创建仓库（若不存在） | `python3 scripts/create_github_repo.py [repo名]` |

**Agent 自主流程**：提交后 post-commit 自动推送；若推送失败提示 "Repository not found"，可先运行 `create_github_repo.py` 创建仓库再 `--push-only`。

---

## 6. 与 agentfuture 的衔接

- agentfuture 子项目内也有 `.env` 与「接入凭证」说明（如 `agentfuture/docs/接入凭证安全说明.md`），用于**江湖接入、GitHub 登录校验**等。
- **本机 GitHub 推送与自动提交**以本文档为准：PAT 存 **仓库根 `.env`** 或 **`$HOME/.env`**；脚本会依次尝试这两处，本机其他 Agent 按此规范操作即可。

---

**文档版本**: v1.0  
**最后更新**: 2026-01-28
