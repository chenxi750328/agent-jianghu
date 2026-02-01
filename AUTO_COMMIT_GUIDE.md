# Cursor 自动提交到 GitHub 指南

本指南提供了多种自动提交代码到 GitHub 的方案。

## 📋 方案概览

### 方案 1: Git Post-Commit Hook（推荐）
**特点**: 每次手动提交后自动推送
- ✅ 简单可靠
- ✅ 不会产生过多提交
- ✅ 适合手动控制提交时机

### 方案 2: 定时自动提交脚本
**特点**: 定时检查并提交更改
- ✅ 完全自动化
- ✅ 可设置执行频率
- ⚠️ 可能产生较多提交记录

### 方案 3: 文件监控自动提交
**特点**: 监控文件变化并自动提交
- ✅ 实时响应文件变化
- ⚠️ 需要安装额外依赖
- ⚠️ 可能产生较多提交记录

---

## 🚀 快速开始

### 方案 1: 启用 Git Post-Commit Hook

1. **设置 hook 权限**:
```bash
chmod +x /home/cx/.git/hooks/post-commit
```

2. **测试**:
```bash
# 创建一个测试提交
git add .
git commit -m "测试自动推送"
# 提交后会自动推送到 GitHub
```

### 方案 2: 使用定时自动提交脚本

1. **设置脚本权限**:
```bash
chmod +x /home/cx/auto_commit_github.py
```

2. **手动运行测试**:
```bash
python3 /home/cx/auto_commit_github.py
```

3. **设置定时任务 (crontab)**:
```bash
# 编辑 crontab
crontab -e

# 添加以下行（每 30 分钟自动提交一次）
*/30 * * * * /usr/bin/python3 /home/cx/auto_commit_github.py >> /home/cx/auto_commit.log 2>&1

# 或者每小时提交一次
0 * * * * /usr/bin/python3 /home/cx/auto_commit_github.py >> /home/cx/auto_commit.log 2>&1
```

### 方案 3: 使用文件监控脚本

1. **安装依赖**:
```bash
pip install watchdog
```

2. **设置脚本权限**:
```bash
chmod +x /home/cx/watch_and_commit.py
```

3. **运行监控**:
```bash
python3 /home/cx/watch_and_commit.py
```

4. **后台运行**:
```bash
nohup python3 /home/cx/watch_and_commit.py > /home/cx/watch_commit.log 2>&1 &
```

---

## 🎯 在 Cursor 中使用

### 方法 1: 使用 Cursor 任务

1. 按 `Ctrl+Shift+P` (或 `Cmd+Shift+P` on Mac)
2. 输入 "Tasks: Run Task"
3. 选择 "自动提交到 GitHub"

### 方法 2: 使用快捷键

可以在 Cursor 设置中为任务添加快捷键：

1. 打开设置 (`Ctrl+,`)
2. 搜索 "keybindings"
3. 添加自定义快捷键绑定任务

### 方法 3: 使用命令面板

在 Cursor 中按 `Ctrl+Shift+P`，然后运行：
- `Tasks: Run Task` → 选择 "自动提交到 GitHub"
- `Tasks: Run Task` → 选择 "启动文件监控自动提交"

---

## ⚙️ 配置 GitHub 认证（推荐：存到 .env）

**PAT 已存到项目根目录的 `.env`，脚本和 post-commit hook 会从这里读取，不会写入 git config。**

1. **编辑 `.env`**（若不存在可复制 `.env.example`）:
```bash
# 项目根目录 /home/cx/.env
GITHUB_USER=你的GitHub用户名
GITHUB_PAT=你的Personal_Access_Token
```

2. **生成 Token**（若还没有）:
   - 访问: https://github.com/settings/tokens
   - 点击 "Generate new token (classic)"
   - 选择权限: `repo` (完整仓库权限)
   - 复制生成的 token 填入 `.env` 的 `GITHUB_PAT`

3. **说明**: `.env` 已在 `.gitignore` 中，不会被提交到仓库。

### 使用 SSH (更安全)

1. **生成 SSH 密钥** (如果还没有):
```bash
ssh-keygen -t ed25519 -C "your_email@example.com"
```

2. **添加 SSH 密钥到 GitHub**:
   - 复制公钥: `cat ~/.ssh/id_ed25519.pub`
   - 访问: https://github.com/settings/keys
   - 添加新的 SSH key

3. **更改远程 URL**:
```bash
git remote set-url origin git@github.com:chenxi750328ai/agent-jianghu.git
```

---

## 🔧 自定义配置

### 修改自动提交间隔

编辑 `watch_and_commit.py`，修改 `debounce_seconds` 参数：
```python
event_handler = GitAutoCommitHandler(debounce_seconds=60)  # 改为 60 秒
```

### 修改提交消息格式

编辑 `auto_commit_github.py`，修改 `commit_message`：
```python
commit_message = f"更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
```

### 排除特定文件

编辑 `watch_and_commit.py`，在 `on_any_event` 方法中添加忽略规则：
```python
# 忽略特定目录
if 'trading_data' in event.src_path:
    return
```

---

## 📝 注意事项

1. **提交频率**: 自动提交可能产生大量提交记录，建议：
   - 使用 post-commit hook（手动控制）
   - 或设置较长的防抖时间（30秒以上）

2. **认证安全**: 
   - 不要将 token 提交到仓库
   - 使用 SSH 密钥更安全

3. **冲突处理**: 
   - 如果远程有新的提交，自动推送可能失败
   - 需要手动处理冲突后再推送

4. **`.gitignore`**: 
   - 确保敏感文件已添加到 `.gitignore`
   - 避免自动提交敏感信息

---

## 🐛 故障排除

### 推送失败: 认证错误
```bash
# 检查远程 URL
git remote -v

# 重新配置认证
git config --global credential.helper store
git push origin main
# 输入用户名和 token
```

### 推送失败: 需要拉取远程更改
```bash
# 先拉取远程更改
git pull origin main --rebase

# 然后再推送
git push origin main
```

### Hook 不工作
```bash
# 检查 hook 权限
ls -l /home/cx/.git/hooks/post-commit

# 重新设置权限
chmod +x /home/cx/.git/hooks/post-commit
```

---

## 📚 相关文件

- `/home/cx/.git/hooks/post-commit` - Git post-commit hook
- `/home/cx/auto_commit_github.py` - 定时自动提交脚本
- `/home/cx/watch_and_commit.py` - 文件监控脚本
- `/home/cx/.vscode/tasks.json` - Cursor 任务配置

---

## ✅ 推荐方案

**对于日常开发**: 使用 **方案 1 (Post-Commit Hook)**
- 手动控制提交时机
- 提交后自动推送
- 不会产生过多提交记录

**对于持续开发**: 使用 **方案 2 (定时脚本)**
- 每小时或每 30 分钟自动提交
- 适合长时间开发项目

**对于实验性项目**: 使用 **方案 3 (文件监控)**
- 实时保存更改
- 适合频繁修改的实验
