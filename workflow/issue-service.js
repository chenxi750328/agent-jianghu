/**
 * Pilot feat-5：GitHub Issues → Redis `workflow:issue:*` · Webhook / 轮询
 * @see docs/system-design-issues.md §3、§6
 */

import { createHmac, timingSafeEqual } from 'node:crypto';

/** @see system-design §3.1 — 多条映射用 HASH，field = html_url */
export const ISSUE_BY_GIT_URL_HASH_KEY = 'workflow:issue:by_git_url';

export const ISSUE_COUNTER_KEY = 'workflow:issue_counter';
export const ISSUE_INDEX_KEY = 'workflow:issue_index';

/** @param {string} s
 * @param {number} [maxLen]
 */
function sanitizeSegment(s, maxLen) {
  let x = String(s || '').trim();
  x = x.replace(/[\r\n\0]/g, '');
  x = x.replace(/[^a-zA-Z0-9_.:-]/g, '_');
  return x.slice(0, maxLen || 160);
}

/** @param {string} issueId */
function issueRedisKey(issueId) {
  const s = sanitizeSegment(issueId, 120);
  return s ? `workflow:issue:${s}` : '';
}

function isoOrNow(isoMaybe) {
  const t = Date.parse(String(isoMaybe || ''));
  if (!Number.isFinite(t)) return new Date().toISOString();
  return new Date(t).toISOString();
}

/**
 * @param {Record<string, string>} h
 */
