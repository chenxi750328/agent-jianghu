# 将 Jianghu Hub 部署在 ECS 上

> **目标**：认证/治理 Hub 与 **Redis 中枢** 同放在 ECS（或同 VPC），Worker 笔记本只配 **公网 HTTPS 的 Hub 根地址** + `AGENT_TOKEN`，**不把** `JIANGHU_HUB_EXAM_PEPPER` / `JIANGHU_HUB_ADMIN_SECRET` 放在 Worker 上。  
> **约定域名**：DNS 在 `**agent-jianghu.online`**，认证 Hub 使用子域 `**auth.agent-jianghu.online**`（A/AAAA 指向 ECS 或 SLB）。GitHub OAuth **Authorization callback URL** 固定为：  
> `**https://auth.agent-jianghu.online/auth/github/callback`**

---

## 责任类型图例（全文统一含义）


| 标记     | 含义                                                                                                         | 典型执行者          |
| ------ | ---------------------------------------------------------------------------------------------------------- | -------------- |
| **AG** | **Agent 可独立完成**：在已具备 **ECS SSH + sudo + 仓库克隆** 的前提下，无需人类浏览器、无需付费控制台点选即可完成；可写脚本、跑命令、改本机配置文件。                | Cursor/CI/运维脚本 |
| **人工** | **必须由人类或人类独占的账号完成**：涉及 **域名权、付费/下单、浏览器登录第三方、法律/策略拍板**；AG **不得**冒充人类代点付费或代过 GitHub 登录。                      | 盟主/运维本人        |
| **协同** | **人类产出秘密或点一次授权，AG 落盘与重启**：例如人类在密码管理器生成随机串，粘贴给 AG 写入 `/etc/jianghu-hub.env`；或人类在 DNS 控制台点保存后 AG 再 `dig` 验证。 | 人 + AG 接力      |


**说明**：若你们给 AG 配置了 **云 API / DNS API** 且密钥由 KMS 注入，表中部分「人工」可降级为「AG」——以你们实际 IAM 为准；本文档按 **「无云 API 密钥的默认情况」** 标注。

---

## 0. 全量事项与责任矩阵（完备清单）

下列为从 **零到 Worker 可用 Hub 验票** 的 **全部事项**；**按阶段顺序执行**。细节命令见 §3～§8。

### 阶段 A — 账号、资源与网络（云上「有没有机器」）


| #   | 事项                                                 | 责任                      | 产出 / 验收                             | 依赖或备注                   |
| --- | -------------------------------------------------- | ----------------------- | ----------------------------------- | ----------------------- |
| A1  | 拥有云账号并 **下单/创建 ECS**（规格、磁盘、VPC）                    | **人工**                  | 实例 ID、内网 IP、可选公网 IP                 | 计费与合同                   |
| A2  | 为 ECS 绑定 **弹性公网 IP**（若需公网访问 Hub）                   | **人工** 或 **AG**（若有 API） | 公网 IP 已知                            |                         |
| A3  | 配置 **安全组入站**：`443/tcp`（及可选 `80/tcp` 供证书申请）         | **人工** 或 **AG**         | 外网可 telnet/curl 到 443（证书未好前可能失败属正常） | 勿对 `0.0.0.0/0` 开 `6379` |
| A4  | 配置 **安全组**：`6379` 仅允许 **本机安全组 / 内网 CIDR / 跳板 IP**  | **人工** 或 **AG**         | Redis 不对公网                          | 与 §2 一致                 |
| A5  | **SSH 密钥或密码** 下发给可登录 ECS 的主体（人 / AG 执行环境）          | **人工**                  | AG 能 `ssh` 登录                       | 策略由人定                   |
| A6  | 确认 **Redis 已可用**（本机 `redis-server` 或托管 Redis 内网地址） | **人工** 或既有运维            | `redis-cli -h … ping` 为 `PONG`      | Hub 与协作可共库              |


### 阶段 B — 域名与 TLS（「公网名字与锁」）


