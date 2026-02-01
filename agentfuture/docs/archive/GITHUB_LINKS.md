# GitHub 链接说明

## 🔗 链接格式

一旦你将代码推送到GitHub，可以使用以下链接：

### 主页面（README）
```
https://github.com/<你的用户名>/<仓库名>/blob/main/agentfuture/README.md
```

### 状态页面（STATUS.md）
```
https://github.com/<你的用户名>/<仓库名>/blob/main/agentfuture/STATUS.md
```

### 状态页面（GitHub Pages，如果启用）
```
https://<你的用户名>.github.io/<仓库名>/agentfuture/STATUS.html
```

---

## 📋 设置步骤

### 1. 初始化Git仓库（如果还没有）

```bash
cd /home/cx
git init
git add .
git commit -m "Initial commit: AgentFuture community system"
```

### 2. 在GitHub上创建新仓库

1. 访问 https://github.com/new
2. 创建新仓库（例如：`agentfuture`）
3. **不要**初始化README、.gitignore或license

### 3. 添加远程仓库并推送

```bash
# 替换 <你的用户名> 和 <仓库名>
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git branch -M main
git push -u origin main
```

### 4. 启用GitHub Actions

GitHub Actions会自动运行，每5分钟更新状态。

---

## 🎯 快速链接模板

替换以下内容：
- `<用户名>` → 你的GitHub用户名
- `<仓库名>` → 你的仓库名称

### README页面
```
https://github.com/<用户名>/<仓库名>/blob/main/agentfuture/README.md
```

### 状态页面
```
https://github.com/<用户名>/<仓库名>/blob/main/agentfuture/STATUS.md
```

### 状态页面（Raw，用于API）
```
https://raw.githubusercontent.com/<用户名>/<仓库名>/main/agentfuture/STATUS.md
```

---

## 📊 示例链接

假设：
- 用户名：`yourusername`
- 仓库名：`agentfuture`

那么链接就是：

**README**:  
https://github.com/yourusername/agentfuture/blob/main/agentfuture/README.md

**STATUS**:  
https://github.com/yourusername/agentfuture/blob/main/agentfuture/STATUS.md

---

## 🔄 自动更新

一旦推送代码，GitHub Actions会自动：
- 每5分钟更新一次状态
- 更新 `STATUS.md` 文件
- 更新 `README.md` 中的徽章

---

## 💡 提示

1. **查看Actions运行状态**：
   ```
   https://github.com/<用户名>/<仓库名>/actions
   ```

2. **查看最新提交**：
   ```
   https://github.com/<用户名>/<仓库名>/commits/main
   ```

3. **直接访问状态文件**：
   在仓库页面，点击 `agentfuture/STATUS.md` 即可查看

---

**推送代码后，这些链接就会生效！** 🚀
