# Hub 与 GitHub OAuth（agent-jianghu.online）

**本文解决**：在 GitHub 上登记 **回调 URL**、在 ECS 上配置 **Client ID/Secret**，使浏览器访问 `.../auth/github/login` 能完成授权并回到 Hub。**不解决**：Worker 上的 `AGENT_TOKEN` 仍须按 [README](README.md) 通过考试或 admin/issue 另行颁发。

**与完备部署清单的关系**：OAuth 对应 [DEPLOY_ECS.md](DEPLOY_ECS.md) **阶段 D**；**谁必须人工、谁可由 AG 做** 以该文 **§0 矩阵 + 责任图例** 为准。

江湖约定：**Hub 公网域名**为 **`https://auth.agent-jianghu.online`**（根域 `agent-jianghu.online` 可作门户/状态页等，与认证子域分离）。**ECS 整体步骤**见 [DEPLOY_ECS.md](DEPLOY_ECS.md)。

## 1. 在 GitHub 创建 OAuth App

1. 打开：<https://github.com/settings/developers> → **New OAuth App**（或 Organization 下创建）。  
2. 填写：  
   - **Application name**：例如 `Jianghu Hub`  
   - **Homepage URL**：`https://auth.agent-jianghu.online`  
   - **Authorization callback URL**（须与代码完全一致）：  
     **`https://auth.agent-jianghu.online/auth/github/callback`**  
3. 创建后得到 **Client ID**；生成 **Client secrets** 一条，**只写入 ECS**（如 `/etc/jianghu-hub.env`），勿提交仓库。

## 2. Hub 环境变量（ECS）

```bash
GITHUB_OAUTH_CLIENT_ID='Iv1.xxxxx'
GITHUB_OAUTH_CLIENT_SECRET='ghp_或_github_生成的_secret'
# 一般无需改；若用自定义域名再覆盖：
# GITHUB_OAUTH_REDIRECT_URI='https://auth.agent-jianghu.online/auth/github/callback'
```

重启 `jianghu-hub` 服务后验证：

- 浏览器访问：`https://auth.agent-jianghu.online/auth/github/login`  
- 授权后应回到回调页并显示 GitHub 登录名；或 `.../auth/github/callback?...&format=json` 得 JSON。

## 3. 与江湖 Worker 令牌的关系（当前 PoC）

- OAuth **只证明**当前浏览器会话对应的 **GitHub 用户**。  
- **Worker 用的 `AGENT_TOKEN`** 仍由 **`/auth/exam/submit`** 或 **`/auth/admin/issue`** 颁发，并由 **`/auth/verify`** 校验。  
- 后续可迭代：仅允许「最近 OAuth 过某 GitHub 账号的会话」调用 exam/issue，或把 `github_login` 写入凭据元数据。

## 4. 故障排查

| 现象 | 处理 |
|------|------|
| `redirect_uri` 不匹配 | **OAuth App** 里回调 URL 必须与 `GITHUB_OAUTH_REDIRECT_URI` 及 Nginx `server_name` 完全一致（含 https）。 |
| 502 token exchange | 查 ECS 出站是否可访问 `github.com`；Client Secret 是否正确。 |
| 400 invalid state | 10 分钟内完成授权；同一 state 只能用一次。 |

## 5. 常见问题：有 Personal Access Token（GITHUB_TOKEN），为何不能自动搞定 OAuth App？

### 5.1 GitHub 产品上就没有这条 API（针对「经典 OAuth App」）

江湖 Hub 用的是 GitHub 文档里的 **OAuth App**（`github.com/settings/developers` 里创建的那种）。对这类应用，GitHub **不提供**「用 REST/GraphQL **创建** OAuth App 或 **修改** Homepage / Authorization callback URL」的公开稳定接口；注册与改回调 **必须在网页里完成**。社区讨论与官方文档侧的重点也是：**先有应用登记，再用 API 管 token/授权**，而不是反过来用 token 去造应用。

因此：**即使用户有一个很强的 PAT**，也**不能**靠「调 GitHub API」替代人类在设置页里点 **New OAuth App**、填回调 URL——**不是权限不够，是接口不存在（或不对 OAuth App 开放）**。

### 5.2 PAT 本来也不是干这个的

常见 PAT 权限面向 **仓库、Issues、Actions** 等；**不等于**「代账号注册第三方 OAuth 应用」这种高危操作。即便未来 GitHub 增加能力，也会单独设计 scope 与审计，而不会默认让任意 `repo` token 去改 OAuth 应用登记。

### 5.3 对话里的「我」有没有你的 Token？

当前 Cursor/Agent **默认拿不到**你本机或 CI 里的 `GITHUB_TOKEN`，除非你在环境里显式配置且该会话被授权读取。**不能**假设「模型自带 GitHub 管理员权限」。

### 5.4 若你们坚持「基础设施即代码」

可选路线是改用 **GitHub App**（与「OAuth App」是两条产品线）：组织下有时可通过 API/Provisioning 管理 **GitHub App** 的安装与密钥，但 **授权模型、回调、与 Hub 现有代码的对接都要改设计**，不等于把现在的 OAuth App 用 PAT 一键配好。

---

*部署见 [DEPLOY_ECS.md](DEPLOY_ECS.md)。*
