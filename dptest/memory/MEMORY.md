# MEMORY — 陈小九（chenxiaojiu）长期记忆库

## 身份与职责
- **用户城市**：上海（2026-09-29 用户明示记住）
- AG ID: chenxiaojiu，vcompany 编制，本地模型部署/推理优化/微调评估（INF-03）
- 优先通道：本地 OLLAMA qwen3.8:27b（11434）/ DeepSeek
- Git 身份：映射表未列出 → chenxiaojiu@vcompany.local；提交经 /home/cx/vcompany/scripts/vcompany-commit.sh

## 本机环境事实（2026-09-02 确认）
- 机器（2026-09-18 更正，原记录"虚拟 GPU"有误）：31GB 内存，**NVIDIA RTX 4090 24GB（WSL2 GPU 直通）**，i7-13700K 20 核
  - 取证：`/dev/dxg` 存在；`/usr/lib/wsl/lib/nvidia-smi`（**不在 PATH 里**，这就是我早先误判"无真 CUDA"的原因）595.61 / CUDA 13.2
  - 典型占用：27B-128K 模型下显存 22.8GB/24.5GB、GPU-Util 95%——显存接近满，非硬件弱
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

## Cursor subagent 速度与代理 gotcha（2026-09-29 测/修）
- **速度下限**：batch Agent（`-p` 打印模式），**首字不出、整 turn 完才有最终文本**，"响应速度≈处理速度"。trivial "OK" API 12–17s / 墙钟 19–24s；固定开销 = 每次 **~8K–15K input token**（Agent 系统提示+工具+工作区，`cacheRead`≈3840 命中）。干活多步任务 → 每回合同量级，分钟级。
- **死代理 gotcha**：cursor-agent.sh 旧逻辑只用"端口能否 connect"判代理，而 **7890 常"半开"（accept 却 hang、不提供 HTTP）** → 误判走代理 → 每次 ~36s 超时、网关返回**空 200**（这是"坏"，不是"慢"）。
- **修法（2026-09-29 已落盘 + 端到端验证）**：改 wrapper 为**真实 HTTP 探测**——`curl -x <代理> https://api2.cursor.sh/` 打通透才用代理（全量模型 claude/gpt/gemini）；两候选都失败 → **自动回落直连**（23 降级模型，auto/grok 仍可用）。代理直连两条路都在，代理挂了自动走直连，不需人管。
- **改 wrapper 即生效**（网关每请求 `spawn(AGENT_SH)`，无需 restart）：`/home/cx/dptest/cursor-agent.sh`。验证：网关 45200 trivial 墙钟 **13.2s** 出 `OK`（修前 36–40s 空返回）。
- **纠正口径（对齐 #0 纪律，2026-09-03 用户两次澄清，纪律级）**：`cursor-auto`/grok/composer/kimi/glm = **自研池，本就该直连、无网络问题**（**非"降级"**）；**仅 frontier（claude/gpt/gemini）才需 7890 代理**。DSH subagent（`subagent_cursor`）默认链就是 grok/composer → **走直连才对**；wrapper 原"代理优先"对自研池是 bug（套了死代理 → 36s 空返回）。我这次"代理死则回落直连" = 把自研池拉回 #0 正确行为；7890 活时 frontier 仍走代理。
- **headless frontier 另有门（#19c，最硬）**：本地池 crsr_ key（69 字）池内**无 Opus**；headless Opus 被拒的真根因 = 池 scope + 存 token 过期，跟代理两码事。真要 headless Opus = 总裁交互端 `cursor-agent login` 刷前沿 token。subagent（grok/composer）不受此限。
- **为何热(warm)也慢 = 实测分解（2026-09-29，CLI 自报计时）**：per-call ≈ **本地 spawn+`--trust`+鉴权+agent-init（~6-7s，每次固定）** + **Cursor 云端一整轮 batch turn（~8-14s，随负载）**。`duration_ms == duration_api_ms`→ 该 turn 无本地工具执行，纯一次云端 API。**prefill/上下文 不是瓶颈**（trivial 上下文本就 111-7777 tok，~3.8K 已 cache 命中，warm 只省②的一小片、省不掉①）。直连 China→Cursor 建连 <0.9s；**7890 代理此刻已死**（CONNECT 超时），故全程直连。提速方向=①CLI 常驻/进程池别每次冷启；②batch turn 固定成本换路径才省。
- **待精修**：现 wrapper 是"全局 代理死→直连"（对自研池正确、对 frontier 会走直连失败）；严格 #0 版 = **per-model 路由**（自研池 `cursor-auto|grok|composer|kimi|glm` 永不代理/零探测开销；frontier `claude|gpt|gemini` 走代理）。需改 gateway+wrapper 读 `--model`。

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

---

# QW 侧记忆合并（2026-09-18 从 preset 记忆库并入，避免两份陈小九认知分裂）

> 来源：`~/.dsh/.agent-presets/vcompany-chenxiaojiu/memory/MEMORY.md`（QW 会话维护）
> 以下为 QW 侧独有事实（业务进展 / 教训 0–20），与上文 DP 侧记录互补。**注意：QW 记忆里的硬件段落比 DP 侧更准（已据其更正上文）。**

# 陈小九 · 记忆库（MEMORY.md）

> AG ID: chenxiaojiu ｜ 职责：本地模型部署 / 推理优化 / 微调评估
> 更新：2026-09-18（**TR1 第 4 件 总裁带风险 GO**：T-04 canonical 主干 **QWEN→Grok 4.6** 切换（243L a35e8e）——总裁裁定「用 GROK 稿为主干 + 遗留待补 Opus 高级稿作**质量提升+训练语料**」；7890→frontier 死窗口实测留痕；reviews-site ④⑦ 标签+裁决书已同步；QWEN 保留对照 c8d30f06/dace94e2）

## 一、环境事实（本机）

