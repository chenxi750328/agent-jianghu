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
- **会话保持**：DSH会话 → cursor chatId 映射，持久化 `~/.dsh/cursor-gateway-state.json`（LRU 100/7天）
- **会话 key** = sha1(system+首条user+model)；warm 轮 `--resume chatId` + 只发最后条 user（增量）
- **实测**：cold 28.2s → warm 11.8s（-58%），上下文延续
- **记忆分工**：对话历史 = DSH 会话层（~/.dsh/sessions）；长期记忆 = AG preset 机制
  （MEMORY.md，AG 自己读写）；网关只做 KV/会话复用
- cursor-agent.sh 已支持绝对路径解析（systemd PATH 不含 ~/.local/bin 的坑）
- 流式关键点：assistant 事件三种形态（独立分片/累积分片/完整重发），**前缀去重**统一处理

## 限制与坑
- Cursor provider 下 DSH 工具链不执行（cursor-agent 自管工具，DSH 只拿到文本）
- 每请求 spawn 一个 cursor-agent 进程（约 7s 含 prefill 开销），无会话保持（可用 --resume/--continue 改进）
- 网关需常驻；机器重启后要手动拉起（无 systemd unit，待办）
- 备份：~/.dsh/settings.yaml.bak-20260902-113401

## 本路实况（2026-09-02 本会话核对）
- 不是 Cursor 侧「流式持久会话」。分层是：DSH 会话持久 + 每轮 SSE；Cursor 侧 `-p` 一次性进程。
- 活进程：`dsh web` :3080、`cursor-gateway.js` :45200；本轮 `cursor-agent -p --output-format stream-json --stream-partial-output --model cursor-grok-4.6-xhigh`，无 `--resume`。
- 历史连续性靠 DSH 把 messages 展平进 prompt（整段对话在 argv 里），外加 `memory/MEMORY.md`；cursor-agent chatId 不跨轮。
- 流式两跳：stream-json NDJSON → 网关 OpenAI SSE → DSH `ctx.llm.stream` / BlockAssembler → Web。
- 分片与 `result.result` 不一致时网关会再 append 全文 delta，GUI 可能出现回复重复。

## 待办
- [ ] cursor-gateway 常驻化（systemd user unit）
- [ ] git 提交 dptest 内容（范围/身份待用户确认；排除 .cursor-api-key/.cursorhome/.cursorcfg）
- [ ] 可选：--resume 会话保持、多请求排队

## Git 基建（2026-09-02 修正/确认）
- /home/cx 大仓 git root；.git 曾混有 49 个 root 遗留文件（HEAD/COMMIT_EDITMSG 等），已 sudo chown cx:cx 修复
- 大仓 post-commit hook = AgentFuture Bot 自动双推（GitHub origin + Gitee）；GitHub 推送易超时/被拒（远端领先需先 fetch）
- vcompany 仓独立于大仓；vcompany-commit.sh 已支持 --repo <path> 与 --as chenxiaojiu
- vcompany-git-authors.json 已注册 陈小九 <chenxiaojiu@vcompany.local>（roles: syseng 借激活位）
- 首次提交 INF-003：vcompany 仓 246967e（syseng 身份）、大仓 098336ccc4（陈小九身份，未推远端）
