# 代码变更记录 — 2026-05-24

## bridge.js (新增 +58/-4)

**原始 commit**: 149cede (07:45) — 新建 436 行
**后续变更**:
1. `BRIDGE_TASK_MAX_UTF8_BYTES: 12KB → 128KB` — 消除 overflow 截断导致 AG 收不到完整 context
2. 新增 `enqueueSpawn()` — 并发队列，MAX_CONCURRENT_SPAWNS=2，防止 36 个 openclaw 子进程同时启动塞爆 gateway session pool
3. `/health` GET endpoint — watchdog 健康检查改用 GET，不再用 POST /spawn 空 payload（返回 400）
4. `chown cx:cx` — 文件权限修复

## dispatcher.js (新增 +2/-2)

**原始 commit**: 149cede (07:45) — 新建 439 行
**后续变更**:
1. 移除 E2BIG 截断保护逻辑 — engine 端已做截断

## engine.js (git 外维护)

**今天变更**:
1. `scanFeaturesLoop()` — 自动扫描 planning features 并入队
2. 分层 agent 分配 — cursor-agent×2 + claude-agent×1
3. 批量上限 MAX_PER_CYCLE=3
4. Stage complete 后自动回写 feature status 到 workflow:features

## status.js (git 外维护)

**今天变更**:
1. `kanbanBadge` 加 `origin: 'FEATURE'/'OR'` 区分
2. 新增 `.kb-badge--is-or` CSS 类（黄色徽标）

## 新增模块

- **deploy/systemd/** — dev/staging/prod 三环境分离 service 文件
- **AGENTS.md 铁律 7/8/9** — 禁止裸奔部署、CI 全覆盖、代码修改归属