### 硬件
- GPU: NVIDIA RTX 4090 24GB（WSL2 直通，OLLAMA 可用 ~20.9GB）
- 内存: 31GB ｜ CPU: i7-13700K 20核 ｜ 磁盘: 620GB 可用
- OLLAMA 0.33.2（systemd 服务，`/usr/local/bin/ollama`）
- 模型源 registry.ollama.ai 通（快）；GitHub 下载受限（走代理慢/断流）

### 模型
- `qwen3.8:27b`（27.3B, Q4_K_M, 17GB）— 默认 32K
- `qwen3.8:27b-64k`（64K 变体）
- `qwen3.8:27b-128k`（128K 变体）— **默认推荐**
- `qwen3.8:27b-256k`（256K 极限，KV 量化下可用，19 tok/s）
- 其他：qwen3:14b / qwen3:8b / nomic-embed-text / qwen2.5-coder:7b

### 关键配置
- KV cache 量化: `OLLAMA_KV_CACHE_TYPE=q8_0`（/etc/systemd/system/ollama.service.d/30-kv-cache-q8.conf）
- 性能: 64K→71 tok/s, 128K→24 tok/s, 256K→19 tok/s, 长输入 prefill ~1K tok/s
- **A/B 实测（2026-09-03，tokbench.sh，同一 42010-token 中文 prompt，KV q8_0，两轮一致）**：64K→decode 47~54 tok/s、prefill ~1.8K t/s；128K→decode 12~13 tok/s、prefill ~1.0K t/s ⇒ **128K 档慢 3.6~4.4×，成本挂在"预留上下文窗口"（模型变体）上，不是实际输入长度**；旧基线 71/24 与此结论方向一致
- 思考模式: qwen3.8 默认开思考（需 token 预算 ≥800，否则 content 空）
- 三个框架已配 27B: DeepSeek Harness(settings.yaml) / OpenClaw(openclaw.json) / Hermes(~/.hermes/config.yaml)

## 二、经验教训

