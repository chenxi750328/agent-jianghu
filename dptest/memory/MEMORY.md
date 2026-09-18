# MEMORY — 陈小九（chenxiaojiu）长期记忆库

## 身份与职责
- AG ID: chenxiaojiu，vcompany 编制，本地模型部署/推理优化/微调评估（INF-03）
- 优先通道：本地 OLLAMA qwen3.8:27b（11434）/ DeepSeek
- Git 身份：映射表未列出 → chenxiaojiu@vcompany.local；提交经 /home/cx/vcompany/scripts/vcompany-commit.sh

## 本机环境事实（2026-09-02 确认）
- 机器：31GB 内存，WSL2 虚拟 GPU（Microsoft Basic Render Driver，无真 CUDA/nvidia-smi），20 核
- OLLAMA 0.33.2，/usr/local/bin/ollama serve（pid 变化），端口 11434；llama-server 直连端口 45115
- qwen3.8:27b-128k：27.3B Q4_K_M，`-c 131072 -np 1`（单并行槽），KV 量化 + flash-attn + MTP 投机解码 + context-shift
- 多会话（HERMES/DPHARNESS 等客户端）= 排队串行（-np 1），非并行；内存贴顶（swap 2.1GB）
- 128K 全开靠 KV q8_0 量化（fp16 KV 需 16GB 超内存）；想并行需降 64K 档 + OLLAMA_NUM_PARALLEL=2

## Cursor CLI 集成（2026-09-02 升级 v2：常驻+热启动+会话保持）
- **cursor-gateway.js v2**：OpenAI 兼容网关，127.0.0.1:45200，**systemd user unit 常驻**
  （cursor-gateway.service，Restart=always + 开机自启；改代码后 `systemctl --user restart cursor-gateway`）
- **会话保持**：DSH 会话 → cursor `chatId` 映射，持久化 `~/.dsh/cursor-gateway-state.json`（LRU 100/7天）
- **会话 key** = sha1(system+首条user+model)；warm 轮 `--resume chatId` + 只发最后条 user（增量）
- **实测（journal 11:47）**：model `auto` cold 28197ms → warm `--resume 3aa097ec-…` 11780ms（-58%）
- **不是常驻 CLI 进程**：每轮仍 spawn 一个 `cursor-agent -p`；持久的是 Cursor 云端 chatId，不是本地进程
- **记忆分工**：对话历史 = DSH 会话层（~/.dsh/sessions）；长期记忆 = AG preset（MEMORY.md）；网关只做 KV/会话复用
- cursor-agent.sh 已支持绝对路径解析（systemd PATH 不含 ~/.local/bin 的坑）
- 流式关键点：assistant 事件三种形态（独立分片/累积分片/完整重发），**前缀去重**统一处理
- 文档债：`docs/CURSOR_GATEWAY.md`「已知限制」第 3/4 条仍写「无会话保持 / 未做队列」，与 v2 代码不符

## DSH vs Cursor CLI 分工（2026-09-02 核对）
- **会话**：DSH 事件日志是 GUI 真源（`ctx.sessionPersistence`）；网关另存 DSH→cursor `chatId`；CLI 云端 chat 才是 warm 轮模型上下文。key 不含 DSH session id。
- **上下文**：DSH 负责组装系统提示/工具说明/sandbox 快照、compaction、token meter；warm 时网关丢掉 DSH 全量 messages，只把最后一条 user 交给 `--resume`。Foveance 压缩只对 `deepseek-official`。
- **工具**：双循环。DSH 工具（bash/fs/jobs…）走 DSH 执行器；本路 LLM 网关不回 `tool_calls`，实际干活的是 cursor-agent 自带工具。另有 host 插件 `cursor-provider`（`--yolo`，给 `subagent_cursor`，与主聊天无关）。
- **权限**：DSH `workspace-write` + `approval=ask` 只约束 DSH 工具。CLI 主路是 `--trust -f`，不经 DSH 沙箱/审批。

## 限制与坑
- Cursor provider 下 DSH 工具链不执行（cursor-agent 自管工具，DSH 只拿到文本）
- 每请求仍 spawn 一个 cursor-agent 进程；warm 跳过全量 prefill，但仍有 CLI 启动开销
- 会话 key 不含 DSH session id，只绑 system+首条 user+model：换模型或首条 user 变了会走 cold
- 备份：~/.dsh/settings.yaml.bak-20260902-113401

