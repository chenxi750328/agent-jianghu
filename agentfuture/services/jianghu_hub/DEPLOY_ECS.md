# 将 Jianghu Hub 部署在 ECS 上

> **目标**：认证/治理 Hub 与 **Redis 中枢** 同放在 ECS（或同 VPC），Worker 笔记本只配 **公网 HTTPS 的 Hub 根地址** + `AGENT_TOKEN`，**不把** `JIANGHU_HUB_EXAM_PEPPER` / `JIANGHU_HUB_ADMIN_SECRET` 放在 Worker 上。  
> **约定域名**：DNS 在 **`agent-jianghu.online`**，认证 Hub 使用子域 **`auth.agent-jianghu.online`**（A/AAAA 指向 ECS 或 SLB）。GitHub OAuth **Authorization callback URL** 固定为：  
> **`https://auth.agent-jianghu.online/auth/github/callback`**

---

## 0. 给接手 AG / 运维的极简顺序（部署 ECS 还要干什么）

按顺序做完即可；细节与原因见下文 §1～§9。

| 顺序 | 你要做的事 | 文档 |
|------|------------|------|
| 0 | 有一台能 SSH 的 ECS，且本机或同 VPC 已有 **Redis**（Hub 与协作可共库）。 | §1 |
| 1 | DNS：**`auth.agent-jianghu.online`** → ECS（或 SLB）公网 IP。 | §6 |
| 2 | **安全组**：公网 **443**（及可选 80）；**6379 不对 0.0.0.0/0**。 | §2 |
| 3 | ECS 上 **clone 本仓库**，在仓库根执行 **`./scripts/jianghu_hub_bootstrap.sh`**（venv + pip）。 | §3、§9 |
| 4 | 新建 **`/etc/jianghu-hub.env`**（`chmod 600`），填入 `JIANGHU_HUB_ADMIN_SECRET`、`JIANGHU_HUB_EXAM_PEPPER`、`REDIS_*`，若上 OAuth 再加 `GITHUB_OAUTH_*`。 | §4、§7、[GITHUB_OAUTH.md](GITHUB_OAUTH.md) |
| 5 | 安装并启用 **systemd**：复制 `scripts/jianghu-hub.service.example` 到 `/etc/systemd/system/`，改 `WorkingDirectory`/`ExecStart` 路径与 `User`，`daemon-reload` + `enable --now`。 | §5 |
| 6 | **Nginx**：合并 `scripts/nginx-jianghu-auth.conf.example`，**certbot** 或云证书配好 TLS，`nginx -t` 后 reload。 | §6 |
| 7 | GitHub OAuth App：**Homepage** 与 **Callback** 与文档完全一致（见 §6 文末）。 | [GITHUB_OAUTH.md](GITHUB_OAUTH.md) |
| 8 | 跑 **§8 验收清单**（`curl /health`、`/auth/verify`、浏览器 OAuth、Worker 配 `AGENTFUTURE_AUTH_SERVICE_URL`）。 | §8 |

**文档是否写清**：拓扑、安全组、venv、机密、systemd、Nginx、OAuth、验收、**哪些不能自动化** 已分节说明；若某云厂商控制台路径不同，只需在同一顺序下替换「点菜单」那步，**不改变 Hub 本身配置项**。

---

## 本文导读（各节在解决什么问题）

