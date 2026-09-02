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

## Cursor CLI 集成（本次会话建立）
- cursor-agent：/home/cx/.local/bin/cursor-agent → versions/2026.08.11-e8db854（真实二进制）
- API key：/home/cx/dptest/.cursor-api-key（crsr_ 开头，0600，**绝不可提交 git**）
- 包装脚本：/home/cx/dptest/cursor-agent.sh（HOME/XDG 重定向 + key 注入 + -p --trust -f）
- **cursor-gateway.js**：OpenAI 兼容网关，127.0.0.1:45200，包 cursor-agent 转 SSE
  - 流式关键点：assistant 事件分片有 timestamp_ms（增量），最后完整重发无 timestamp_ms → 只发有 ts 的，result.result 权威兜底
  - thinking delta → reasoning_content
- DSH 注册：~/.dsh/settings.yaml → llm-pi-ai.providers.cursor（9 模型，api: openai-completions，baseURL http://127.0.0.1:45200/v1）
- DSH 机制：LLM 层 = ctx.llm + adapter 插件；dsh-llm-pi-ai 通过 settings 段动态注册 route（installSettingsSection）
- 账户可用模型：cursor-grok-4.6 系列 / composer-2.5 / kimi-k3 / glm-5.2 / auto

## 限制与坑
- Cursor provider 下 DSH 工具链不执行（cursor-agent 自管工具，DSH 只拿到文本）
- 每请求 spawn 一个 cursor-agent 进程（约 7s 含 prefill 开销），无会话保持（可用 --resume/--continue 改进）
- 网关需常驻；机器重启后要手动拉起（无 systemd unit，待办）
- 备份：~/.dsh/settings.yaml.bak-20260902-113401

## 待办
- [ ] cursor-gateway 常驻化（systemd user unit）
- [ ] git 提交 dptest 内容（范围/身份待用户确认；排除 .cursor-api-key/.cursorhome/.cursorcfg）
- [ ] 可选：--resume 会话保持、多请求排队