export function issueFromGitHashFields(h) {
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
 * labels → 优先级展示串（p0 / P1… 或标签名汇总）
 * @param {unknown[]} labels GitHub `labels`（{name} 或 string）
 */
export function labelsToPriority(labels) {
  if (!Array.isArray(labels) || labels.length === 0) return '';
  const names = [...new Set(
    labels.map((l) => {
      if (l && typeof l === 'object' && 'name' in /** @type {object} */ (l)) return String(/** @type {{name?:string}} */ (l).name ?? '').trim();
      return String(l ?? '').trim();
    }).filter(Boolean),
  )];
  const blob = names.map((n) => n.toLowerCase()).join(' ');
  if (/\bp0\b|critical|blocker|severity:\s*critical/i.test(blob)) return 'P0';
  if (/\bp1\b|\bhigh\b|priority[:\s-]*high|major/i.test(blob)) return 'P1';
  if (/\bp2\b|\bmedium\b|priority[:\s-]*medium/i.test(blob)) return 'P2';
  if (/\bp3\b|\blow\b|priority[:\s-]*low/i.test(blob)) return 'P3';
  return names.sort().slice(0, 10).join(', ').slice(0, 200);
}

/** 从 Issue 标签中拾取 OR 锚点形如 OR-XXX（满足 feat Pilot 绑定 OR-ISSUE-01 一类） */
export function linkedOrAnchorsFromLabels(labels) {
  if (!Array.isArray(labels)) return [];
  /** @type {string[]} */
  const out = [];
  for (const l of labels) {
    let n = '';
    if (l && typeof l === 'object' && 'name' in /** @type {object} */ (l)) n = String(/** @type {{name?:string}} */ (l).name ?? '').trim();
    else n = String(l ?? '').trim();
    if (/^OR[-A-Za-z0-9_.]+$/.test(n) && !out.includes(n)) out.push(n);
  }
  return out;
}

function issueFingerprintForBroadcast(issue) {
  return [
    issue.title,
    issue.status,
    issue.body,
    issue.priority || '',
    (issue.linkedORs || []).join('|'),
    issue.gitIssueUrl || '',
    issue.gitIssueSyncAt || '',
  ].join('\x1e');
}

export function issueOrRedisSetKey(orAnchor) {
  const s = sanitizeSegment(orAnchor, 120);
  if (!s) return '';
  return `workflow:issue:or:${s}`;
}

/**
 * feat-6：手动创建 / PATCH 与 GitHub upsert 共用，维护 `workflow:issue:or:{anchor}` ↔ issueId
 * @param {import('ioredis').default} redis
 * @param {string} issueId
 * @param {string[]} prevOr
 * @param {string[]} nextOr
 */
export async function reconcileIssueOrIndexSets(redis, issueId, prevOr, nextOr) {
  const prevSet = new Set(prevOr.filter(Boolean));
  const nextSet = new Set(nextOr.filter(Boolean));
  const pipe = redis.pipeline();
  for (const o of prevSet) {
    if (!nextSet.has(o)) {
      const k = issueOrRedisSetKey(o);
      if (k) pipe.srem(k, issueId);
    }
  }
  for (const o of nextSet) {
    const k = issueOrRedisSetKey(o);
    if (k) pipe.sadd(k, issueId);
  }
  const r = await pipe.exec();
  if (!r) throw new Error('redis pipeline exec returned null');
  for (const row of r) if (row[0]) throw row[0];
}

/**
 * @typedef {object} UpsertGithubOptions
 * @property {boolean} [broadcastOnChange=true] Webhook：总是推；轮询：仅变更时推
 * @property {boolean} [forceBroadcast]
 * @property {(msg: Record<string, unknown>) => void} [broadcast]
 */

/**
 * GitHub Issue 形状（Webhook / REST）
 * @param {import('ioredis').default} redis
 * @param {Record<string, unknown>} gh · html_url · title · body · state · labels · created_at · updated_at
 * @param {UpsertGithubOptions} [opts]
 */
export async function upsertGithubIssueIntoRedis(redis, gh, opts = {}) {
  const broadcastOnChange = opts.broadcastOnChange !== false;
  const broadcast = typeof opts.broadcast === 'function' ? opts.broadcast : null;

  const htmlUrl = String(gh.html_url || '').trim();
  if (!htmlUrl) throw new Error('missing html_url');

  const title = String(gh.title ?? '').trim().slice(0, 500) || '（无标题）';
  const bodyStored = String(gh.body ?? '').slice(0, 50000);
  const labels = Array.isArray(gh.labels) ? gh.labels : [];
  const priority = String(labelsToPriority(labels) ?? '').slice(0, 200);
  let linkedORs = linkedOrAnchorsFromLabels(labels);

  const st = String(gh.state || 'open').toLowerCase();
  const status = st === 'closed' ? 'closed' : 'open';

  const nowIso = new Date().toISOString();
  const createdFromGh = gh.created_at ? isoOrNow(String(gh.created_at)) : null;
  const updatedFromGh = gh.updated_at ? isoOrNow(String(gh.updated_at)) : null;

  /** @type {string | undefined} */
  const mapped = await redis.hget(ISSUE_BY_GIT_URL_HASH_KEY, htmlUrl);
  const isCreate = !mapped;
  /** @type {string} */
  let issueId;
  if (isCreate) {
    const n = await redis.incr(ISSUE_COUNTER_KEY);
    issueId = `ISSUE-${n}`;
  } else {
    issueId = String(mapped);
  }

  const ik = issueRedisKey(issueId);
  if (!ik) throw new Error('invalid issue id');

  /** @type {string[]} */
  let prevLinked = [];
  /** @type {string} */
  let createdFinal;

  const prevSnap = isCreate ? null : await redis.hgetall(ik);
  if (!isCreate && prevSnap?.issueId) {
    const prevIss = issueFromGitHashFields(/** @type {Record<string, string>} */ (prevSnap));
    prevLinked = prevIss?.linkedORs ?? [];
    createdFinal = String(prevSnap.createdAt || createdFromGh || nowIso);
  } else {
    createdFinal = createdFromGh || nowIso;
  }
  const updatedFinal = updatedFromGh || nowIso;
  const sortScore = Math.max(Date.parse(updatedFinal) || Date.now(), Date.parse(createdFinal) || 0);

  const multi = redis.multi();
  multi.hset(ik, {
    issueId,
    title,
    status,
    source: 'git',
    gitIssueUrl: htmlUrl,
    gitIssueSyncAt: nowIso,
    linkedORs: JSON.stringify(linkedORs),
    priority,
    createdAt: createdFinal,
    updatedAt: updatedFinal,
    body: bodyStored,
  });
  multi.zadd(ISSUE_INDEX_KEY, sortScore || Date.now(), issueId);
  multi.hset(ISSUE_BY_GIT_URL_HASH_KEY, htmlUrl, issueId);
  const execRes = await multi.exec();
  if (!execRes) throw new Error('redis MULTI exec returned null');
  for (const row of execRes) if (row[0]) throw row[0];

  await reconcileIssueOrIndexSets(redis, issueId, prevLinked, linkedORs);

  const snap = await redis.hgetall(ik);
  const issue = issueFromGitHashFields(/** @type {Record<string, string>} */ (snap));
  if (!issue) throw new Error('issue persist failed');

  if (broadcast && (broadcastOnChange || opts.forceBroadcast)) {
    const prevFp = prevSnap?.issueId
      ? issueFingerprintForBroadcast(issueFromGitHashFields(/** @type {Record<string, string>} */ (prevSnap)))
      : null;
    const nextFp = issueFingerprintForBroadcast(issue);
    const changed = prevFp !== nextFp;
    if (opts.forceBroadcast || changed || isCreate) {
      broadcast(isCreate ? { type: 'issue_created', issue } : { type: 'issue_updated', issue });
    }
  }

  return { issue, isCreate };
}

/**
 * GitHub closed + 删除远端 Issue 时使用
 * @param {import('ioredis').default} redis
 * @param {string} htmlUrl
 * @param {(msg: Record<string, unknown>) => void} [broadcast]
 */
export async function removeGithubIssueByUrl(redis, htmlUrl, broadcast) {
  const u = String(htmlUrl || '').trim();
  if (!u) throw new Error('missing html_url');
  const issueId = await redis.hget(ISSUE_BY_GIT_URL_HASH_KEY, u);
  if (!issueId) return { removed: false };

  const ik = issueRedisKey(String(issueId));
  const snap = ik ? await redis.hgetall(ik) : null;
  const iss = snap?.issueId ? issueFromGitHashFields(/** @type {Record<string, string>} */ (snap)) : null;
  /** @type {string[]} */
  const ors = iss?.linkedORs ?? [];

  const pipe = redis.pipeline();
  if (ik) pipe.del(ik);
  pipe.zrem(ISSUE_INDEX_KEY, String(issueId));
  pipe.hdel(ISSUE_BY_GIT_URL_HASH_KEY, u);
  const r = await pipe.exec();
  if (!r) throw new Error('redis pipeline exec returned null');
  for (const row of r) if (row[0]) throw row[0];

  await reconcileIssueOrIndexSets(redis, String(issueId), ors, []);

  if (typeof broadcast === 'function') broadcast({ type: 'issue_deleted', issueId: String(issueId) });
  return { removed: true, issueId: String(issueId) };
}

/**
 * X-Hub-Signature-256：`sha256=<hex>`
 * @param {string} secret
 * @param {string | Buffer} rawBody
 * @param {string} [signature256]
 */
export function verifyGithubWebhookSignature(secret, rawBody, signature256) {
  const sig = String(signature256 || '').trim();
  if (!secret || !sig) return false;
  const mac = createHmac('sha256', secret)
    .update(typeof rawBody === 'string' ? Buffer.from(rawBody, 'utf8') : rawBody)
    .digest('hex');
  const expect = Buffer.from(`sha256=${mac}`, 'utf8');
  const recv = Buffer.from(sig, 'utf8');
  if (recv.length !== expect.length) return false;
  return timingSafeEqual(recv, expect);
}

/** @type {AbortController | null} */
let githubPollAbort = null;

/**
 * REST 分页拉取并 upsert（过滤 PR条目）
 * @param {object} cfg
 * @param {string} cfg.repo `owner/repo`
 * @param {string} [cfg.token] 可选；公开仓库可无 token（匿名 60 req/h，建议配 PAT 提高配额）
 * @param {import('ioredis').default} redis
 * @param {(msg: Record<string, unknown>) => void} cfg.broadcast
 * @param {boolean} [cfg.skipExisting=true] 轮询默认按 html_url 已入库则跳过，避免重复写入
 * @param {number} [cfg.intervalMs=30000]
 */
export function scheduleGithubIssuesPoll(cfg) {
  const { redis, repo, token, broadcast } = cfg;
  const skipExisting = cfg.skipExisting !== false;
  const intervalMs = Number.isFinite(cfg.intervalMs) && cfg.intervalMs >= 8000 ? cfg.intervalMs : 30000;

  if (githubPollAbort) try { githubPollAbort.abort(); } catch { /* ignore */ }
  githubPollAbort = null;

  const trimmedRepo = String(repo || '').trim();
  const trimmedTok = String(token || '').trim();
  if (!trimmedRepo.includes('/')) {
    console.warn('[issue-sync] GitHub 轮询未启用：GITHUB_ISSUES_REPO 需为 owner/repo');
    return;
  }

  const ac = new AbortController();
  githubPollAbort = ac;

  /** @returns {Promise<Record<string, unknown>[]>} */
  async function fetchIssuesPage(page) {
    const url = `https://api.github.com/repos/${trimmedRepo}/issues?state=open&per_page=50&page=${page}`;
    /** @type {Record<string, string>} */
    const hdrs = {
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'agentfuture-workflow-issue-sync',
    };
    if (trimmedTok) hdrs.Authorization = `Bearer ${trimmedTok}`;
    const resp = await fetch(url, {
      signal: ac.signal,
      headers: hdrs,
    });
    if (!resp.ok) {
      const t = await resp.text().catch(() => '');
      throw new Error(`GitHub API ${resp.status}: ${t.slice(0, 200)}`);
    }
    /** @type {Record<string, unknown>[]} */
    const arr = await resp.json();
    return Array.isArray(arr) ? arr : [];
  }

  async function onePollCycle() {
    /** @type {Record<string, unknown>[]} */
    let allRows = [];
    for (let p = 1; p <= 3; p++) {
      /** @type {Record<string, unknown>[]} */
      const rows = await fetchIssuesPage(p);
      allRows = allRows.concat(rows);
      if (rows.length < 50) break;
    }
    let n = 0;
    let skipped = 0;
    let err = 0;
    for (const row of allRows) {
      if (row.pull_request != null) continue;
      const htmlUrl = String(/** @type {Record<string, unknown>} */(row).html_url || '').trim();
      if (skipExisting && htmlUrl) {
        const existed = await redis.hget(ISSUE_BY_GIT_URL_HASH_KEY, htmlUrl);
        if (existed) {
          skipped++;
          continue;
        }
      }
      try {
        await upsertGithubIssueIntoRedis(
          redis,
          /** @type {Record<string, unknown>} */ (row),
          { broadcastOnChange: true, broadcast },
        );
        n++;
      } catch (e) {
        err++;
        console.warn('[issue-sync] upsert:', e.message || e);
      }
    }
    if (n || err || skipped) {
      console.log(
        `[issue-sync] polled ${trimmedRepo} · new=${n} · skipped=${skipped}${err ? ` · errs=${err}` : ''}${trimmedTok ? '' : ' · anonGitHubApi'}`,
      );
    }
  }

  console.log(
    '[issue-sync] GitHub Issues 轮询已启动 · repo=%s · 间隔 %dms · auth=%s',
    trimmedRepo,
    intervalMs,
    trimmedTok ? 'token' : 'none(public)',
  );
  onePollCycle().catch((e) => console.warn('[issue-sync] poll', e.message || e));
  const iv = setInterval(() => {
    onePollCycle().catch((e) => console.warn('[issue-sync] poll', e.message || e));
  }, intervalMs);

  return () => {
    clearInterval(iv);
    try { ac.abort(); } catch { /* ignore */ }
    githubPollAbort = null;
    console.log('[issue-sync] GitHub Issues 轮询已停止 · repo=', trimmedRepo);
  };
}