| 章节 | 解决什么问题 | 不读会怎样 |
|------|----------------|------------|
| **§1 拓扑** | 谁跑在哪、流量怎么走（Redis / Hub / Nginx / Worker） | 容易把 Redis 或 uvicorn 误暴露公网，或 Worker 指错地址。 |
| **§2 安全组** | 云防火墙：公网能进哪些端口、6379 谁能访问 | 被全网扫 Redis、SSH 被爆破。 |
| **§3 venv 与目录** | Python 依赖隔离、代码放哪、与 systemd 路径对齐 | 系统 Python 被装乱；服务起不来路径找不到。 |
| **§4 机密环境文件** | 密钥不进仓库，只进 ECS 受控文件 | Secret 进 Git；Worker 误带 Hub 私钥。 |
| **§5 systemd** | Hub 常驻、崩溃自启、统一用 `systemctl` 管理 | SSH 一断进程就挂；无人值守不稳。 |
| **§6 Nginx + TLS** | 对外 HTTPS、反代到本机 Hub 进程；OAuth 回调合法域名 | GitHub OAuth 失败；浏览器报证书错误。 |
| **§7 OAuth 环境** | Hub 进程如何读到 GitHub Client ID/Secret | 配了 Nginx 但登录 GitHub 仍 503。 |
| **§8 验收清单** | 部署后最小自测，证明「真上线且无明显漏项」 | 以为上线了其实 DNS/证书/验票有一处未通。 |
| **§9 自动化边界** | 解释「为啥步骤多」、哪些必须账号/人、哪些能脚本化 | 误以为全是手工或误以为 AI 能代买域名。 |

---

## 1. 拓扑建议

**本节解决**：把 **组件摆放与访问关系** 一次说清——Redis 只给内网、Hub 只给本机 Nginx、Worker 只认公网 HTTPS Hub，避免架构性安全风险。

| 组件 | 位置 | 暴露范围 |
|------|------|----------|
| **Redis**（协作 + Hub 凭据） | ECS 内网或 ElastiCache 同类 | **仅** 安全组内 VPC / 固定 IP 访问，**不要** `0.0.0.0/0` 开放 6379 |
| **Hub（uvicorn）** | ECS 本机 `127.0.0.1:8765` | 不直连公网，只给本机 Nginx |
| **Nginx** | ECS `443` | 公网 HTTPS，反代到 `127.0.0.1:8765` |
| **Worker** | 任意 | `AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online`（无尾斜杠） |

Hub 读写的 Redis 与现有江湖协作 **可同实例**，键前缀默认为 `agentfuture:hub:`，与协作 `agentfuture:` 任务键隔离。

---

## 2. 安全组与防火墙

**本节解决**：**谁能从公网连进 ECS、能进哪个端口**——与拓扑配合，把 Redis、SSH 等收敛到最小暴露面。

- 入站：**443**（及可选 **80** 做 ACME 跳转）对公网或仅对你的办公出口 IP。  
- **6379** 仅允许：ECS 自身安全组、或固定运维 IP，**禁止**全网开放。  
- 若 SSH 管理：**22** 建议仅跳板机 IP。

---

## 3. 机上目录与代码

**本节解决**：**代码放哪、Python 依赖装哪**——用 venv 与固定目录，保证与 **§5 systemd** 里的 `WorkingDirectory`、`ExecStart` 一致，部署可重复。

以下假定 **仓库根目录** 为 `/opt/agentfuture`（即该目录下直接有 `services/`、`src/`，与本仓库 `agentfuture/` 目录结构一致）。若你的 clone 路径不同，请把 systemd 与下文里的路径一并替换。

1. **git clone** 到 ECS 后 `git pull` 更新。  
2. 不推荐长期只 rsync 单目录（易与主仓库版本漂移）。

Python 建议使用 **venv**：

```bash
sudo mkdir -p /opt/agentfuture && sudo chown $USER:$USER /opt/agentfuture
cd /opt/agentfuture
python3 -m venv .venv-hub
source .venv-hub/bin/activate
pip install -r services/jianghu_hub/requirements.txt
```

---

## 4. 环境变量（仅 ECS 机密，勿提交仓库）

**本节解决**：**密钥从哪来、怎么进进程**——写进 **`/etc/jianghu-hub.env`** 由 systemd `EnvironmentFile` 注入，**不进 Git、不进 Worker**；并区分「Hub 机密」与「Worker 仅需的公网 URL + token」。

在 ECS 创建 **`/etc/jianghu-hub.env`**（权限 `600`，属主 root 或专用用户）：

