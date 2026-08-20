/**
 * Workflow board — feature×flow dual-view matrix + kanban swimlanes + event ingest + editable prompts.
 * Single HTTP server, no extra deps.
 */

/*
 * ── 领域数据模型（MVP） ─────────────────────────────────────────────
 *
 * OR（需求卡片 / 本轮输入）
 *   - 每条通过看板提交的「业务需求」即一次 OR。
 *   - OR 与客户可选的「OR 锚点」(orAnchor) 绑定：同一锚点在存在运行中的工作流时会拒绝重复入队，
 *     语义上视作「同一个 OR」尚未结束。
 *   - feat-91：请求体可带 `sourceDedupKey`（或 `channelDedupKey`）；在未显式传 `orAnchor` 时映射为合成锚点
 *     `SRC-{sha256 前缀}`，与多渠道 `externalKey` 生成的键对齐，避免重复投递产生多条活跃 OR。
 *
 * 特性（Feature）
 *   - 产品视角的一行条目，存放在 Redis `workflow:features`。
 *   - OR → 特性：提交时可显式传 `featureId`，或留空则由服务端根据正文与特性名的 **简单关键词包含匹配** 推断并写入 FIFO → run 的 `featureId`。
 *
 * 工作流（Workflow / run）
 *   - 引擎按规则 JSON 将 Stream 事件匹配为一次 **run**（随机 runId），状态在 `workflow:run:{runId}:status`，索引在 `workflow:runs`（RUN_INDEX_KEY）。
 *   - 特性 → 工作流：MVP 下 **一个特性在同一时期可对应 0..N 个历史 run**；通过 run 哈希上的 `featureId` 与特性 id 关联。
 *   - 同一特性在 **已有运行中 run**（见 `workflow:feat:{id}:activeRun`）时，新的匹配入队会被拒绝，避免重复触发开发流程。
 *
 * 工作流阶段
 *   - **串行链**（当前 MVP）：`rule.stages[]` 顺序执行，同一时刻只有一个阶段在处理。
 *   - 每阶段 = 阶段名 + 负责 AG（agent）+ action；run 的 `currentStage` 与规则表推导出的 `stageAgent` 反映当前节点。
 *
 * OR 提交 → 自动触发（与 engine.js 配合）
 *   - `POST /api/events`：Redis MULTI 内 `XADD` 到 Stream，并在 **同一事务** 内向 `workflow:event_bind_fifo` 做若干次 LPUSH
 *    （次数 = max(1, 匹配到的规则数)；无匹配时走内联 FALLBACK_RULE，等价于 1 次绑定）。
 *   - engine `streamLoop` 消费事件：匹配规则 → `status.initRun` → …；matchCount===0 时由本服务在 ingestion 侧直接 `initRun`+
 *    首阶段入队，`streamLoop` 仅 ACK Stream。`initRun` 对每个新 run RPOP FIFO 读出绑定，写入 featureId/orAnchor/traceId。
 *   - **Vitest 合成载荷（feat-55）**：`source=vitest` 且无法从正文推断 `featureId` 时，须至少提供 `orAnchor` 或 `traceId`；否则 400，错误文案含 `vitest-correlation-v1`。
 */

import http from 'node:http';
import { URL, fileURLToPath } from 'node:url';
import path from 'node:path';
import fs from 'node:fs/promises';
import { createHash, randomUUID } from 'node:crypto';
import {
  generateFeaturesForOrTriageRun,
  isOrTriageFeatureSourceWorkflow,
  bumpFeatureCounterIfBehind,
} from './feature-generator.js';
import { attachRevisionToSnapshot, nextRevisionFromSnapshotString } from './stage-outputs-hydrate.js';
import { emitWorkflowTraceV1 } from './workflow-trace-log.js';
import {
  ISSUE_BY_GIT_URL_HASH_KEY,
  upsertGithubIssueIntoRedis,
  removeGithubIssueByUrl,
  verifyGithubWebhookSignature,
  scheduleGithubIssuesPoll,
  reconcileIssueOrIndexSets,
} from './issue-service.js';
import { getBaselinePipelineHealth } from './baseline-data-pipeline.js';
import {
  dispatchControlledExperimentPair,
  getLastExperimentDispatch,
} from './control-experiment-dispatcher.js';
import {
  buildUtilizationDailyCsv,
  getUtilizationDashboardSummary,
  recordUtilizationSample,
} from './utilization-saturation-dashboard.js';
import {
  agProfileDimensionCompletion,
  AG_PROFILE_FEATURE_ID,
  diffAgProfileRevisions,
  getAgProfile,
  getAgProfileHistory,
  putAgProfile,
  sanitizeAgentProfileId,
} from './ag-profile.js';
import {
  confirmRecycle,
  getIdleCandidates,
  getRecycledAgents,
  getRecycleConfig,
  patchRecycleConfig,
} from './idle-model-recycler.js';
import { appendAuditTrail, readAuditTrail } from './audit-trail.js';
import {
  buildChannelSourceDedupKey,
  extractUrlVerificationChallenge,
  listRecentChannelIngests,
  normalizeChannelPayload,
  persistChannelIngest,
} from './channel-adapter.js';
import {
  applyTimerMergeWindow,
  buildTimerMergeSourceKey,
  clampMergeWindowMs,
} from './timer-merge-window.js';
import {
  buildImCanonicalFeishu,
  buildImCanonicalSlackEvent,
  buildImCanonicalSlackSlash,
  buildImOrTextFromFeishu,
  buildImOrTextFromSlackEvent,
  buildImOrTextFromSlackSlash,
  forwardToWorkflowViaHttp,
  parseSlackSlashCommand,
  verifyFeishuWebhook,
  verifySlackWebhook,
} from './im-trigger.js';
import {
  BUDGET_REDLINES_KEY,
  getTokenUsageDetailSince,
  getTokenUsageSummaryMultiDay,
  isBudgetFrozen,
  parseBudgetRedlines,
} from './token-audit.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/** matchCount===0 时走此内联定义，不写 /rules/，避免与普通规则重复装载 */
const FALLBACK_RULE = {
  id: 'or_triage',
  name: 'OR需求澄清',
  // agentId 须与 openclaw agents.list 注册 id 一致（旧 claude-agent/cursor-agent 已不在 list）
  stages: [
    { name: '需求评审', agent: 'chenfangjin', action: 'review_or' },
    { name: '需求分析', agent: 'chenzhengfei', action: 'clarify_or' },
    { name: '设计拆解', agent: 'chenzhengchang', action: 'design_breakdown' },
    { name: '方案评审', agent: 'chenzhenggu', action: 'review_design' },
  ],
  escalation: { max_retries: 3, timeout_seconds: 300, alert_to: 'feishu' },
};

// ── Feature matrix (editable via API) ──
const FEATURES_KEY = 'workflow:features';
const defaultFeatures = [];
/** Redis INCR，用于 POST /api/features 生成 feat-{序号} id */
const FEATURE_COUNTER_KEY = 'workflow:feature_counter';
const FEATURE_PHASES = ['设计','实现','测试','评审','发布'];
const FEATURE_STATUSES = ['规划中', '已生成', '开发中', '测试中', '已交付'];

const RUN_INDEX_KEY = 'workflow:runs';
/** Vitest 缺省 featureId 时的入站关联键校验（与 OR 规则 `linkedFeatureId: feat-55` 对齐） */
export const VITEST_CORRELATION_RULE_ID = 'vitest-correlation-v1';
/** 与 engine 消费顺序一致：MULTI 内 XADD 之后 LPUSH，initRun 内 RPOP（FIFO） */
const EVENT_BIND_FIFO = 'workflow:event_bind_fifo';
/** fallback 路径未填写 orAnchor 且未传 sourceDedupKey 时分配 OR-{序号}（Redis INCR）；否则 feat-91 用 SRC-{hash} 作合成锚点 */
const OR_COUNTER_KEY = 'workflow:or_counter';

/** Pilot Issue（feat-3/4）；键名见 docs/system-design-issues.md §3 */
const ISSUE_COUNTER_KEY = 'workflow:issue_counter';
const ISSUE_INDEX_KEY = 'workflow:issue_index';
/** POST /api/issues 幂等键 → issueId，TTL 24h */
const ISSUE_IDEMPOTENCY_PREFIX = 'workflow:issue:idempot:';

/** @param {string} issueId */
function issueRedisKey(issueId) {
  const s = sanitizeSegment(issueId, 120);
  return s ? `workflow:issue:${s}` : '';
}

/**
 * @param {Record<string, string>} h
 * @returns {ReturnType<ObjectConstructor> | null}
 */
function issueFromHash(h) {
  if (!h || typeof h !== 'object' || !String(h.issueId || '').trim()) return null;
  /** @type {string[]} */
  let linkedORs = [];
  try {
    const p = JSON.parse(String(h.linkedORs || '[]'));
    linkedORs = Array.isArray(p) ? p.map((x) => String(x ?? '').trim()).filter(Boolean) : [];
  } catch {
    linkedORs = [];
  }
  const gsa = String(h.gitIssueSyncAt ?? '').trim();
  return {
    issueId: String(h.issueId),
    title: String(h.title || ''),
    status: String(h.status || 'open'),
    source: String(h.source || 'manual'),
    gitIssueUrl: String(h.gitIssueUrl || ''),
    gitIssueSyncAt: gsa || null,
    linkedORs,
    linkedORCount: linkedORs.length,
    createdAt: String(h.createdAt || ''),
    updatedAt: String(h.updatedAt || ''),
    body: String(h.body ?? ''),
    priority: String(h.priority ?? '').trim(),
  };
}

/**
 * @param {import('ioredis').default} redis
 * @param {URL} url
 */
async function listIssuesForApi(redis, url) {
  const sp = url.searchParams;
  const statusFilter = String(sp.get('status') || '').trim().toLowerCase();
  const sourceFilter = String(sp.get('source') || '').trim().toLowerCase();
  let limit = Number.parseInt(String(sp.get('limit') ?? '50'), 10);
  let offset = Number.parseInt(String(sp.get('offset') ?? '0'), 10);
  const sort = String(sp.get('sort') || 'updated_desc').trim().toLowerCase();

  if (!Number.isFinite(limit) || limit < 1 || limit > 200) {
    throw new Error('invalid query: limit');
  }
  if (!Number.isFinite(offset) || offset < 0) {
    throw new Error('invalid query: offset');
  }
  if (statusFilter && !['open', 'closed'].includes(statusFilter)) throw new Error('invalid query: status');
  if (sourceFilter && !['manual', 'git'].includes(sourceFilter)) throw new Error('invalid query: source');
  if (!['updated_desc', 'updated_asc', 'created_desc'].includes(sort)) throw new Error('invalid query: sort');

  /** @type {string[]} */
  let idOrder = [];
  if (sort === 'updated_asc') {
    idOrder = await redis.zrange(ISSUE_INDEX_KEY, 0, -1);
  } else {
    idOrder = await redis.zrevrange(ISSUE_INDEX_KEY, 0, -1);
  }

  /** @type {Record<string, Record<string, string>>} */
  const byId = {};
  if (idOrder.length) {
    const pipe = redis.pipeline();
    for (const id of idOrder) pipe.hgetall(issueRedisKey(String(id)));
    const rows = await pipe.exec();
    for (let i = 0; i < idOrder.length; i++) {
      const cell = rows && rows[i] ? rows[i][1] : null;
      if (cell && typeof cell === 'object') byId[String(idOrder[i])] = /** @type {Record<string, string>} */(cell);
    }
  }

  /** @type {any[]} */
  let ordered = [];
  for (const id of idOrder) {
    const iss = issueFromHash(byId[id] || {});
    if (!iss) continue;
    ordered.push(iss);
  }

  if (sort === 'created_desc') {
    ordered = ordered.slice().sort(
      (a, b) => (Date.parse(b.createdAt) || 0) - (Date.parse(a.createdAt) || 0),
    );
  }

  const filtered = ordered.filter((it) => {
    if (statusFilter && String(it.status).toLowerCase() !== statusFilter) return false;
    if (sourceFilter && String(it.source).toLowerCase() !== sourceFilter) return false;
    return true;
  });

  const total = filtered.length;
  const page = filtered.slice(offset, offset + limit);
  return { ok: true, total, items: page };
}

/**
 * Pilot feat-4：手动创建必填 title + description（body）不少于 10 字（对齐验收）。
 * feat-6：幂等键 + OR↔issue 反向索引（与 issue-service 共用 reconcile）。
 * @param {import('ioredis').default} redis
 * @param {Record<string, unknown>} bodyObj
 * @param {string} [idempotencyKey]
 */
async function redisCreateIssue(redis, bodyObj, idempotencyKey) {
  const idk = String(idempotencyKey || '').trim();
  let idemRedisKey = '';
  if (idk) {
    const h = createHash('sha256').update(idk, 'utf8').digest('hex').slice(0, 48);
    idemRedisKey = `${ISSUE_IDEMPOTENCY_PREFIX}${h}`;
    const existingId = await redis.get(idemRedisKey);
    if (existingId) {
      const ik0 = issueRedisKey(String(existingId));
      if (ik0) {
        const snap0 = await redis.hgetall(ik0);
        const replay = issueFromHash(snap0);
        if (replay) return { ...replay, idempotentReplay: true };
      }
    }
  }

  const rawTitle = String(bodyObj.title ?? '').trim();
  const rawBody = String(bodyObj.body ?? bodyObj.description ?? '').trim();
  const title = rawTitle.slice(0, 500);
  if (!title) {
    throw new Error('title required');
  }
  if (rawBody.length < 10) {
    throw new Error('description must be at least 10 characters');
  }

  /** @type {string[]} */
  let linkedORs = [];
  if (bodyObj.linkedORs !== undefined && bodyObj.linkedORs !== null) {
    if (!Array.isArray(bodyObj.linkedORs)) throw new Error('linkedORs must be an array');
    linkedORs = bodyObj.linkedORs.map((x) => sanitizeSegment(String(x ?? ''), 160)).filter(Boolean);
  }

  let status = String(bodyObj.status ?? 'open').trim().toLowerCase();
  if (!['open', 'closed'].includes(status)) throw new Error('invalid status');

  let source = String(bodyObj.source ?? 'manual').trim().toLowerCase();
  if (!['manual', 'git'].includes(source)) throw new Error('invalid source');

  const nowIso = new Date().toISOString();
  const n = await redis.incr(ISSUE_COUNTER_KEY);
  const issueId = `ISSUE-${n}`;
  const ik = issueRedisKey(issueId);
  if (!ik) throw new Error('invalid issue id');

  const bodyStored = rawBody.slice(0, 50000);

  const multi = redis.multi();
  multi.hset(ik, {
    issueId,
    title,
    status,
    source,
    gitIssueUrl: '',
    gitIssueSyncAt: '',
    linkedORs: JSON.stringify(linkedORs),
    priority: '',
    createdAt: nowIso,
    updatedAt: nowIso,
    body: bodyStored,
  });
  multi.zadd(ISSUE_INDEX_KEY, Date.parse(nowIso) || Date.now(), issueId);
  const execRes = await multi.exec();
  if (!execRes) throw new Error('redis MULTI exec returned null');
  for (const row of execRes) {
    if (row[0]) throw row[0];
  }

  await reconcileIssueOrIndexSets(redis, issueId, [], linkedORs);
  if (idemRedisKey) await redis.setex(idemRedisKey, 86400, issueId);

  const snap = await redis.hgetall(ik);
  const issue = issueFromHash(snap);
  if (!issue) throw new Error('issue persist failed');
  return issue;
}

/** @param {any[]} featuresList @param {string} pid */
function featureTitleById(featuresList, pid) {
  const id = String(pid || '').trim();
  if (!id) return '';
  const x = featuresList.find((f) => f && f.id === id);
  return x ? String(x.name || x.id || '').trim() : '';
}

/**
 * feat-6：看板 DTO — Feature 蓝 / SR 灰 + OR 来源 + 父特性摘要（供 JSON 与卡片渲染）
 * @param {Record<string, unknown>} feat
 * @param {any[]} runs
 * @param {any[]} allFeatures
 */
function buildKanbanBadge(feat, runs, allFeatures) {
  const f = feat && typeof feat === 'object' ? feat : {};
  const parentId = String(f.parentFeatureId || f.parentFeature || '').trim();
  const kind = String(f.kind || f.type || '').trim().toUpperCase();
  const isSr = Boolean(parentId) || kind === 'SR';
  const cardType = isSr ? 'sr' : 'feature';
  const tint = isSr ? 'gray' : 'blue';
  const run0 = Array.isArray(runs) && runs.length ? runs[0] : null;
  const orSource = run0 ? String(run0.orAnchor || run0.workflowId || '').trim() : '';
  const tt = run0 ? String(run0.triggerText || '').trim() : '';
  const baseTitle = String(f.name || f.title || f.id || '').trim();
  let summary = baseTitle;
  if (tt) {
    const ttShort = tt.length > 100 ? `${tt.slice(0, 100)}…` : tt;
    summary = `${baseTitle} · ${ttShort}`.slice(0, 220);
  }
  const parentFeatureLabel = parentId ? (featureTitleById(allFeatures, parentId) || parentId) : '';
  return {
    cardType,
    tint,
    origin: 'FEATURE',
    orSource: orSource || null,
    parentFeatureId: parentId || null,
    parentFeatureLabel: parentFeatureLabel || null,
    summary,
  };
}

function issueOrListRedisKey(orAnchor) {
  const s = sanitizeSegment(orAnchor, 120);
  return s ? `workflow:issue:or:${s}` : '';
}

/**
 * @param {import('ioredis').default} redis
 * @param {string} issueIdRaw
 * @param {Record<string, unknown>} bodyObj
 */
async function redisPatchIssue(redis, issueIdRaw, bodyObj) {
  const issueId = sanitizeSegment(String(issueIdRaw), 120);
  const ik = issueRedisKey(issueId);
  if (!ik) throw new Error('invalid issue id');
  const prevSnap = await redis.hgetall(ik);
  if (!prevSnap?.issueId) throw new Error('not found');
  const prevIss = issueFromHash(prevSnap);
  if (!prevIss) throw new Error('not found');

  const prevLinked = prevIss.linkedORs || [];

  let title = prevIss.title;
  if (bodyObj.title !== undefined) {
    const t = String(bodyObj.title ?? '').trim().slice(0, 500);
    if (!t) throw new Error('title required');
    title = t;
  }

  let bodyStored = prevIss.body;
  if (bodyObj.body !== undefined || bodyObj.description !== undefined) {
    const rawB = String(bodyObj.body ?? bodyObj.description ?? '').trim();
    if (rawB.length < 10) throw new Error('description must be at least 10 characters');
    bodyStored = rawB.slice(0, 50000);
  }

  let status = String(prevIss.status || 'open').toLowerCase();
  if (bodyObj.status !== undefined) {
    const st = String(bodyObj.status ?? '').trim().toLowerCase();
    if (!['open', 'closed'].includes(st)) throw new Error('invalid status');
    status = st;
  }

  /** @type {string[]} */
  let nextLinked = prevLinked.slice();
  if (bodyObj.linkedORs !== undefined && bodyObj.linkedORs !== null) {
    if (!Array.isArray(bodyObj.linkedORs)) throw new Error('linkedORs must be an array');
    nextLinked = bodyObj.linkedORs.map((x) => sanitizeSegment(String(x ?? ''), 160)).filter(Boolean);
  } else {
    const add = Array.isArray(bodyObj.linkedORsAdd) ? bodyObj.linkedORsAdd : [];
    const rem = Array.isArray(bodyObj.linkedORsRemove) ? bodyObj.linkedORsRemove : [];
    const addSet = add.map((x) => sanitizeSegment(String(x ?? ''), 160)).filter(Boolean);
    const remSet = new Set(rem.map((x) => sanitizeSegment(String(x ?? ''), 160)).filter(Boolean));
    nextLinked = [...new Set([...nextLinked.filter((x) => !remSet.has(x)), ...addSet])];
  }

  const nowIso = new Date().toISOString();
  const sortScore = Date.parse(nowIso) || Date.now();

  const multi = redis.multi();
  multi.hset(ik, {
    issueId,
    title,
    status,
    body: bodyStored,
    linkedORs: JSON.stringify(nextLinked),
    updatedAt: nowIso,
  });
  multi.zadd(ISSUE_INDEX_KEY, sortScore, issueId);
  const execRes = await multi.exec();
  if (!execRes) throw new Error('redis MULTI exec returned null');
  for (const row of execRes) if (row[0]) throw row[0];

  await reconcileIssueOrIndexSets(redis, issueId, prevLinked, nextLinked);

  const snap = await redis.hgetall(ik);
  const issue = issueFromHash(snap);
  if (!issue) throw new Error('issue persist failed');
  return issue;
}

/**
 * @param {import('ioredis').default} redis
 * @param {string} issueIdRaw
 */
async function redisDeleteIssue(redis, issueIdRaw) {
  const issueId = sanitizeSegment(String(issueIdRaw), 120);
  const ik = issueRedisKey(issueId);
  if (!ik) throw new Error('invalid issue id');
  const snap = await redis.hgetall(ik);
  if (!snap?.issueId) throw new Error('not found');
  const iss = issueFromHash(snap);
  const linked = iss?.linkedORs ?? [];
  const gitUrl = String(snap.gitIssueUrl || '').trim();

  const pipe = redis.pipeline();
  pipe.del(ik);
  pipe.zrem(ISSUE_INDEX_KEY, issueId);
  if (gitUrl) pipe.hdel(ISSUE_BY_GIT_URL_HASH_KEY, gitUrl);
  const r = await pipe.exec();
  if (!r) throw new Error('redis pipeline exec returned null');
  for (const row of r) if (row[0]) throw row[0];

  await reconcileIssueOrIndexSets(redis, issueId, linked, []);
}

