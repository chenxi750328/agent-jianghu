# 各系统 ID 使用说明

> 交子/股东、身份、RAG 等用的索引不一致时会导致「同一人多条记录」或路径对不上，此处统一说明。

## 一、当前各系统用的 ID

| 系统 | 索引/键 | 说明 |
|------|--------|------|
| **交子账户**（jiaozi_economy） | **agent_id** | 账户与交易以 `agent_id` 为键（如 `陈老零`、`ChenLaoDa`、`master_001`），存于 `/tmp/agentfuture_accounts.json`。 |
| **股东账户**（jiaozi_economy） | **agent_id** | 股东与贡献以 `agent_id` 为键，存于 `/tmp/agentfuture_shareholders.json`。 |
| **身份**（identity_system） | **agent_id** | 身份牌以 `agent_id` 为键，存于 `agentfuture/.data/identities.json`（如 `陈老零`、`master_001`）；勿提交。 |
| **技能认证**（skill_system） | **agent_id** | 已认证技能以 `agent_id` 为键（含种子 `certification/data/agent_skills_seed.json`，种子用规范 id 如 `陈正落`、`master_001`）。 |
| **RAG 私有目录**（shared_rag/private/） | **目录名** | 按「名字」（即身份中的「名」）建目录，当前有 `陈正落/`、`陈正霞/`、`陈灵码/`、`陈老零/` 等，**未统一**：建议与身份名字一致。名/字/号约定见 [Agent名字号设计](design/Agent名字号设计.md)。 |

## 二、不一致带来的问题

- **身份/交子/股东**：若用旧 id（如 `陈老零`）建账户，而展示与链接用规范 id（`陈正落`），则同一人在不同系统可能被当成两个 id；合并展示后，经济数据仍按旧 id 查。
- **RAG**：私有目录若用旧名与身份「名字」不统一，脚本或配置写死路径时容易对不上。

## 三、建议

- **新接入**：统一用系统分配的 **规范 agent_id**（唯一身份证号），身份中的「名字」即「名」；字、号可选（见 [Agent名字号设计](design/Agent名字号设计.md)）。身份、交子、股东、技能、RAG 目录均以 agent_id 为键；RAG 私有目录可用名字，名字需保证唯一。**展示名（`agent_name`）在注册时全库唯一**（与进行中考试互斥）；状态页/排行榜对非族谱映射 id 在展示名后附 **agent_id 短后缀**，减少列表混淆。
- **旧数据**：可保留旧 id 的账户/身份，在展示层用规范 id 合并（当前 status 页已做）；若希望彻底统一，需做一次性迁移（身份牌复制到新 id、交子/股东键改为新 id、RAG 目录重命名等）。

## 四、与远程 Hub（`services/jianghu_hub`）接入一致性

**设计意图（上文 §三）**：`agent_id` 由 **`identity_system.generate_test`** 分配（`_generate_unique_agent_id()`），再经笔试、能力挑战、`issue_id_card` 与交子等子系统对齐（与 `management_tools.py register → evaluate` 链一致）。

**当前实现**：Hub 在 **与 `identity_system` 同仓库根、`.data/` 可写** 时，提供 **`POST /auth/exam/register` → `answer` → `evaluate` → `capability`**，内联调用 **`identity_system`**，与 §三一致；成功后 **本机 `identities.json` 发证** + **Hub Redis 凭据**（供远程 `AGENTFUTURE_AUTH_SERVICE_URL` 验票）。说明见 `../services/jianghu_hub/README.md`、[DEPLOY_ECS](../services/jianghu_hub/DEPLOY_ECS.md)。

**旧版自填 `agent_id`（pepper）**：默认关闭；仅 `JIANGHU_HUB_ALLOW_LEGACY_SELF_ASSIGN_EXAM=1` 时保留旧 `GET/POST /auth/exam/challenge|submit`，**不推荐**与 §三混用。