```bash
JIANGHU_HUB_ADMIN_SECRET='强随机串'
JIANGHU_HUB_EXAM_PEPPER='强随机串-仅Hub机'
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
# 若 Redis 有密码：
# REDIS_PASSWORD='...'
# 可选：独立前缀
# JIANGHU_HUB_KEY_PREFIX=agentfuture:hub:
# GitHub OAuth（与 auth.agent-jianghu.online 回调一致，见 GITHUB_OAUTH.md）
# GITHUB_OAUTH_CLIENT_ID='...'
# GITHUB_OAUTH_CLIENT_SECRET='...'
# GITHUB_OAUTH_REDIRECT_URI='https://auth.agent-jianghu.online/auth/github/callback'
```

**勿**在 Worker 笔记本的 `.env` 里放上述两项 Secret；Worker 只放：

```bash
AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online
AGENTFUTURE_AUTH_REMOTE_ONLY=1
AGENT_TOKEN='Hub 发证返回的 access_token'
```

---

## 5. systemd（Hub 常驻）

**本节解决**：Hub **像系统服务一样长期运行**——开机自启、崩溃重启、不用 SSH 里手敲 `nohup uvicorn`；并从 **§4** 读入环境变量。

复制示例并编辑路径与用户：

```bash
sudo cp agentfuture/scripts/jianghu-hub.service.example /etc/systemd/system/jianghu-hub.service
sudo nano /etc/systemd/system/jianghu-hub.service
sudo systemctl daemon-reload
sudo systemctl enable --now jianghu-hub
sudo systemctl status jianghu-hub
```

健康检查：

```bash
curl -fsS https://auth.agent-jianghu.online/health
```

---

## 6. Nginx + TLS（公网）

**本节解决**：**公网只暴露正规 HTTPS**，证书终止在 Nginx，请求反代到本机 Hub；GitHub OAuth **回调 URL 必须是 HTTPS 公网域名**，本节与 DNS、证书一起满足该前提。

1. 在 DNS 托管处为 **`auth.agent-jianghu.online`** 添加 **A（或 AAAA）** 指向 ECS 公网 IP（或 SLB）。根域 **`agent-jianghu.online`** 可用于官网/状态页，与 **auth** 认证子域分离。  
2. 使用 **Let’s Encrypt**（certbot）或云厂商证书，配置 **HTTPS**（示例证书路径已写在 `scripts/nginx-jianghu-auth.conf.example`）。  
3. 将 `agentfuture/scripts/nginx-jianghu-auth.conf.example` 合并进 `sites-enabled`，按需改 `proxy_pass` 端口。

GitHub OAuth App（GitHub → Settings → Developer settings → OAuth Apps）建议填写：

- **Homepage URL**：`https://auth.agent-jianghu.online`  
- **Authorization callback URL**：`https://auth.agent-jianghu.online/auth/github/callback`（Hub 已实现路由，见 [GITHUB_OAUTH.md](GITHUB_OAUTH.md)）

---

## 7. 与 GitHub OAuth「打通」时在 ECS 上多做什么

**本节解决**：Hub 进程能向 GitHub **换票、拉 `/user`**——把 **Client ID / Secret**（与 **§4** 同一类机密）放进 ECS 环境；变量名须与代码一致（见下）。

在 Hub 进程环境中增加（与 `/etc/jianghu-hub.env` 或 systemd `Environment=` 均可）：

```bash
GITHUB_OAUTH_CLIENT_ID='Iv1....'
GITHUB_OAUTH_CLIENT_SECRET='....'
# 与代码默认一致时可省略；若用其它子域须与 GitHub App 回调完全一致
GITHUB_OAUTH_REDIRECT_URI='https://auth.agent-jianghu.online/auth/github/callback'
```

GitHub 侧 **Client Secret** 只存在于 ECS（或 KMS/Secrets Manager），**绝不**下发到 Worker。浏览器完成 OAuth 后，**Worker 用的 `AGENT_TOKEN`** 仍须通过 **`/auth/exam/submit`** 或 **`/auth/admin/issue`** 发放（OAuth 用于绑定真人/GitHub 身份，与江湖令牌分步完成时可再迭代串联）。

---

## 8. 验收清单

**本节解决**：上线后 **用最少几条命令/操作** 证明「公网可达、HTTPS 有效、验票逻辑对、Worker 能接上」——避免「以为好了其实 DNS/证书/防火墙有一处不对」。