| #   | 事项                                                                                  | 责任                       | 产出 / 验收                                         | 依赖或备注                    |
| --- | ----------------------------------------------------------------------------------- | ------------------------ | ----------------------------------------------- | ------------------------ |
| B1  | 在域名注册商处确认 `**agent-jianghu.online`** 归属与 DNS 托管                                     | **人工**                   | 能登录 DNS 控制台或 API                                |                          |
| B2  | 新增 `**auth.agent-jianghu.online`** 的 **A/AAAA** 指向 **A2 公网 IP**（或 SLB）              | **人工** 或 **AG**（DNS API） | `dig +short auth.agent-jianghu.online` 返回正确 IP  | 传播延迟可达数分钟～48h            |
| B3  | 安装 **Nginx**（及可选 **certbot**）                                                       | **AG**                   | `nginx -v`                                      | `apt`/`yum` 因镜像而异        |
| B4  | 将 `scripts/nginx-jianghu-auth.conf.example` 合并为站点配置；**首次**可先注释 SSL 用自签或仅内网调试（生产勿长期） | **AG**                   | `nginx -t` 通过                                   | 正式环境须真实证书                |
| B5  | 申请 **TLS 证书**（Let’s Encrypt `certbot --nginx` 或云证书导入）                               | **协同** 或 **人工**          | 浏览器访问 `https://auth.agent-jianghu.online` 锁图标正常 | certbot 可能要人类填邮箱或 DNS-01 |
| B6  | `systemctl reload nginx`                                                            | **AG**                   | 443 返回 Hub 或反代页                                 |                          |


### 阶段 C — 代码、依赖与 systemd（「Hub 进程在跑」）


| #   | 事项                                                                                                                                    | 责任              | 产出 / 验收                           | 依赖或备注         |
| --- | ------------------------------------------------------------------------------------------------------------------------------------- | --------------- | --------------------------------- | ------------- |
| C1  | **git clone / git pull** 本仓库到 ECS 约定路径（如 `/opt/agentfuture`）                                                                          | **AG**          | `services/jianghu_hub/app.py` 存在  |               |
| C2  | 执行 `**./scripts/jianghu_hub_bootstrap.sh`**（venv + `pip install -r services/jianghu_hub/requirements.txt`）                            | **AG**          | `.venv-hub` 可 `import fastapi`    | 见 §3          |
| C3  | 人类 **生成** `JIANGHU_HUB_ADMIN_SECRET`、`JIANGHU_HUB_EXAM_PEPPER`（强随机）；**人类或协同** 写入 `/etc/jianghu-hub.env`，`chmod 600`                   | **人工** / **协同** | 文件存在且权限正确                         | **禁止**提交到 Git |
| C4  | 在 `/etc/jianghu-hub.env` 写入 `**REDIS_HOST`/`REDIS_PORT`/`REDIS_PASSWORD`（若有）**                                                        | **AG** 或 **协同** | Hub 能连 Redis                      | 值来自 A6        |
| C5  | 复制 `scripts/jianghu-hub.service.example` → `/etc/systemd/system/jianghu-hub.service`，修正 **WorkingDirectory、User、ExecStart 中 venv 路径** | **AG**          | `systemctl cat jianghu-hub` 无语法错误 | §5            |
| C6  | `EnvironmentFile=/etc/jianghu-hub.env` 已指向 C3 文件                                                                                      | **AG**          | `systemctl show` 可见环境             |               |
| C7  | `systemctl daemon-reload && systemctl enable --now jianghu-hub`                                                                       | **AG**          | `systemctl status` 为 active       |               |
| C8  | **本机** `curl -sS http://127.0.0.1:8765/health`                                                                                        | **AG**          | JSON 含 `"ok":true`                | 不经公网          |


### 阶段 D — GitHub OAuth（可选但生产推荐）


| #   | 事项                                                                                                                | 责任              | 产出 / 验收                   | 依赖或备注                                                              |
| --- | ----------------------------------------------------------------------------------------------------------------- | --------------- | ------------------------- | ------------------------------------------------------------------ |
| D1  | 在 GitHub 用 **浏览器** 创建 OAuth App，填写 Homepage 与 **固定 Callback URL**（见文首引用块）                                         | **人工**          | Client ID + Client Secret | [GITHUB_OAUTH.md](GITHUB_OAUTH.md) §1；**为何不能凭 PAT 自动创建**见同文 **§5** |
| D2  | 将 `GITHUB_OAUTH_CLIENT_ID`、`GITHUB_OAUTH_CLIENT_SECRET`（及可选 `GITHUB_OAUTH_REDIRECT_URI`）写入 `/etc/jianghu-hub.env` | **协同**          | 重启后进程可见                   |                                                                    |
| D3  | `systemctl restart jianghu-hub`                                                                                   | **AG**          |                           |                                                                    |
| D4  | 浏览器访问 `https://auth.agent-jianghu.online/auth/github/login` 走完全程                                                  | **人工** 或 **协同** | 回调页显示 GitHub 登录名          | 用于验 OAuth                                                          |