/** feat-87：从请求头取操作者标识（看板 / 脚本可传 `x-actor-id`） */
function actorFromReq(req) {
  return (
    String(req.headers['x-actor-id'] || req.headers['x-operator'] || '').trim().slice(0, 80) || 'anonymous'
  );
}

/**
 * feat-87：PUT `/api/features` 全量替换时，对变更行写 CREATE/UPDATE/DELETE 审计事件。
 * @param {import('ioredis').default} redis
 * @param {import('http').IncomingMessage} req
 * @param {unknown[]} nextArr
 */
async function diffAndAuditFeatureCatalogReplace(redis, req, nextArr) {
  const actor = actorFromReq(req);
  let prevArr = [];
  try {
    const fraw = await redis.get(FEATURES_KEY);
    if (fraw) {
      const parsed = JSON.parse(fraw);
      prevArr = Array.isArray(parsed) ? parsed : [];
    }
  } catch {
    prevArr = [];
  }
  /** @type {Map<string, Record<string, unknown>>} */
  const prevMap = new Map();
  for (const x of prevArr) {
    if (x && typeof x === 'object' && String(/** @type {any} */ (x).id || '').trim()) {
      prevMap.set(String(/** @type {any} */ (x).id), /** @type {Record<string, unknown>} */ (x));
    }
  }
  /** @type {Map<string, Record<string, unknown>>} */
  const nextMap = new Map();
  for (const x of nextArr) {
    if (x && typeof x === 'object' && String(/** @type {any} */ (x).id || '').trim()) {
      nextMap.set(String(/** @type {any} */ (x).id), /** @type {Record<string, unknown>} */ (x));
    }
  }
  const allIds = new Set([...prevMap.keys(), ...nextMap.keys()]);
  for (const id of allIds) {
    const o = prevMap.get(id);
    const n = nextMap.get(id);
    try {
      if (n && !o) {
        await appendAuditTrail(redis, {
          entityType: 'feature',
          entityId: id,
          action: 'CREATE',
          actor,
          meta: { source: 'PUT /api/features', note: 'catalog row added' },
        });
      } else if (o && !n) {
        await appendAuditTrail(redis, {
          entityType: 'feature',
          entityId: id,
          action: 'DELETE',
          actor,
          meta: { source: 'PUT /api/features', note: 'catalog row removed' },
        });
      } else if (o && n && JSON.stringify(o) !== JSON.stringify(n)) {
        await appendAuditTrail(redis, {
          entityType: 'feature',
          entityId: id,
          action: 'UPDATE',
          actor,
          meta: { source: 'PUT /api/features' },
        });
      }
    } catch (e) {
      console.error('[audit-trail] feature catalog diff', id, e.message || e);
    }
  }
}

function envStr(name, fallback) {
  const v = process.env[name];
  return v === undefined || v === '' ? fallback : v;
}

const RULES_DIR = envStr('WORKFLOW_RULES_DIR', path.join(__dirname, 'rules'));
/** 与 engine.startEngine 默认一致，供 fallback 直接把首阶段塞进队列 */
const STAGE_QUEUE_KEY = envStr('WORKFLOW_STAGE_QUEUE', 'workflow:stage_queue');

/** 与 engine.compileMatcher 等价，用于 ingestion 防抖与前端展示推导 AG */
function compileRuleMatcher(rule) {
  const src = rule.trigger?.source;
  const pat = rule.trigger?.pattern || '';
  let re;
  try {
    re = new RegExp(pat);
  } catch {
    console.error('[status] invalid regex in rule', rule?.id || '?');
    return null;
  }
  return (evt) => evt.source === src && re.test(evt.text || '');
}

let rulesCacheTs = 0;
/** @type {any[]} */
let rulesCacheList = [];

async function loadRulesFromDiskFresh() {
  const rules = [];
  let names = [];
  try {
    names = await fs.readdir(RULES_DIR);
  } catch {
    console.warn('[status] RULES_DIR unreadable:', RULES_DIR);
    return rules;
  }
  for (const n of names) {
    if (!n.endsWith('.json')) continue;
    try {
      const raw = await fs.readFile(path.join(RULES_DIR, n), 'utf8');
      rules.push(JSON.parse(raw));
    } catch {}
  }
  return rules;
}

async function loadRulesCached() {
  const now = Date.now();
  if (rulesCacheTs > 0 && now - rulesCacheTs < 5000) return rulesCacheList;
  rulesCacheList = await loadRulesFromDiskFresh();
  rulesCacheTs = now;
  return rulesCacheList;
}

function buildMatchersFromRules(rules) {
  return rules.flatMap((r) => {
    const match = compileRuleMatcher(r);
    return match ? [{ rule: r, match }] : [];
  });
}

/** @returns {number} 与 engine.streamLoop 中「会为该事件创建的 run」数量一致 */
function countMatchedRules(evt, matchers) {
  let c = 0;
  for (const { rule, match } of matchers) {
    if (!rule.stages?.length) continue;
    if (match(evt)) c++;
  }
  return c;
}

function rulesByWorkflowId(list) {
  /** @type {Record<string, any>} */
  const o = {};
  for (const r of list) {
    if (r && r.id) o[String(r.id)] = r;
  }
  return o;
}

function agentForStage(rule, stageName) {
  if (!rule?.stages?.length) return '';
  const st = String(stageName || '').trim();
  for (const s of rule.stages) {
    if (String(s?.name || '') === st) return String(s.agent || '');
  }
  return '';
}

/** AG id → 看板展示用中文别名（不改变 Redis / 队列中的技术 id） */
function agentLabel(agentId) {
  const map = {
    'claude-agent': '陈正孤',
    'cursor-agent': '陈正飞',
    chenzhengluo: '陈正落',
    chenzhengqiu: '陈正秋',
    chenzhengshui: '陈正水',
    chenzhengxia: '陈正霞',
    chenzhengyu: '陈正与',
    chenzhengchang: '陈正长',
    chenzhengtian: '陈正天',
    chenzhengyi: '陈正一',
    chenzhenggong: '陈正共',
    chenfangjin: '陈方锦',
    'llama-agent': '陈正齐',
  };
  const raw = agentId === undefined || agentId === null ? '' : String(agentId);
  return map[raw] || raw;
}

/** Redis 指针 key 段落（避免空格/注入） */
function sanitizeSegment(s, maxLen) {
  let x = String(s || '').trim();
  x = x.replace(/[\r\n\0]/g, '');
  x = x.replace(/[^a-zA-Z0-9_.:-]/g, '_');
  return x.slice(0, maxLen || 160);
}

function featActiveRedisKey(fid) {
  const s = sanitizeSegment(fid, 80);
  if (!s) return '';
  return `workflow:feat:${s}:activeRun`;
}

function orActiveRedisKey(oa) {
  const s = sanitizeSegment(oa, 120);
  if (!s) return '';
  return `workflow:or:${s}:activeRun`;
}

function runKey(runId) {
  const id = sanitizeSegment(runId, 120);
  return `workflow:run:${id}:status`;
}

async function verifyActivePointer(busyKey) {
  if (!redisRef || !busyKey) return null;
  const rid = await redisRef.get(busyKey);
  if (!rid) return null;
  const snap = await redisRef.hgetall(runKey(String(rid)));
  const st = String(snap.state || '').trim().toLowerCase();
  // accepted/running：引擎在途；draft：OR 锚点/sourceDedupKey 仍占坑（feat-91 防重复起单）
  if (st === 'running' || st === 'accepted' || st === 'draft') return String(rid);
  await redisRef.del(busyKey);
  return null;
}

/** @param {unknown} v */
function metaBool(v, dflt = false) {
  if (v === true || v === 1) return true;
  if (v === false || v === 0) return false;
  const s = String(v ?? '').trim().toLowerCase();
  if (!s) return dflt;
  return s === '1' || s === 'true' || s === 'yes';
}

/** @param {unknown} v */
function metaPositiveInt(v, dflt) {
  const n = Number(v);
  if (Number.isFinite(n) && n >= 1) return Math.floor(n);
  return dflt;
}

function stageOutline(rule) {
  if (!rule?.stages?.length) return '';
  return rule.stages.map((s) =>
    `${s.name}(${s.agent ? agentLabel(String(s.agent)) : '?'})`,
  ).join(' → ');
}

/** @type {import('ioredis').default | null} */
let redisRef = null;
/** @type {Set<import('ws').WebSocket>} */
const wsClients = new Set();

export function attachRedis(redis) { redisRef = redis; }
export function registerWebSocket(ws) {
  wsClients.add(ws);
  ws.on('close', () => wsClients.delete(ws));
  ws.on('error', () => wsClients.delete(ws));
}

function broadcast(obj) {
  const raw = JSON.stringify(obj);
  for (const ws of wsClients) {
    if (ws.readyState === 1) try { ws.send(raw); } catch {}
  }
}

/**
 * 引擎完成各阶段时写入，供 `updateStageProgress` 在完成态下做特性/规则回溯生成。
 * @param {import('ioredis').default} redis
 * @param {string} runId
 * @param {Record<string, unknown>} contextObj
 */
export async function persistRunStageContext(redis, runId, contextObj) {
  if (!redis) return;
  const key = runKey(runId);
  const rid = String(runId || '').trim();
  const [prevRaw, orAnchorRaw, traceIdRaw] = await Promise.all([
    redis.hget(key, 'stageOutputsJson'),
    redis.hget(key, 'orAnchor'),
    redis.hget(key, 'traceId'),
  ]);
  const orAnchor = String(orAnchorRaw || '').trim();
  const traceId = String(traceIdRaw || '').trim();
  const revision = nextRevisionFromSnapshotString(prevRaw);
  const body = attachRevisionToSnapshot(
    contextObj && typeof contextObj === 'object' ? contextObj : {},
    revision,
  );
  try {
    await redis.hset(key, 'stageOutputsJson', JSON.stringify(body));
    emitWorkflowTraceV1({
      op: 'redis_stage_outputs_commit',
      runId: rid,
      orAnchor,
      traceId,
      stage: 'persistRunStageContext',
      ok: true,
      reasonSummary: `revision=${revision}; bytes=${Buffer.byteLength(JSON.stringify(body), 'utf8')}`,
      revision,
    });
  } catch (e) {
    emitWorkflowTraceV1({
      op: 'redis_stage_outputs_commit',
      runId: rid,
      orAnchor,
      traceId,
      stage: 'persistRunStageContext',
      ok: false,
      reasonSummary: String(e?.message || e || 'redis_hset_failed'),
      revision,
    });
    throw e;
  }
}

/**
 * @param {string} runId
 * @param {Record<string, unknown>} meta
 * @returns {{ featureId: string, orAnchor: string, traceId: string, enqueueFirstStage: boolean }}
 */
export async function initRun(runId, meta) {
  if (!redisRef) throw new Error('Redis not attached');
  const key = runKey(runId);
  const t = String(Date.now());
  /** @type {{ featureId?: string, orAnchor?: string, traceId?: string }} */
  let bind = {};
  try {
    const raw = await redisRef.rpop(EVENT_BIND_FIFO);
    if (raw) {
      bind = JSON.parse(raw);
      if (!bind || typeof bind !== 'object') bind = {};
    }
  } catch { bind = {}; }
  const featureId = sanitizeSegment(bind.featureId, 80);
  let orRaw = String(bind.orAnchor ?? '').trim();
  if (Object.prototype.hasOwnProperty.call(meta, 'resolvedOrAnchor')) {
    const m = String(meta.resolvedOrAnchor ?? '').trim();
    if (m) orRaw = m;
  }
  const orAnchor = sanitizeSegment(orRaw, 120);
  const traceId = sanitizeSegment(bind.traceId, 120);

  const autoExecute = metaBool(meta.auto_execute, false);
  const maxIterations = metaPositiveInt(meta.max_iterations, 2);
  const allowCreateChildOr = metaBool(meta.allow_create_child_or, false);

  /** 纯展示：用户触发工作流的原始正文（不参与匹配）；上限与事件入站一致 */
  const triggerText = String(meta.triggerText ?? '').slice(0, 8192);
  const source = String(meta.source ?? '').trim().slice(0, 160);

  /** OR（有 orAnchor）：默认 draft；auto_execute 为真时等同旧版直接 accepted 入队 */
  let initialState;
  if (Object.prototype.hasOwnProperty.call(meta, 'initialState') && String(meta.initialState ?? '').trim()) {
    initialState = String(meta.initialState).trim().toLowerCase();
  } else if (orAnchor) {
    initialState = autoExecute ? 'accepted' : 'draft';
  } else {
    initialState = 'running';
  }

  await redisRef.hset(key, {
    runId,
    workflowId: meta.workflowId,
    name: meta.name || '',
    state: initialState,
    currentStage: meta.currentStage || '',
    stageIndex: String(meta.stageIndex ?? 0),
    updatedAt: t,
    startedAt: t,
    error: '',
    featureId: featureId || '',
    orAnchor: orAnchor || '',
    traceId: traceId || '',
    triggerText,
    source,
    auto_execute: autoExecute ? '1' : '0',
    max_iterations: String(maxIterations),
    allow_create_child_or: allowCreateChildOr ? '1' : '0',
  });
  await redisRef.zadd(RUN_INDEX_KEY, Date.now(), runId);

  // OR 有 orAnchor（含 sourceDedupKey→SRC-*）时 draft 也占 active 指针，避免重复起单（feat-91）
  // 纯 feature 无 or 时仍仅非 draft 占坑
  const occupies = initialState !== 'draft' || Boolean(orAnchor);
  const fk = featureId ? featActiveRedisKey(featureId) : '';
  if (fk && initialState !== 'draft') await redisRef.set(fk, runId);
  const ok = orAnchor ? orActiveRedisKey(orAnchor) : '';
  if (ok && occupies) await redisRef.set(ok, runId);

  const enqueueFirstStage = initialState !== 'draft';

  broadcast({ type: 'run_init', runId, meta: { ...meta, featureId, orAnchor, traceId } });
  return { featureId: featureId || '', orAnchor: orAnchor || '', traceId: traceId || '', enqueueFirstStage };
}

export async function updateStageProgress(runId, patch) {
  if (!redisRef) throw new Error('Redis not attached');
  const key = runKey(runId);
  const flat = {};
  for (const [k, v] of Object.entries(patch)) flat[k] = v === undefined || v === null ? '' : String(v);
  flat.updatedAt = String(Date.now());
  await redisRef.hset(key, flat);
  const snapBefore = await redisRef.hgetall(key);
  const st = String(snapBefore.state || '').trim().toLowerCase();
  let snap = snapBefore;
  if (st === 'completed' && isOrTriageFeatureSourceWorkflow(snapBefore.workflowId)) {
    try {
      await generateFeaturesForOrTriageRun(redisRef, snapBefore, RULES_DIR);
      rulesCacheTs = 0;
      snap = await redisRef.hgetall(key);
    } catch (e) {
      console.error('[status] feature generation failed', runId, e.message || e);
    }
  }
  if (st === 'completed' || st === 'failed') {
    const fid = String(snapBefore.featureId || '').trim();
    const fk = fid ? featActiveRedisKey(fid) : '';
    if (fk) {
      const cur = await redisRef.get(fk);
      if (cur === runId) await redisRef.del(fk);
    }
    const oa = String(snapBefore.orAnchor || '').trim();
    const ok = oa ? orActiveRedisKey(oa) : '';
    if (ok) {
      const cur = await redisRef.get(ok);
      if (cur === runId) await redisRef.del(ok);
    }
  }
  broadcast({ type: 'run_update', runId, status: snap });
}

export async function getRunStatus(runId) {
  if (!redisRef) throw new Error('Redis not attached');
  return redisRef.hgetall(runKey(runId));
}

export async function listRecentRuns(limit = 50) {
  if (!redisRef) throw new Error('Redis not attached');
  const ids = await redisRef.zrevrange(RUN_INDEX_KEY, 0, limit - 1);
  const rows = [];
  for (const id of ids) rows.push(await redisRef.hgetall(runKey(id)));
  return rows;
}

/** 底层 hash.state（技术）→ OR 列表展示用业务语义；不改变 Redis 字段 */
const OR_STATE_MAP = {
  running: 'developing',
  completed: 'delivered',
  failed: 'rejected',
};

/** 将 run hash 中的 JSON 数组字段解析为 string[]（失败则 []） */
function parseStringArrayField(raw) {
  const s = String(raw ?? '').trim();
  if (!s) return [];
  try {
    const p = JSON.parse(s);
    if (!Array.isArray(p)) return [];
    return p.filter((x) => typeof x === 'string');
  } catch {
    return [];
  }
}

/** 扫描 OR 列表：仅含 Redis 中已写入的 orAnchor（fallback 入库前已分配 OR-{序号}） */
async function listOrRuns() {
  if (!redisRef) throw new Error('Redis not attached');
  const keys = await redisRef.keys('workflow:run:*:status');
  /** @type {Array<{orAnchor:string,triggerText:string,runId:string,workflowName:string,state:string,currentStage:string,featureId:string,derivedFeatureIds:string[],startedAt:string,updatedAt:string,workflowId?:string}>} */
  const ors = [];
  for (const key of keys) {
    const data = await redisRef.hgetall(key);
    let runId = String(data.runId || '').trim();
    if (!runId) {
      const m = String(key).match(/^workflow:run:([^:]+):status$/);
      if (m) runId = m[1].trim();
    }
    let oa = String(data.orAnchor || '').trim();
    const stateRaw = String(data.state || '').trim();
    if (!oa) continue;
    const workflowId = String(data.workflowId || '').trim();
    const st = stateRaw.toLowerCase();
    const techState = st === 'completed' || st === 'failed' || st === 'running' || st === 'accepted'
      || st === 'draft' || st === 'approved'
      ? st
      : (st || 'running');
    let orState = OR_STATE_MAP[techState];
    if (orState === undefined) orState = techState;
    if (techState === 'completed' && isOrTriageFeatureSourceWorkflow(workflowId)) orState = 'reviewed';
    const derivedFeatureIds = parseStringArrayField(data.derivedFeatureIds);
    const auto_execute = String(data.auto_execute || '').trim() === '1';
    const max_iterations = metaPositiveInt(data.max_iterations, 2);
    const allow_create_child_or = String(data.allow_create_child_or || '').trim() === '1';
    ors.push({
      orAnchor: oa,
      triggerText: data.triggerText || '',
      runId,
      workflowName: data.name || '',
      workflowId,
      state: techState,
      /** 与 `state` 一致，便于调用方显式读取 OR 技术状态 */
      status: techState,
      orState,
      source: String(data.source || '').trim(),
      currentStage: data.currentStage || '',
      featureId: String(data.featureId || '').trim(),
      derivedFeatureIds,
      startedAt: data.startedAt || '',
      updatedAt: data.updatedAt || '',
      auto_execute,
      max_iterations,
      allow_create_child_or,
    });
  }
  ors.sort((a, b) => Number(b.startedAt || 0) - Number(a.startedAt || 0));
  return ors;
}

/**
 * draft OR → `accepted` 并入队首阶段（供 PATCH /api/ors/:runId）
 * @param {string} runId
 * @param {Record<string, unknown>} bodyObj
 */
async function approveDraftOrRunEnqueue(runId, bodyObj) {
  if (!redisRef) throw new Error('Redis not attached');
  const rid = sanitizeSegment(runId, 120);
  const key = runKey(rid);
  const snap = await redisRef.hgetall(key);
  const r0 = String(snap.runId || rid).trim();
  if (!snap || !r0) {
    const err = new Error('not found');
    /** @type {any} */ (err).httpStatus = 404;
    throw err;
  }
  const oa = String(snap.orAnchor || '').trim();
  if (!oa) throw new Error('run has no orAnchor');
  const st = String(snap.state || '').trim().toLowerCase();
  const want = String(bodyObj.state ?? bodyObj.status ?? '').trim().toLowerCase();
  if (want !== 'approved') throw new Error('expected body { "state": "approved" }');
  if (st !== 'draft') throw new Error(`can only approve from draft (current: ${st || 'empty'})`);

  const wfId = String(snap.workflowId || '').trim();
  const rules = await loadRulesCached();
  const wfMap = rulesByWorkflowId(rules);
  // or_triage 始终用内联 FALLBACK（避免 rules 缓存/派生规则误带旧 agentId）
  let rule = wfId === FALLBACK_RULE.id ? FALLBACK_RULE : wfMap[wfId];
  if (!rule?.stages?.length && wfId === FALLBACK_RULE.id) rule = FALLBACK_RULE;
  if (!rule?.stages?.length) throw new Error('workflow rule not found');

  const busyOr = orActiveRedisKey(oa);
  if (busyOr) {
    const cur = await redisRef.get(busyOr);
    if (cur && String(cur) !== rid) throw new Error('OR anchor busy');
  }

  const fid = String(snap.featureId || '').trim();
  const tr = String(snap.traceId || '').trim();
  const correlationPrimaryKey = fid ? 'featureId' : oa ? 'orAnchor' : tr ? 'traceId' : 'runId';
  const payloadObj = { source: String(snap.source || ''), text: String(snap.triggerText || '') };
  const triggerEvt = {
    source: String(snap.source || 'human_chat'),
    text: String(snap.triggerText || ''),
    raw: { source: snap.source, text: snap.triggerText, payload: payloadObj },
  };
  /** @type {Record<string, unknown>} */
  const fbCtx = {
    triggerEvent: triggerEvt,
    runId: rid,
    correlationPrimaryKey,
  };
  if (fid) fbCtx.featureId = fid;
  if (oa) fbCtx.orAnchor = oa;
  if (tr) fbCtx.traceId = tr;

  const t = String(Date.now());
  await redisRef.hset(key, {
    state: 'accepted',
    currentStage: String(rule.stages[0]?.name || snap.currentStage || ''),
    stageIndex: '0',
    error: '',
    updatedAt: t,
  });

  const fk = fid ? featActiveRedisKey(fid) : '';
  if (fk) await redisRef.set(fk, rid);
  if (busyOr) await redisRef.set(busyOr, rid);

  await redisRef.lpush(STAGE_QUEUE_KEY, JSON.stringify({
    runId: rid,
    workflowId: rule.id,
    workflowName: rule.name || rule.id,
    stageIndex: 0,
    stages: rule.stages,
    context: fbCtx,
    escalation: rule.escalation || {},
  }));

  const snap2 = await redisRef.hgetall(key);
  broadcast({ type: 'run_update', runId: rid, status: snap2 });
  return snap2;
}