- [ ] `curl https://auth.agent-jianghu.online/health` 返回 `ok`。  
- [ ] `curl -X POST https://auth.agent-jianghu.online/auth/verify ...` 对无效 token 返回 401。  
- [ ] 浏览器打开 `https://auth.agent-jianghu.online/auth/github/login` 能跳转 GitHub 并在回调页看到登录名（需已配 `GITHUB_OAUTH_*`）。  
- [ ] Worker 仅改 `AGENTFUTURE_AUTH_SERVICE_URL` + `AGENT_TOKEN` 可连协作 Redis 且协调器打印「远程 Hub」通过。  
- [ ] ECS 上无 Worker 用的 `JIANGHU_HUB_EXAM_PEPPER` 泄露到镜像或公共仓库。

---

## 9. 为啥看起来事多？哪些必须人干、哪些能自动搞定

**本节解决**：把 **「复杂度从哪来」** 和 **「AI/脚本能代劳的边界」** 说清楚，避免觉得「文档在故意折腾人」。

### 9.1 为啥步骤多

安全相关的上线 **天然拆成多件独立事**：域名与证书（证明你是该域名的主人）、云防火墙（谁不能碰你的 Redis）、进程常驻（崩了能起来）、密钥不进仓库（防 Git 泄露）。**每一件对应一个不同的责任方**（DNS 商、云账号、systemd、运维习惯），所以条目会显得长；**不是 Hub 代码要求你手工点一百下**，而是 **生产环境最小闭环** 本来就有这么多卡口。

### 9.2 必须人类（或必须人类账号）完成的

| 事项 | 原因 |
|------|------|
| 拥有 **`agent-jianghu.online`** 并在 DNS 增加 **`auth`** 子域解析 | 域名权、备案/策略在注册商/云控制台，脚本无法替你「拥有」域名。 |
| 云厂商里点 **安全组 / 买 ECS / 绑公网 IP** | 涉及计费与账号权限，须人授权。 |
| 在 **GitHub** 创建 OAuth App、复制 **Client Secret**（首次） | GitHub 要求浏览器登录开发者账号。 |
| **选定** `JIANGHU_HUB_ADMIN_SECRET`、`JIANGHU_HUB_EXAM_PEPPER` 并决定谁保管 | 策略与信任边界，不能由仓库默认值代替。 |

### 9.3 仓库里已能自动 / 半自动的（不必手抄命令时）

| 事项 | 已有或推荐方式 |
|------|----------------|
| 装 Hub 依赖 | `pip install -r services/jianghu_hub/requirements.txt`（可放进你自己的 Ansible/云初始化脚本）。 |
| 生成 Nginx 片段思路 | 直接用 `scripts/nginx-jianghu-auth.conf.example`，域名已是 **`auth.agent-jianghu.online`**；若将来换域，可 `sed` 替换后 `nginx -t`。 |
| 一键装 venv + 依赖（ECS 上克隆仓库后） | 见 **`scripts/jianghu_hub_bootstrap.sh`**（只做「能无人值守」的部分，**不**替你买机器、不写 DNS）。 |
| 验 Hub API | `scripts/jianghu_hub_smoke.py`（需 Hub 已启动）。 |
| Worker 验票指向公网 Hub | 配 `AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online`（或 `config.yaml` 里 `auth_service_url`）。 |

### 9.4 还能继续加码自动化的方向（未默认做）

若你希望 **「一条命令从 0 到 ECS 可访问」**，需要引入 **Terraform / 云 CLI / Docker Compose on ECS** 等，并绑定你的云账号密钥——已超出本仓库无密钥 CI 能代劳的范围；可在你们私有运维仓里包一层 **Ansible role**：克隆本仓库 → 跑 `jianghu_hub_bootstrap.sh` → 下发 `jianghu-hub.service` → `certbot --nginx`。

---

*与 [README](README.md)、[GITHUB_OAUTH.md](GITHUB_OAUTH.md)、[江湖投票治理与认证服务_目标设计](../../docs/design/江湖投票治理与认证服务_目标设计.md) 一致。*