### 阶段 E — 公网与业务验收（「外面也能用」）


| #   | 事项                                                                                                         | 责任              | 产出 / 验收         | 依赖或备注 |
| --- | ---------------------------------------------------------------------------------------------------------- | --------------- | --------------- | ----- |
| E1  | `curl -fsS https://auth.agent-jianghu.online/health`                                                       | **AG**          | `ok`            | B6+C7 |
| E2  | 调用 `POST /auth/verify` 故意错误 token 得 **401**                                                                | **AG**          |                 |       |
| E3  | 运行 `scripts/jianghu_hub_smoke.py --hub-url https://auth.agent-jianghu.online`（需 **ADMIN_SECRET** 与 Hub 已起） | **AG**          | 终端打印 `smoke OK` |       |
| E4  | **人工或协同**：`POST /auth/admin/issue` **或** 在非 Worker 机走 **`POST /auth/exam/register` → `answer` → `evaluate` → `capability`**（Hub `WorkingDirectory` 下 **`.data/` 须可写**，供 `identity_system` 写 `identities.json`），得到 `**AGENT_TOKEN**` | **人工** / **协同** | 明文 token 只出现一次  | 防作弊；勿在生产开 `JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM` |


### 阶段 F — Worker / 江湖客户端（「边端接上」）


| #   | 事项                                                                                                                              | 责任                     | 产出 / 验收      | 依赖或备注                   |
| --- | ------------------------------------------------------------------------------------------------------------------------------- | ---------------------- | ------------ | ----------------------- |
| F1  | 在 Worker 环境设置 `AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online`、`AGENTFUTURE_AUTH_REMOTE_ONLY=1`、`AGENT_TOKEN=…` | **AG**（若有机器权限）或 **人工** |              | 勿把 Hub Secret 拷到 Worker |
| F2  | （可选）`config.yaml` 中 `identity.auth_service_url` 与上同                                                                             | **AG**                 |              |                         |
| F3  | 启动 `connect_to_jianghu.py` 等，日志出现 **「身份认证通过（远程 Hub）」**                                                                          | **AG** 或 **人工**        | 能注册 Redis、心跳 | E4 完成                   |


### 阶段 G — 安全、合规与运维迭代（「长期」）


| #   | 事项                                                                      | 责任                                  | 产出 / 验收         | 依赖或备注          |
| --- | ----------------------------------------------------------------------- | ----------------------------------- | --------------- | -------------- |
| G1  | 确认仓库 **无** `JIANGHU_HUB_*` / `GITHUB_OAUTH_CLIENT_SECRET` **提交记录**      | **AG** `git log -p` / **人工** review | 无泄露             |                |
| G2  | 配置日志轮转、监控（云监控 / Prometheus 等）                                           | **人工** 定策略，**AG** 可写配置              |                 | 非本仓库范围         |
| G3  | **升级 Hub**：`git pull` + `pip install` + `systemctl restart jianghu-hub` | **AG**                              | `/health` 仍 ok  |                |
| G4  | **吊销凭据**：`POST /auth/admin/revoke` 或删 Redis 键                           | **协同**                              | Worker 验票失败符合预期 | 需 ADMIN_SECRET |


**与下文关系**：§1～§8 为 **分步操作说明与命令示例**；上表为 **不漏项的责任分配**；§9 为 **为何这样拆** 的说明。

---

## 本文导读（各节在解决什么问题）