function swimlane(state) {
  const s = String(state || '').trim().toLowerCase();
  if (s === 'running' || s === 'accepted') return 'running';
  if (s === 'completed' || s === 'failed') return 'done';
  if (s === 'draft' || s === 'approved') return 'todo';
  return 'todo';
}

/** 正文推断关联特性：特性名或 id 被正文包含（最长匹配优先），最短匹配长度 ≥2 */
function inferFeatureIdFromText(text, features) {
  const list = Array.isArray(features) ? features : [];
  const t = String(text || '').trim().toLowerCase();
  if (!t) return '';
  let bestId = '';
  let bestLen = 0;
  for (const f of list) {
    if (!f || typeof f !== 'object') continue;
    const fid = String(f.id || '').trim();
    const name = String(f.name || '').trim().toLowerCase();
    const idLower = fid.toLowerCase();
    const candidates = [];
    if (name.length >= 2) candidates.push({ needle: name, id: fid });
    if (idLower.length >= 2) candidates.push({ needle: idLower, id: fid });
    for (const { needle, id } of candidates) {
      if (needle && t.includes(needle) && needle.length > bestLen) {
        bestLen = needle.length;
        bestId = id;
      }
    }
  }
  return sanitizeSegment(bestId, 80);
}

/** AG → 成本级别展示（与后端实际计费对齐；未知保守标为待定） */
function agentCostTier(agentId) {
  const raw = String(agentId || '').trim();
  const a = raw.toLowerCase();
  /** @type {'high'|'sub'|'free'|'unknown'} */
  let tier = 'unknown';
  if (a === 'chenzhengtian') tier = 'free';
  else if (a === 'chenzhengchang' || a === 'cursor-agent') tier = 'sub';
  else if (a === 'claude-agent') tier = 'high';
  else if (a === 'llama-agent') tier = 'sub';
  else if (/sonnet|opus/.test(a)) tier = 'high';
  else if (/ollama/.test(a)) tier = 'free';
  else if (/cursor|codex/.test(a)) tier = 'sub';

  const label =
    tier === 'high' ? '💰高' :
      tier === 'sub' ? '💳订阅' :
        tier === 'free' ? '🆓免费' :
          '📌待定';
  return { tier, label, agent: raw };
}

/**
 * MVP 串行链路的阶段完成情况 + 成本标签。
 * @returns {{ executionMode:'serial', stages: Array<{name:string,agent:string,status:string,costLabel:string}>, costSummary:string }}
 */
function deriveStagesDetail(rule, run) {
  const stages = rule?.stages || [];
  const n = stages.length;
  const idx = Number(run.stageIndex ?? 0);
  const state = String(run.state || '').trim().toLowerCase();
  /** @type {Array<{name:string,agent:string,status:string,costLabel:string}>} */
  const rows = [];
  const tiers = [];
  for (let i = 0; i < n; i++) {
    const st = stages[i];
    const agentRaw = String(st?.agent || '');
    const { label } = agentCostTier(agentRaw);
    tiers.push(label);

    let status = 'pending';
    if (state === 'completed') {
      status = 'done';
    } else if (state === 'failed') {
      if (i < idx) status = 'done';
      else if (i === idx) status = 'failed';
      else status = 'pending';
    } else if (state === 'accepted' || state === 'draft' || state === 'approved') {
      status = 'pending';
    } else {
      if (i < idx) status = 'done';
      else if (i === idx) status = 'running';
      else status = 'pending';
    }
    rows.push({
      name: String(st?.name || ''),
      agent: agentLabel(agentRaw),
      status,
      costLabel: label,
    });
  }
  const order = ['💰高', '💳订阅', '🆓免费', '📌待定'];
  const seen = new Set();
  let costSummary = '';
  for (const o of order) {
    if (tiers.includes(o) && !seen.has(o)) {
      seen.add(o);
      costSummary += (costSummary ? ' · ' : '') + o;
    }
  }
  return {
    executionMode: 'serial',
    stages: rows,
    costSummary,
  };
}