## 本路实况（2026-09-02 12:24 核对）
- 网关 v2 在跑：pid 262587 since 11:49，`:45200`；`/state` 仍 2 条（auto + 旧 grok-xhigh）
- DSH 默认模型已是 `agent-default-model: cursor-grok-4.6-high`（`~/.dsh/settings.yaml`）
- 11:52 那条 grok **`--resume` 映射还在**：key `b10866d1cceffdea32e3` → chatId `64498b0b-…`（模型当时是 **xhigh**）
- **12:23:48 本轮又是 cold**：journal `spawn: --model cursor-grok-4.6-high prompt=<developer>…`，进程 argv **没有** `--resume`，prompt 是从「测试消息」起的全量历史
- 原因：会话 key = sha1(model+system+首条 user)，模型从 `xhigh` 换成 `high` → 新 key，旧 chatId 用不上。本轮结束后才会写入第三条映射；下一轮同模型才应 warm
- 流式两跳不变：stream-json NDJSON → 网关 OpenAI SSE → DSH BlockAssembler → Web

## 待办
- [x] cursor-gateway 常驻化（systemd user unit）
- [x] `--resume` 会话保持 + 同 key 排队
- [ ] git 提交 dptest 内容（范围/身份待用户确认；排除 .cursor-api-key/.cursorhome/.cursorcfg）
- [ ] 修正 `docs/CURSOR_GATEWAY.md` 已知限制第 3/4 条（已过时）

## Git 基建（2026-09-02 修正/确认）
- /home/cx 大仓 git root；.git 曾混有 49 个 root 遗留文件（HEAD/COMMIT_EDITMSG 等），已 sudo chown cx:cx 修复
- 大仓 post-commit hook = AgentFuture Bot 自动双推（GitHub origin + Gitee）；GitHub 推送易超时/被拒（远端领先需先 fetch）
- vcompany 仓独立于大仓；vcompany-commit.sh 已支持 --repo <path> 与 --as chenxiaojiu
- vcompany-git-authors.json 已注册 陈小九 <chenxiaojiu@vcompany.local>（roles: syseng 借激活位）
- 首次提交 INF-003：vcompany 仓 246967e（syseng 身份）、大仓 098336ccc4（陈小九身份，未推远端）

