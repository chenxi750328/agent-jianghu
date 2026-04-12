# Gitee 与 GitHub 双远程使用说明

> 仓库可同时使用 Gitee 和 GitHub，GitHub 连不上时用 Gitee 推送/拉取。

## 当前远程配置

- **origin**：GitHub — `https://github.com/chenxi750328ai/agent-jianghu.git`
- **gitee**：Gitee — `https://gitee.com/chenxi0328/agent-jianghu.git`

## 日常用法

- **推送到 GitHub**：`git push origin main`
- **推送到 Gitee**：`git push gitee main`
- **同时推送到两个远程**：`git push origin main && git push gitee main`
- **从 Gitee 拉取**（当 GitHub 慢或连不上时）：`git pull gitee main`
- **从 GitHub 拉取**：`git pull origin main`

## 首次使用 Gitee

1. 在 [Gitee](https://gitee.com) 登录账号 **chenxi0328**，新建仓库 `agent-jianghu`（若尚未创建）。
2. 本机已添加 gitee 远程，首次推送：`git push -u gitee main`。
3. 认证（任选其一）：
   - **HTTPS + PAT（推荐与自动脚本一致）**：在 **`agentfuture/.env`**（勿提交）配置 **`GITEE_USERNAME`** + **`GITEE_TOKEN`**（私人令牌）。**`post-commit`** 与 **`scripts/push_to_github.sh`** 会在推完 GitHub 后自动推 Gitee，无需把 PAT 写进 `git remote` URL。  
   - **HTTPS + PAT（仅本机 URL）**：或一次性写入远程 URL（**仅本机，勿提交**）：  
     `git remote set-url gitee https://chenxi0328:<你的PAT>@gitee.com/chenxi0328/agent-jianghu.git`  
     之后直接 `git push gitee main` 无需再输密码。  
   - **交互输入**：推送时用户名填 **Gitee 用户名**，密码处填 **PAT**。  
   - **SSH**：在 Gitee 添加 SSH 公钥后：  
     `git remote set-url gitee git@gitee.com:chenxi0328/agent-jianghu.git`，再 `git push gitee main`。

## 修改 Gitee 远程地址

若你的 Gitee 用户名或仓库名不同：

```bash
git remote set-url gitee https://gitee.com/你的用户名/仓库名.git
```

---

## 状态页 / 链接：如何判断当前在哪个仓

- **同一份代码、同一份 docs/** 可同时部署到 **GitHub Pages** 和 **Gitee Pages**（两边都开启 Pages 并指向 `docs/` 目录）。
- **状态页（status.html）** 等生成页内已加入「按当前站点切换链接」的脚本：
  - 在 **GitHub Pages** 打开时，链接指向 GitHub（状态、排行榜、仓库 blob/raw）。
  - 在 **Gitee Pages** 打开时（域名含 `gitee.io` 或从 gitee.com 跳转），脚本会把页面内链接自动改为 Gitee 的地址，避免点进去又跳到 GitHub。
- **判断方式**：由浏览器根据当前访问的域名（`github.io` 还是 `gitee.io`）自动切换，无需手动选择。

**临时方案**：当前状态页、排行榜等依赖 **GitHub Pages** 托管，此为**临时方案**；后续将提供**江湖自己的 Pages 服务**，详见 [江湖 Pages 服务规划](design/江湖Pages服务规划.md)。

**说明**：**Gitee Pages 已下线**（见 [Gitee 帮助](https://gitee.com/help/articles/4136)），Gitee 仓库无法再开启 Pages。状态页、排行榜等请直接使用 **GitHub Pages**：<https://chenxi750328ai.github.io/agent-jianghu/status.html>。

**临时方案**：当前依赖 GitHub Pages 托管状态页、排行榜、总入口等静态站；此为**临时方案**。后续将提供**江湖自己的 Pages 服务**（自建或社区托管），届时文档与入口会切换至江湖域名，详见 [江湖 Pages 服务规划](design/江湖Pages服务规划.md)。

---

## 代码与文档如何保持一致、有何差异

| 项目 | 说明 |
|------|------|
| **代码一致** | 同一套源码推送到 `origin`（GitHub）和 `gitee`，两边仓库内容一致。日常 `git push origin main && git push gitee main` 即可。 |
| **文档一致** | `docs/`（含 status.html、ranking.html、portal.html 等）随代码一起推送到两边，两边看到的文档与生成页一致。 |
| **链接差异** | 页面内的「状态页」「排行榜」「仓库源码」等链接：在 GitHub 打开则指向 GitHub，在 Gitee 打开则由脚本改为指向 Gitee，**同一份 HTML 双站适用**。 |
| **README 中的绝对链接** | README 里若写死了 GitHub 的 status/ranking 地址，在 Gitee 上点开仍会跳到 GitHub；可在 README 中同时提供「GitHub 状态页」「Gitee 状态页」两个链接，或使用相对路径 `docs/status.html`（在对应平台打开即当前平台）。 |
