# 📤 推送代码到GitHub指南

## 🚀 方法一：使用脚本（推荐）

```bash
cd /home/cx
./agentfuture/push_to_github.sh
```

脚本会自动：
1. 初始化Git仓库（如果还没有）
2. 添加远程仓库
3. 添加所有文件
4. 提交更改
5. 推送到GitHub

---

## 📝 方法二：手动推送

### 步骤1：初始化Git仓库（如果还没有）

```bash
cd /home/cx
git init
```

### 步骤2：添加远程仓库

```bash
git remote add origin https://github.com/chenxi750328ai/AgentFuture.git
```

如果已经存在，更新地址：
```bash
git remote set-url origin https://github.com/chenxi750328ai/AgentFuture.git
```

### 步骤3：添加文件

```bash
git add .
```

### 步骤4：提交

```bash
git commit -m "Initial commit: AgentFuture community system with status dashboard"
```

### 步骤5：设置主分支

```bash
git branch -M main
```

### 步骤6：推送到GitHub

```bash
git push -u origin main
```

---

## 🔐 GitHub认证

### 方式1：Personal Access Token（推荐）

1. **创建Token**：
   - 访问：https://github.com/settings/tokens
   - 点击 "Generate new token" → "Generate new token (classic)"
   - 勾选 `repo` 权限
   - 生成并复制token

2. **推送时使用**：
   - 用户名：`chenxi750328ai`
   - 密码：粘贴你的token

### 方式2：SSH密钥（如果已配置）

```bash
# 更改远程地址为SSH
git remote set-url origin git@github.com:chenxi750328ai/trade.git

# 推送
git push -u origin main
```

### 方式3：GitHub CLI

```bash
# 安装GitHub CLI后
gh auth login
git push -u origin main
```

---

## ⚠️ 常见问题

### 问题1：推送时要求输入密码

**解决方案**：使用Personal Access Token代替密码

### 问题2：权限被拒绝

**解决方案**：
- 检查仓库是否属于你的账户
- 确认token有`repo`权限
- 或使用SSH方式

### 问题3：远程仓库已存在内容

**解决方案**：
```bash
# 先拉取远程内容
git pull origin main --allow-unrelated-histories

# 解决冲突后推送
git push -u origin main
```

---

## ✅ 推送成功后

推送成功后，可以访问：

- **状态页面**: https://github.com/chenxi750328ai/trade/blob/main/agentfuture/STATUS.md
- **主页面**: https://github.com/chenxi750328ai/trade/blob/main/agentfuture/README.md
- **GitHub Actions**: https://github.com/chenxi750328ai/trade/actions

GitHub Actions会自动每5分钟更新状态！

---

## 🎯 快速命令（复制粘贴）

```bash
cd /home/cx
git init
git remote add origin https://github.com/chenxi750328ai/AgentFuture.git
git add .
git commit -m "Initial commit: AgentFuture community system"
git branch -M main
git push -u origin main
```

---

**准备好后运行脚本或手动执行上述命令！** 🚀