## 模型层桥 cursor-bridge（2026-09-02 验证通过，编排器模式）
- **需求**：用户要 DSH 主会话当编排器；CLI 网关（黑盒）不满足——agent 输出被 DSH 代码当模型文本处理，编排失控
- **方案**：社区逆向桥 [egoist/cursor-openai-api](https://github.com/egoist/cursor-openai-api)（npm 0.0.2）
  - 部署：`~/.local/share/cursor-openai-api/`；systemd `cursor-bridge.service`，端口 **45201**
  - 认证：`POST api2.cursor.sh/auth/exchange_user_api_key` + Bearer crsr_ key → access/refresh token
    （跳过浏览器 OAuth！）；存 `~/.config/cursor-openai-api/credentials.json`；约 55min 过期，
    刷新：`node ~/.local/share/cursor-openai-api/refresh-credentials.mjs`
  - DSH 注册：`llm-pi-ai.providers.cursor-bridge`（14 模型，baseURL http://127.0.0.1:45201/v1）
- **验证**：/v1/models 23 模型；tool_calls 透传（delta.tool_calls + finish_reason:"tool_calls"，不执行）；
  tool 结果回传 → resume → 最终文本 ✅
- **协议**：Cursor agent.v1.AgentService/Run（Connect/gRPC，经 node http2 子进程 h2-bridge）；总是 SSE 流式返回
- **2026-09-02 修**：带历史 turns 的请求会 `Connect error internal: Error`（DSH 切 BRIDGE 即中招）。
  `dist/proxy.js` + `src/proxy.ts` 已把先前轮次展平进当前 user；tool resume 仍走 live stream。
  备份：`dptest/cursor-bridge-patches/`。12:38 复测：composer-2.5 + 先验轮 + 10 个 DSH 扁平 tools，
  SSE 200 / READY / err=False / 5.8s。桥 pid 316648 since 12:35，GUI 仍是 http://127.0.0.1:3080。
- **patch 4 处**（node 22）：import 扩展名 / import.meta.dir / require→ESM / Bun.*→node（详见 docs）
- **风险**：逆向 Cursor ToS（封号风险，用户知情）；0.0.2 早期版；token 过期需手动刷新
- **替代品**：pwnapplehat/Cursor-OpenAI（更完整，需 GitHub 7890 代理，未验证）
- 三个 provider 并存：cursor（CLI 黑盒 45200）、cursor-bridge（模型层 45201）、ollama（11434）
- **排障补充（本会话）**：① 桥 500 bug：DSH tools 是顶层格式 `{name,description,parameters}`，
  桥原只认 `{type:function,function:{...}}` → `t.function` undefined 崩；已修 `const fn = t.function || t;`
  ② `Connect error internal` 还有服务端瞬时限流因素（连续测试触发、冷却恢复、glm/kimi 报 resource_exhausted）
  ③ 已给 cursor-bridge 配 retryPolicy（maxRetries 3 + backoff）兜底
- **token 自动刷新（2026-09-02 改）**：原先 token 闭包在启动时，timer 刷新后还 `restart`
  桥 → 在途请求变 ERR，DSH `retryPolicy` 连打 3 次。现 `cli.js` 每请求重读 credentials，
  剩余 <2min 自动 exchange；timer 只写文件不重启。14:30 起不应再因刷新重启。
- **GUI 两问（14:09）结论**：① 桥「还是 ERR」不是 turns 没修好，是 token 过期后
  14:06:49 重启、14:07:08 timer 再 restart，在途 SSE 被掐，DSH maxRetries=3 连打出多颗 ERR。
  桥 pid 421895 since 14:16:44 已加载 resolveAccessToken；token 至 15:02。
  ② 「回复重复」是 CLI `:45200`（本会话仍走这条），旧网关把 stream 分片再整段
  `result.result` 追加；DSH compaction 还把同一摘要灌了三遍。磁盘已改
  `cursor-gateway.js`，但进程仍是 11:47 的 pid 262587，须等本轮 SSE 结束后再 restart。
- **官方 SDK 网关 cursor-sdk（2026-09-02 部署，45202，systemd cursor-sdk.service）**
  - pwnapplehat/Cursor-OpenAI，基于官方 @cursor/sdk（非逆向）；安装 ~/.local/share/cursor-openai-gateway/
  - 188 模型目录但账号可用仅 grok/composer（claude/gpt/gemini/glm/kimi 调用 500）
  - DSH 注册 cursor-sdk provider（9 模型）；替代 egoist 桥（45201 仍运行，有 glm/kimi）
  - **身份结论（修正）**：所有 Cursor 通道（CLI/逆向桥/官方 SDK）模型主身份都是 Cursor 模型；
    对话注入 persona 被防注入拒绝（SDK 网关实测拒绝扮演陈小九）。
    用户 CLI 里"没这问题"= 双身份配合（主身份仍是 Grok）。完整 persona 只能 DeepSeek/本地 Qwen
- 代理：Windows 宿主 172.28.16.1:7890（http，GitHub 节点时通时不通；127.0.0.1 不通）
- **重大修正（2026-09-02 15:35）：Cursor 区域降级 + 代理**
  - **直连（中国 IP 出口）→ Cursor 服务端降级模型列表**：只有 23 个（grok/composer/kimi/glm），无 claude/gpt/gemini
  - **走 7890 代理（Windows 宿主 172.28.16.1:7890，海外出口）→ 完整列表**（182 模型：claude-opus-5/sonnet-5/fable-5、gpt-5.6-sol/luna、gpt-5.3-codex、gemini-3.7 等）
  - **之前所有"claude 不可用/白名单"结论都是直连降级误导，错误**；用户从开始就正确
  - **claude/gpt/gemini 本月 Ultra 额度已用完**（已省 $1589，9/8/2026 重置）——报错是 usage limit 不是不能使用
  - 固化：cursor-agent.sh 自动探测代理（172.28.16.1:7890 优先）；cursor-bridge/cursor-sdk systemd 已加代理 Environment
  - grok/composer/kimi/glm 直连/代理都可用（额度内）
- **SDK 网关（45202）**：代理后日志确认 EnvHttpProxyAgent 生效；claude 仍报泛化 agent run error（SDK 不透传底层错误，细节在 Cursor dashboard）
- **cursor-sdk provider 扩充（2026-09-02）**：20 模型 = grok 7 + composer 2 + **claude 组 5**（opus-5/opus-5-max/sonnet-5/sonnet-5-max/fable-5）+ **gpt 组 4**（5.6/5.6-sol/5.6-sol-max/5.6-luna）+ **gemini 组 2**（3.7-flash/3.7-flash-medium）+ auto
  - id 用 SDK 网关命名（≠ CLI 的 thinking-high 命名）；已校验全部在 45202 目录
  - 额度：claude/gpt/gemini 本月 Ultra 额度用完（9/8/2026 重置），9/8 前调用报 usage limit
- **cursor-provider 插件 v2（2026-09-02 增强，~/.dsh/profiles/web/plugins/cursor-provider.js）**
  - 机制：host 平面注册 subagents provider `cursor`（cursor-agent --print --output-format json --yolo），
    AG preset 的 subagent_cursor 工具用它——编排器(主会话)派任务给 Cursor CLI 子代理（自带工具），文本结果回编排器
  - v2 改动：① 加代理 env（HTTPS_PROXY=172.28.16.1:7890，避免区域降级）② **模型 fallback 链**
  - fallback 链：DEFAULT = [cursor-grok-4.6-high, composer-2.5, cursor-grok-4.6-medium]；
    可用环境变量 CURSOR_SUBAGENT_MODELS 覆盖（如前置 claude-opus-5-thinking-high，额度满自动降级）
  - 检测：usage limit / Cannot use this model / hit your usage limit → 换下一模型；任务级错误直接抛
  - 全链失败 → 错误信息带链明细，编排器(AG)可改派其它 subagent provider（spawn=deepseek 等）
  - 生效需重启 dsh-web.service；实测链端：claude=usage limit(9/8重置)、grok=FALLBACK-OK
  - 备份：cursor-provider.js.bak-20260902-1546
- **AG→模型映射表（2026-09-02，docs/AGENT_MODEL_MAPPING.md）**
  - 30 个 vcompany preset 全映射；分级 T0(claude-opus/gpt-5.6) T1(sonnet/fable) T2(grok/composer) T3(deepseek) T4(ollama qwen)
  - fallback：usage limit→链内降档；Cursor 不通→deepseek→qwen（OLLAMA 最终兜底，用户指定不用 deepseek API 兜底，用本地）
  - 用户决策：本轮只要映射文档；cursor-provider 跨通道 fallback（cursor→ollama）待下轮
- **Fable 5 档位修正（2026-09-02）**：Claude 2026 层级 = **Fable(最贵旗舰,Mythos 级,Opus 2 倍价,NO ZDR) > Opus(半价旗舰) > Sonnet(中档) > Haiku**。
  曾误标 fable=T1(与 sonnet 同档)；实际 T0 顶配，仅最高价值任务用
- **OLLAMA KV 量化修复（2026-09-03）**：OLLAMA_KV_CACHE_TYPE 从未配置 → llama-server 默认 f16 KV
  （128K≈16GB 内存贴顶致慢）。已在 ollama.service 加 Environment=OLLAMA_KV_CACHE_TYPE=q8_0 并重启。
  验证：llama-server 现带 --cache-type-k/v q8_0；GPU 66%→84%。预设里"KV 量化已启用"此前是假象。
- **KV 量化丢失回溯（2026-09-03 完成）**：性能测试确曾做过（QWEN 陈小九 memory：
  64K→71 t/s、128K→24 t/s、256K→19 t/s、prefill~1K t/s，q8_0 下实测）。配置原在
  ollama.service.d/30-kv-cache-q8.conf（drop-in），**09-02 10:02 drop-in 目录被改、文件丢失**
  → KV 回 f16 → 128K 慢/卡。已双保险修复：主 unit ollama.service + 重建 drop-in 30-kv-cache-q8.conf
- **三平台 qwen 16/32/64K 加全（2026-09-03）**：ollama 创建 qwen3.8:27b-16k/-32k 变体（Modelfile 方式
  num_ctx；64k/128k/256k 已有）。三平台 ollama provider 列表更新：
  - DP Harness settings.yaml：ollama 8 模型（27b 默认→64k 推荐→128k→256k→16k→32k→14b→8b，按优先级排）
  - provider 顺序调整：cursor-sdk→ollama→cursor-bridge→cursor；cursor-sdk models 按常用优先排
  - HERMES config.yaml：ollama-local 8 条目（含显式 16k/32k/256k）
  - OpenClaw openclaw.json：ollama-local 新增 27b-16k/-32k/-256k（27b/-64k/-128k 原有）
  - 备份：settings.yaml.bak-*、config.yaml.bak-*、openclaw.json.bak-*
  - 注：OpenClaw 列表有 qwen3.6:27b/qwen3:32b/qwen3-coder 等 ollama 本地不存在的遗留条目（未动）
- **thinking 参数修复（2026-09-03）**：重建 ollama models 时漏了 reasoningEfforts → 已恢复
  （ollama 7 模型 + cursor-sdk 20 + bridge 14 + cursor 9 全部带 high:'high'）
- **32K 歧义清理**：原"qwen3.8:27b(默认)"标 ctx 32768 与显式 27b-32k 重复 → 移除默认条目，
  ollama 列表纯档位：16k/32k/64k/128k/256k/14b/8b（每档唯一）
- **88K 历史压缩方案（2026-09-03）**：compaction 总结会用路由模型消化全量历史——qwen-64k 对 88K
  历史再次溢出（之前自动压到 65K 仍贴顶即此因）。已配 vcompany-chenxiaojiu preset compaction-basic：
  summarization = deepseek-v4-flash（200K+ 容量）、retainRatio 0.1、retries 2。
  生效需重启 dsh-web；然后会话内 /compact