function formatDuration(ms) {
  if (!Number.isFinite(ms) || ms < 0) return '—';
  const s = Math.floor(ms / 1000), m = Math.floor(s / 60), h = Math.floor(m / 60);
  if (h > 0) return `${h}h ${m % 60}m`;
  if (m > 0) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

async function readBody(req, maxBytes = 65536) {
  return new Promise((resolve, reject) => {
    const chunks = []; let total = 0;
    req.on('data', c => { total += c.length; if (total > maxBytes) return reject(new Error('payload too large')); chunks.push(c); });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

async function buildBoard(bootJson) {
  const project = envStr('WORKFLOW_BOARD_TITLE', 'Workflow');
  let redisOk = false; try { redisOk = await redisRef.ping() === 'PONG'; } catch {}
  const rows = (await listRecentRuns()).filter(r => r && r.runId);
  let features = defaultFeatures;
  try { const raw = await redisRef.get(FEATURES_KEY); if (raw) features = JSON.parse(raw); } catch {}

  const rules = await loadRulesCached();
  const wfMap = rulesByWorkflowId(rules);
  // 内联的 FALLBACK_RULE 也注册进 wfMap方便看板渲染
  if (FALLBACK_RULE && FALLBACK_RULE.id && !wfMap[FALLBACK_RULE.id]) {
    wfMap[FALLBACK_RULE.id] = FALLBACK_RULE;
  }

  const summary = { running: 0, failed: 0, completed: 0 };
  const columns = { todo: [], running: [], done: [] };
  const runsByFeature = {};
  for (const f of features) runsByFeature[f.id] = [];

  const now = Date.now();
  for (const r of rows) {
    const st = String(r.state || '').trim().toLowerCase();
    if (st === 'running' || st === 'accepted') summary.running++; else if (st === 'failed') summary.failed++; else if (st === 'completed') summary.completed++;
    const lane = swimlane(r.state);
    const start = Number(r.startedAt || r.updatedAt || now);
    const ruleRef = wfMap[r.workflowId] || null;
    const stageAgentRaw = agentForStage(ruleRef, r.currentStage);
    const stageAgent = stageAgentRaw ? agentLabel(stageAgentRaw) : '';
    const serialChain = stageOutline(ruleRef);
    const stagesDetail = deriveStagesDetail(ruleRef, r);
    const fid = String(r.featureId || '').trim();
    const featObj = fid ? (features.find((x) => x && x.id === fid) || { id: fid, name: '' }) : { id: '', name: '' };
    const model = {
      runId: r.runId,
      workflowId: r.workflowId || '',
      featureId: fid,
      orAnchor: String(r.orAnchor || '').trim(),
      triggerText: String(r.triggerText || '').trim(),
      name: r.name || r.workflowId || '—',
      state: st,
      currentStage: r.currentStage || '—',
      stageAgent: stageAgent || '—',
      serialChain: serialChain || '',
      stagesDetail,
      error: r.error || '',
      updatedAt: r.updatedAt || '',
      elapsedMs: now - start,
      elapsedLabel: formatDuration(now - start),
      lane,
      kanbanBadge: (() => {
        const badge = buildKanbanBadge(featObj, [{ ...r, workflowId: r.workflowId || '', orAnchor: String(r.orAnchor || '').trim(), triggerText: String(r.triggerText || '').trim() }], features);
        const orAnchorVal = String(r.orAnchor || '').trim();
        if (orAnchorVal) badge.origin = 'OR';
        return badge;
      })(),
    };
    columns[lane].push(model);
    if (fid) {
      if (!runsByFeature[fid]) runsByFeature[fid] = [];
      runsByFeature[fid].push(model);
    }
  }
  const featuresOut = features.map((f) => ({
    ...f,
    kanbanBadge: buildKanbanBadge(f, runsByFeature[f.id] || [], features),
  }));
  return { project, redisOnline: redisOk, wsClients: wsClients.size, summary, columns, features: featuresOut, runsByFeature, bootJson };
}

// ── HTML template (built once, served to all clients) ──
const BOARD_HTML = `<!DOCTYPE html><html lang="zh-CN">
<head><meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>工作流看板</title>
<style>
:root { --bg:#f3f4f6; --line:#e5e7eb; --text:#111827; --muted:#6b7280; --card:#fff; --shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08); --accent:#6366f1; --radius:10px; --run:#2563eb; --done:#16a34a; --fail:#dc2626; --todo:#64748b; }
* { box-sizing:border-box; }
body { margin:0; font:14px/1.45 ui-sans-serif,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); }
.wrap { max-width:1300px; margin:0 auto; padding:16px; }
.hd { display:flex; flex-wrap:wrap; align-items:center; gap:12px 20px; margin-bottom:14px; }
.hd-title { font-size:18px; font-weight:700; letter-spacing:-.02em; }
.badge { display:inline-flex; align-items:center; gap:6px; padding:4px 10px; border-radius:999px; font-size:12px; background:#fff; border:1px solid var(--line); color:var(--muted); }
.dot { width:7px; height:7px; border-radius:50%; background:#94a3b8; }
.dot.ok { background:#22c55e; box-shadow:0 0 0 3px rgba(34,197,94,.2); }
.dot.bad { background:var(--fail); box-shadow:0 0 0 3px rgba(220,38,38,.15); }
.metrics { display:flex; gap:8px; }
.metric { background:#fff; border:1px solid var(--line); border-radius:var(--radius); padding:6px 14px; font-size:12px; min-width:80px; text-align:center; box-shadow:var(--shadow); }
.metric b { display:block; font-size:18px; font-weight:600; }
.metric small { color:var(--muted); font-size:10px; text-transform:uppercase; }
.metric.run b { color:var(--run); } .metric.fail b { color:var(--fail); } .metric.done b { color:var(--done); }

.composer { display:flex; flex-direction:column; gap:10px; margin-bottom:14px; background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:10px; box-shadow:var(--shadow); }
.composer-row-main { display:flex; flex-wrap:wrap; gap:8px; width:100%; align-items:center; }
.composer-row-main input[type=text], .composer-row-main input:not([type]) { flex:1; min-width:200px; border:1px solid var(--line); border-radius:8px; padding:8px 12px; font:inherit; outline:none; }
.composer-row-main input:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(99,102,241,.12); }
.composer-meta { display:flex; flex-wrap:wrap; gap:8px 12px; align-items:center; font-size:12px; color:var(--muted); }
.composer-meta label { white-space:nowrap; font-weight:500; color:var(--muted); }
.composer-meta select, .composer-meta input { flex:1; min-width:160px; max-width:360px; border:1px solid var(--line); border-radius:8px; padding:6px 10px; font:inherit; outline:none; }
.composer button { border:none; border-radius:8px; padding:8px 18px; font:inherit; font-weight:600; background:linear-gradient(180deg,#6165ee,#534ce8); color:#fff; cursor:pointer; flex-shrink:0; }
.composer button:hover { opacity:.93; }
.composer .prompt-btn { background:linear-gradient(180deg,#8b5cf6,#7c3aed); }

.modal .modal-field { margin-top:10px; display:flex; flex-direction:column; gap:4px; font-size:12px; color:var(--muted); }
.modal .modal-field label { font-weight:500; }
.modal .modal-field select, .modal .modal-field input { width:100%; border:1px solid var(--line); border-radius:8px; padding:8px; font:inherit; }
/* Feature matrix cards */
.ft-add-bar { display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:12px; }
.ft-add-bar input[type=text] { flex:1; min-width:180px; border:1px solid var(--line); border-radius:8px; padding:8px 12px; font:inherit; outline:none; }
.ft-add-bar input:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(99,102,241,.12); }
.ft-add-bar button { border:none; border-radius:8px; padding:8px 16px; font:inherit; font-weight:600; background:linear-gradient(180deg,#6165ee,#534ce8); color:#fff; cursor:pointer; flex-shrink:0; }
.ft-add-bar button:hover { opacity:.93; }
.ft-add-bar button:disabled { opacity:.72; cursor:not-allowed; }
.ft-grid { display:grid; grid-template-columns:repeat(auto-fill, minmax(220px, 1fr)); gap:8px; margin-bottom:16px; }
.ft-card { background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:10px; box-shadow:var(--shadow); cursor:pointer; }
.ft-card:hover { border-color:var(--accent); }
.ft-card.editing { border-color:var(--accent); box-shadow:0 0 0 3px rgba(99,102,241,.15); }
.ft-head { display:flex; align-items:flex-start; justify-content:space-between; gap:8px; }
.ft-pen { flex-shrink:0; border:none; background:rgba(243,244,246,.95); cursor:pointer; border-radius:6px; font-size:14px; line-height:1; padding:4px 7px; color:var(--muted); }
.ft-pen:hover { color:var(--accent); background:#eef2ff; }
.ft-name { font-weight:600; font-size:13px; margin-bottom:6px; }
.ft-meta { font-size:11px; color:var(--muted); display:flex; gap:6px; flex-wrap:wrap; }
.ft-expand { margin-top:10px; padding-top:10px; border-top:1px dashed var(--line); font-size:11px; }
.ft-chain-h { font-weight:600; color:var(--text); margin-bottom:8px; font-size:11px; }
.ft-run { background:rgba(249,250,251,.9); border:1px solid var(--line); border-radius:8px; padding:8px 10px; margin-bottom:8px; }
.ft-run:last-child { margin-bottom:0; }
.ft-run-meta { display:block; margin-top:6px; line-height:1.45; color:var(--muted); }
.ft-run-sm { margin-top:4px; font-size:10px; color:#9ca3af; }
.ft-empty { color:var(--muted); font-style:italic; padding:4px 0; }
.ft-meta select, .ft-meta input { font:inherit; border:1px solid var(--line); border-radius:4px; padding:1px 4px; font-size:11px; }
.ft-phase { padding:2px 6px; border-radius:4px; font-size:10px; font-weight:600; }
.ft-phase.设计 { background:#ede9fe; color:#7c3aed; }
.ft-phase.实现 { background:#dbeafe; color:var(--run); }
.ft-phase.测试 { background:#fef3c7; color:#d97706; }
.ft-phase.评审 { background:#fce7f3; color:#db2777; }
.ft-phase.发布 { background:#dcfce7; color:var(--done); }
.ft-run-chain-hint { margin-top:6px;font-size:10px;color:#9ca3af;line-height:1.35 }
.ft-stages-wrap { margin-top:8px;padding-top:8px;border-top:1px dashed var(--line); }
.ft-cost-sum { font-size:10px;color:var(--muted);margin-bottom:6px;line-height:1.45 }
.ft-cost-sum strong { color:var(--text); font-weight:600; }
.ft-stage-row { display:grid; grid-template-columns:14px minmax(0,1fr) minmax(0,78px) auto auto; gap:6px; align-items:center; font-size:10px; padding:4px 0; border-bottom:1px solid #eef2f7; }
.ft-stage-row:last-child { border-bottom:none; }
.ft-stage-ic { color:var(--muted); text-align:center; font-weight:700; }
.ft-stage-name { font-weight:500; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.ft-stage-ag { color:#64748b; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.ft-stage-cost { white-space:nowrap; }
.ft-stage-st { color:var(--muted); text-align:right; white-space:nowrap; }
.ft-stage-row.is-done .ft-stage-ic,
.ft-stage-row.is-done .ft-stage-st { color:var(--done); font-weight:600; }

/* Docs tab — rendered markdown */
.doc-select-row { margin-top:10px; }
#docSelect { border:1px solid var(--line); border-radius:8px; padding:8px 12px; font:inherit; background:var(--card); min-width:220px; }
#docContent { font-size:13px; line-height:1.65; max-height:70vh; overflow-y:auto; padding:14px 16px; background:var(--card); border:1px solid var(--line); border-radius:var(--radius); margin-top:10px; }
#docContent.doc-md h1 { font-size:1.35em; margin:0.6em 0 0.35em; border-bottom:1px solid var(--line); padding-bottom:0.2em; }
#docContent.doc-md h2 { font-size:1.15em; margin:1em 0 0.4em; }
#docContent.doc-md h3 { font-size:1.05em; margin:0.85em 0 0.3em; }
#docContent.doc-md p { margin:0.45em 0; }
#docContent.doc-md ul { margin:0.4em 0 0.6em 1.2em; padding:0; }
#docContent.doc-md li { margin:0.2em 0; }
#docContent.doc-md pre, #docContent.doc-md pre.md-table { white-space:pre-wrap; word-break:break-word; background:#f8fafc; border:1px solid var(--line); border-radius:8px; padding:10px; font-size:12px; overflow-x:auto; margin:0.6em 0; }
#docContent.doc-md code { background:#eef2ff; padding:2px 5px; border-radius:4px; font-size:0.92em; }
#docContent.doc-md pre code { background:transparent; padding:0; }
#docContent.doc-md a { color:var(--accent); }
#docContent.doc-loading { color:var(--muted); font-style:italic; }

/* Kanban boards */
.board { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
@media (max-width:960px) { .board { grid-template-columns:1fr; } }
.lane { background:transparent; border-radius:var(--radius); min-height:120px; }
.lane-h { font-size:12px; font-weight:600; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); margin:0 0 8px 6px; }
.lane-cards { display:flex; flex-direction:column; gap:8px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:var(--radius); padding:10px 12px; box-shadow:var(--shadow); }
.card.card--fail { border-color:#fecaca; background:linear-gradient(180deg,#fff,#fff5f5); }
.card-head { display:flex; align-items:flex-start; justify-content:space-between; gap:6px; margin-bottom:6px; }
.kb-row { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-bottom:6px; }
.kb-badge { font-size:10px; font-weight:700; padding:2px 8px; border-radius:999px; letter-spacing:.02em; }
.kb-badge--ft { background:#dbeafe; color:#1d4ed8; border:1px solid #93c5fd; }
.kb-badge--sr { background:#f3f4f6; color:#4b5563; border:1px solid #d1d5db; }
.kb-badge--is-or { background:#fef3c7; color:#92400e; border:1px solid #fcd34d; }
.kb-or { font-size:10px; color:var(--muted); max-width:100%; word-break:break-all; }
.ft-kb { display:flex; flex-wrap:wrap; gap:4px; margin-bottom:4px; align-items:center; }
.ft-kb .kb-badge { font-size:9px; padding:1px 6px; }
.card-name { font-weight:600; font-size:13px; letter-spacing:-.01em; }
.state-pill { flex-shrink:0; font-size:10px; font-weight:600; padding:2px 7px; border-radius:5px; text-transform:uppercase; }
.state-pill.todo { background:#f1f5f9; color:var(--todo); }
.state-pill.running { background:#dbeafe; color:var(--run); }
.state-pill.completed { background:#dcfce7; color:var(--done); }
.state-pill.ready { background:#fff7ed; color:#c2410c; }
.state-pill.failed { background:#fee2e2; color:var(--fail); }
.state-pill.failed { background:#fee2e2; color:var(--fail); }
/* OR 业务状态标签（不按英文大写） */
.or-table .state-pill { text-transform:none; letter-spacing:normal; }
.state-pill.accepted { background:#ffedd5; color:#c2410c; }
.state-pill.developing { background:#dbeafe; color:#1d4ed8; }
.state-pill.delivered { background:#dcfce7; color:#15803d; }
.state-pill.rejected { background:#fee2e2; color:#b91c1c; }
.card-meta { font-size:11px; color:var(--muted); display:grid; gap:2px; }
.card-meta span strong { color:var(--text); font-weight:500; }
.card-text { font-size:11px; color:var(--muted); margin-bottom:8px; line-height:1.4; word-break:break-word; }
.ft-trigger-text { font-size:10px; color:#6b7280; margin-top:6px; line-height:1.4; word-break:break-word; }
.err-line { margin-top:4px; font-size:11px; color:var(--fail); word-break:break-word; }
.empty { color:var(--muted); font-size:12px; padding:14px; text-align:center; border:1px dashed var(--line); border-radius:var(--radius); background:rgba(255,255,255,.5); }
.note { margin-top:14px; font-size:11px; color:#9ca3af; text-align:center; }
.hidden { display:none; }

/* Main tabs — 工作流 / OR 管理 */
.main-tabs { display:flex; gap:6px; margin-bottom:14px; flex-wrap:wrap; align-items:center; }
.main-tabs .tab-btn { border:1px solid var(--line); background:#fff; border-radius:999px; padding:6px 16px; font:inherit; font-size:12px; font-weight:600; color:var(--muted); cursor:pointer; box-shadow:var(--shadow); }
.main-tabs .tab-btn:hover { border-color:#c7d2fe; color:var(--text); }
.main-tabs .tab-btn.active { background:linear-gradient(180deg,#6165ee,#534ce8); border-color:#4f46e5; color:#fff; }

/* OR 列表表格 */
.or-wrap { margin-bottom:14px; }
.or-table-toolbar { font-size:12px; color:var(--muted); margin-bottom:8px; display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.or-table { width:100%; border-collapse:collapse; font-size:12px; }
.or-table thead th { text-align:left; font-weight:600; font-size:11px; color:var(--muted); text-transform:uppercase; letter-spacing:.04em; padding:8px 10px; border-bottom:1px solid var(--line); background:rgba(249,250,251,.95); }
.or-table tbody td { padding:10px 10px; border-bottom:1px solid var(--line); vertical-align:middle; }
.or-table tbody tr:last-child td { border-bottom:none; }
.or-trigger { max-width:280px; color:var(--text); word-break:break-word; line-height:1.4; }
.or-actions { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
.or-actions button { border:1px solid var(--line); border-radius:8px; padding:5px 10px; font:inherit; font-size:11px; font-weight:600; cursor:pointer; background:#fff; }
.or-actions button:hover { border-color:#c7d2fe; }
.or-actions .btn-retry { color:var(--run); border-color:#bfdbfe; background:#eff6ff; }
.or-actions button:disabled { opacity:.72; cursor:not-allowed; }
.or-actions .btn-or-busy { color:var(--run); border-color:#bfdbfe; background:#f8fafc; }
.or-actions .btn-or-progress { color:#c2410c; border-color:#fdba74; background:#fff7ed; }
.or-actions .btn-or-accept { color:#15803d; border-color:#86efac; background:#f0fdf4; }
.or-meta { font-size:11px; color:var(--muted); }
@media (max-width:960px) { .or-table { display:block; overflow-x:auto; -webkit-overflow-scrolling:touch; } }

/* Prompt modal */
.modal-bg { display:none; position:fixed; inset:0; background:rgba(0,0,0,.4); z-index:100; justify-content:center; align-items:center; }
.modal-bg.open { display:flex; }
.modal { background:var(--card); border-radius:var(--radius); padding:20px; width:90vw; max-width:600px; box-shadow:0 20px 60px rgba(0,0,0,.2); }
.modal h3 { margin:0 0 12px; font-size:16px; }
.modal textarea { width:100%; height:200px; border:1px solid var(--line); border-radius:8px; padding:10px; font:inherit; resize:vertical; outline:none; }
.modal textarea:focus { border-color:var(--accent); box-shadow:0 0 0 3px rgba(99,102,241,.12); }
.modal-or-composer { max-width:680px; }
.modal-or-composer .or-modal-scroll { max-height:58vh; overflow-y:auto; padding-right:6px; margin:0 -4px 0 0; }
.modal-or-composer textarea.or-req-field { height:88px; min-height:72px; }
.modal-or-composer .field-err { color:var(--fail); font-size:11px; margin-top:4px; min-height:14px; line-height:1.35; }
.modal-or-composer textarea.or-req-field.input-err { border-color:var(--fail); box-shadow:0 0 0 2px rgba(220,38,38,.12); }
.modal-field input.input-err,
.modal-field textarea.input-err { border-color:var(--fail) !important; box-shadow:0 0 0 2px rgba(220,38,38,.12); }
.modal-actions { display:flex; gap:8px; margin-top:12px; justify-content:flex-end; }
.modal-actions button { border:none; border-radius:8px; padding:8px 18px; font:inherit; font-weight:600; cursor:pointer; }
.modal-actions .btn-primary { background:linear-gradient(180deg,#6165ee,#534ce8); color:#fff; }
.modal-actions .btn-ghost { background:#f3f4f6; color:var(--text); }
</style></head><body>
<div class="wrap">
<header class="hd">
  <div class="hd-title" id="proj">—</div>
  <span class="badge" id="badge"><span class="dot" id="dot"></span><span id="stxt">检测中…</span></span>
  <div class="metrics" id="metrics"></div>
</header>
<div class="composer">
  <div class="composer-row-main">
    <input id="evtText" maxlength="4096" placeholder="可在此草拟一句；点「发送」打开表单填写完整 OR…"/>
    <button id="evtSend" type="button">发送</button>
    <button type="button" class="prompt-btn" id="openPrompt">🤖 Prompt</button>
  </div>
</div>

<nav class="main-tabs" aria-label="看板视图">
  <button type="button" class="tab-btn active" id="tabWorkflow" data-panel="workflow">工作流</button>
  <button type="button" class="tab-btn" id="tabOrs" data-panel="ors">OR 管理</button>
  <button type="button" class="tab-btn" id="tabIssues" data-panel="issues">问题单</button>
  <button type="button" class="tab-btn" id="tabDocs" data-panel="docs">文档</button>
</nav>

<div id="panel-workflow">
<!-- Feature matrix -->
<section id="ftSection"></section>

<!-- Kanban -->
<div class="board">
  <section class="lane"><h2 class="lane-h">Todo</h2><div class="lane-cards" id="lane-todo"></div></section>
  <section class="lane"><h2 class="lane-h">进行中</h2><div class="lane-cards" id="lane-running"></div></section>
  <section class="lane"><h2 class="lane-h">已完成</h2><div class="lane-cards" id="lane-done"></div></section>
</div>
<p class="note">5s 刷新 · WebSocket 实时推送</p>
</div>

<div id="panel-ors" class="hidden">
  <div class="card or-wrap">
    <div class="or-table-toolbar"><span id="orsToolbar">载入中…</span></div>
    <table class="or-table"><thead><tr>
      <th>OR 锚点</th>
      <th>来源</th>
      <th>需求原文</th>
      <th>状态</th>
      <th>当前阶段</th>
      <th>关联特性</th>
      <th>耗时</th>
      <th>操作</th>
    </tr></thead><tbody id="orsTbody"><tr><td colspan="8" class="empty" style="border:none">切换到此页即加载列表</td></tr></tbody></table>
  </div>
</div>

<div id="panel-issues" class="hidden">
  <div class="card or-wrap">
    <div class="or-table-toolbar"><span id="issuesToolbar">载入中…</span><button type="button" class="btn-primary" id="openIssueCreate" style="margin-left:auto">新建问题单</button></div>
    <table class="or-table"><thead><tr>
      <th>标题</th>
      <th>状态</th>
      <th>优先级</th>
      <th>来源</th>
      <th>关联 OR 数</th>
    </tr></thead><tbody id="issuesTbody"><tr><td colspan="5" class="empty" style="border:none">切换到此页即加载列表</td></tr></tbody></table>
  </div>
</div>

<div id="panel-docs" class="hidden">
  <div class="card or-wrap doc-select-row">
    <label for="docSelect" style="font-size:12px;font-weight:600;color:var(--muted)">选择文档</label>
    <select id="docSelect" aria-label="选择文档">
      <option value="AGENTS.md">项目约定（AGENTS）</option>
      <option value="ARCHITECTURE.md">架构说明</option>
      <option value="OR_LIST.md">OR 索引</option>
    </select>
  </div>
  <div id="docContent" class="doc-md doc-loading">载入中…</div>
</div>

</div>

<!-- Pilot feat-4：手动创建问题单 -->
<div class="modal-bg" id="issueCreateModalBg"><div class="modal">
  <h3>新建问题单</h3>
  <p style="margin:0 0 10px;font-size:12px;color:var(--muted)">标题必填；描述（正文）必填且不少于 <strong>10</strong> 字。</p>
  <div class="modal-field">
    <label for="issueTitleIn">标题 <span style="color:var(--fail)">*</span></label>
    <input id="issueTitleIn" maxlength="500" class="featAssocSel" style="width:100%;padding:10px;border:1px solid #dbeafe;border-radius:8px;font-size:14px" placeholder="一句话概括问题"/>
    <div class="field-err" id="issueErrTitle"></div>
  </div>
  <div class="modal-field">
    <label for="issueBodyIn">描述 <span style="color:var(--fail)">*</span></label>
    <textarea id="issueBodyIn" maxlength="50000" placeholder="背景、现状、期望（服务端存为 body，至少10字）" rows="8" style="width:100%;padding:10px;border:1px solid #dbeafe;border-radius:8px;font-size:14px;line-height:1.45;font-family:inherit;resize:vertical"></textarea>
    <div class="field-err" id="issueErrBody"></div>
  </div>
  <div class="field-err" id="issueErrGlobal" style="margin-bottom:8px"></div>
  <div class="modal-actions">
    <button type="button" class="btn-ghost" id="closeIssueCreate">取消</button>
    <button type="button" class="btn-primary" id="submitIssueCreate">创建</button>
  </div>
</div></div>

<!-- Prompt modal -->
<div class="modal-bg" id="modalBg"><div class="modal">
  <h3>发送大模型 Prompt</h3>
  <div class="modal-field">
    <label for="featAssocPrompt">关联特性（可选）</label>
    <select id="featAssocPrompt" class="featAssocSel"><option value="">留空 · 按正文关键词自动推断 featureId</option></select>
  </div>
  <div class="modal-field">
    <label for="orAnchorPrompt">OR 锚点（可选）</label>
    <input id="orAnchorPrompt" maxlength="160" placeholder="可与主输入区一致；独立于需求正文"/>
  </div>
  <textarea id="promptText" placeholder="在这里输入大模型工作请求…"></textarea>
  <div class="modal-actions">
    <button class="btn-ghost" id="closeModal">取消</button>
    <button class="btn-primary" id="sendPrompt">发送</button>
  </div>
</div></div>

<!-- OR 看板提交：多字段表单（发送按钮打开） -->
<div class="modal-bg" id="orComposerModalBg"><div class="modal modal-or-composer">
  <h3>提交 OR</h3>
  <p style="margin:0 0 10px;font-size:12px;color:var(--muted)">标 <span style="color:var(--fail)">*</span> 为必填；将一并写入工作流事件正文。</p>
  <div class="or-modal-scroll">
    <div class="modal-field">
      <label for="orBody">需求正文 <span style="color:var(--fail)">*</span></label>
      <textarea id="orBody" class="or-req-field" maxlength="8192" placeholder="本次要做什么"></textarea>
      <div class="field-err" id="orErrBody" aria-live="polite"></div>
    </div>
    <div class="modal-field">
      <label for="orValue">需求价值 <span style="color:var(--fail)">*</span></label>
      <textarea id="orValue" class="or-req-field" maxlength="4096" placeholder="为什么要做"></textarea>
      <div class="field-err" id="orErrValue" aria-live="polite"></div>
    </div>
    <div class="modal-field">
      <label for="orConstraints">规格约束 <span style="color:var(--fail)">*</span></label>
      <textarea id="orConstraints" class="or-req-field" maxlength="4096" placeholder="边界条件、限制与非目标"></textarea>
      <div class="field-err" id="orErrConstraints" aria-live="polite"></div>
    </div>
    <div class="modal-field">
      <label for="orAcceptance">验收标准 <span style="color:var(--fail)">*</span></label>
      <textarea id="orAcceptance" class="or-req-field" maxlength="4096" placeholder="怎样算完成"></textarea>
      <div class="field-err" id="orErrAcceptance" aria-live="polite"></div>
    </div>
    <div class="modal-field">
      <label for="orScenario">场景描述 <span style="color:var(--fail)">*</span></label>
      <textarea id="orScenario" class="or-req-field" maxlength="4096" placeholder="典型用例与使用情境"></textarea>
      <div class="field-err" id="orErrScenario" aria-live="polite"></div>
    </div>
  </div>
  <div class="modal-field">
    <label for="featAssocOrModal">关联特性（可选）</label>
    <select id="featAssocOrModal" class="featAssocSel"><option value="">留空 · 按正文关键词自动推断 featureId</option></select>
  </div>
  <div class="modal-field">
    <label for="orAnchorOrModal">OR 锚点（可选）</label>
    <input id="orAnchorOrModal" maxlength="160" placeholder="同一锚点在运行中时不再入队" title="防抖：重复的 OR"/>
  </div>
  <div class="modal-actions">
    <button type="button" class="btn-ghost" id="closeOrComposerModal">取消</button>
    <button type="button" class="btn-primary" id="submitOrComposer">提交</button>
  </div>
</div></div>

<script>
document.getElementById('stxt').textContent = 'JS 已加载…';
const K = encodeURIComponent;
/** NL via fromCharCode：避免外层 Node 模板字面量把 \\n \\r 类转义展开成真实换行，破坏内嵌脚本 */
var NL = String.fromCharCode(10);
function trimEndMarkdownWs(s) {
  var t = String(s || '');
  while (t.length) {
    var c = t.charCodeAt(t.length - 1);
    if (c === 32 || c === 9) t = t.slice(0, -1); else break;
  }
  return t;
}
function splitMarkdownLines(md) {
  var s = String(md || '');
  var out = [], cur = '';
  for (var i = 0; i < s.length; i++) {
    var ch = s.charCodeAt(i);
    if (ch === 13) {
      var nx = s.charCodeAt(i + 1);
      if (nx === 10) i++;
      out.push(cur); cur = ''; continue;
    }
    if (ch === 10) { out.push(cur); cur = ''; continue; }
    cur += s.charAt(i);
  }
  out.push(cur);
  return out;
}
function isMarkdownTableRow(line) {
  var tr = trimEndMarkdownWs(line || '');
  if (tr.charCodeAt(0) !== 124) return false;
  var k, n = tr.length;
  for (k = 1; k < n; k++) {
    var c = tr.charCodeAt(k);
    if (c === 10 || c === 13) return false;
  }
  return n >= 3;
}
function esc(s) { return String(s).replace(/[&<>"']/g, function(c){ return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]; }); }
function sourceLabel(s) {
  var map = {
    'workflow_composer': '工作流输入框',
    'human_chat': '人工',
    'feishu': '飞书',
    'openclaw_chat': 'OpenClaw',
    'agent_autonomous': 'AG自发',
  };
  return map[String(s||'').trim()] || s || '人工';
}
/** 卡片展示：超过 100 字截断并加 ...（纯展示） */
function triggerTextPreview100(s){ var t=String(s||''); if(t.length<=100)return t; return t.slice(0,100)+'...'; }
/** OR 表格：需求原文截断 80 字 */
function triggerTextPreview80(s){ var t=String(s||''); if(t.length<=80)return t; return t.slice(0,80)+'…'; }
function formatMs(ms){ if(!Number.isFinite(ms)||ms<0)return '—'; var s=Math.floor(ms/1000), m=Math.floor(s/60), h=Math.floor(m/60); if(h>0)return h+'h '+(m%60)+'m'; if(m>0)return m+'m '+(s%60)+'s'; return s+'s'; }
function orElapsedLabel(row){ var st=Number(row.startedAt||0); if(!st)return '—'; var now=Date.now(); var stt=String(row.state||'').toLowerCase(); var en=(stt==='completed'||stt==='failed')?Number(row.updatedAt||now):now; if(!Number.isFinite(en))en=now; return formatMs(en-st); }
function pillClass(st) { var s=(st||'').toLowerCase(); if(!s)return 'todo'; if(s==='accepted')return'accepted'; if(s==='running')return 'running'; if(s==='completed')return 'completed'; if(s==='failed')return 'failed'; return 'todo'; }
function pillLabel(st) { var s=(st||'').toLowerCase(); if(!s)return '待开始'; if(s==='accepted')return'已接收'; if(s==='running')return'运行中'; if(s==='completed')return'完成'; if(s==='failed')return'失败'; return st; }
/** OR 管理表：基于 API 返回的 orState（业务语义） */
function orBizPillClass(os){ var s=String(os||'').toLowerCase(); if(s==='accepted')return'accepted'; if(s==='developing')return'developing'; if(s==='delivered')return'delivered'; if(s==='reviewed')return'running'; if(s==='rejected')return'rejected'; return 'todo'; }
function orBizPillLabel(os){ var s=String(os||'').toLowerCase(); if(s==='accepted')return'已接收'; if(s==='developing')return'开发中'; if(s==='delivered')return'已交付'; if(s==='reviewed')return'已评审'; if(s==='rejected')return'拒绝'; if(!s)return '—'; return os; }
function orPrimaryActions(row){ var rid=String(row.runId||''); var ra=escAttr(rid); var os=String(row.orState||(row.state||'')).toLowerCase(); var delBtn='<button type="button" class="btn-del" data-or-act="del" data-run-id="'+ra+'">删除</button>'; var primary=''; if(os==='accepted') primary='<button type="button" class="btn-or-progress" data-or-act="progress" data-run-id="'+ra+'">查看进度</button>'; else if(os==='developing') primary='<button type="button" class="btn-or-busy" disabled title="引擎处理中">开发中...</button>'; else if(os==='delivered') primary='<button type="button" class="btn-retry" data-or-act="retry" data-run-id="'+ra+'">重新发起</button>'; else if(os==='reviewed') primary='<button type="button" class="btn-retry" data-or-act="retry" data-run-id="'+ra+'">排入开发</button>'; else if(os==='rejected') primary='<button type="button" class="btn-retry" data-or-act="retry" data-run-id="'+ra+'">重新发起</button>'; else primary='<button type="button" class="btn-retry" data-or-act="retry" data-run-id="'+ra+'">重新发起</button>'; return primary+delBtn; }

var _orRowsCache = [];
var activeMainPanel = 'workflow';

/** Pilot 问题单行：来源展示 */
function issuePilotSourceLabel(s) {
  var v = String(s || '').trim().toLowerCase();
  if (v === 'manual') return '手动';
  if (v === 'git') return 'Git Issue';
  return String(s || '').trim() || '—';
}
/** Pilot：open/closed 中文 */
function issuePilotStatusLabel(st) {
  var v = String(st || '').trim().toLowerCase();
  if (v === 'open') return '进行中';
  if (v === 'closed') return '已关闭';
  return String(st || '').trim() || '—';
}
function issuePilotPillClass(st) {
  var v = String(st || '').trim().toLowerCase();
  if (v === 'closed') return 'completed';
  return 'todo';
}

function setMainPanel(p) {
  activeMainPanel = p;
  var w = document.getElementById('tabWorkflow'), o = document.getElementById('tabOrs'), iq = document.getElementById('tabIssues'), d = document.getElementById('tabDocs');
  if (w) w.classList.toggle('active', p === 'workflow');
  if (o) o.classList.toggle('active', p === 'ors');
  if (iq) iq.classList.toggle('active', p === 'issues');
  if (d) d.classList.toggle('active', p === 'docs');
  var pw = document.getElementById('panel-workflow'), po = document.getElementById('panel-ors'), pi = document.getElementById('panel-issues'), pd = document.getElementById('panel-docs');
  if (pw) pw.classList.toggle('hidden', p !== 'workflow');
  if (po) po.classList.toggle('hidden', p !== 'ors');
  if (pi) pi.classList.toggle('hidden', p !== 'issues');
  if (pd) pd.classList.toggle('hidden', p !== 'docs');
  if (p === 'ors') loadOrs();
  if (p === 'issues') loadIssues();
  if (p === 'docs') loadDoc();
}

async function loadIssues() {
  var tb = document.getElementById('issuesToolbar');
  var tbody = document.getElementById('issuesTbody');
  if (!tb || !tbody) return;
  function renderIssueRows(rows) {
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="5" class="empty" style="border:none">暂无问题单 · 可点右上角「新建问题单」创建</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map(function (row) {
      var pcl = issuePilotPillClass(row.status);
      return '<tr data-issue-id="' + escAttr(row.id) + '">' +
        '<td title="' + escAttr(row.title) + '">' + esc(triggerTextPreview80(row.title)) + '</td>' +
        '<td><span class="state-pill ' + pcl + '" style="text-transform:none">' + esc(issuePilotStatusLabel(row.status)) + '</span></td>' +
        '<td title="' + escAttr(row.priHint || '') + '">' + esc(row.pr) + '</td>' +
        '<td title="' + escAttr(row.src) + '">' + esc(row.src) + '</td>' +
        '<td>' + esc(String(row.cnt)) + '</td></tr>';
    }).join('');
  }
  try {
    var r = await fetch('/api/issues', { headers: { 'Accept': 'application/json' } });
    var j = await r.json().catch(function () { return {}; });
    if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
    var items = j.items;
    if (!Array.isArray(items)) throw new Error('bad response');
    var rows = items.map(function (it) {
      var pi = String(it.priority || '').trim();
      return {
        id: String(it.issueId || ''),
        title: String(it.title || ''),
        status: String(it.status || ''),
        pr: pi || '—',
        priHint: pi ? ('Git/GitHub 标签映射：' + pi) : '',
        src: issuePilotSourceLabel(it.source),
        cnt: Number.isFinite(Number(it.linkedORCount)) ? Number(it.linkedORCount) : 0,
      };
    });
    tb.textContent = '共 ' + (j.total != null ? j.total : rows.length) + ' 条 · GET /api/issues（Redis Pilot）';
    renderIssueRows(rows);
  } catch (e) {
    tb.textContent = '加载失败 · ' + e.message;
    tbody.innerHTML = '<tr><td colspan="5" class="empty" style="border:none">' + esc(String(e.message)) + '</td></tr>';
  }
}

function clearIssueCreateFieldErrors() {
  var gt = document.getElementById('issueErrGlobal');
  if (gt) gt.textContent = '';
  var t = document.getElementById('issueTitleIn');
  var b = document.getElementById('issueBodyIn');
  if (t) { t.classList.remove('input-err'); var et=document.getElementById('issueErrTitle'); if(et) et.textContent=''; }
  if (b) { b.classList.remove('input-err'); var eb=document.getElementById('issueErrBody'); if(eb) eb.textContent=''; }
}

function validateIssueCreateForm() {
  clearIssueCreateFieldErrors();
  var titleEl = document.getElementById('issueTitleIn');
  var bodyEl = document.getElementById('issueBodyIn');
  var title = (titleEl && titleEl.value || '').trim();
  var bod = (bodyEl && bodyEl.value || '').trim();
  var ok = true;
  if (!title) {
    ok = false;
    if (titleEl) titleEl.classList.add('input-err');
    var et = document.getElementById('issueErrTitle'); if (et) et.textContent = '请输入标题';
  }
  if (bod.length < 10) {
    ok = false;
    if (bodyEl) bodyEl.classList.add('input-err');
    var eb = document.getElementById('issueErrBody'); if (eb) eb.textContent = '描述至少 10 字';
  }
  return ok;
}

function openIssueCreateModal() {
  var bg = document.getElementById('issueCreateModalBg');
  if (!bg) return;
  clearIssueCreateFieldErrors();
  var t = document.getElementById('issueTitleIn');
  var b = document.getElementById('issueBodyIn');
  if (t) t.value = '';
  if (b) b.value = '';
  bg.classList.add('open');
}

async function submitIssueCreateModal() {
  if (!validateIssueCreateForm()) return;
  var title = (document.getElementById('issueTitleIn').value || '').trim();
  var bodyTxt = (document.getElementById('issueBodyIn').value || '').trim();
  var btn = document.getElementById('submitIssueCreate');
  if (btn) btn.disabled = true;
  clearIssueCreateFieldErrors();
  try {
    var resp = await fetch('/api/issues', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify({ title: title, body: bodyTxt, source: 'manual', status: 'open' }),
    });
    var j = await resp.json().catch(function () { return {}; });
    if (!resp.ok) throw new Error(j.error || ('HTTP ' + resp.status));
    var modalBgClose = document.getElementById('issueCreateModalBg');
    if (modalBgClose) modalBgClose.classList.remove('open');
    await loadIssues();
    setTimeout(poll, 300);
  } catch (e) {
    var g = document.getElementById('issueErrGlobal');
    if (g) g.textContent = String(e.message || e);
    else alert('创建失败：' + e.message);
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function loadOrs() {
  var tb = document.getElementById('orsToolbar');
  var body = document.getElementById('orsTbody');
  if (!tb || !body) return;
  try {
    var r = await fetch('/api/ors', { headers: { 'Accept': 'application/json' } });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    var rows = await r.json();
    if (!Array.isArray(rows)) throw new Error('bad json');
    _orRowsCache = rows.slice();
    tb.textContent = '共 ' + rows.length + ' 条 · 含 OR 锚点的 run（按开始时间降序）';
    if (!rows.length) {
      body.innerHTML = '<tr><td colspan="8" class="empty" style="border:none">暂无带 OR 锚点的记录</td></tr>';
      return;
    }
    body.innerHTML = rows.map(function (row) {
      var rid = String(row.runId || '');
      var orst = row.orState || row.state || '';
      return '<tr data-run-id="' + escAttr(rid) + '">' +
        '<td><div>' + esc(row.orAnchor || '') + '</div>' + (row.workflowName ? ('<div class="or-meta">' + esc(row.workflowName) + '</div>') : '') + '</td>' +
        '<td title="' + escAttr(row.source || '') + '">' + esc(sourceLabel(row.source)) + '</td>' +
        '<td class="or-trigger" title="' + escAttr(row.triggerText || '') + '">' + esc(triggerTextPreview80(row.triggerText)) + '</td>' +
        '<td><span class="state-pill ' + orBizPillClass(orst) + '">' + esc(orBizPillLabel(orst)) + '</span></td>' +
        '<td>' + esc(row.currentStage || '—') + '</td>' +
        '<td>' + esc(row.featureId || '—') + '</td>' +
        '<td>' + esc(orElapsedLabel(row)) + '</td>' +
        '<td class="or-actions">' + orPrimaryActions(row) + '</td></tr>';
    }).join('');
  } catch (e) {
    tb.textContent = '加载失败 · ' + e.message;
    body.innerHTML = '<tr><td colspan="8" class="empty" style="border:none">' + esc(String(e.message)) + '</td></tr>';
  }
}

async function retryOrRow(runId) {
  var row = null;
  for (var i = 0; i < _orRowsCache.length; i++) if (String(_orRowsCache[i].runId) === runId) { row = _orRowsCache[i]; break; }
  if (!row) { alert('找不到该 run 的缓存行'); return; }
  var text = String(row.triggerText || '').trim();
  if (!text) { alert('该记录无需求原文，无法重新发起'); return; }
  var payload = { text: text };
  if (row.featureId) payload.featureId = row.featureId;
  if (row.orAnchor) payload.orAnchor = row.orAnchor;
  if (row.source) payload.source = row.source;
  try {
    var resp = await fetch('/api/events', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) });
    var j = await resp.json().catch(function () { return {}; });
    if (!resp.ok) throw new Error(j.error || ('HTTP ' + resp.status));
    setTimeout(function () { poll(); loadOrs(); }, 400);
  } catch (e) { alert('重新发起失败: ' + e.message); }
}

async function deleteOrRow(runId) {
  if (!runId) return;
  if (!confirm('确定删除该 run 在 Redis 中的状态？（workflow:run:' + runId.slice(0, 8) + '…）')) return;
  try {
    var resp = await fetch('/api/ors/' + encodeURIComponent(runId), { method: 'DELETE' });
    var j = await resp.json().catch(function () { return {}; });
    if (!resp.ok) throw new Error(j.error || ('HTTP ' + resp.status));
    loadOrs();
    poll();
  } catch (e) { alert('删除失败: ' + e.message); }
}

// ── Feature matrix render ──
var features = [], editingId = null, runsByFeat = {}, expandedFeat = {};

function visibleFeatures() {
  return (features || []).filter(function (f) { return !f.archived; });
}

function populateFeatSelectors() {
  var html='<option value="">留空 · 按正文关键词自动推断 featureId</option>';
  var vis = visibleFeatures();
  for(var i=0;i<vis.length;i++){
    var f=vis[i];
    html += '<option value="'+escAttr(f.id)+'">'+esc(f.name)+' ('+esc(f.id)+')</option>';
  }
  var sels=document.querySelectorAll('.featAssocSel');
  for(var k=0;k<sels.length;k++){
    var prev=sels[k].value;
    sels[k].innerHTML=html;
    if(prev){ try{sels[k].value=prev}catch(_){}}
  }
}
function escAttr(s){ return esc(String(s)); }

function sortRunsFreshFirst(list){
  var a=(list||[]).slice(); a.sort(function(x,y){ return Number(y.updatedAt||0)-Number(x.updatedAt||0); }); return a;
}

function stageRowZh(st){ if(st==='done')return '完成'; if(st==='running')return '进行中'; if(st==='failed')return '失败'; return '待处理'; }
function stageRowIc(st){ if(st==='done')return '✓'; if(st==='running')return '▶'; if(st==='failed')return '✗'; return '○'; }

function ftRunHtml(r){
  var sd=r.stagesDetail||{};
  var modeLabel=(sd.executionMode||'')==='serial'?'串行（当前 MVP 均为串行）':'并发';
  var stagesHtml='';
  if(sd.stages&&sd.stages.length){
    stagesHtml='<div class="ft-stages-wrap"><div class="ft-chain-h">阶段完成情况 · '+esc(modeLabel)+'</div>';
    if(sd.costSummary) stagesHtml+='<div class="ft-cost-sum">成本级别：<strong>'+esc(sd.costSummary)+'</strong> · 按 AG 后端归类（暂无 token 消耗回写）</div>';
    for(var si=0;si<sd.stages.length;si++){
      var st=sd.stages[si];
      var rowDone = String(st.status || '').toLowerCase() === 'done';
      stagesHtml+='<div class="ft-stage-row'+(rowDone?' is-done':'')+'">'+
        '<span class="ft-stage-ic">'+stageRowIc(st.status)+'</span>'+
        '<span class="ft-stage-name">'+esc(st.name)+'</span>'+
        '<span class="ft-stage-ag" title="'+escAttr(st.agent)+'">'+esc(st.agent)+'</span>'+
        '<span class="ft-stage-cost">'+esc(st.costLabel)+'</span>'+
        '<span class="ft-stage-st">'+esc(stageRowZh(st.status))+'</span>'+
        '</div>';
    }
    stagesHtml+='</div>';
  }
  var chain=r.serialChain?('<div class="ft-run-chain-hint">流程预览 · '+esc(r.serialChain)+'</div>'):'';
  var trig=(r.triggerText&&String(r.triggerText).trim())?('<div class="ft-trigger-text">OR: '+esc(triggerTextPreview100(r.triggerText))+'</div>'):'';
  return '<div class="ft-run">'+
    '<div style="display:flex;justify-content:space-between;gap:8px;align-items:center;flex-wrap:wrap">'+
    '<strong style="font-size:11px;color:var(--text)">'+esc(r.workflowId||'')+'</strong>'+
    '<span class="state-pill '+pillClass(r.state)+'">'+esc(pillLabel(r.state))+'</span></div>'+
    trig+
    '<span class="ft-run-meta"><strong style="color:var(--text)">当前阶段</strong> · '+esc(r.currentStage)+
    ' &nbsp;· <strong style="color:var(--text)">负责 AG</strong> · '+esc(r.stageAgent||'—')+
    ' &nbsp;· <strong style="color:var(--text)">耗时</strong> · '+esc(r.elapsedLabel)+'</span>'+
    '<div class="ft-run-sm"><code>'+esc((r.runId||'').slice(0,12))+'</code>'+(String(r.featureId||'')?(' · fid '+esc(r.featureId)):'')+(String(r.orAnchor||'')?' · '+esc(String(r.orAnchor)): '')+'</div>'+
    stagesHtml+chain+'</div>';
}

function renderFeatures() {
  var h = '';
  var vis = visibleFeatures();
  for (var i=0;i<vis.length;i++) {
    var f=vis[i], e=f.id===editingId;
    var exp=! !expandedFeat[f.id];
    h+='<div class="ft-card'+(e?' editing':'')+'" id="fc-'+K(f.id)+'" data-fid="'+K(f.id)+'">';
    h+='<div class="ft-head">';
    h+='<div style="flex:1;min-width:0">';
    if(e){
      h+='<div class="ft-name">'+esc(f.name)+'</div>';
      h+='<div class="ft-meta">';
      h+='<select data-fid="'+K(f.id)+'" data-field="status">'+['规划中','已生成','开发中','测试中','已交付'].map(function(s){ return '<option value="'+s+'"'+(f.status===s?' selected':'')+'>'+s+'</option>'; }).join('')+'</select>';
      h+='<select data-fid="'+K(f.id)+'" data-field="phase">'+['设计','实现','测试','评审','发布'].map(function(s){ return '<option value="'+s+'"'+(f.phase===s?' selected':'')+'>'+s+'</option>'; }).join('')+'</select>';
      h+='<input data-fid="'+K(f.id)+'" data-field="owner" value="'+esc(f.owner||'')+'" size="8"/>';
      h+='</div>';
    } else {
      h+='<div class="ft-name">'+esc(f.name)+'</div>';
      var kb=f.kanbanBadge;
      if(kb&&kb.cardType){
        if(kb.origin==='OR'){
          var tip2=String(kb.summary||'');
          h+='<div class="ft-kb" title="'+esc(tip2)+'"><span class="kb-badge kb-badge--is-or">OR</span>'+
            (kb.orSource?'<span class="kb-or">'+esc(String(kb.orSource))+'</span>':'')+'</div>';
        } else {
          var bcls2=(kb.cardType==='sr'||kb.tint==='gray')?'kb-badge kb-badge--sr':'kb-badge kb-badge--ft';
          var lbl2=kb.cardType==='sr'?'SR':'Feature';
          var tip2=String((kb.cardType==='sr'?(kb.parentFeatureLabel||kb.summary):kb.summary)||'');
          h+='<div class="ft-kb" title="'+esc(tip2)+'"><span class="'+bcls2+'">'+lbl2+'</span>'+
            (kb.orSource?'<span class="kb-or">'+esc(String(kb.orSource))+'</span>':'')+'</div>';
        }
      }
      h+='<div class="ft-meta">';
      h+='<span class="ft-phase '+(f.phase||'')+'">'+(f.phase||'—')+'</span>';
      h+='<span>'+esc(f.owner||'—')+'</span>';
      h+='<span style="color:var(--muted)">'+esc(f.status||'')+'</span>';
      h+='</div>';
    }
    h+='</div>';
    h+='<button type="button" class="ft-pen" data-fedit="'+K(f.id)+'" title="编辑特性">✎</button>';
    h+='</div>';
    if(exp){
      var rl=sortRunsFreshFirst(runsByFeat[f.id]||[]);
      h+='<div class="ft-expand">';
      h+='<div class="ft-chain-h">本特性 workflow runs（workflow:runs 索引）</div>';
      if(!rl.length){ h+='<div class="ft-empty">暂无与该特性 featureId 绑定的 run · 可下拉关联特性，或让正文包含特性名称以自动推断。</div>';
      } else { for(var k=0;k<rl.length;k++) h+=ftRunHtml(rl[k]); }
      h+='</div>';
    }
    h+='</div>';
  }
  var archN = Math.max(0, features.length - vis.length);
  document.getElementById('ftSection').innerHTML = '<h3 style="font-size:13px;font-weight:600;margin:0 0 8px">特性矩阵 <span style="font-weight:400;color:#9ca3af">'+vis.length+' 活跃'+(archN?(' · '+archN+' 已归档隐藏'):'')+' · 单击展开 run · ✎ 编辑</span></h3>'+
    '<div class="ft-add-bar"><input id="newFeatName" type="text" maxlength="160" placeholder="新特性名称"/>'+
    '<button type="button" id="newFeatBtn">新增特性</button></div><div class="ft-grid">'+h+'</div>';

  (function(){
    var btn=document.getElementById('newFeatBtn'), inp=document.getElementById('newFeatName');
    if(!btn||!inp)return;
    btn.onclick=function(){
      var nm=String(inp.value||'').trim(); if(!nm){ alert('请填写特性名称'); return; }
      btn.disabled=true;
      fetch('/api/features',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:nm,owner:'',status:'规划中'})})
        .then(function(r){ return r.json().then(function(j){ return {r:r,j:j}; }); })
        .then(function(x){
          if(!x.r.ok) throw new Error(x.j.error||('HTTP '+x.r.status));
          inp.value='';
          return poll();
        })
        .catch(function(e){ alert('新增失败: '+e.message); })
        .finally(function(){ btn.disabled=false; });
    };
    inp.onkeydown=function(ev){ if(ev.key==='Enter'){ ev.preventDefault(); btn.click(); } };
  })();

  for(var ii=0;ii<vis.length;ii++){ (function(f){
    var el=document.getElementById('fc-'+K(f.id));
    var pen= el ? el.querySelector('.ft-pen') : null;
    if(!el)return;
    el.onclick=function(ev){
      if(ev.target.closest('.ft-pen')) return;
      if(ev.target.closest('select')||ev.target.closest('input')) return;
      expandedFeat[f.id]= !expandedFeat[f.id];
      renderFeatures();
    };
    if(pen){
      pen.onclick=function(ev){
        ev.stopPropagation();
        editingId=(editingId===f.id?null:f.id);
        renderFeatures();
      };
    }
  })(vis[ii]); }

  var sel=document.querySelectorAll('.ft-meta select,.ft-meta input');
  for(var j=0;j<sel.length;j++){
    sel[j].onchange = function(){
      var fid=this.dataset.fid, field=this.dataset.field, val=this.value;
      for(var n=0;n<features.length;n++) if(features[n].id===fid){ features[n][field]=val; break; }
      saveFeatures();
    };
  }
}

async function saveFeatures() {
  await fetch('/api/features',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(features)}).catch(function(){});
}

// ── Kanban render ──
function cardHtml(c) {
  var failed = String(c.state||'').toLowerCase()==='failed';
  var pill = pillClass(c.state);
  var laneDone = String(c.lane || '') === 'done';
  var label = pillLabel(c.state);
  if (!failed && laneDone && pill === 'todo') { pill = 'completed'; label = '完成'; }
  var err = failed && c.error ? '<div class="err-line">'+esc(c.error)+'</div>' : '';
  var kb = c.kanbanBadge;
  var kbSeg = '';
  if (kb && kb.cardType) {
    if (kb.origin === 'OR') {
      var tip = esc(String(kb.summary || ''));
      kbSeg = '<div class="kb-row" title="'+tip+'"><span class="kb-badge kb-badge--is-or">OR</span>'+
        (kb.orSource ? '<span class="kb-or">'+esc(String(kb.orSource))+'</span>' : '')+'</div>';
    } else {
      var bcls = (kb.cardType === 'sr' || kb.tint === 'gray') ? 'kb-badge kb-badge--sr' : 'kb-badge kb-badge--ft';
      var lbl = kb.cardType === 'sr' ? 'SR' : 'Feature';
      var tip = esc(String((kb.cardType === 'sr' ? (kb.parentFeatureLabel || kb.summary) : kb.summary) || ''));
      kbSeg = '<div class="kb-row" title="'+tip+'"><span class="'+bcls+'">'+lbl+'</span>'+
        (kb.orSource ? '<span class="kb-or">'+esc(String(kb.orSource))+'</span>' : '')+'</div>';
    }
  }
  var trigLine = (c.triggerText&&String(c.triggerText).trim()) ? ('<div class="card-text">OR: '+esc(triggerTextPreview100(c.triggerText))+'</div>') : '';
  var chainStr = String(c.serialChain!=null&&c.serialChain!==undefined ? c.serialChain : '');
  var chainSeg = '';
  if (chainStr) {
    var excerpt = chainStr.length > 120 ? chainStr.slice(0,120)+'…' : chainStr;
    chainSeg = '<span><strong>链路</strong> · '+esc(excerpt)+'</span>';
  }
  var rid = typeof c.runId === 'string' ? c.runId : String(c.runId||'');
  return '<div class="card'+(failed?' card--fail':'')+'">'+
    '<div class="card-head"><div class="card-name">'+esc(c.name)+'</div>'+
    '<span class="state-pill '+pill+'">'+esc(label)+'</span></div>'+
    kbSeg+
    trigLine+
    '<div class="card-meta">'+
    '<span><strong>阶段</strong> · '+esc(c.currentStage)+'</span>'+
    '<span><strong>AG</strong> · '+esc(c.stageAgent||'—')+'</span>'+
    '<span><strong>耗时</strong> · '+esc(c.elapsedLabel)+'</span>'+
    '<span><strong>run</strong> · <code>'+esc(rid.slice(0,8))+'…</code></span>'+
    chainSeg+
    '</div>'+err+'</div>';
}

var _boardData = null;
function render(data) {
  var dot = document.getElementById('dot'), st = document.getElementById('stxt');
  var ws = (data && Number.isFinite(Number(data.wsClients))) ? Number(data.wsClients) : Number(data.wsClients||0)||0;
  if (st) {
    if (data && data.redisOnline) {
      if (dot) dot.className = 'dot ok';
      st.textContent = '引擎在线 · Redis OK · WS '+ws;
    } else {
      if (dot) dot.className = 'dot bad';
      st.textContent = 'Redis 不可达 · WS '+ws;
    }
  }
  try {
    _boardData = data;
    features = (data && data.features) || [];
    runsByFeat = (data && data.runsByFeature) || {};
    var proj = document.getElementById('proj');
    if (proj) proj.textContent = (data && data.project) || 'Workflow';
    populateFeatSelectors();
    var s = (data && data.summary) || {};
    var mx = document.getElementById('metrics');
    if (mx) {
      mx.innerHTML =
      '<div class="metric run"><small>运行中</small><b>'+(s.running||0)+'</b></div>'+
      '<div class="metric fail"><small>失败</small><b>'+(s.failed||0)+'</b></div>'+
      '<div class="metric done"><small>完成</small><b>'+(s.completed||0)+'</b></div>';
    }
    ['todo','running','done'].forEach(function(lane){
      var el = document.getElementById('lane-'+lane);
      var cards = (data && data.columns && data.columns[lane]) || [];
      if (!el) return;
      try {
        el.innerHTML = cards.length ? cards.map(cardHtml).join('') : '<div class="empty">暂无</div>';
      } catch (laneErr) {
        el.innerHTML = '<div class="empty">卡片渲染异常 · '+esc(String(laneErr&&laneErr.message||laneErr))+'</div>';
      }
    });
    renderFeatures();
  } catch (e) {
    if (st) st.textContent = '渲染异常: '+(e && e.message ? e.message : String(e));
    if (dot) dot.className = 'dot bad';
    try { console.error('[workflow board render]', e); } catch (_) {}
  }
}

async function poll() {
  // 🔥 强制诊断：立即更新 stxt 证明 poll() 被执行了
  try {
    var st = document.getElementById('stxt');
    if (st) st.textContent = 'poll 已执行…';
  } catch(_) {}

  try {
    var r=await fetch('/api/workflow/status?format=json',{headers:{'Accept':'application/json'}});
    if(!r.ok) throw new Error('HTTP '+r.status);
    var data = await r.json();
    // 🔥 诊断：在 render 前先更新状态
    try {
      var st2 = document.getElementById('stxt');
      if (st2) st2.textContent = 'API OK, 正在渲染…';
    } catch(_) {}
    render(data);
  } catch(e) {
    var msg = e ? (e.message || String(e)) : 'unknown';
    document.getElementById('stxt').textContent = '拉取失败: ' + msg;
    document.getElementById('dot').className='dot bad';
  }
}

function clearOrComposerFieldErrors() {
  var ids=['orErrBody','orErrValue','orErrConstraints','orErrAcceptance','orErrScenario'];
  for(var i=0;i<ids.length;i++){ var e=document.getElementById(ids[i]); if(e) e.textContent=''; }
  var ta=document.querySelectorAll('.modal-or-composer textarea.or-req-field');
  for(var j=0;j<ta.length;j++) ta[j].classList.remove('input-err');
}

function validateOrComposerForm() {
  clearOrComposerFieldErrors();
  var ok=true;
  var pairs=[
    {id:'orBody', err:'orErrBody'},
    {id:'orValue', err:'orErrValue'},
    {id:'orConstraints', err:'orErrConstraints'},
    {id:'orAcceptance', err:'orErrAcceptance'},
    {id:'orScenario', err:'orErrScenario'}
  ];
  for(var i=0;i<pairs.length;i++){
    var el=document.getElementById(pairs[i].id);
    var v=(el&&el.value||'').trim();
    if(!v){
      ok=false;
      var errEl=document.getElementById(pairs[i].err);
      if(errEl) errEl.textContent='此项为必填';
      if(el) el.classList.add('input-err');
    }
  }
  return ok;
}

function buildOrStructuredText() {
  var b=(document.getElementById('orBody').value||'').trim();
  var val=(document.getElementById('orValue').value||'').trim();
  var c=(document.getElementById('orConstraints').value||'').trim();
  var a=(document.getElementById('orAcceptance').value||'').trim();
  var s=(document.getElementById('orScenario').value||'').trim();
  var L=String.fromCharCode(10);
  return '## 需求正文'+L+b+L+L+'## 需求价值'+L+val+L+L+'## 规格约束'+L+c+L+L+'## 验收标准'+L+a+L+L+'## 场景描述'+L+s;
}

function openOrComposerModal() {
  var bg=document.getElementById('orComposerModalBg');
  if(!bg) return;
  populateFeatSelectors();
  clearOrComposerFieldErrors();
  var draft=(document.getElementById('evtText').value||'').trim();
  var ob=document.getElementById('orBody');
  if(ob && draft && !(String(ob.value||'').trim())) ob.value=draft;
  bg.classList.add('open');
}

function resetOrComposerForm() {
  var ids=['orBody','orValue','orConstraints','orAcceptance','orScenario'];
  for(var i=0;i<ids.length;i++){ var el=document.getElementById(ids[i]); if(el) el.value=''; }
  var oa=document.getElementById('orAnchorOrModal'); if(oa) oa.value='';
  var fs=document.getElementById('featAssocOrModal'); if(fs) fs.value='';
  clearOrComposerFieldErrors();
}

async function submitPromptModal() {
  var text=(document.getElementById('promptText').value||'').trim();
  var feat=document.getElementById('featAssocPrompt');
  var orEl=document.getElementById('orAnchorPrompt');
  var featureId=(feat&&feat.value||'').trim();
  var orAnchor=(orEl&&orEl.value||'').trim();
  if(!text)return;
  var btn=document.getElementById('sendPrompt');
  btn.disabled=true;
  try {
    var resp=await fetch('/api/events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text, featureId: featureId||undefined, orAnchor: orAnchor||undefined, source: 'workflow_composer'})});
    var j=await resp.json().catch(function(){return{};});
    if(!resp.ok) throw new Error(j.error||('HTTP '+resp.status));
    document.getElementById('promptText').value='';
    document.getElementById('modalBg').classList.remove('open');
    setTimeout(poll,500);
  } catch(e) { alert('发送失败: '+e.message); }
  finally { btn.disabled=false; }
}

async function submitOrComposerModal() {
  if(!validateOrComposerForm()) return;
  var text=buildOrStructuredText();
  if(text.length>8192){ alert('合并后的正文超过 8192 字（服务端上限），请缩短各字段'); return; }
  var feat=document.getElementById('featAssocOrModal');
  var orEl=document.getElementById('orAnchorOrModal');
  var featureId=(feat&&feat.value||'').trim();
  var orAnchor=(orEl&&orEl.value||'').trim();
  var btn=document.getElementById('submitOrComposer');
  btn.disabled=true;
  try {
    var resp=await fetch('/api/events',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:text, featureId: featureId||undefined, orAnchor: orAnchor||undefined, source: 'workflow_composer'})});
    var j=await resp.json().catch(function(){return{};});
    if(!resp.ok) throw new Error(j.error||('HTTP '+resp.status));
    document.getElementById('evtText').value='';
    resetOrComposerForm();
    document.getElementById('orComposerModalBg').classList.remove('open');
    setTimeout(poll,500);
  } catch(e) { alert('发送失败: '+e.message); }
  finally { btn.disabled=false; }
}

document.getElementById('evtSend').onclick=function(){ openOrComposerModal(); };
document.getElementById('evtText').onkeydown=function(ev){ if(ev.key==='Enter'&&!ev.shiftKey){ ev.preventDefault(); openOrComposerModal(); } };
document.getElementById('openPrompt').onclick=function(){document.getElementById('modalBg').classList.add('open');populateFeatSelectors();};
document.getElementById('closeModal').onclick=function(){document.getElementById('modalBg').classList.remove('open');};
document.getElementById('sendPrompt').onclick=function(){ submitPromptModal(); };

document.getElementById('closeOrComposerModal').onclick=function(){ document.getElementById('orComposerModalBg').classList.remove('open'); };
document.getElementById('submitOrComposer').onclick=function(){ submitOrComposerModal(); };

(function bindOrComposerInputs(){
  var ids=['orBody','orValue','orConstraints','orAcceptance','orScenario'];
  var errMap={ orBody:'orErrBody', orValue:'orErrValue', orConstraints:'orErrConstraints', orAcceptance:'orErrAcceptance', orScenario:'orErrScenario' };
  for(var i=0;i<ids.length;i++){(function(fid){
    var el=document.getElementById(fid);
    if(!el)return;
    el.oninput=function(){
      if(!(String(el.value||'').trim())) return;
      el.classList.remove('input-err');
      var eid=errMap[fid]; if(eid){ var pe=document.getElementById(eid); if(pe) pe.textContent=''; }
    };
  })(ids[i]); }
})();

// click outside modal to close
document.getElementById('modalBg').onclick=function(ev){if(ev.target===this)this.classList.remove('open');};
document.getElementById('orComposerModalBg').onclick=function(ev){ if(ev.target===this) this.classList.remove('open'); };

var _issueCreateBg = document.getElementById('issueCreateModalBg');
if (_issueCreateBg) _issueCreateBg.onclick = function (ev) { if (ev.target === this) this.classList.remove('open'); };
var _openIssueBtn = document.getElementById('openIssueCreate');
if (_openIssueBtn) _openIssueBtn.onclick = function () { openIssueCreateModal(); };
var _closeIssueBtn = document.getElementById('closeIssueCreate');
if (_closeIssueBtn) _closeIssueBtn.onclick = function () { var bg = document.getElementById('issueCreateModalBg'); if (bg) bg.classList.remove('open'); };
var _submitIssueBtn = document.getElementById('submitIssueCreate');
if (_submitIssueBtn) _submitIssueBtn.onclick = function () { submitIssueCreateModal(); };

poll(); setInterval(function () { poll(); if (activeMainPanel === 'ors') loadOrs(); if (activeMainPanel === 'issues') loadIssues(); if (activeMainPanel === 'docs') loadDoc(); }, 5000);
try{
  var ws=new WebSocket((location.protocol==='https:'?'wss:':'ws:')+'//'+location.host+'/');
  ws.onmessage=function(){ poll(); if (activeMainPanel === 'ors') loadOrs(); if (activeMainPanel === 'issues') loadIssues(); if (activeMainPanel === 'docs') loadDoc(); };
}catch(_){}

document.getElementById('tabWorkflow').onclick = function () { setMainPanel('workflow'); };
document.getElementById('tabOrs').onclick = function () { setMainPanel('ors'); };
document.getElementById('tabIssues').onclick = function () { setMainPanel('issues'); };
document.getElementById('tabDocs').onclick = function () { setMainPanel('docs'); };

/** 轻量 Markdown → HTML（项目文档用，非通用解析器） */
function renderMarkdown(md) {
  var lines = splitMarkdownLines(md);
  var out = [];
  var inFence = false;
  var fenceBuf = [];
  function inlineFmt(s) {
    var t = esc(s);
    t = t.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    t = t.replace(/\x60([^\x60]+)\x60/g, '<code>$1</code>');
    t = t.replace(/[[]([^]]+)]((https?:[^)]+))/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    return t;
  }
  for (var i = 0; i < lines.length; i++) {
    var line = lines[i];
    if (/^\x60\x60\x60/.test(line.trim())) {
      if (inFence) {
        out.push('<pre><code>' + esc(fenceBuf.join(NL)) + '</code></pre>');
        fenceBuf = [];
        inFence = false;
      } else { inFence = true; }
      continue;
    }
    if (inFence) { fenceBuf.push(line); continue; }
    if (!line.trim()) { out.push('<br/>'); continue; }
    if (/^### /.test(line)) { out.push('<h3>' + inlineFmt(line.slice(4)) + '</h3>'); continue; }
    if (/^## /.test(line)) { out.push('<h2>' + inlineFmt(line.slice(3)) + '</h2>'); continue; }
    if (/^# /.test(line)) { out.push('<h1>' + inlineFmt(line.slice(2)) + '</h1>'); continue; }
    if (/^[-*] /.test(line)) {
      out.push('<ul>');
      for (; i < lines.length && /^[-*] /.test(lines[i]); i++) {
        out.push('<li>' + inlineFmt(lines[i].replace(/^[-*] /, '')) + '</li>');
      }
      i--;
      out.push('</ul>');
      continue;
    }
    if (isMarkdownTableRow(line)) {
      var block = [line];
      while (i + 1 < lines.length && isMarkdownTableRow(lines[i + 1])) { i++; block.push(lines[i]); }
      out.push('<pre class="md-table">' + esc(block.join(NL)) + '</pre>');
      continue;
    }
    out.push('<p>' + inlineFmt(line) + '</p>');
  }
  if (inFence && fenceBuf.length) out.push('<pre><code>' + esc(fenceBuf.join(NL)) + '</code></pre>');
  return out.join('');
}

async function loadDoc() {
  var el = document.getElementById('docContent'), sel = document.getElementById('docSelect');
  if (!el) return;
  var name = (sel && sel.value) ? sel.value : 'AGENTS.md';
  try {
    var enc = encodeURIComponent(name).replace(/%2F/g, '');
    var r = await fetch('/api/docs/' + enc, { headers: { 'Accept': 'application/json' } });
    var j = await r.json().catch(function () { return {}; });
    if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status));
    el.className = 'doc-md';
    el.innerHTML = renderMarkdown(j.content || '');
  } catch (e) {
    el.className = 'doc-md doc-loading';
    el.textContent = '加载失败：' + e.message;
  }
}

(function bindDocSelect() {
  var sel = document.getElementById('docSelect');
  if (sel) sel.onchange = function () { loadDoc(); };
})();

(function () {
  var tb = document.getElementById('orsTbody');
  if (!tb) return;
  tb.onclick = function (ev) {
    var b = ev.target && ev.target.closest && ev.target.closest('button[data-or-act]');
    if (!b) return;
    var act = b.getAttribute('data-or-act');
    var rid = b.getAttribute('data-run-id') || '';
    if (act === 'progress') { setMainPanel('workflow'); poll(); }
    else if (act === 'retry') retryOrRow(rid);
    else if (act === 'del') deleteOrRow(rid);
  };
})();
</script></body></html>`;

/** 最近一次 listen 的实际端口（供能力与 reload 推导 baseUrl） */
let statusAdvertisedPort = 19801;

/**
 * 从 BOARD_HTML（看板嵌入脚本）中抓取 fetch/WS 用到的路径片段，再结合 listen 端口组装「操作能力」说明。
 * 供 `/sync` 能力维度拉取 OR 视图（GET /api/ors）等与观点摘要不同的运行时端点清单。
 *
 * @param {{ boardHtml?: string, listenPort?: number, publicHost?: string }} [opts]
 * @returns {{ chapterMarkdown: string, baseUrl: string, endpoints: Array<{ path: string, methods: string[], note?: string }>, wsUrl: string, publicHost: string, listenPort: number }}
 */
export function buildCapabilitiesPayload(opts = {}) {
  const boardHtml = opts.boardHtml !== undefined && opts.boardHtml !== ''
    ? String(opts.boardHtml)
    : BOARD_HTML;
  const listenPort = Number.isFinite(Number(opts.listenPort))
    ? Number(opts.listenPort)
    : statusAdvertisedPort;
  const publicHost = envStr(
    'WORKFLOW_PUBLIC_HOST',
    String(opts.publicHost || '127.0.0.1').trim() || '127.0.0.1',
  );
  const baseUrl = `http://${publicHost}:${listenPort}`;
  const wsUrl = `ws://${publicHost}:${listenPort}/`;

  /** @type {Map<string, { methods: Set<string>, note?: string }>} */
  const byPath = new Map();

  function addEp(pathRaw, methods, note) {
    const p = String(pathRaw || '').trim();
    if (!p.startsWith('/')) return;
    if (!byPath.has(p)) byPath.set(p, { methods: new Set() });
    const row = byPath.get(p);
    const arr = Array.isArray(methods) ? methods : [methods];
    for (const m of arr) {
      const u = String(m || '').trim().toUpperCase();
      if (u) row.methods.add(u);
    }
    if (note && !row.note) row.note = note;
  }

  /** @param {number} idxAfterClosingQuote fetch('path' 末尾引号之后的索引 */
  function sniffHttpMethod(idxAfterClosingQuote) {
    const tail = boardHtml.slice(idxAfterClosingQuote, idxAfterClosingQuote + 260);
    const md = /\bmethod\s*:\s*['"](GET|POST|PUT|DELETE|PATCH)['"]/i.exec(tail);
    return md ? md[1].toUpperCase() : 'GET';
  }

  const fetchRe = /\bfetch\s*\(\s*(['"])(\/(?:api|workspace)[^'"]*)\1/g;
  let fm;
  while ((fm = fetchRe.exec(boardHtml)) !== null) {
    let p = fm[2];
    const qIdx = p.indexOf('?');
    if (qIdx >= 0) p = p.slice(0, qIdx);
    while (p.length > 1 && p.endsWith('/')) p = p.slice(0, -1);
    const afterQuoted = fm.index + fm[0].length;
    const methodGuess = sniffHttpMethod(afterQuoted);
    addEp(p || '/', [methodGuess]);
  }

  addEp('/', ['WS'], '实时推送 · BOARD_HTML 中 `WebSocket(ws|wss)//host/`');
  addEp('/api/workflow/status', ['GET'], 'HTML 含 %BOOT%；`?format=json` 返回 buildBoard JSON');
  addEp('/api/events', ['POST'], '写入 Stream + FIFO 绑定；无规则匹配时 FALLBACK 起单。可传 sourceDedupKey/channelDedupKey（未传 orAnchor 时映射为 SRC-* 合成锚点，活跃期内去重）');
  addEp('/api/ors', ['GET'], '飞书/OpenClaw 侧陈小二：**先于此拉 OR**，勿仅从 Redis Stream 推断');
    addEp('/api/ors/:runId', ['PATCH', 'DELETE'], 'PATCH draft→approved 并入队；DELETE 删除 run + 索引 + busy 指针');
  addEp('/api/issues', ['GET', 'POST'], 'Pilot 问题单：列表 GET · 创建 POST；支持 Idempotency-Key 幂等');
  addEp('/api/entities/:entityType/:entityId', ['GET'], 'feat-87：单实体快照 + CRUD 审计时间线（响应前追加一条 READ；`entityType`=issue|feature）');
  addEp('/api/issues/by-or', ['GET'], 'feat-6：`?anchor=` OR 锚点反查关联的 issueId 列表（Redis SET）');
  addEp('/api/issues/:issueId', ['PATCH', 'DELETE'], 'feat-6：PATCH 更新 / DELETE 删除问题单并回收 OR↔issue 双向索引');
  addEp('/api/webhooks/github', ['POST'], 'feat-5：GitHub `issues` webhook → Redis，`X-Hub-Signature-256` 可选（GITHUB_WEBHOOK_SECRET）');
  addEp('/api/webhooks/channel/:channel', ['POST'], 'feat-88/90：`channel`=feishu|slack|timer；timer 同源 5 分钟窗口合并 `mergeRunId`（可 `mergeWindowMs`/`mergeKey`）+ 入库');
  addEp('/api/channel-adapters/ingests', ['GET'], 'feat-88：最近入库的多渠道触发记录 `?limit=`');
  addEp('/webhook/feishu', ['POST'], 'feat-89：飞书 IM 事件入口（签名校验 + 入库 + 回环 POST /api/events）');
  addEp('/webhook/slack', ['POST'], 'feat-89：Slack IM（Events JSON 或 Slash Command，签名校验 + 入库 + 回环 /api/events）');
  addEp('/api/sync/capabilities', ['GET'], '`/sync` 能力增补：返回 chapterMarkdown JSON，飞书/OpenClaw 侧应并入同步 payload');
  addEp('/api/docs/:name.md', ['GET'], 'basename only，例如 /api/docs/AGENTS.md');
  addEp('/api/rules/reload', ['POST'], '清规则磁盘缓存后立即广播 capabilities_sync · 等价 `POST /api/workflow/reload`');
  addEp('/api/workflow/reload', ['POST'], '同上 `/api/rules/reload`');
  addEp('/api/workflow/restart', ['POST'], '不代替 systemd：仅广播 capabilities_sync，供运维或 /sync 在「重启后」对齐能力');
  addEp('/api/baseline-pipeline/health', ['GET'], 'feat-52：基线采集管道健康度（`pm.data_gap_rate` 估算、末次 tick 延迟 SLO）');
  addEp('/api/utilization-dashboard/summary', ['GET'], 'feat-57：按日×小时×模型的利用率汇总（热力图数据源 JSON）');
  addEp('/api/utilization-dashboard/export.csv', ['GET'], 'feat-57：按 UTC 日导出 CSV（`?date=YYYY-MM-DD`）');
  addEp('/api/utilization-dashboard/ingest', ['POST'], 'feat-57：写入 GPU/CPU/时间片占用样本（JSON body）');
  addEp('/api/experiment-control/dispatch', ['POST'], 'feat-56：对照实验单次派发（双实例 + 共享 taskIdPrefix）');
  addEp('/api/experiment-control/last', ['GET'], 'feat-56：最近一次对照实验派发记录（Redis）');
  addEp('/api/token/usage', ['GET'], 'spawn token 审计按日×AG 汇总 `?days=`；含 redlines 解析与 frozen 标志');
  addEp('/api/token/usage/detail', ['GET'], 'spawn 逐条明细 `?hours=`（LPUSH 队列，跨日合并）');

  /** @type {Array<{ path: string, methods: string[], note?: string }>} */
  const endpoints = [...byPath.entries()]
    .map(([path, row]) => ({
      path,
      methods: [...row.methods].sort(),
      note: row.note,
    }))
    .sort((a, b) => a.path.localeCompare(b.path));

  const lines = [];
  lines.push('## Workflow 操作能力同步（自动生成）');
  lines.push('');
  lines.push(`> 本节由 status 服务从 **BOARD_HTML** 模板中的 \`fetch\` 路径推导，并结合当前监听端口拼装完整 URL。**观点级**结论仍走 MEMORY/RAG；**能力级**请以本节与 \`GET /api/sync/capabilities\` 为准。`);
  lines.push('');
  lines.push('### OR-SYNC-01 / 跨通道对齐');
  lines.push('');
  lines.push('- 飞书/OpenClaw 侧执行 `/sync` 时除观点摘要外，应合并本节或请求 `GET /api/sync/capabilities` JSON 中的 `chapterMarkdown`。');
  lines.push(`- **看 OR**：\`curl -s '${baseUrl}/api/ors' | jq\`（或等价 HTTP 客户端），不要仅从 Redis Stream 推断 OR 正文。`);
  lines.push('');
  lines.push('### OR-ARC-EVOLVE-01（信道）');
  lines.push('');
  lines.push('- **AG 间统一 SSH 认证**属于主机/网关层能力，BOARD_HTML 中不可见；实现与密钥分发请以各 AG 宿主上的 OpenClaw/运维文档为准，本节仅保证 **HTTP/WebSocket workflow 端口**可被重复发现。');
  lines.push('');
  lines.push('### 入口与时间线');
  lines.push('');
  lines.push(`- **看板（HTML）**: \`${baseUrl}/api/workflow/status\``);
  lines.push(`- **看板（JSON）**: \`${baseUrl}/api/workflow/status?format=json\``);
  lines.push(`- **WebSocket**: \`${wsUrl}\``);
  lines.push('');
  lines.push('### API 一览（方法与路径）');
  lines.push('');
  for (const row of endpoints) {
    const m = row.methods.length ? row.methods.join(', ') : 'GET';
    const abs = `${baseUrl}${row.path}`;
    lines.push(`- **${m}** \`${row.path}\` → \`${abs}\`${row.note ? ` — ${row.note}` : ''}`);
  }
  lines.push('');
  lines.push('_generatedAt: ' + new Date().toISOString() + '_');

  return {
    chapterMarkdown: lines.join('\n'),
    baseUrl,
    endpoints,
    wsUrl,
    publicHost,
    listenPort,
  };
}

function broadcastCapabilitiesSync(reason) {
  try {
    const cap = buildCapabilitiesPayload({ boardHtml: BOARD_HTML });
    broadcast({
      type: 'capabilities_sync',
      reason: String(reason || ''),
      chapterMarkdown: cap.chapterMarkdown,
      baseUrl: cap.baseUrl,
      wsUrl: cap.wsUrl,
      endpoints: cap.endpoints,
    });
  } catch (e) {
    console.warn('[status] broadcastCapabilitiesSync failed:', e.message || e);
  }
}

// ── HTTP server ──
export function createStatusHttpServer(port = 19801) {
  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url || '/', `http://${req.headers.host}`);

      // GET /api/health — 健康检查（不依赖 Redis，纯内存响应）
      if (req.method === 'GET' && url.pathname === '/api/health') {
        res.writeHead(200, jsonH());
        res.end(JSON.stringify({ ok: true, service: 'workflow-engine' }));
        return;
      }

      // GET /api/token/usage — spawn 用量按 AG 汇总（多日）
      if (req.method === 'GET' && url.pathname === '/api/token/usage') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        let days = Number.parseInt(String(url.searchParams.get('days') ?? '1'), 10);
        if (!Number.isFinite(days) || days < 1) days = 1;
        try {
          const rawRed = await redisRef.get(BUDGET_REDLINES_KEY).catch(() => null);
          const redlines = parseBudgetRedlines(rawRed);
          const frozen = await isBudgetFrozen(redisRef);
          const summary = await getTokenUsageSummaryMultiDay(redisRef, days);
          /** 便于验收与 jq：`days=1` 时与 `summary[0].agents` 等价的一维列表 */
          const list = days === 1 && summary[0] ? summary[0].agents : null;
          res.writeHead(200, jsonH());
          res.end(
            JSON.stringify({
              ok: true,
              days,
              frozen,
              redlines,
              summary,
              ...(list ? { list } : {}),
            })
          );
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/token/usage/detail — 逐条 spawn 明细
      if (req.method === 'GET' && url.pathname === '/api/token/usage/detail') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        let hours = Number.parseInt(String(url.searchParams.get('hours') ?? '24'), 10);
        if (!Number.isFinite(hours) || hours < 1) hours = 24;
        try {
          const entries = await getTokenUsageDetailSince(redisRef, hours);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, hours, entries }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/entities/:entityType/:entityId — feat-87：单实体快照 + CRUD 审计时间线（本请求记一条 READ）
      if (req.method === 'GET') {
        const mEnt = /^\/api\/entities\/([^/]+)\/([^/]+)$/u.exec(url.pathname);
        if (mEnt) {
          if (!redisRef) {
            res.writeHead(503, jsonH());
            res.end(JSON.stringify({ error: 'redis not attached' }));
            return;
          }
          const entityType = decodeURIComponent(mEnt[1] || '').trim().toLowerCase();
          const entityId = decodeURIComponent(mEnt[2] || '').trim();
          if (!['issue', 'feature'].includes(entityType)) {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: 'unsupported entityType (issue|feature)' }));
            return;
          }
          const actor = actorFromReq(req);
          try {
            /** @type {unknown} */
            let snapshot = null;
            if (entityType === 'issue') {
              const sid = sanitizeSegment(entityId, 120);
              const ik = issueRedisKey(sid);
              if (!ik) {
                res.writeHead(400, jsonH());
                res.end(JSON.stringify({ error: 'invalid entity id' }));
                return;
              }
              const h = await redisRef.hgetall(ik);
              if (!h?.issueId) {
                res.writeHead(404, jsonH());
                res.end(JSON.stringify({ error: 'not found' }));
                return;
              }
              snapshot = issueFromHash(h);
            } else {
              const fraw = await redisRef.get(FEATURES_KEY);
              /** @type {any[]} */
              let list = [];
              try {
                const parsed = fraw ? JSON.parse(fraw) : [];
                list = Array.isArray(parsed) ? parsed : [];
              } catch {
                list = [];
              }
              const row = list.find((f) => f && typeof f === 'object' && String(f.id || '') === entityId);
              if (!row) {
                res.writeHead(404, jsonH());
                res.end(JSON.stringify({ error: 'not found' }));
                return;
              }
              snapshot = row;
            }
            try {
              await appendAuditTrail(redisRef, {
                entityType,
                entityId,
                action: 'READ',
                actor,
                meta: { via: 'GET /api/entities' },
              });
            } catch (e) {
              console.error('[audit-trail] READ append', e.message || e);
            }
            const events = await readAuditTrail(redisRef, entityType, entityId, { limit: 120 });
            res.writeHead(200, jsonH());
            res.end(JSON.stringify({ ok: true, entityType, entityId, snapshot, events }));
          } catch (e) {
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: String(e.message || e) }));
          }
          return;
        }
      }

      // GET /api/baseline-pipeline/health — feat-52 基线采集管道（Redis tick + 缺口率）
      if (req.method === 'GET' && url.pathname === '/api/baseline-pipeline/health') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        try {
          const health = await getBaselinePipelineHealth(redisRef);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, ...health }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/experiment-control/dispatch — feat-56 对照实验双实例派发
      if (req.method === 'POST' && url.pathname === '/api/experiment-control/dispatch') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        let body = '';
        try {
          body = await readBody(req);
        } catch {
          res.writeHead(413, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'payload too large' }));
          return;
        }
        /** @type {Record<string, unknown>} */
        let obj = {};
        if (body && body.trim()) {
          try {
            obj = JSON.parse(body);
          } catch {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ ok: false, error: 'invalid JSON body' }));
            return;
          }
        }
        const label = typeof obj.label === 'string' ? obj.label : '';
        try {
          const payload = await dispatchControlledExperimentPair(redisRef, { label });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, dispatch: payload }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/experiment-control/last — feat-56 最近一次派发
      if (req.method === 'GET' && url.pathname === '/api/experiment-control/last') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        try {
          const last = await getLastExperimentDispatch(redisRef);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, last }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/utilization-dashboard/summary — feat-57 利用率与饱和度（热力图数据）
      if (req.method === 'GET' && url.pathname === '/api/utilization-dashboard/summary') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        const date = url.searchParams.get('date') || '';
        try {
          const summary = await getUtilizationDashboardSummary(redisRef, date);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, ...summary }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/utilization-dashboard/export.csv — feat-57 按日 CSV
      if (req.method === 'GET' && url.pathname === '/api/utilization-dashboard/export.csv') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end('redis not attached\n');
          return;
        }
        const date = url.searchParams.get('date') || '';
        try {
          const csv = await buildUtilizationDailyCsv(redisRef, date);
          res.writeHead(200, {
            'Content-Type': 'text/csv; charset=utf-8',
            'Cache-Control': 'no-store',
          });
          res.end(csv);
        } catch (e) {
          res.writeHead(500, { 'Content-Type': 'text/plain; charset=utf-8' });
          res.end(String(e.message || e));
        }
        return;
      }

      // POST /api/utilization-dashboard/ingest — feat-57 外部样本摄入
      if (req.method === 'POST' && url.pathname === '/api/utilization-dashboard/ingest') {
        if (!redisRef) {
          res.writeHead(503, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'redis not attached' }));
          return;
        }
        let body = '';
        try {
          body = await readBody(req);
        } catch {
          res.writeHead(413, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'payload too large' }));
          return;
        }
        /** @type {Record<string, unknown>} */
        let obj = {};
        if (body && body.trim()) {
          try {
            obj = JSON.parse(body);
          } catch {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ ok: false, error: 'invalid JSON body' }));
            return;
          }
        }
        const modelId = typeof obj.modelId === 'string' ? obj.modelId : '';
        if (!modelId.trim()) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ ok: false, error: 'modelId required' }));
          return;
        }
        try {
          await recordUtilizationSample(redisRef, {
            modelId: modelId.trim(),
            ts: Number.isFinite(Number(obj.ts)) ? Number(obj.ts) : undefined,
            cpuUtil: obj.cpuUtil,
            gpuUtil: obj.gpuUtil,
            timeSliceUtil: obj.timeSliceUtil,
            source: typeof obj.source === 'string' ? obj.source : 'ingest',
          });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, featureId: 'feat-57' }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/sync/capabilities — 能力载荷（MEMORY.md payload 增补章节）；不依赖 Redis
      if (req.method === 'GET' && url.pathname === '/api/sync/capabilities') {
        try {
          const cap = buildCapabilitiesPayload({ boardHtml: BOARD_HTML });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({
            ok: true,
            chapterMarkdown: cap.chapterMarkdown,
            baseUrl: cap.baseUrl,
            wsUrl: cap.wsUrl,
            endpoints: cap.endpoints,
          }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/rules/reload 或 /api/workflow/reload — 「reload」：刷新 rules 磁盘缓存并推送 capabilities_sync
      if (req.method === 'POST'
        && (url.pathname === '/api/rules/reload' || url.pathname === '/api/workflow/reload')) {
        try {
          rulesCacheTs = 0;
          await loadRulesCached();
          broadcastCapabilitiesSync('reload');
          const cap = buildCapabilitiesPayload({ boardHtml: BOARD_HTML });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, reloaded: true, ...cap }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/workflow/restart — 「restart」钩子：不向 systemd 发信号；仅推送能力章节供 /sync / 监听方重新对齐
      if (req.method === 'POST' && url.pathname === '/api/workflow/restart') {
        try {
          broadcastCapabilitiesSync('restart');
          const cap = buildCapabilitiesPayload({ boardHtml: BOARD_HTML });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({
            ok: true,
            bounced: true,
            note: '此为 HTTP 层的「操作能力再见告」——真正进程重启仍由 systemd / 宿主负责',
            ...cap,
          }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ ok: false, error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/docs 及 /api/docs/<file>.md — 返回 docs/ 下 Markdown（不依赖 Redis）
      if (req.method === 'GET' && (url.pathname === '/api/docs' || url.pathname.startsWith('/api/docs/'))) {
        const tail = url.pathname.replace(/^\/api\/docs\/?/, '');
        let docName = tail ? path.basename(tail) : 'AGENTS.md';
        if (!docName.endsWith('.md')) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'invalid doc' }));
          return;
        }
        const docsRoot = path.resolve(path.join(__dirname, 'docs'));
        const docPath = path.resolve(path.join(docsRoot, docName));
        if (!docPath.startsWith(docsRoot + path.sep)) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'invalid path' }));
          return;
        }
        try {
          const content = await fs.readFile(docPath, 'utf8');
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, content }));
        } catch {
          res.writeHead(404, jsonH());
          res.end(JSON.stringify({ error: 'not found' }));
        }
        return;
      }

      // POST /api/events — ingest event to Redis Stream（与 engine.streamLoop 对齐：XADD + 绑定 FIFO）
      if (req.method === 'POST' && url.pathname === '/api/events') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({error:'redis not attached'})); return; }
        let body; try { body = await readBody(req); } catch { res.writeHead(413, jsonH()); res.end(JSON.stringify({error:'payload too large'})); return; }
        let text = '';
        let rawFeatureId = '';
        let rawOrAnchor = '';
        let rawTraceId = '';
        let rawSourceDedupKey = '';
        let evtSource = 'human_chat';
        /** @type {Record<string, unknown>} */
        let eventBodyObj = {};
        if (String(req.headers['content-type']||'').includes('json')) {
          let o;
          try { o = JSON.parse(body||'{}'); } catch { res.writeHead(400, jsonH()); res.end(JSON.stringify({error:'invalid JSON'})); return; }
          eventBodyObj = o && typeof o === 'object' && !Array.isArray(o) ? o : {};
          text = o.text || o.message || '';
          rawFeatureId = o.featureId ?? o.feature ?? '';
          rawOrAnchor = o.orAnchor ?? o.or ?? '';
          rawTraceId = o.traceId ?? o.clientTraceId ?? '';
          rawSourceDedupKey = String(o.sourceDedupKey ?? o.channelDedupKey ?? '').trim().slice(0, 800);
          if (o.source) evtSource = String(o.source || '').trim() || evtSource;
        } else {
          text = body;
        }
        text = String(text||'').trim().slice(0, 8192);
        if (!text) { res.writeHead(400, jsonH()); res.end(JSON.stringify({error:'empty'})); return; }

        evtSource = String(evtSource || 'human_chat').trim() || 'human_chat';

        const rules = await loadRulesCached();
        const matchers = buildMatchersFromRules(rules);
        const evt = { source: evtSource, text };
        const matchCount = countMatchedRules(evt, matchers);

        let featuresList = defaultFeatures;
        try {
          const fraw = await redisRef.get(FEATURES_KEY);
          if (fraw) featuresList = JSON.parse(fraw);
        } catch { featuresList = defaultFeatures; }

        let featureTrim = sanitizeSegment(rawFeatureId, 80);
        let featureIdInferred = false;
        if (!featureTrim) {
          featureTrim = inferFeatureIdFromText(text, featuresList);
          featureIdInferred = Boolean(featureTrim);
        }

        const traceTrim = sanitizeSegment(rawTraceId, 120);
        const userOrSan = sanitizeSegment(rawOrAnchor, 120);
        let syntheticOr = '';
        if (rawSourceDedupKey && !String(rawOrAnchor || '').trim()) {
          syntheticOr = `SRC-${createHash('sha256').update(rawSourceDedupKey, 'utf8').digest('hex').slice(0, 24)}`;
        }
        const orTrim = userOrSan || sanitizeSegment(syntheticOr, 120);

        if (evtSource === 'vitest' && !featureTrim && !orTrim && !traceTrim) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({
            error:
              `缺少关键关联键（${VITEST_CORRELATION_RULE_ID}）：Vitest 合成载荷在无法从正文推断 featureId 时，须显式提供 orAnchor 或 traceId。`,
          }));
          return;
        }

        if (featureTrim) {
          const fk = featActiveRedisKey(featureTrim);
          const busyRun = await verifyActivePointer(fk);
          if (busyRun) {
            res.writeHead(409, jsonH());
            res.end(JSON.stringify({ error: '该特性仍有运行中的工作流', busy: 'feature', busyRunId: busyRun }));
            return;
          }
        }
        if (orTrim) {
          const ok = orActiveRedisKey(orTrim);
          const busyRun = await verifyActivePointer(ok);
          if (busyRun) {
            res.writeHead(409, jsonH());
            res.end(JSON.stringify({ error: '同一 OR 锚点仍有运行中的工作流', busy: 'or', busyRunId: busyRun }));
            return;
          }
        }

        const fifoPushes = matchCount === 0 ? 1 : matchCount;

        const sk = envStr('WORKFLOW_STREAM_KEY', 'jianghu:workflow:events');
        /** @type {Record<string, string>} */
        const payloadObjFlat = {
          source: evtSource,
          text,
          featureId: featureTrim,
          orAnchor: orTrim,
        };
        if (traceTrim) payloadObjFlat.traceId = traceTrim;
        if (rawSourceDedupKey) payloadObjFlat.sourceDedupKey = rawSourceDedupKey.slice(0, 800);
        const payloadBlob = JSON.stringify(payloadObjFlat);
        /** @type {Record<string, string>} */
        const bindFlat = { featureId: featureTrim, orAnchor: orTrim };
        if (traceTrim) bindFlat.traceId = traceTrim;
        const bindJson = JSON.stringify(bindFlat);

        try {
          const multi = redisRef.multi();
          multi.xadd(sk, '*', 'source', evtSource, 'text', text, 'payload', payloadBlob);
          for (let i = 0; i < fifoPushes; i++) multi.lpush(EVENT_BIND_FIFO, bindJson);
          const execRes = await multi.exec();
          if (!execRes) throw new Error('redis MULTI exec returned null');
          for (let i = 0; i < execRes.length; i++) {
            const [err] = execRes[i];
            if (err) throw err;
          }
          const streamId = execRes[0] ? String(execRes[0][1] || '') : '';

          /** 与 engine.streamLoop：无规则匹配时用内联 FALLBACK_RULE 直接起 run（stream 仍 XADD，供审计） */
          if (matchCount === 0 && FALLBACK_RULE.stages?.length) {
            let payloadObj = {};
            try { payloadObj = JSON.parse(payloadBlob); } catch { payloadObj = {}; }
            const triggerEvt = {
              source: evtSource,
              text,
              raw: { source: evtSource, text, payload: payloadObj },
            };
            let assignedOrAnchor = orTrim;
            if (!assignedOrAnchor) {
              const ctr = await redisRef.incr(OR_COUNTER_KEY);
              assignedOrAnchor = `OR-${ctr}`;
            }
            assignedOrAnchor = sanitizeSegment(assignedOrAnchor, 120);

            const runId = randomUUID();
            const bindMeta = await initRun(runId, {
              workflowId: FALLBACK_RULE.id,
              name: FALLBACK_RULE.name || FALLBACK_RULE.id,
              currentStage: FALLBACK_RULE.stages[0].name,
              stageIndex: 0,
              triggerText: text,
              source: evtSource,
              resolvedOrAnchor: assignedOrAnchor,
              auto_execute: eventBodyObj.auto_execute ?? eventBodyObj.autoExecute,
              max_iterations: eventBodyObj.max_iterations,
              allow_create_child_or: eventBodyObj.allow_create_child_or ?? eventBodyObj.allowCreateChildOr,
            });
            const fidFb = String(bindMeta.featureId || '').trim();
            const oaFb = String(assignedOrAnchor || bindMeta.orAnchor || '').trim();
            const trFb = String(bindMeta.traceId || '').trim();
            const correlationPrimaryKey = fidFb
              ? 'featureId'
              : oaFb
                ? 'orAnchor'
                : trFb
                  ? 'traceId'
                  : 'runId';
            /** @type {Record<string, unknown>} */
            const fbCtx = {
              triggerEvent: triggerEvt,
              runId,
              correlationPrimaryKey,
            };
            if (fidFb) fbCtx.featureId = fidFb;
            if (oaFb) fbCtx.orAnchor = oaFb;
            if (trFb) fbCtx.traceId = trFb;
            if (bindMeta.enqueueFirstStage) {
              await redisRef.lpush(STAGE_QUEUE_KEY, JSON.stringify({
                runId,
                workflowId: FALLBACK_RULE.id,
                workflowName: FALLBACK_RULE.name || FALLBACK_RULE.id,
                stageIndex: 0,
                stages: FALLBACK_RULE.stages,
                context: fbCtx,
                escalation: FALLBACK_RULE.escalation || {},
              }));
            }
          }

          res.writeHead(200, jsonH());
          /** @type {Record<string, unknown>} */
          const okBody = {
            ok: true,
            id: streamId,
            matchedRules: Math.max(1, matchCount),
            stream: sk,
            featureId: featureTrim || undefined,
            featureIdInferred,
          };
          if (traceTrim) okBody.traceId = traceTrim;
          if (evtSource === 'vitest' || featureTrim || orTrim || traceTrim) {
            okBody.correlationPrimaryKey = featureTrim
              ? 'featureId'
              : orTrim
                ? 'orAnchor'
                : traceTrim
                  ? 'traceId'
                  : 'runId';
          }
          res.end(JSON.stringify(okBody));
        } catch (e) {
          res.writeHead(502, jsonH());
          res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // GET/PUT /api/features
      if (req.method === 'GET' && url.pathname === '/api/features') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify([])); return; }
        try { const raw = await redisRef.get(FEATURES_KEY); res.writeHead(200, jsonH()); res.end(JSON.stringify(raw ? JSON.parse(raw) : defaultFeatures)); } catch { res.writeHead(500, jsonH()); res.end('[]'); }
        return;
      }
      if (req.method === 'PUT' && url.pathname === '/api/features') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({error:'redis not attached'})); return; }
        let body; try { body = await readBody(req); } catch { res.writeHead(413, jsonH()); res.end(JSON.stringify({error:'payload too large'})); return; }
        try {
          const arr = JSON.parse(body || '[]');
          if (!Array.isArray(arr)) throw new Error('expected array');
          try {
            await diffAndAuditFeatureCatalogReplace(redisRef, req, arr);
          } catch (e) {
            console.error('[audit-trail] PUT /api/features diff', e.message || e);
          }
          await redisRef.set(FEATURES_KEY, JSON.stringify(arr));
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, count: arr.length }));
        } catch (e) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/features — body: { name, owner?, status? } · INCR workflow:feature_counter → id feat-{n} · 追加至 FEATURES_KEY
      if (req.method === 'POST' && url.pathname === '/api/features') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        let rawBody;
        try { rawBody = await readBody(req); } catch {
          res.writeHead(413, jsonH()); res.end(JSON.stringify({ error: 'payload too large' })); return;
        }
        let o = {};
        try {
          o = JSON.parse(rawBody || '{}');
          if (!o || typeof o !== 'object' || Array.isArray(o)) throw new Error('expected object');
        } catch {
          res.writeHead(400, jsonH()); res.end(JSON.stringify({ error: 'invalid JSON' })); return;
        }
        const name = String(o.name ?? '').trim();
        const owner = String(o.owner ?? '').trim();
        const statusRaw = String(o.status ?? '规划中').trim();
        const status = FEATURE_STATUSES.includes(statusRaw) ? statusRaw : FEATURE_STATUSES[0];
        if (!name) { res.writeHead(400, jsonH()); res.end(JSON.stringify({ error: 'name required' })); return; }
        try {
          await bumpFeatureCounterIfBehind(redisRef, { featuresKey: FEATURES_KEY, counterKey: FEATURE_COUNTER_KEY });
          const n = await redisRef.incr(FEATURE_COUNTER_KEY);
          const featureId = `feat-${n}`;
          let arr = [];
          try {
            const fraw = await redisRef.get(FEATURES_KEY);
            if (fraw) {
              const parsed = JSON.parse(fraw);
              arr = Array.isArray(parsed) ? parsed : [];
            }
          } catch { arr = []; }
          const newFeat = {
            id: featureId,
            name: name.slice(0, 200),
            owner: owner.slice(0, 80),
            status,
            phase: FEATURE_PHASES[0],
          };
          arr.push(newFeat);
          await redisRef.set(FEATURES_KEY, JSON.stringify(arr));
          try {
            await appendAuditTrail(redisRef, {
              entityType: 'feature',
              entityId: featureId,
              action: 'CREATE',
              actor: actorFromReq(req),
              meta: { name: newFeat.name, source: 'POST /api/features' },
            });
          } catch (e) {
            console.error('[audit-trail] feature CREATE', e.message || e);
          }
          res.writeHead(200, jsonH()); res.end(JSON.stringify(newFeat));
        } catch (e) {
          res.writeHead(500, jsonH()); res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/features/:featureId/status — 应急：绕过工作流写入 workflow:features[].status（body: {"status":"开发中"|"已完成"}）
      {
        const m = /^\/api\/features\/([^/]+)\/status$/u.exec(url.pathname);
        if (req.method === 'POST' && m) {
          if (!redisRef) {
            res.writeHead(503, jsonH());
            res.end(JSON.stringify({ error: 'redis not attached' }));
            return;
          }
          const featureId = decodeURIComponent(m[1] || '').trim();
          /** @type {string[]} */
          const HOTFIX_STATUSES = ['开发中', '已完成'];
          let rawBody;
          try {
            rawBody = await readBody(req);
          } catch {
            res.writeHead(413, jsonH());
            res.end(JSON.stringify({ error: 'payload too large' }));
            return;
          }
          let bodyObj = {};
          try {
            bodyObj = JSON.parse(rawBody || '{}');
          } catch {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: 'invalid JSON' }));
            return;
          }
          const nextStatus = String(bodyObj.status ?? '').trim();
          if (!featureId || !HOTFIX_STATUSES.includes(nextStatus)) {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: 'expect body {"status":"开发中"|"已完成"} with valid featureId' }));
            return;
          }
          try {
            let arr = [];
            const fraw = await redisRef.get(FEATURES_KEY);
            if (fraw) {
              const parsed = JSON.parse(fraw);
              arr = Array.isArray(parsed) ? parsed : [];
            }
            const idx = arr.findIndex((row) => row && typeof row === 'object' && String(row.id || '') === featureId);
            if (idx < 0) {
              res.writeHead(404, jsonH());
              res.end(JSON.stringify({ error: 'feature not found' }));
              return;
            }
            const prevStatus = String(
              /** @type {Record<string, unknown>} */ (arr[idx]).status || '',
            );
            arr[idx] = { .../** @type {Record<string, unknown>} */ (arr[idx]), status: nextStatus };
            await redisRef.set(FEATURES_KEY, JSON.stringify(arr));
            try {
              await appendAuditTrail(redisRef, {
                entityType: 'feature',
                entityId: featureId,
                action: 'UPDATE',
                actor: actorFromReq(req),
                meta: {
                  field: 'status',
                  from: prevStatus,
                  to: nextStatus,
                  source: 'POST /api/features/:id/status',
                },
              });
            } catch (e) {
              console.error('[audit-trail] feature status', e.message || e);
            }
            res.writeHead(200, jsonH());
            res.end(JSON.stringify({ ok: true, id: featureId, status: nextStatus }));
          } catch (e) {
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: String(e.message || e) }));
          }
          return;
        }
      }

      // GET /api/ors — 列出含 OR 锚点的 run
      if (req.method === 'GET' && url.pathname === '/api/ors') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        try {
          const ors = await listOrRuns();
          res.writeHead(200, jsonH());
          res.end(JSON.stringify(ors));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/webhooks/github — feat-5 Git Issue 同步（issues 事件）
      if (req.method === 'POST' && url.pathname === '/api/webhooks/github') {
        if (!redisRef) {
          res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return;
        }
        let rawWebhook;
        try {
          rawWebhook = await readBody(req, 1_048_576);
        } catch {
          res.writeHead(413, jsonH());
          res.end(JSON.stringify({ error: 'payload too large' }));
          return;
        }
        const webhookSecret = envStr('GITHUB_WEBHOOK_SECRET', '').trim();
        const sigHdr = req.headers['x-hub-signature-256'];
        if (webhookSecret) {
          const okSig = verifyGithubWebhookSignature(webhookSecret, rawWebhook, String(sigHdr || ''));
          if (!okSig) {
            res.writeHead(401, jsonH());
            res.end(JSON.stringify({ error: 'invalid webhook signature' }));
            return;
          }
        }
        /** @type {Record<string, unknown>} */
        let payloadObj = {};
        try {
          payloadObj = JSON.parse(rawWebhook || '{}');
        } catch {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'invalid JSON' }));
          return;
        }

        const ghEvent = String(req.headers['x-github-event'] || '').toLowerCase();
        if (ghEvent === 'ping') {
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, ping: true }));
          return;
        }
        if (ghEvent !== 'issues') {
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, ignored: ghEvent || 'unknown' }));
          return;
        }

        const action = String(payloadObj.action || '');
        const ghIssueRaw = payloadObj.issue;
        if (!ghIssueRaw || typeof ghIssueRaw !== 'object') {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'missing issue' }));
          return;
        }
        /** @type {Record<string, unknown>} */
        const ghIssue = /** @type {Record<string, unknown>} */ (ghIssueRaw);
        try {
          if (action === 'deleted') {
            const htmlUrl = String(ghIssue.html_url || '').trim();
            await removeGithubIssueByUrl(redisRef, htmlUrl, broadcast);
          } else {
            await upsertGithubIssueIntoRedis(redisRef, ghIssue, {
              broadcast,
              broadcastOnChange: true,
              forceBroadcast: true,
            });
          }
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true }));
        } catch (e) {
          const msg = String(e.message || e);
          console.error('[status] POST /api/webhooks/github', e);
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: msg }));
        }
        return;
      }

      // GET /api/channel-adapters/ingests — feat-88 最近入库
      if (req.method === 'GET' && url.pathname === '/api/channel-adapters/ingests') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        const lim = Number(url.searchParams.get('limit') || '50');
        try {
          const rows = await listRecentChannelIngests(redisRef, lim);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, total: rows.length, rows }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // POST /api/webhooks/channel/:channel — feat-88 多渠道样例入库
      if (req.method === 'POST' && url.pathname.startsWith('/api/webhooks/channel/')) {
        if (!redisRef) {
          res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return;
        }
        const parts = url.pathname.split('/').filter(Boolean);
        const channel = String(parts[parts.length - 1] || '').toLowerCase();
        const allowed = new Set(['feishu', 'slack', 'timer']);
        if (!allowed.has(channel)) {
          res.writeHead(404, jsonH());
          res.end(JSON.stringify({ error: 'unknown channel', allowed: [...allowed] }));
          return;
        }
        let rawWebhook;
        try {
          rawWebhook = await readBody(req, 1_048_576);
        } catch {
          res.writeHead(413, jsonH());
          res.end(JSON.stringify({ error: 'payload too large' }));
          return;
        }
        /** @type {Record<string, unknown>} */
        let payloadObj = {};
        try {
          payloadObj = JSON.parse(rawWebhook || '{}');
        } catch {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'invalid JSON' }));
          return;
        }
        const chal = extractUrlVerificationChallenge(payloadObj);
        if (chal != null && (channel === 'feishu' || channel === 'slack')) {
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ challenge: chal }));
          return;
        }
        try {
          const norm = normalizeChannelPayload(channel, payloadObj);
          const sourceDedupKey = buildChannelSourceDedupKey(channel, norm.externalKey);
          /** @type {{ mergeRunId?: string, mergedInWindow?: number, mergeFreshWindow?: boolean }} */
          let mergeMeta = {};
          if (channel === 'timer') {
            const mergeKey = buildTimerMergeSourceKey(payloadObj);
            const windowMs = clampMergeWindowMs(
              /** @type {number | undefined} */ (payloadObj.mergeWindowMs),
            );
            const merge = await applyTimerMergeWindow(redisRef, mergeKey, { windowMs });
            mergeMeta = {
              mergeRunId: merge.mergeRunId,
              mergedInWindow: merge.mergedInWindow,
              mergeFreshWindow: merge.freshWindow,
            };
          }
          const row = await persistChannelIngest(redisRef, {
            channel,
            externalKey: norm.externalKey,
            summary: norm.summary,
            rawSnippet: String(rawWebhook).slice(0, 8000),
            sourceDedupKey,
            ...mergeMeta,
          });
          res.writeHead(200, jsonH());
          res.end(
            JSON.stringify({
              ok: true,
              ingest: row,
              sourceDedupKey,
              dedupHint:
                'POST /api/events 时传入同名 sourceDedupKey（且勿同时传 orAnchor）可在 OR 仍活跃时抑制重复起单',
              ...(channel === 'timer' && mergeMeta.mergeRunId
                ? {
                    merge: {
                      mergeRunId: mergeMeta.mergeRunId,
                      mergedInWindow: mergeMeta.mergedInWindow,
                      freshWindow: mergeMeta.mergeFreshWindow,
                      mergeKey: buildTimerMergeSourceKey(payloadObj),
                    },
                  }
                : {}),
            }),
          );
        } catch (e) {
          const msg = String(e.message || e);
          console.error('[status] POST /api/webhooks/channel/', channel, e);
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: msg }));
        }
        return;
      }

      // GET /api/issues/by-or?anchor= — feat-6：OR 锚点反查 issueId 列表
      if (req.method === 'GET' && url.pathname === '/api/issues/by-or') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        const anchorRaw = String(url.searchParams.get('anchor') || '').trim();
        if (!anchorRaw) {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'anchor required' }));
          return;
        }
        try {
          const anchor = sanitizeSegment(anchorRaw, 160);
          const k = issueOrListRedisKey(anchor);
          if (!k) throw new Error('invalid anchor');
          const ids = await redisRef.smembers(k);
          ids.sort();
          res.writeHead(200, jsonH());
          res.end(JSON.stringify({ ok: true, anchor, issueIds: ids }));
        } catch (e) {
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: String(e.message || e) }));
        }
        return;
      }

      // GET /api/issues · POST /api/issues（Pilot 问题单，Redis）
      if (req.method === 'GET' && url.pathname === '/api/issues') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        try {
          const out = await listIssuesForApi(redisRef, url);
          res.writeHead(200, jsonH());
          res.end(JSON.stringify(out));
        } catch (e) {
          const msg = String(e.message || e);
          if (msg.includes('invalid query')) {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: msg }));
            return;
          }
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: msg }));
        }
        return;
      }
      if (req.method === 'POST' && url.pathname === '/api/issues') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
        let rawBody;
        try {
          rawBody = await readBody(req);
        } catch {
          res.writeHead(413, jsonH());
          res.end(JSON.stringify({ error: 'payload too large' }));
          return;
        }
        /** @type {Record<string, unknown>} */
        let o = {};
        try {
          o = JSON.parse(rawBody || '{}');
          if (!o || typeof o !== 'object' || Array.isArray(o)) throw new Error('invalid JSON');
        } catch {
          res.writeHead(400, jsonH());
          res.end(JSON.stringify({ error: 'invalid JSON' }));
          return;
        }
        try {
          const idem = String(req.headers['idempotency-key'] || req.headers['x-idempotency-key'] || o.idempotencyKey || '').trim();
          const issue = await redisCreateIssue(redisRef, o, idem);
          if (!issue.idempotentReplay) {
            broadcast({ type: 'issue_created', issue });
            try {
              await appendAuditTrail(redisRef, {
                entityType: 'issue',
                entityId: issue.issueId,
                action: 'CREATE',
                actor: actorFromReq(req),
                meta: { title: issue.title, source: 'POST /api/issues' },
              });
            } catch (e) {
              console.error('[audit-trail] issue CREATE', e.message || e);
            }
          } else broadcast({ type: 'issue_updated', issue });
          res.writeHead(200, jsonH());
          res.end(JSON.stringify(issue));
        } catch (e) {
          const msg = String(e.message || e);
          const validationBad = msg === 'title required'
            || msg === 'description must be at least 10 characters'
            || msg === 'linkedORs must be an array'
            || msg === 'invalid status'
            || msg === 'invalid source';
          if (validationBad) {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: msg }));
            return;
          }
          console.error('[status] POST /api/issues', e);
          res.writeHead(500, jsonH());
          res.end(JSON.stringify({ error: msg }));
        }
        return;
      }

      // PATCH /api/issues/:issueId — feat-6：更新字段与 linkedORs（含 add/remove）
      if (req.method === 'PATCH') {
        const mPatch = url.pathname.match(/^\/api\/issues\/([^/]+)$/);
        if (mPatch) {
          if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
          let rawBody;
          try {
            rawBody = await readBody(req);
          } catch {
            res.writeHead(413, jsonH());
            res.end(JSON.stringify({ error: 'payload too large' }));
            return;
          }
          /** @type {Record<string, unknown>} */
          let po = {};
          try {
            po = JSON.parse(rawBody || '{}');
            if (!po || typeof po !== 'object' || Array.isArray(po)) throw new Error('invalid JSON');
          } catch {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: 'invalid JSON' }));
            return;
          }
          try {
            const issue = await redisPatchIssue(redisRef, mPatch[1], po);
            broadcast({ type: 'issue_updated', issue });
            try {
              await appendAuditTrail(redisRef, {
                entityType: 'issue',
                entityId: issue.issueId,
                action: 'UPDATE',
                actor: actorFromReq(req),
                meta: { source: 'PATCH /api/issues' },
              });
            } catch (e) {
              console.error('[audit-trail] issue UPDATE', e.message || e);
            }
            res.writeHead(200, jsonH());
            res.end(JSON.stringify(issue));
          } catch (e) {
            const msg = String(e.message || e);
            if (msg === 'not found') {
              res.writeHead(404, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            const validationBad = msg === 'title required'
              || msg === 'description must be at least 10 characters'
              || msg === 'linkedORs must be an array'
              || msg === 'invalid status';
            if (validationBad) {
              res.writeHead(400, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            console.error('[status] PATCH /api/issues', e);
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: msg }));
          }
          return;
        }

        const mOrPatch = url.pathname.match(/^\/api\/ors\/([a-fA-F0-9-]+)$/);
        if (mOrPatch) {
          if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
          let rawOrBody;
          try {
            rawOrBody = await readBody(req);
          } catch {
            res.writeHead(413, jsonH());
            res.end(JSON.stringify({ error: 'payload too large' }));
            return;
          }
          /** @type {Record<string, unknown>} */
          let orPo = {};
          try {
            orPo = JSON.parse(rawOrBody || '{}');
            if (!orPo || typeof orPo !== 'object' || Array.isArray(orPo)) throw new Error('invalid JSON');
          } catch {
            res.writeHead(400, jsonH());
            res.end(JSON.stringify({ error: 'invalid JSON' }));
            return;
          }
          try {
            const snapOr = await approveDraftOrRunEnqueue(mOrPatch[1], orPo);
            res.writeHead(200, jsonH());
            res.end(JSON.stringify({ ok: true, status: snapOr }));
          } catch (e) {
            const msg = String(e.message || e);
            const httpSt = /** @type {{ httpStatus?: number }} */ (e).httpStatus;
            if (httpSt === 404 || msg === 'not found') {
              res.writeHead(404, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            if (
              msg.includes('expected body')
              || msg.includes('can only approve')
              || msg === 'run has no orAnchor'
            ) {
              res.writeHead(400, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            if (msg === 'OR anchor busy') {
              res.writeHead(409, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            if (msg === 'workflow rule not found') {
              res.writeHead(500, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            console.error('[status] PATCH /api/ors', e);
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: msg }));
          }
          return;
        }
      }

      // DELETE /api/issues/:issueId — feat-6；DELETE /api/ors/:runId
      if (req.method === 'DELETE') {
        const mIss = url.pathname.match(/^\/api\/issues\/([^/]+)$/);
        if (mIss) {
          if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
          try {
            const sid = sanitizeSegment(String(mIss[1]), 120);
            const ik = issueRedisKey(sid);
            if (ik) {
              const h = await redisRef.hgetall(ik);
              if (h?.issueId) {
                try {
                  await appendAuditTrail(redisRef, {
                    entityType: 'issue',
                    entityId: String(h.issueId),
                    action: 'DELETE',
                    actor: actorFromReq(req),
                    meta: { title: String(h.title || '').slice(0, 240), source: 'DELETE /api/issues' },
                  });
                } catch (e) {
                  console.error('[audit-trail] issue DELETE', e.message || e);
                }
              }
            }
            await redisDeleteIssue(redisRef, mIss[1]);
            broadcast({ type: 'issue_deleted', issueId: sanitizeSegment(String(mIss[1]), 120) });
            res.writeHead(200, jsonH());
            res.end(JSON.stringify({ ok: true, issueId: mIss[1] }));
          } catch (e) {
            const msg = String(e.message || e);
            if (msg === 'not found') {
              res.writeHead(404, jsonH());
              res.end(JSON.stringify({ error: msg }));
              return;
            }
            console.error('[status] DELETE /api/issues', e);
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: msg }));
          }
          return;
        }
        const m = url.pathname.match(/^\/api\/ors\/([a-fA-F0-9-]+)$/);
        if (m) {
          if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'redis not attached' })); return; }
          const runId = m[1];
          const key = runKey(runId);
          try {
            const snap = await redisRef.hgetall(key);
            await redisRef.del(key);
            await redisRef.zrem(RUN_INDEX_KEY, runId);
            const fid = String(snap.featureId || '').trim();
            const fk = fid ? featActiveRedisKey(fid) : '';
            if (fk) {
              const cur = await redisRef.get(fk);
              if (cur === runId) await redisRef.del(fk);
            }
            const oa = String(snap.orAnchor || '').trim();
            const ok = oa ? orActiveRedisKey(oa) : '';
            if (ok) {
              const cur = await redisRef.get(ok);
              if (cur === runId) await redisRef.del(ok);
            }
            res.writeHead(200, jsonH());
            res.end(JSON.stringify({ ok: true, runId }));
          } catch (e) {
            res.writeHead(500, jsonH());
            res.end(JSON.stringify({ error: String(e.message || e) }));
          }
          return;
        }
      }

      // GET /api/workflow/status
      if (req.method === 'GET' && url.pathname === '/api/workflow/status') {
        if (!redisRef) { res.writeHead(503, plainH()); res.end('Redis not attached'); return; }
        const payload = await buildBoard(url.searchParams.get('boot') || null);
        if (url.searchParams.get('format') === 'json') { res.writeHead(200, jsonH()); res.end(JSON.stringify(payload)); return; }
        res.writeHead(200, htmlH()); res.end(BOARD_HTML.replace('%BOOT%', JSON.stringify(payload)));
        return;
      }

      // ── feat-59: 闲置模型回收 API ────────────────────────────────────────────

      // GET /api/ag/idle-candidates — 获取闲置候选列表
      if (req.method === 'GET' && url.pathname === '/api/ag/idle-candidates') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'Redis not attached' })); return; }
        const candidates = await getIdleCandidates(redisRef);
        res.writeHead(200, jsonH()); res.end(JSON.stringify({ ok: true, candidates }));
        return;
      }

      // POST /api/ag/recycle/confirm — 确认回收指定 AG
      if (req.method === 'POST' && url.pathname === '/api/ag/recycle/confirm') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'Redis not attached' })); return; }
        let body59 = {};
        try { body59 = JSON.parse(await readBody(req)); } catch { body59 = {}; }
        const agentId59 = String(body59.agentId || '').trim();
        if (!agentId59) { res.writeHead(400, jsonH()); res.end(JSON.stringify({ error: 'agentId required' })); return; }
        const result59 = await confirmRecycle(redisRef, agentId59);
        broadcast({ type: 'agent_recycled', agentId: agentId59 });
        res.writeHead(200, jsonH()); res.end(JSON.stringify(result59));
        return;
      }

      // GET /api/ag/recycled — 获取已回收列表
      if (req.method === 'GET' && url.pathname === '/api/ag/recycled') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'Redis not attached' })); return; }
        const recycled = await getRecycledAgents(redisRef);
        res.writeHead(200, jsonH()); res.end(JSON.stringify({ ok: true, recycled }));
        return;
      }

      // GET /api/ag/recycle-config — 获取回收配置
      if (req.method === 'GET' && url.pathname === '/api/ag/recycle-config') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'Redis not attached' })); return; }
        const config59 = await getRecycleConfig(redisRef);
        res.writeHead(200, jsonH()); res.end(JSON.stringify({ ok: true, config: config59 }));
        return;
      }

      // PATCH /api/ag/recycle-config — 更新回收配置
      if (req.method === 'PATCH' && url.pathname === '/api/ag/recycle-config') {
        if (!redisRef) { res.writeHead(503, jsonH()); res.end(JSON.stringify({ error: 'Redis not attached' })); return; }
        let patchBody = {};
        try { patchBody = JSON.parse(await readBody(req)); } catch { patchBody = {}; }
        const updated59 = await patchRecycleConfig(redisRef, patchBody);
        res.writeHead(200, jsonH()); res.end(JSON.stringify({ ok: true, config: updated59 }));
        return;
      }

      res.writeHead(404, plainH()); res.end('Not found');
    } catch (e) { console.error('[status]', e); res.writeHead(500, plainH()); res.end(String(e.message||e)); }
  });
  server.listen(port, () => {
    statusAdvertisedPort = port;
    console.log(`[status] board → http://127.0.0.1:${port}/api/workflow/status`);
    console.log(`[status] ingest POST http://127.0.0.1:${port}/api/events`);
    console.log(`[status] capabilities GET http://127.0.0.1:${port}/api/sync/capabilities`);
    broadcastCapabilitiesSync('startup');
    if (redisRef) {
      // feat-5 轮询：无公网 webhook 时从 GitHub API 同步 open Issues（可无 token，公开仓库只读）
      const pollRepo = envStr(
        'GITHUB_ISSUES_REPO',
        'chenxi750328ai/agent-jianghu',
      ).trim();
      const pollTok = envStr('GITHUB_TOKEN', envStr('GH_TOKEN', '')).trim();
      const pollMs = Number.parseInt(envStr('GITHUB_ISSUES_POLL_MS', '30000'), 10);
      scheduleGithubIssuesPoll({
        redis: redisRef,
        repo: pollRepo,
        token: pollTok,
        broadcast,
        intervalMs: Number.isFinite(pollMs) && pollMs >= 8000 ? pollMs : 30000,
        skipExisting: true,
      });
    }
  });
  return server;
}

function jsonH() { return { 'Content-Type': 'application/json; charset=utf-8' }; }
function htmlH() { return { 'Content-Type': 'text/html; charset=utf-8' }; }
function plainH() { return { 'Content-Type': 'text/plain; charset=utf-8' }; }