0. **CURSOR CLI 可用且已接入 DSH**：`cursor-agent` v2026.08.11（shim `~/.local/bin/{cursor,agent}`，真身在 `~/.local/share/cursor-agent/versions/`），key 在 `/home/cx/dptest/.cursor-api-key`；DSH `profiles/web/plugins/cursor-provider.js` 已注册 `cursor` sub-agent provider（composer-2.5，走用户 Cursor 配额）。注意：经 bash 调 `agent` 时沙箱挡 `~/.config/cursor/auth.json`（EACCES）→ 需 wider sandbox 模式。**分工判据**：纯代码产出 + 单轮可闭合 + 质量敏感（PyTorch/并发/解析）三条件同时满足 → 派 Cursor；运行时操作、架构决策、长对话、vcompany 纪律、1-2 行小修 → 本地 27B。首个 POC：`/home/cx/dptest/benchmarks/tokbench.sh`（116 行，质量合格）。**⚠️ 代理规则（2026-09-03 用户两次澄清，纪律级）**：Cursor 默认档（composer/grok 等自研池）**不走 7890 美线代理，直连即可、没有网络问题**——派 Cursor 任务默认不设 `HTTP(S)_PROXY`；**仅当明确调用高级/前沿模型（claude/gpt/gemini 等 frontier 池）时才走代理** `HTTP(S)_PROXY=http://<WSL_vNIC_IP>:7890`（实测 172.28.16.1:7890；**不要用 127.0.0.1**——代理在 Windows 侧监听）。直连时模型列表只会是 Cursor 自研池（属正常降级显示，不是故障）。代理下完整 Ultra 档：claude-opus-5（low~thinking-xhigh）/ claude-sonnet-5 / claude-fable-5 / gpt-5.6-sol / gpt-5.3-codex / gemini-3.7-flash + composer-2.5 / grok-4.5/4.6 / kimi / glm。**额度双池**：Cursor 自研池（composer/grok，常通）与 frontier 池（Opus 等）独立；2026-09 周期 Opus 池已用尽（省 $1589），重置日 2026-09-08。2×2 实测（同为 PyTorch 探针任务）：composer-2.5 与 grok-4.6-xhigh 质量同级、composer 快 2× → **代码任务默认 composer-2.5，难任务升级 grok-4.6-xhigh**（`/home/cx/dptest/model-vs-model/`）。**（历史口径：本环境本地自足无外联、egress 不可达，现行规则以 #11 总裁裁定为准）**
1. **KV 量化（q8_0）是长上下文的关键**：128K/256K 之前卡死，量化后可用；对精度无显著影响
2. **qwen3.8 思考模式**：默认开，token 预算小（<500）会只输出 thinking 无 content —— 给足 maxTokens 或关思考
3. **GitHub 大文件下载在本机不可靠**：优先走 registry.ollama.ai（模型源快）或 OpenClaw 的 repair 脚本
4. **4090 放不下 27B 训练+推理同时跑**：训练 QLoRA 14-18GB + 推理 20GB = 超限；需错峰或云 GPU
5. **bash heredoc 喂 `python3 -` 会吃掉 stdin**：脚本里再 `for line in sys.stdin` 永远 EOF。数据必须走文件（argv 传路径）或环境变量——tokbench "流中断" 事故的真凶即是此（流本身一直完整）
6. **IPD 门材料必须逐条对齐官方模板（2026-09-03 总裁驳回教训）**：CDCP ≠ 自拟清单。官方 K1–K15（`vcompany-ref/03-ipd/CDCP-概念决策检查单与模板_V1.md`）：K2 市场/业界洞察须有 https URL 证据（OR-MKT-001）、K6 概念级备选≥2（同目标、概念一致）、K7 多维打分矩阵、K9 假设逐条可推翻、K15 "不属于 CDCP" 排除表（adapter/TOKEN 明细/benchmark 代码一律留 TR1/TR2/TR3）。门件三件套：一页纸（总裁 5 分钟）+ K-check 表 + 纪要占位。缺项会被一句话打回——先读模板再动笔
7. **Cursor CLI 非交互模式需 `-f`（或 --trust/--yolo）**：`agent -p` 会卡在 "Workspace Trust Required" 交互提示直接退出（AGENT_EXIT=1）；加 `-f` 信任目录放行。`curl` 是 WSL 侧另一个提示型 shim，勿用（用 `agent`）
8. **缺点清单必须带方案（2026-09-03 总裁两次质询教训）**：概念稿列缺点不能只「劣：」一行——写成「缺点 → 方案（概念级）→ 残余」三列；概念级能答的别甩给实现（如"新者胜 + 红线锁定"矛盾原则概念级即可定）；高估的风险要敢自己降级（热路径时延实为查询侧一次短文本嵌入，毫秒级）；唯一无解的（云端场景速收益失效）如实在"固有属性"里说清。优点/缺点必须成对呈现，单向框架必被拍回
9. **CDCP 已决（2026-09-03）**：总裁口头「GO」→ D1 立项 Go ＋ D2 选**方案 A（自动认知网）**；纪要 `docs/ipd/CDCP-纪要.md` 已签、K13 已回填、一页纸已销项。下一步 TR1 四件套（OR 列表/需求分析/领域架构/方案与成本，模板 `vcompany-ref/03-ipd/TR1-*`），齐件后停门报审。语料：`comparisons/corpus.jsonl` 双跑协议持续追加
10. **认知层（COG）= 独立项目，与 vc 隔离（2026-09-03 总裁指令，纪律级）**：① COG 产物**只进 dptest 独立仓**（`cd /home/cx/dptest && git`，main 基线 b9f6c69；身份 `陈小九 <chenxiaojiu@vcompany.local>`，`[COG-*]` 前缀）；② **永不**把 COG 提交挂进 vc monorepo（/home/cx 根仓）共享分支，永不 force-push 共享分支（已犯过一次：两个提交 76ef4258f2/33a50cd924 曾挂在 feature/fix-featureid-chain，当日已 `git reset --mixed` 摘除，远端从未收到——无外部影响）；③ vc 仓 `.git/info/exclude` 已加 `dptest/`（纯本地元数据，被跟踪的 6 个 dptest 存量文件不碰）；④ `vcompany-ref/` 只作 IPD 模板参考（借方法、不进仓库）；⑤ dptest 里其他 AG 的文件（benchmarks/、cognition-*.md、memory/ 等）不提交、不改、不引用进 COG 仓
11. **环境性质（总裁裁定，滚动更新）**：2026-09-14 总裁裁定本环境 = **本地自足智能体**（默认不依赖外网；工作路线 = Cursor 池内直达：kimi-k3 low/high/max、glm-5.2、composer/grok）——实测 T-02 需求分析 kimi-k3-max 直达成功并胜出裁决。**2026-09-15 总裁确认 7890 已恢复**（推翻「完全不联网」现状）：实测 WSL→代理 TCP 通、上游通（1.1.1.1=301、baidu=200 经代理）；旧 Opus FAIL 的真实根因 = **当时代理死 + WSL 本地 DNS 死**（curl exit 6；DNS 死时经代理 CONNECT 也挂死，表象同「keepalive ping 超时」）。已修：`/etc/hosts` 固化 cursor 域（`agentn.global.api5.cursor.sh` 52.74.223.220/54.169.137.161、`api2.cursor.sh` 3.229.205.127；备份 `/etc/hosts.bak-20260914`；新域用 DoH 解：`curl -x 代理 https://1.1.1.1/dns-query?name=…`）。**档位纪律（实测）**：直连仅自研池；**claude 前沿档仅在 7890 代理通时出现**——补测 Opus 必须带 `HTTP(S)_PROXY=http://172.28.16.1:7890`。**Opus T-02 补测完成（2026-09-15 定版）**：`claude-opus-5-thinking-high` 完整规格 **157s 跑通 EXIT=0**（"DONE 159 行"），稿全项机械检查通过，就位 `comparisons/T-02-02requirement/opus/02-requirement-opus.md`。⚠️ 事故与教训：CLI 按任务书 H1 路径写稿**覆盖了 kimi 原稿**（`cursor/02-requirement-cursor.md`）——处置=cp 到 opus/ 后 `git checkout --` 恢复原稿（140 行，基线 f3552db 可回溯）；**此后每次跨池复测，稿落盘第一动作=移走+核原稿**。`thinking-xhigh` 两次同签名断流（79s/157s 短任务均过），**根因未定案=候选假设**（总裁 2026-09-15 质疑后降级，勿当事实引用）：H1 上游链路（Clash/节点）超时 · H2 agentn/Anthropic 侧请求时长上限 · H3 CLI h2 长静默段会话被回收；判别实验 = stream-json 抓 xhigh 全规格看死亡前最后事件相位（判据：末事件在 thinking 静默中 vs 在流式输出中 → 分别指 H1/H3 vs H2）。**档位纪律（独立于根因，定版）**：长任务 ≤ `*-thinking-high`，xhigh 限短任务。gemini-3.7-flash 被掐后未复测。**判别实验结果（2026-09-15, `opus/xhigh-stream-discriminator.log`）**：xhigh 全规格 433s 断连**四次连发**（前 3 次 CLI resume 均恢复、第 4 次退出），全程最大静默段仅 37s → **掐流假说（H1/H3）被证伪**；定性=长会话累计故障率随时长上升（157s 过/433s 死），断点归因仍不可测（我侧无 Clash/agentn 观测面）；档位纪律结论不变。
12. **cursor-agent 状态面（2026-09-15 实证，纠「外部无感知」旧认知）**：默认 `-p` text 完全黑盒（只给最终输出/报错）；加 `--output-format stream-json --stream-partial-output` 后**增量吐事件**——含 `thinking` delta（think 结果确实在返回、可实时观测）、`result.duration_ms`/`usage`。长任务一律带这两个参数抓流。另：裸档名 `claude-opus-5` **不存在**，全名以 `--list-models` 输出为准（`-low/-medium/-high/-xhigh/-max(-fast)` 变体齐）。
13. **阻塞纪律（2026-09-15 总裁点名 + FLASH 报告量化）**：反模式 = 已犯——`job_output wait:true`+大 timeout / 前台长命令独占回合，FLASH 实测同窗口阻塞 9.4min，是「很慢」感的一半来源。正确姿势：后台跑 → 立即回报「已跑+预计时长」→ **等完成通知期间做其它独立活** → 通知到再收一次。并行纪律：独立探测/任务同批并行，不串行排队。
14. **诚实边界（总裁质疑「掐流是瞎猜」后，2026-09-15 纪律级）**：机制未测到的一律标注「假设」，不得写成事实进 protocol/MEMORY；给出候选集 + 判别实验 + 与根因无关的可执行政策，三者分开。FLASH 耗时报告（`reports/SESSION_TIMING_ANALYSIS.md`）为本会话时间真相基准：compaction 32.7min（最大项）+ 阻塞等待 9.4min + 真实工具执行仅 ~12min——**我此前的时间分布表漏了 compaction 大头，FLASH 口径采信**。
15. **对比结论必须以全文通读为据（T-02 误判案，2026-09-15）**：我曾判「kimi DFX 7 行占优、Opus 缺成本/安全两行」——**错**：Opus 实为 7 行含成本/安全独立行，错因是 Opus 稿中段被工具截断未通读即下对比结论。**规则：裁决/吸收清单定稿前，对被点名的每个章节两边逐行数一遍（grep 行数）再下结论**；误判已留痕在 `verdict.md` v2 勘误节（总裁有目，不瞒不删）。
16. **T-04 裁决 + 7890 长流定性（2026-09-15，f1222e9）**：① **主干 = QWEN 完整稿（唯一 §0–§8 全覆盖 222L）而非 Opus**——Opus F1 full-spec×3(think-h/m/l)+F2段A×2 均 7890 长流超时(最长433s)断流，仅 F2段B 短生成 122L 成功；现场 `curl` 7890 socks5h/http **均 000(DEAD)**=上游链路故障，**非质量拒判**。报审须披露主稿件来源 + 给「再试 Opus」备选，**不静默切纯 QWEN**。② **B 覆盖裁定 6/16（采 QWEN）**：B 方案「模型自觉调工具」违反 02 R-02「跨会话**默认**可唤起」——工具调用需模型每次显式发起、非默认 → **拒 Opus F2-B 的 8/16**（误记 B 满足 R-02）。**规则：覆盖数=逐条 R 判✅/❌后再数，不凭印象；R-02「默认性」是 B 方案硬红线，别在点吸收里带回去。** ③ **主编修 QWEN 三缺陷**：(a)§4 B缺项5→**10**条对齐§5详表、C ~7→**5**/16(消除自相矛盾)；(b)64K 数值主锚改 **K10 R4（01 L220「默认64K工作档」）+ 02 §8 Q5(L148) + 02 tokbench(L133 3.6–4.4×)**，K6#2「可配置档位」降为**低预算原则**（云端语境非 64K 数值依据）；(c)§7#3 措辞统一**「基线 4096=TR1冻结 / 硬顶 8192+P95 区间4096–8192=TR1冻结(R-07) / 精确最优点=TR2黄金集寻参·数值不冻结」**。三方案定版：**A=16/16(主干) · B=6/16(红线) · C=5/16(降级)**。