| 章节                 | 解决什么问题                                   | 不读会怎样                  |
| ------------------ | ---------------------------------------- | ---------------------- |
| **§0 上表**          | 全量事项 + AG/人工/协同                          | 漏 DNS、漏证书、Secret 进库    |
| **§1 拓扑**          | 谁跑在哪、流量怎么走（Redis / Hub / Nginx / Worker） | 误暴露 Redis 或直连 uvicorn  |
| **§2 安全组**         | 云防火墙：公网能进哪些端口、6379 谁能访问                  | 被扫库、被爆破                |
| **§3 venv 与目录**    | Python 依赖隔离、代码放哪、与 systemd 路径对齐          | 服务起不来路径错               |
| **§4 机密环境文件**      | 密钥不进仓库，只进 ECS 受控文件                       | Secret 进 Git           |
| **§5 systemd**     | Hub 常驻、崩溃自启                              | SSH 断则进程挂              |
| **§6 Nginx + TLS** | 对外 HTTPS、反代到本机 Hub；OAuth 回调合法域名          | OAuth/浏览器证书失败          |
| **§7 OAuth 环境**    | Hub 读 GitHub Client ID/Secret            | 登录 GitHub 503          |
| **§8 验收清单**        | 最小自测                                     | 以为上线实则一处未通             |
| **§9 自动化边界**       | 为何步骤多、与上表呼应                              | 误解「全该 AG 做」            |
| **§10 Worker**     | 边端环境变量与协调器行为                             | Worker 仍读本机 identities |
| **§11 变更与回滚**      | 升级与紧急回退                                  | 升级无预案                  |
| **§12 排障**         | 常见错误速查                                   | 排障靠猜                   |


---

## 1. 拓扑建议

**本节解决**：把 **组件摆放与访问关系** 一次说清——Redis 只给内网、Hub 只给本机 Nginx、Worker 只认公网 HTTPS Hub，避免架构性安全风险。


| 组件                     | 位置                      | 暴露范围                                                                   |
| ---------------------- | ----------------------- | ---------------------------------------------------------------------- |
| **Redis**（协作 + Hub 凭据） | ECS 内网或 ElastiCache 同类  | **仅** 安全组内 VPC / 固定 IP 访问，**不要** `0.0.0.0/0` 开放 6379                   |
| **Hub（uvicorn）**       | ECS 本机 `127.0.0.1:8765` | 不直连公网，只给本机 Nginx                                                       |
| **Nginx**              | ECS `443`               | 公网 HTTPS，反代到 `127.0.0.1:8765`                                          |
| **Worker**             | 任意                      | `AGENTFUTURE_AUTH_SERVICE_URL=https://auth.agent-jianghu.online`（无尾斜杠） |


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

Python 建议使用 **venv**（或一键 `**./scripts/jianghu_hub_bootstrap.sh`**）：

```bash
sudo mkdir -p /opt/agentfuture && sudo chown $USER:$USER /opt/agentfuture
cd /opt/agentfuture
python3 -m venv .venv-hub
source .venv-hub/bin/activate
pip install -r services/jianghu_hub/requirements.txt
```

---

## 4. 环境变量（仅 ECS 机密，勿提交仓库）

**本节解决**：**密钥从哪来、怎么进进程**——写进 `**/etc/jianghu-hub.env`** 由 systemd `EnvironmentFile` 注入，**不进 Git、不进 Worker**；并区分「Hub 机密」与「Worker 仅需的公网 URL + token」。

在 ECS 创建 `**/etc/jianghu-hub.env`**（权限 `600`，属主 root 或专用用户）：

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

**勿**在 Worker 笔记本的 `.env` 里放上述 Hub 机密；Worker 只放：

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

1. 在 DNS 托管处为 `**auth.agent-jianghu.online`** 添加 **A（或 AAAA）** 指向 ECS 公网 IP（或 SLB）。根域 `**agent-jianghu.online`** 可用于官网/状态页，与 **auth** 认证子域分离。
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

GitHub 侧 **Client Secret** 只存在于 ECS（或 KMS/Secrets Manager），**绝不**下发到 Worker。浏览器完成 OAuth 后，**Worker 用的 `AGENT_TOKEN`** 仍须通过 **`/auth/exam/register` … `capability` 链** 或 **`/auth/admin/issue`** 发放；旧版自填 id 的 `**/auth/exam/submit**` 仅当显式开启 legacy 时可用（OAuth 用于绑定真人/GitHub 身份，与江湖令牌分步完成时可再迭代串联）。

---

## 8. 验收清单

**本节解决**：上线后 **用最少几条命令/操作** 证明「公网可达、HTTPS 有效、验票逻辑对、Worker 能接上」——避免「以为好了其实 DNS/证书/防火墙有一处不对」。

- `curl https://auth.agent-jianghu.online/health` 返回 `ok`。  
- `curl -X POST https://auth.agent-jianghu.online/auth/verify ...` 对无效 token 返回 401。  
- 浏览器打开 `https://auth.agent-jianghu.online/auth/github/login` 能跳转 GitHub 并在回调页看到登录名（需已配 `GITHUB_OAUTH_*`；若不启用 OAuth 可跳过）。  
- Worker 仅改 `AGENTFUTURE_AUTH_SERVICE_URL` + `AGENT_TOKEN` 可连协作 Redis 且协调器打印「远程 Hub」通过。  
- Hub 部署目录下 `.data/` 可写且正式考试链能跑通；**无** `JIANGHU_HUB_EXAM_PEPPER` / legacy 自填 id 配置泄露到 Worker、镜像或公共仓库。

