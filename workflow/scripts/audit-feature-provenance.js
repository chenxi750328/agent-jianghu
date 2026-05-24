#!/usr/bin/env node
/**
 * 特性台账 provenance 机读审计 — 供 quality/business inspector cron 第一步调用
 * 用法: node scripts/audit-feature-provenance.js [--http URL]
 * exit 0 = PASS, exit 1 = 有 FAIL 项（stdout JSON）
 */
const BASE = process.env.WORKFLOW_HTTP || 'http://127.0.0.1:19801';

const EXEC_STATUSES = new Set(['开发中', '测试中', '已交付']);
const EXEC_PHASES = new Set(['实现', '测试', '评审', '发布']);

/** @param {string} path */
async function api(path) {
  const r = await fetch(`${BASE}${path}`);
  if (!r.ok) throw new Error(`${path} HTTP ${r.status}`);
  return r.json();
}

/** @param {Record<string, unknown>} f @param {Record<string, unknown[]>} runsByFeature */
function auditFeature(f, runsByFeature) {
  /** @type {{ id: string, code: string, detail: string }[]} */
  const fails = [];
  const id = String(f.id || '');
  const status = String(f.status || '');
  const phase = String(f.phase || '');
  const owner = String(f.owner || '').trim();
  const archived = !!f.archived;
  if (archived) return fails;

  const runs = runsByFeature[id] || [];

  // K2-ish: 非 archived 须进入可排期执行态
  const k2Ok =
    EXEC_STATUSES.has(status) ||
    (status === '规划中' && !!owner) ||
    status === '已完成';
  if (!k2Ok) {
    fails.push({
      id,
      code: 'K2_NOT_SCHEDULABLE',
      detail: `status=${status} owner=${owner || '(空)'}`,
    });
  }

  // 假完成：已完成但 phase 仍在设计/规划
  if (status === '已完成' && (phase === '设计' || phase === '规划中' || !phase)) {
    fails.push({
      id,
      code: 'DONE_BUT_DESIGN_PHASE',
      detail: `status=已完成 phase=${phase || '(空)'}`,
    });
  }

  // 假完成：无 OR/run 溯源
  const orAnchor = f.orAnchor ?? f.or_anchor;
  const sourceRunId = f.sourceRunId ?? f.source_run_id;
  if (status === '已完成' && !orAnchor && !sourceRunId) {
    fails.push({
      id,
      code: 'DONE_NO_PROVENANCE',
      detail: '无 orAnchor/sourceRunId',
    });
  }

  if (status === '已完成' && runs.length === 0) {
    fails.push({
      id,
      code: 'DONE_ZERO_RUNS',
      detail: 'workflow runs 绑定数=0',
    });
  }

  return fails;
}

async function main() {
  const features = await api('/api/features');
  if (!Array.isArray(features)) throw new Error('features not array');

  let runsByFeature = {};
  try {
    const st = await api('/api/workflow/status?format=json');
    runsByFeature = st.runsByFeature || {};
  } catch {
  }

  /** @type {{ id: string, code: string, detail: string }[]} */
  const allFails = [];
  const active = features.filter((f) => !f.archived);
  for (const f of active) {
    allFails.push(...auditFeature(f, runsByFeature));
  }

  // 看板版本污染：active 过多（用户无法一眼看懂当前版本）
  if (active.length > 10) {
    allFails.push({
      id: '(board)',
      code: 'KANBAN_ACTIVE_OVERFLOW',
      detail: `active_count=${active.length}（>10，用户看板特性矩阵过载）`,
    });
  }

  // 同构特性名重复（bulk feature-generator 垃圾）
  /** @type {Map<string, string[]>} */
  const byName = new Map();
  for (const f of active) {
    const key = String(f.name || '')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 40);
    if (!key) continue;
    const arr = byName.get(key) || [];
    arr.push(String(f.id));
    byName.set(key, arr);
  }
  for (const [name, ids] of byName) {
    if (ids.length >= 3) {
      allFails.push({
        id: ids.join(','),
        code: 'DUPLICATE_FEATURE_NAMES',
        detail: `"${name}" ×${ids.length}`,
      });
    }
  }

  // OR 业务：completed 但 derived 空
  try {
    const ors = await api('/api/ors');
    if (Array.isArray(ors)) {
      const emptyDerived = ors.filter(
        (o) => o.state === 'completed' && !(o.derivedFeatureIds && String(o.derivedFeatureIds).trim()),
      );
      if (emptyDerived.length >= ors.length && ors.length > 0) {
        allFails.push({
          id: '(ors)',
          code: 'OR_COMPLETED_NO_DERIVED',
          detail: `${emptyDerived.length}/${ors.length} completed OR 无 derivedFeatureIds`,
        });
      }
    }
  } catch {
    /* optional */
  }

  const out = {
    ok: allFails.length === 0,
    active_count: active.length,
    fail_count: allFails.length,
    fails: allFails,
    kanban_url: `${BASE}/api/workflow/status`,
    note: '看板给用户用：active 应个位数且可排期；FAIL 须进业务巡检 P0',
  };
  console.log(JSON.stringify(out, null, 2));
  process.exit(allFails.length ? 1 : 0);
}

main().catch((e) => {
  console.error(JSON.stringify({ ok: false, error: String(e.message || e) }));
  process.exit(2);
});