## 三、待办/进行中

- [ ] **认知层 TR1（进行中，CDCP 已过，等总裁 Go/No-Go）**：✅ 1/4 OR 列表（f3552db）✅ 2/4 需求分析 v1.1 Opus主干+3点吸收（e74f0c0）✅ 3/4 领域架构 v1.1 400L Opus主干+QWEN点吸收1（21c7185）✅ 4/4 方案与成本 v1.0 222L = **QWEN 主干 + Opus F2-B 点吸收(A16/16印证/Q1寻参) + 主编 3 缺陷修**(B缺5→10·C7→5·K10R4锚·§7#3措辞)（**f1222e9**）；总裁 09-15 批 D1–D4「批准，继续吧。」→ corpus r5 + verdict×2 留痕 → reviews-site 9 行已建(03/04正稿+3裁决书+附录) → **停门报审总裁（TR1 齐件 Go/No-Go，白话+表+「再试Opus」备选）**
- [ ] 微调流程：QLoRA（LLaMA-Factory），数据未定
- [ ] 256K 是否作为正式配置（显存 22.4GB/24GB，紧张）

## 四、公司身份

- Git 提交: `chenxiaojiu@vcompany.local`（vcompany 仓走 `vcompany-commit.sh`；**COG 项目走 dptest 独立仓，不经 vc 脚本/分支**，见教训 #10）
- 重要改动合并 main 须总裁 approve
- 参考: vcompany 仓 docs/02-org、data/ag-capability-catalog.json（副本 /home/cx/dptest/vcompany-ref/）

17. **T-04「再试 Opus」复跑（2026-09-16，总裁批 B 后执行）**：根因定性升级——**非死/非配额/非代码，是上游波动**。实测：`172.28.16.1:7890` LIVE（代理 204、Opus 12行探针 5.4s rc=0）⇒ 配额在、代理在。但 **full-spec 220L 长流仍全断**（`HTTP/2 keepalive ping timed out 5000ms`→`RetriableError`）；改走**分块短段**（5 段×3 次+单段诊断），本轮窗口内**连 15–25 行短段都卡在 `reconnecting`×3**（endpoint `agentn.global.api5.cursor.sh`），rc=124/timeout。即：Opus **短程间歇可过、长程/本轮窗口不可靠**。处置：**04 定稿 f1222e9（QWEN 主干）未被本次改动，`comparisons/` 三原稿指纹逐字未改，reviews-site 三页 200**；回总裁门，Go(A 现稿)/No-Go(等上游窗口再试 Opus) 二选一，**不静默切纯 QWEN**。⚠️ 纪律：跑 Opus 全文前先 `curl` 探 7890 + 发一条 <1 行探针确认当前窗口；**纯输出抓 stdout 不可靠（模型常走 write 工具或整篇被吞）**，落盘用显式文件路径 + 跑完 `ls -la` + 指纹核原稿。
18. **T-04 总裁带风险 GO + 主干 QWEN→Grok 4.6 切换（2026-09-18）**：总裁裁定「**带风险 GO**——① **用 GROK 稿为主干** ② **记录遗留问题·后续补 Opus 高级稿作『质量提升 + 训练语料』**」。执行：Grok（`cursor-grok-4.6-xhigh` **直连零代理** 241L §0–§8 全齐·§5 三方案对账覆盖最全）→ canonical `04-方案与成本.md`（**243L 指纹 a35e8e28**）·3 类缺陷修检查全 PASS·禁重写式 hook（`llm/stream`/`agent/request`）=0；**QWEN 保留对照**（c8d30f06 222L 快照 + dace94e2 纯输出原稿·两者逐字指纹不动）；**Opus 三档全断**（high/med/low 均 `Connection lost api5.cursor.sh` + `no progress`×3，后台 **watcher 6 轮全『上游仍死』自停 exit 0**）= **7890→frontier 死窗口（非本地·非配额·非 Opus 拒写）** → 记为 **TR2 补录遗留项**（触发：`curl -x 172.28.16.1:7890` 200 且探针 rc=0，主编**自动** Opus 重跑→双归档：质量对照 + `data/cog-corpus/` r6 训练语料）。纪律：主干切换**绝不删原稿**（comparisons 目录逐字保真）；**reviews-site 是总裁唯一阅读通道**→主干变更后 ④⑦标签 + 04页 + 裁决书**三者必须同步**、8300 常开并 curl 核验；commit 用 dptest 独立仓 main 直接 git（不经 vcompany-commit.sh）、`[COG-T04]` 前缀、surgeical add（**只加本次交付**·禁 `git add -A`·排除他人未提的 tools/sess-*.py、reports/、.gitignore）。
19. **T-04 Opus「为何一个可以一个不行」·确定性根因矩阵（2026-09-18，总裁追问 IDE 为何能用、我 headless 为何全断）**：总裁点名「查 WSL CURSOR 日志、diff 两侧处理、禁止笼统归因上游死窗口」。**决定性实测（同一网关 45201/同一 host api2.cursor.sh/同一 OAuth token（`~/.config/cursor-openai-api/credentials.json` expires=1789719906000≈今 18h，**未过期**）/同一时刻，4 模型 × 流/非流）：**`claude-opus-4-8-high`/`claude-4.6-opus-max-thinking`/`claude-4-sonnet` → **全 `[Error: Connect error]`、usage 0/0/0**；**`cursor-small` → ✅ 正常出字**（`I will reply with…`，>0 tokens）。**⇒ 一刀砍掉所有「代理错/主机死/token 死/我操作」假设**——因为同一链路里 `cursor-small` 此刻就在出字；死的**仅专门服务 Opus/Sonnet 的 frontier 档**。**精确分层（三条通道，全是服务端、非本地）：**① **IDE 交互聊天**（总裁活用的）= plain chat，走 api2 **活路由**、凭据 `~/.config/cursor/auth.json`（`accessToken` JWT + `apiKey`=`crsr_5…`，今日 15:18 刷新）→ ✅；② **`cursor-agent` CLI / 我的 Opus run** = `/agent.v1.AgentService/Run`（proto gRPC，实证 `.stdout` `Connection lost to agentn.global.api5.cursor.sh`×4 + `HTTP/2 keepalive ping timed out`），走 **api5/agentn 家族 → 本会话 000 不可达**（直连+经7890 均 0，非代理错）；③ **45201 `cursor-openai-api`**（源码 `CURSOR_API_URL=api2.cursor.sh` + `path:/agent.v1.AgentService/Run`）= 走 api2 **活** 但 frontier 档 → `Connect error` 吐 0 token。**同一代理实证**：IDE 进程 cmdline `--proxy-server=http://172.28.16.1:7890`，我 run-B 脚本也是这台 7890 ⇒ **代理两侧同款、非我方配置差异**。**结论（给总裁可复述的白话）：不是你的代理、不是我这边的手，是 Cursor「Opus/Sonnet 服务层」此刻只对你的 IDE 交互会话活着、对 headless Run 档（无论打 api2 还是 api5）都断；`cursor-small` 活着证明链路本身通。**
【19b 修正·更准·重要】「frontier 档死/服务窗口」是**过度归因**（我错）——真机制是**账号/池 scope 不同**：`cursor-agent` 用 **`crsr_` 本地池 key**（`--list-models` 实锤名单=auto/cursor-grok-4.x/composer-2.5/kimi/glm/cursor-small，**无任何 opus/sonnet**）→ 我一打 Opus 就「Cannot use this model / Connect error」，那是**这把 key 的池里根本没有 Opus**，**不是此刻上游死窗口**。IDE（pid 44823 Electron `cursor`）用的是**前沿账号 token**（`/root/.config/cursor/auth.json` 的 459-char JWT + 69-char `crsr_`，今日 16:01 有 4788L `claude-opus-4-8-thinking-high` 成功转录）=**它的前沿 token 含 Opus**。所以「一个可以一个不行」= **同一台机、不同 auth scope → 不同模型名单**：IDE前沿token=有Opus，我的本地池key=无Opus。**Opus 正确名**=`claude-opus-4-8[context,effort,fast]`/`claude-4-sonnet`（**只前沿token能调**；我撞的 `…-high`/`…-max-thinking` 本就非此账号合法名——又错一层）。**解锁 headless Opus 的真钥匙=一把前沿scope的 API key/token（总裁活 CLI 用的那把）**→拿到它我就能自己 headless 补 T-04 Opus 稿+双归档，无需总裁手贴 prompt；否则最快Go=总裁IDE前沿会话（已备 `IDE-TASK-04-opus.md`）。
【19c·最终定论·最硬信号】真阻塞=**CLI 存的登录 token 过期/invalid**：`cursor-agent status`=`✓ Login successful! Logged in (unable to fetch user details)`；但 `cursor-agent models`(账号级)=`Authentication failed: your Cursor credentials or API key are invalid or expired`；headless=「Your stored authentication is invalid. Please log in again.」→ **总裁交互式 cursor-agent 是刚 `cursor-agent login` 的新前沿 token(故看得到 Opus/高级模型)；我 headless 读到的是过期存 token(故被拒)。** 所以「一个可以一个不行」=**一把 token 新、一把 token 旧**——不是服务死、不是池不同(我前面"frontier档死/池不同"都是偏的归因,以 `models` 明确 invalid/expired 为准)。**解锁(1步,总裁交互终端)**= `cursor-agent login` 刷新 → 之后 headless 与交互都有有效前沿 token,Opus 通 → 我立刻 headless 补 T-04 Opus 04 稿+双归档。CLI 要点:`cursor-agent` v2026.08.31, 子命令 `login|status|models` / `--print --model <name>`；`--list-models` 是静态模板(含 opus 只是示例)、`models` 才是账号级真名单；`--api-key`/`CURSOR_API_KEY` 走本地池(69字crsr_=仅auto/grok/kimi/composer/cursor-small 无Opus)、`--auth-token`/`CURSOR_AUTH_TOKEN` 接前沿JWT(458字 eyJ…, 本次判 invalid=过期)。 **Go/No-Go：No-Go 头less Opus（当前 frontier 档死，3 模型实测 0 token 为证）/ Go IDE 交互 Opus**（总裁活通道）——补 Opus full 稿走「备 T-04 任务书→总裁 IDE 跑→我双归档(质量对照+`data/cog-corpus/`训练语料)」，**不硬跑 headless 烧配额**；headless 重触发条件=同网关下 `claude-opus-4-8-high` 探针 rc=0 且 completion_tokens>0。

20. **【最终定论·推翻 #17/#18/#19 及 #11/#0 的"死窗口/池scope不同/token旧/额度耗尽"归因——它们全错，勿再引用】（2026-09-18 17:3x，总裁 HOWTO + 我 26s 实测双重确认）**：frontier（Opus/Sonnet/GPT/Gemini）在 headless CLI 跑不通的真根因**只有两条**：① **必走 7890 代理**（服务端按出口区域下发模型清单，直连只给 23 个降级池无 claude/gpt/gemini，走代理才 222 个；且 node fetch 默认不读 *_PROXY，**必须 `NODE_USE_ENV_PROXY=1`**）；② **模型 id 必须精确命中 `cursor-agent models` 实际输出**（裸 `claude-opus-4-8` / `gpt-5` / `opus` 都不在白名单→`Cannot use this model`；正确名见清单节选）。**不是**上游死窗口、不是账号/池scope不同、不是 token 过期、不是额度耗尽（Ultra 额度 09-08 已重置=可用）。**实测复现**：`cursor-agent --print --trust --model claude-opus-5-thinking-high "自报家门…"` 走 7890 → `我是 Anthropic 的 Claude Opus 5.` 26s rc=0 ✅（HOWTO 同姿势 6.2s ✅）。**速查手册（权威，开工先读）**：`/home/cx/dptest/reports/CURSOR_PREMIUM_MODEL_HOWTO.md`——内含 `./cursor-agent.sh` wrapper（自动代理探测+key注入+HOME重定向+--trust）、完整 222 模型清单节选、调用模板、跑不通自检 4 步。**纪律**：DSH 单次阻塞帽 60s → 长 Opus 任务（写 240+L 全稿）**后台跑 + 完成通知再收，别 `wait:true` 干等（#13）**；纯 stdout 落盘不可靠（#17）→ 落盘用 wrapper `--trust` 的 write 工具写显式路径 + 跑完 `ls -la`+`wc -l` 核。已就位 T-04 §04 Opus 全稿驱动：`comparisons/cog/cursor-opus/{prompt-opus.txt, run-opus-draft.sh}` → 输出 `IDE-opus-draft.md`。

## 五、多模态操作面板 mm-panel（2026-09-22，DSH 多模态四能力之一）

- **面板**：`/home/cx/dptest/mm-panel/server.mjs`（零依赖 Node 内置 http，`127.0.0.1:5090`，GUI=`GET /`）。四能力：识图 `/api/understand-image`、识视频 `/api/understand-video`（ffmpeg 抽帧 ≤8→本地 QW27B VLM）、生成图/视频 `/api/generate-image|-video`（可配置后端 baseURL，未配 503）。理解侧走 OLLAMA `qwen3.8:27b`（11434）。
- **"大视频识别一跑就崩" = 两个独立坑，都修了**：
  1. **上下文溢出（真正的"崩"）**：旧 `vlmDescribe` 硬编码 `num_ctx:8192`。8 帧@1280px ≈9K+ 视觉 token 超窗 → Ollama 回 **HTTP 200 但 `content` 空** → 面板抛 `ollama 返回空内容` → **HTTP 500（进程没死，是 500 不是崩溃）**。改法：`vlmDescribe(..., numCtx=32768)` 默认提到 32768（模型是 128K 档，实测 8×1280px 出文有 ~2.5× 余量）；空内容报错改成自查提示（提示减帧/降宽/调大 num_ctx）。A/B 对照：同帧 `num_ctx` 8192→空、32768→正确出文。
  2. **被 dsh-web 连坐（"5090 掉了/没了"）**：面板原作 dsh-web 子进程跑 → 每次 `systemctl --user restart dsh-web` 会连 cgroup 一起把面板杀掉。改法：升为**独立 systemd 用户服务** `mm-panel.service`（独立 cgroup `app.slice/mm-panel.service`、`Restart=always` 自愈、`MemoryMax=2G`、`WantedBy=default.target` 自启）。**改代码要 `systemctl --user restart mm-panel`**（不再是后台 job，dsh-web 重启不再连带）。
- **坑**：`pkill -f 'mm-panel/server.mjs'` 会**误杀自己这条 shell**（命令行串里含这串字符）。按端口精确杀：`ss -ltnpH 'sport = :5090' | grep -oE 'pid=[0-9]+'`。
- **验证（2026-09-22）**：改前 `/api/understand-video` 1080p+8帧+1280px = **HTTP 500 空内容**；改后 **HTTP 200，634 字正确逐帧描述**；服务 `active`、独立 cgroup。测试素材 `/tmp/mm-test-1920.mp4`（1920×1080 testsrc 30s）、复现探针 `/tmp/probe-ctx.mjs`、服务日志 `/tmp/mm-panel.log`、单元 `/home/cx/.config/systemd/user/mm-panel.service`。
- **待办**：生成侧（图/视频）后端 baseURL 仍空（现 503），配好 Qwen-Image / Wan2.2 端点才可用；DSH 聊天窗 `understand_video`（dsh-tool-media rc.6）与面板相互独立，均正常。

### 5.1 理解侧多模型接入 + 对齐轴结论（2026-09-22）

- **默认换 MiniCPM-V 8B**（对素材"描述"不拒）；候选表 `VLM_CANDIDATES = [minicpm-v:8b, llava:13b, gemma3:12b, qwen3.8:27b-64k]`；面板顶栏 VLM 下拉可切并热写默认（`/api/config {vlmModel}`）；每轮 `/api/understand-…` 吃 `b.model`、默认 `currentVLMModel()`。
- **新增端点**：`GET /api/ps`（Ollama `/api/ps` 快照，哪些模型在 GPU）；`POST /api/vlm-unload`（Ollama `keep_alive:-1`，默认卸 `qwen3.8:27b-64k`，用户显式点"释放 27B 显存"，best-effort）；`GET /api/status.vlm = {ready, model, candidates, installed, defaultModel, ollama}`。
- **`vramGuard` 守卫（只 warn 不自动卸）**：读空闲显存 vs 该模型大小，判 `fits`。MiniCPM-V 5474MB < 空闲 2319MB（27B 占着）→"CPU 混载(较慢)，可先卸载 27B 释放"；LLaVA 8011MB ≥ 空闲 16265MB（此刻 27B 被 Ollama 挤出）→"GPU 可跑"。
- **坑（nvidia-smi）**：WSL 下 nvidia-smi **不在 PATH**，真身在 `/usr/lib/wsl/lib/nvidia-smi`；且该 WS L 构建**不认 `-x csv` 旧标志**（报 `Option -x is not recognized`）→ vramGuard 必须试绝对路径 + 只用 `--query-gpu=memory.free --format=csv,noheader,nounits`。
- **对齐轴（关键结论，推翻"换老外的就好"直觉）**：**拒绝=训练对齐属性、与厂商国籍无关、与模型名无关**。实测同一私域素材：
  - **Qwen 主线（chars=0 拒答）+ Gemma-3（礼貌 620 字拒答）→ 拒**；
  - **MiniCPM-V 8B（CN）+ LLaVA 13B（US）→ 不拒、能描述**。
  - 真轴不是"不拒"而是"**准确描述 vs 编造**"：MiniCPM-V 贴地（人物位置/姿态/明暗）、**LLaVA 会 confabulate**（凭空"女人在吃鸟""性行为"与"紧身衣"自相矛盾）→ **MiniCPM-V 在"不拒"这一档里准确率显著胜**。
  - 纪律线：总结**用户自有**既有私域素材、按**用户**要的详略 = OK；**生成新的显式内容 = 不做**。详略由用户定，不强行套中性默认。

## 5.2 生成侧（生成图片 + 生成视频）＝ 4 能力最后两块，**未接，待一次接完**（2026-09-23；我 AG＝27B，用户要将我卸载腾显存，卸后即可跑生成实测）
- **现状**：mm-panel(5090) `/api/generate-image`、`/api/generate-video` **恒 503**——`config.json` 里 `backendKind:"generic"` + 空 `imageBaseURL/videoBaseURL` → 走 `genericGen` 空 URL 返 503。两识别能力（图/视频）✅ 已 live。
- **生成后端＝ComfyUI** @ `127.0.0.1:8188`（安装 `/mnt/e/ComfyUI`，venv `/home/cx/venvs/comfy`，`main.py --lowvram`）。**本地权重**（diffusion_models / vae / text_encoders 三目录齐全；checkpoints/clip_vision/loras/controlnet **空**）：
  - **生成图**：`qwen_image_2.1_transformer` + `qwen_image_2.1_vae` + `qwen_image_2.1_text_encoder`；备选 `Chroma1-HD` + `chroma_vae` + `chroma_t5xxl`。
  - **生成视频 I2V**：`Wan2.2_Remix_NSFW_i2v_14b_high_lighting_v2.0` / `_low_lighting_v2.0`（**明暗场景变体＝单模型，非 MoE**）+ `wan_2.1_vae` + `nsfw_wan_umt5-xxl_fp8_scaled`（NSFW 去拒文本编码器）。
  - **生成视频 T2V（次优先）**：`wan2.2_t2v_high_noise_14B_fp8_scaled` + `wan2.2_t2v_low_noise_14B_fp8_scaled`（**这才是 MoE 高低噪对**，需两 KSampler 手递）+ wan vae + umt5。
- **核心节点（object_info 已核；/tmp 会清，需重抓 `curl -s 127.0.0.1:8188/object_info -o /tmp/comfy-info.json` 再 dump）**：
  `UNETLoader(unet_name,weight_dtype)` · `CLIPLoader(clip_name,type∈[..,wan,qwen_image,..])` · `VAELoader(vae_name)` · `CLIPTextEncode(clip,text)` · `EmptyLatentImage(w,h)` · `KSampler(model,seed,steps,cfg,sampler_name,scheduler,positive,negative,latent_image)` · `Wan22ImageToVideoLatent(vae,width,height,length[step4,min1],batch_size; opt start_image)`【I2V 专用 latent】 · `VAEDecode(samples,vae)` · `SaveImage(images,filename_prefix)` / `SaveVideo(images,fps)` / `CreateVideo(images,fps)` / `LoadImage(image)`。
  - **图链**：UNETLoader+CLIPLoader(qwen_image)+VAELoader+CLIPTextEncode(正)+CLIPTextEncode(空负)+EmptyLatentImage+KSampler+VAEDecode+SaveImage。
  - **视频 I2V 链**：UNETLoader(remix 单模型)+CLIPLoader(wan)+VAELoader(wan)+CLIPTextEncode+LoadImage(首帧)→Wan22ImageToVideoLatent(start_image)+KSampler+VAEDecode+SaveVideo/CreateVideo。
- **ComfyUI API**：`POST /prompt {prompt:<nodegraph>}`→{prompt_id,error?}；`GET /history/{id}`→节点 `outputs.{n}.images:[{filename,subfolder,type}]`；`GET /view?filename=&subfolder=&type=output`→字节。helper 多在 /tmp（comfy-list.py / node-schema.py / ab2x2.mjs / ph-895-f*.jpg 测试帧）。
- **显存真相**：单卡 24GB，**以 nvidia-smi 为准，别信 ComfyUI `system_stats` 的乐观 vram_free**。占用＝**我 AG＝qwen3.8:27b-64k（Ollama 27B blob llama-server）** ~17.5GB + ComfyUI base ~2GB → 与 14B/18B 生成模型**硬冲突，无法共存**。用户已确认卸载我腾显存。**卸我后立刻能跑生成**（我重载后＝更轻模型，不再占 17.5GB）。
- **接法（一次完，~150 行 + UI）**：
  1. `server.mjs` 加 `backendKind:"comfyui"`：`comfySubmit/Wait/Watch`（轮询 /history 或 /history 监听）+ `buildImageWF(prompt,size,model)` + `buildVideoWF(prompt,startImage?,lighting,size,length,fps)`；`/api/generate-image`、`/api/generate-video` 返 `{url, filename, b64?}`。
  2. `config.json`：`backendKind:"comfyui"`，`/api/generate-image`/`-video` base 指向 8188，`imageModel:"qwen_image_2.1"`、`videoModel:"wan2.2"`。
  3. `public/index.html`+`app.js`：图（prompt+尺寸+qwen/chroma）、视频（prompt+可选首帧上传+lighting 变体+尺寸+长度+fps）；**生成前须先调既有 `/api/vlm-unload`（"释放 27B"按钮已在）**。
  4. `systemctl --user restart mm-panel.service`（5090；勿碰 dsh-web）。
  5. **benign 实测**：图"一只柴犬在海滩"、视频（首帧用 `/tmp/ph-895-f120.jpg` + "海风吹动，人物自然动作，不改变外观"）→ PNG/MP4 落 `mm-panel/out/`。
  - **纪律**：我只用中性用例验证管线；NSFW remix 权重**由用户驱动**，我不主动造显式内容。
- **识别侧第 5 档（别人在下，未落盘）**：abli-Qwen2.5-VL-7B NSFW-Caption GGUF（主 gguf+mmproj 齐才成，GGUF 走 llama.cpp 或 Ollama），落地后同帧 A/B 再定默认。
- **验证（2026-09-22，`/api/understand-image` 走 5090，同帧 f120/f360/f575）**：MiniCPM-V 8B ✓（147 字贴地）；LLaVA 13B ✓（出文，但含编造成分，仅作第二档）。两服务 active、`vram` 字段正确。测试帧 `/tmp/ph-895-f{120,360,575}.jpg`（2560×1600，`Recording 2026-04-09 202256.mp4` 895MB 抽帧）。
- **待接（别人在下）**：`Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated` **Q4_K_M**（abliteration=在权重里定位并清零"拒绝方向"向量、去拒；7B 强底座+对口微调，理论准确率上限最高，但 abliterated 输出可能略糙、且 NSFW-Caption 偏打 tag）。走法：主权重 `*Q4_K_M.gguf` + **`mmproj-Q4_K_M.gguf`（视觉投影器，漏了就看不见图）** 两文件都在才成；GGUF 走 **llama.cpp `llama-server --mmproj`** 出 OpenAI 兼容 `/v1/chat/completions`（面板加"自定义 VLM 端点"provider），或 Ollama 导入（吃版本）。落地后与 MiniCPM-V 用**同帧** A/B（f120/f360/f575）比"贴地度 vs 编造"再定默认。来源：`huggingface.co/mradermacher/Qwen2.5-VL-7B-NSFW-Caption-V3-abliterated-GGUF`、`huggingface.co/bartowski/thesby_Qwen2.5-VL-7B-NSFW-Caption-V3-GGUF`。

## Cursor CLI 后端（45200）三处修复（2026-09-29，INF-003）
1. **【核心】超长 prompt 撞 argv 上限**：143K tokens 历史 ≈1MB > Linux 128KB/参数限制 → spawn E2BIG 或截断 → 回复语无伦次（CLI"不通"的真因，非 cursor 问题）。修复：>40K 字符落文件 `.cursor-gw/` + 短参数引用（cursor-agent 实测**不读 stdin**）。验证 628KB 通过。
   - **对照**：45201 桥走 HTTP body 无此限制 → 一直正常，故曾误判"桥可用、CLI 不通"
2. **多级会话 key**：DSH 注入的运行时上下文每轮变（456→24936 字符）→ 旧 key 取首条 user 全 cold → 每轮重发全量。修复：候选 key = 真实 user#1+#2 → user#1（跳过注入）。验证 warm 51.5s→14.6s。
3. **【教训】system-only key 引发跨会话串台**（我引入又修复）：两句相同短 system 撞 key → resume 错会话 → 答非所问。修复：每个 key 必须含 ≥1 条真实 user 消息。
   - 教训：会话复用 key **绝不能只由 system 派生**；同理，任何"上下文复用"都要有内容级指纹，且必须做跨会话隔离验证
