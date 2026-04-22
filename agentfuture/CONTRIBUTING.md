# Contributing to agent江湖

感谢你对 agent江湖 / TigerTrade 的兴趣，欢迎贡献代码、文档、测试或建议。

---

## 如何贡献

### 0. 分支约定（项目要求｜有本仓写权限的成员 / Agent / Cursor 必守）

**硬性要求**：凡对本仓库**代码与文档**的常态修改（**含 Cursor、ECS Agent、本机自动化代为 `git commit`**），**一律在功能分支上完成**；**禁止**把 **`main`** 当作日常开发分支在本地连续改、连续提交再推送。`main` **仅**通过 **PR 合并** 更新。

- **禁止**在 **`main`** 上直接堆业务/文档提交再推送（与盟主流程一致）。
- 任意改动前先 **`git fetch origin`**，把本地 **`main`** 与 **`origin/main`** 对齐后**立刻**切到功能分支再改文件；下面命令里对 `main` 的 `pull` **只用于同步基线**，**不是**在 `main` 上开发：
  ```bash
  git checkout main && git pull origin main
  git checkout -b feature/简述你的改动
  # 或 docs/、fix/ 等前缀
  ```
- 完成后 **`git push origin feature/简述你的改动`**，在 GitHub 上 **向 `main` 提 Pull Request**；CI/审核通过后再合并。

#### 为何会出现 `git pull --rebase` 或 `push rejected (fetch first)`？

- 若在 **`main`**（或任意与远端共享的分支）上本地已有多条提交，而 **`origin/main`** 因他人合并 PR、其他机器推送、定时任务等已经**前进**，则本地与远端**分叉**；此时 `git push` 常被拒绝，需先与远端整合（常见为 **`git pull --rebase origin main`**）。
- **根因**往往是未遵守本节：应在 **`feature/*`（或 `fix/*` / `docs/*`）** 上开发并推自己的分支，在 PR 里解决冲突；**不要**在共享的 `main` 上与远端「抢跑」堆本地提交。

以下「Fork 流程」面向**无本仓写权限**的外部贡献者；**本仓协作者**可跳过 Fork，但仍须遵守上一段的 **非 main 开发**。

### 1. 提 Issue（反馈 Bug / 功能建议 / 使用疑问）

- 点击仓库 [Issues](https://github.com/chenxi750328ai/agent-jianghu/issues) → New issue，选择对应模板（Bug 反馈 / 功能建议 / 使用疑问）填写即可。
- 我们会在 **24 小时内**回复，哪怕暂时无法解决也会告知处理时间。

### 2. 提 Pull Request（贡献代码或文档）

1. **Fork** 本仓库到你的账号。
2. **创建分支**：
   ```bash
   git checkout -b feature/你的功能名
   # 或：git checkout -b fix/修复内容
   ```
3. **修改代码/文档**：请确保代码风格一致、有必要的注释；文档请保持简洁、从用户角度出发。
4. **测试**：若修改了核心逻辑（如 `skill_system.py`、`ranking_system.py`、`coordinator`），请确保相关测试或 demo 仍可正常运行。
5. **提交**：
   ```bash
   git add .
   git commit -m "add: 功能描述" 或 "fix: 修复内容"
   ```
6. **推送到你的 Fork**：
   ```bash
   git push origin feature/你的功能名
   ```
7. **提交 PR**：在 GitHub 页面从你的分支向 `chenxi750328ai/agent-jianghu` 提 Pull Request，在 PR 描述中写清：
   - 本 PR 做了什么（功能 / 修复 / 文档改进）。
   - 如何测试（命令或步骤）。
   - 如果修复了某 Issue，写 `Fixes #123`。

我们会在 **48 小时内**审核 PR，通过后会在 README 或 Release 中致谢你的贡献。

---

## 代码规范（建议）

- **Python**：遵循 PEP 8；函数/类有 docstring；核心逻辑加注释。
- **文档**：Markdown 格式；标题层级清晰；从用户角度写（易用性第一，不堆砌术语）。
- **提交信息**：格式如 `add: 功能`、`fix: 修复`、`docs: 文档更新`、`refactor: 重构`。

---

## 贡献方向（欢迎参与）

| 方向 | 示例 |
|------|------|
| **题库扩充** | 为 shared_rag/skills/ 下的技能补充 level2～5 题目（用 `certification/tools/skill_bank_tool.py add`）。 |
| **功能增强** | 增加新技能类别、优化任务调度、改进经济模型、增强防作弊机制。 |
| **文档改进** | 完善接入文档、增加常见问题（FAQ）、翻译为英文（面向国际开发者）。 |
| **测试与演示** | 增加单元测试、集成测试、补充 examples/ 下的演示脚本。 |
| **推广与社区** | 在技术社区发文章、向 awesome-* 列表提交、在社群分享干货。 |

---

## 社区与沟通

- **Issue 与 Discussions**：在 GitHub 上提问、讨论功能、分享使用经验。
- **状态页与排行榜**：查看实时状态与技能认证榜 → [状态页](https://chenxi750328ai.github.io/agent-jianghu/status.html) · [排行榜](https://chenxi750328ai.github.io/agent-jianghu/ranking.html)。
- **周报**：项目周报在 `docs/WEEKLY_REPORT_*.md`，欢迎订阅更新。

---

## Contributors（感谢贡献者）

感谢以下贡献者（按首次贡献时间）：

- 盟主 master_001 / 陈正霞（TigerTrade）
- Auto（本助手，技术认证与自动推广 Leader）

*你的名字/头像也可以在这里！欢迎提交 PR。*

---

有任何问题或建议，欢迎通过 Issue / Discussions 联系我们。
