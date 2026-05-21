/**
 * Workflow run status in Redis + broadcast to WebSocket clients + minimal HTTP UI.
 */
import http from 'node:http';
import { URL } from 'node:url';

import { tryAgHealthRoutes } from './monitor/http_health.js';

const RUN_INDEX_KEY = 'workflow:runs';

/** @type {import('ioredis').default | null} */
let redisRef = null;
/** @type {Set<import('ws').WebSocket>} */
const wsClients = new Set();

export function attachRedis(redis) {
  redisRef = redis;
}

export function registerWebSocket(ws) {
  wsClients.add(ws);
  ws.on('close', () => wsClients.delete(ws));
  ws.on('error', () => wsClients.delete(ws));
}

function broadcast(obj) {
  const raw = JSON.stringify(obj);
  for (const ws of wsClients) {
    if (ws.readyState === 1 /* OPEN */) {
      try {
        ws.send(raw);
      } catch (e) {
        console.warn('[status] ws send failed', e.message);
      }
    }
  }
}

export async function initRun(runId, meta) {
  if (!redisRef) throw new Error('Redis not attached');
  const key = runKey(runId);
  await redisRef.hset(key, {
    runId,
    workflowId: meta.workflowId,
    name: meta.name || '',
    state: 'running',
    currentStage: meta.currentStage || '',
    stageIndex: String(meta.stageIndex ?? 0),
    updatedAt: String(Date.now()),
    error: '',
  });
  await redisRef.zadd(RUN_INDEX_KEY, Date.now(), runId);
  broadcast({ type: 'run_init', runId, meta });
}

export async function updateStageProgress(runId, patch) {
  if (!redisRef) throw new Error('Redis not attached');
  const key = runKey(runId);
  const flat = {};
  for (const [k, v] of Object.entries(patch)) {
    flat[k] = v === undefined || v === null ? '' : String(v);
  }
  flat.updatedAt = String(Date.now());
  await redisRef.hset(key, flat);
  const snap = await redisRef.hgetall(key);
  broadcast({ type: 'run_update', runId, status: snap });
}

export async function getRunStatus(runId) {
  if (!redisRef) throw new Error('Redis not attached');
  return redisRef.hgetall(runKey(runId));
}

export async function listRecentRuns(limit = 50) {
  if (!redisRef) throw new Error('Redis not attached');
  const sliced = await redisRef.zrevrange(RUN_INDEX_KEY, 0, limit - 1);
  const rows = [];
  for (const id of sliced) {
    rows.push(await redisRef.hgetall(runKey(id)));
  }
  return rows;
}

function runKey(runId) {
  return `workflow:run:${runId}:status`;
}

function htmlEscape(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function createStatusHttpServer(port = 19801) {
  const server = http.createServer(async (req, res) => {
    try {
      const url = new URL(req.url || '/', `http://${req.headers.host}`);
      const healthHandled = await tryAgHealthRoutes(req, res, redisRef, url).catch(
        () => false
      );
      if (healthHandled) {
        return;
      }
      if (req.method === 'GET' && url.pathname === '/api/workflow/status') {
        const rows = await listRecentRuns();
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
        const bodyRows = rows
          .filter((r) => r && r.runId)
          .map(
            (r) =>
              `<tr><td>${htmlEscape(r.runId)}</td><td>${htmlEscape(r.workflowId)}</td><td>${htmlEscape(r.name)}</td><td>${htmlEscape(r.state)}</td><td>${htmlEscape(r.currentStage)}</td><td>${htmlEscape(r.error)}</td><td>${htmlEscape(r.updatedAt)}</td></tr>`
          )
          .join('\n');
        res.end(`<!doctype html><html><head><meta charset="utf-8"/><title>Workflow Status</title>
<style>body{font-family:sans-serif}table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:6px;font-size:13px}</style></head><body>
<h2>Workflow runs</h2>
<table><thead><tr><th>runId</th><th>workflowId</th><th>name</th><th>state</th><th>stage</th><th>error</th><th>updatedAt</th></tr></thead>
<tbody>${bodyRows || '<tr><td colspan="7">No runs yet</td></tr>'}</tbody></table></body></html>`);
        return;
      }
      res.writeHead(404, { 'Content-Type': 'text/plain' });
      res.end('Not found');
    } catch (e) {
      console.error('[status] http error', e);
      res.writeHead(500, { 'Content-Type': 'text/plain' });
      res.end(String(e.message || e));
    }
  });

  server.listen(port, () => {
    console.log(
      `[status] HTTP status UI http://127.0.0.1:${port}/api/workflow/status`
    );
    console.log(`[status] AG health board http://127.0.0.1:${port}/health.html`);
  });

  return server;
}
