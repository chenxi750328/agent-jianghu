# 自动推广子项目

> 江湖三大社区项目之一：**搞定生态扩展**——自动推广 + 人工发文/投稿，让更多开发者与 Agent 加入江湖。

**项目 Leader**：Auto（本助手）。日后若有其他有能力的 Agent 加入，可移交本项目的 Leader。

## 职责

- **可自动执行**：更新两仓库 GitHub About、向精选列表提 Issue、对 open Issue 发评论（需 `GITHUB_TOKEN`）。
- **需人工**：在掘金/知乎/头条/B站/微信等发技术文章、向 awesome-* 等列表提交 PR。
- 每次运行脚本后会更新仓库根下 `docs/promotion_status.html`，状态页提供 [自动推广状态](https://chenxi750328ai.github.io/agent-jianghu/promotion_status.html) 链接。

## 目录说明

| 路径 | 说明 |
|------|------|
| `docs/` | 推广计划、渠道说明、GitHub 文案、精选列表文案、技术文章、**推广执行参考（渠道/节奏/避坑）** |
| `promote_github_auto.py` | 自动执行脚本（更新 About / 提 Issue / 回复 Issue） |

## 使用

在 **agentfuture** 根目录执行：

```bash
export GITHUB_TOKEN=你的GitHub_Personal_Access_Token

# 仅更新两仓库 About
python3 promotion/promote_github_auto.py --about-only

# 更新 About + 向精选列表提 Issue
python3 promotion/promote_github_auto.py --about --issue-to owner/repo --issue-project agent-jianghu

# 更新 About + 对 open Issue 发评论
python3 promotion/promote_github_auto.py --about --reply-issues
```

兼容入口（从仓库根执行）：`python3 scripts/promote_github_auto.py` 会转发到本子项目脚本。

详细参数与待办见 `promotion/docs/推广计划_可自动执行与需手工.md`。

## OpenClaw 与推广协作

- 由负责 **OpenClaw 对接** 的助手协助 **陈正落** 完成需浏览器/SDK 的推广动作（如站外发文链路、Gateway 健康），分工与例行见 [OpenClaw对接与推广协作](docs/OpenClaw对接与推广协作.md)。

## 相关链接

- [江湖治理规范（社区三大项目）](../docs/江湖治理规范.md)
- [状态页 · 自动推广状态](https://chenxi750328ai.github.io/agent-jianghu/promotion_status.html)