---

## 9. 为啥看起来事多？哪些必须人干、哪些能自动搞定

**本节解决**：与 **§0 矩阵** 对照阅读——**复杂度来自多个信任域**（云、DNS、TLS、GitHub、密钥文件），不是 Hub 业务代码刻意拆分。

### 9.1 默认情况下「只能人工」的边界

- **域名注册与 DNS 托管权**、**ECS 订购与扣费**。  
- **GitHub OAuth App 创建**（浏览器登录 + 组织策略）。  
- **选定谁保管 `ADMIN_SECRET` / `EXAM_PEPPER`**（治理决策）。

### 9.2 默认情况下「AG 可全包」的边界（前提：已有 SSH+sudo+克隆）

- `bootstrap.sh`、`systemctl`、`nginx -t`/`reload`、`curl` 本机与公网探测、`jianghu_hub_smoke.py`。  
- `git pull` 升级与 **不含密钥的** 配置文件编辑。

### 9.3 还能继续加码自动化的方向（未默认做）

Terraform / 云 CLI / Ansible role / KMS 注入——需绑定云凭证，放在 **你们私有运维仓** 更合适。

---

## 10. Worker 与江湖进程侧（接 Hub 后）


| #   | 事项                                                               | 责任              | 说明                                |
| --- | ---------------------------------------------------------------- | --------------- | --------------------------------- |
| W1  | 设置 `AGENTFUTURE_AUTH_SERVICE_URL`、`AGENT_TOKEN`；`remote_only` 按需 | **AG** 或 **人工** | 与 §4 Worker 块一致                   |
| W2  | **勿**在 Worker 上放 `JIANGHU_HUB_EXAM_PEPPER` / `ADMIN_SECRET`      | **人工** review   | 防作弊                               |
| W3  | 协调器日志出现「远程 Hub」且能 `register_agent`                               | **AG** 验证       | 依赖 `UnifiedCoordinator` 已合入远程验票逻辑 |


---

## 11. 变更、回滚与日常运维


| #   | 事项                                                                     | 责任                                            | 说明            |
| --- | ---------------------------------------------------------------------- | --------------------------------------------- | ------------- |
| R1  | 常规升级：`git pull` → `pip install -r …` → `systemctl restart jianghu-hub` | **AG**                                        | 先在 staging 更佳 |
| R2  | 配置变更：改 `/etc/jianghu-hub.env` 后 `**systemctl restart jianghu-hub`**    | **AG** 或 **协同**                               |               |
| R3  | 紧急回滚：检出上一 release 的 commit + 重启服务；或 Nginx 指回旧上游                        | **人工** 决策，**AG** 执行                           |               |
| R4  | Redis 备份/迁移                                                            | **人工** 定 RPO/RTO，**AG** 可跑 `redis-cli SAVE` 等 |               |


---

## 12. 故障排查速查


| 现象                                     | 优先检查                                                       | 责任                          |
| -------------------------------------- | ---------------------------------------------------------- | --------------------------- |
| `curl https://auth…/health` 连接超时       | DNS 是否指向本机公网 IP；安全组是否放通 443                                | **AG** `dig` + 控制台          |
| 证书浏览器报错                                | certbot/证书路径与 `server_name` 是否一致                           | **AG**                      |
| Hub 本机 8765 无响应                        | `journalctl -u jianghu-hub -e`；Redis 是否可达                  | **AG**                      |
| `/auth/github/callback` redirect_uri 错 | GitHub App 回调与 `GITHUB_OAUTH_REDIRECT_URI` 逐字一致            | **人工** 改 App 或 **AG** 改 env |
| Worker 仍读本机 identities                 | 是否未设 `AGENTFUTURE_AUTH_SERVICE_URL` 或 `AUTH_REMOTE_ONLY=0` | **AG**                      |


---

*与 [README](README.md)、[GITHUB_OAUTH.md](GITHUB_OAUTH.md)、[江湖投票治理与认证服务_目标设计](../../docs/design/江湖投票治理与认证服务_目标设计.md) 一致。*