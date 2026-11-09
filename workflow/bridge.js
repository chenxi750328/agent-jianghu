#!/usr/bin/env node
/**
 * 本地 HTTP 桥：POST /spawn → `openclaw agent --agent <id> --message <task>`
 * 监听 19802。除 Node 内置模块外，复用 `feature-generator` 解析 summary 中的 JSON fenced 功能单元。
 *
 * `task` 正文由调用方（engine → dispatcher）拼装；`or_triage` 在「需求分析」「设计拆解」阶段
 * 会在 dispatcher 中追加「额外输出要求」（顶层键 `functionalUnits`），与本文件 `extractJsonFenceFeatureUnits` 对齐。
 */
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import Redis from 'ioredis';
import { extractJsonFenceFeatureUnits } from './feature-generator.js';
import {
  checkBudgetBeforeSpawn,
  pushBlockLog,
  recordSpawnUsage,
  utcDateString,
} from './token-audit.js';

const PORT = Number(process.env.OPENCLAW_BRIDGE_PORT ?? 19802);
const GATEWAY_TIMEOUT_MS = Math.max(
  5000,
  Number(process.env.OPENCLAW_BRIDGE_GATEWAY_MS ?? 120000)
);

function randomSimKey() {
  return `sim-${randomBytes(6).toString('hex')}`;
}

// 并发控制：防止 36 个并发 /spawn 同时启动 36 个 openclaw 子进程塞爆 gateway session pool
// ACP cursor pool 只有 2 个槽，bridge 必须排队，不能无限制并发
const MAX_CONCURRENT_SPAWNS = 2;
let activeSpawns = 0;
const spawnQueue = [];

function enqueueSpawn(fn) {
  return new Promise((resolve, reject) => {
    const run = async () => {
      activeSpawns++;
      try { resolve(await fn()); }
      catch (e) { reject(e); }
      finally {
        activeSpawns--;
        if (spawnQueue.length > 0) spawnQueue.shift()();
      }
    };
    if (activeSpawns < MAX_CONCURRENT_SPAWNS) run();
    else spawnQueue.push(run);
  });
}

/** 懒初始化 Redis 客户端（bridge 进程独立连接，不依赖 index.js） */
let _redis = null;
function getRedis() {
  if (_redis) return _redis;
  const host = process.env.REDIS_HOST || '127.0.0.1';
  const port = Number(process.env.REDIS_PORT || '6379');
  const db = Number(process.env.REDIS_DB || '0');
  const password = process.env.REDIS_PASSWORD || undefined;
  _redis = new Redis({
    host,
    port,
    db: Number.isFinite(db) ? db : 0,
    password,
    maxRetriesPerRequest: null,
    lazyConnect: false,
  });
  _redis.on('error', (e) => console.error('[bridge:redis]', e.message));
  return _redis;
}

/**
 * 当 task 超过 BRIDGE_TASK_MAX_UTF8_BYTES 时，将完整内容写入 Redis，
 * 返回轻量引用字符串，供 --message 使用。
 * Key: bridge:context:{refId}，TTL 24h（足够 agent 读取）。
 * @param {string} fullTask
 * @param {string} [runId]
 * @param {string} [stageName]
 * @returns {Promise<string>} 截断后的 message（含 Redis 引用）
 */
async function overflowToRedis(fullTask, runId, stageName) {
  const refId = runId
    ? `${String(runId).replace(/[^a-zA-Z0-9_.:-]/g, '_').slice(0, 120)}:${String(stageName || 'stage').replace(/[^a-zA-Z0-9_.:-]/g, '_').slice(0, 60)}`
    : `overflow:${randomBytes(8).toString('hex')}`;
  const redisKey = `bridge:context:${refId}`;
  try {
    const redis = getRedis();
    await redis.set(redisKey, fullTask, 'EX', 86400); // TTL 24h
    // 精简版 message：只保留前 2KB 的概要 + Redis 引用
    const preview = truncateUtf8Bytes(fullTask, 2 * 1024);
    return (
      preview +
      `\n\n---\n[context_overflow] 完整 task 已存入 Redis key=${redisKey}（TTL 24h）。` +
      `\n运行 \`redis-cli GET '${redisKey}'\` 查看原文。\n[runId=${runId || ''}][stage=${stageName || ''}]`
    );
  } catch (e) {
    console.error('[bridge] Redis overflow write failed, falling back to truncation:', e.message);
    // Redis 不可用时降级为硬截断，避免彻底卡死
    return truncateUtf8Bytes(fullTask, BRIDGE_TASK_MAX_UTF8_BYTES);
  }
}

function parseJson(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function readBody(req, maxLen = 512 * 1024) {
  return new Promise((resolve, reject) => {
    let buf = '';
    let len = 0;
    req.on('data', (chunk) => {
      len += chunk.length;
      if (len > maxLen) {
        reject(new Error('payload too large'));
        req.destroy();
        return;
      }
      buf += chunk;
    });
    req.on('end', () => resolve(buf));
    req.on('error', reject);
  });
}

/** 避免 E2BIG：ARG_MAX 足够大但 openclaw 二进制内部 _SC_ARG_MAX/argv 拼接有限，保守截断 --message */
const BRIDGE_TASK_MAX_UTF8_BYTES = 128 * 1024;

function truncateUtf8Bytes(str, maxBytes) {
  const s = String(str ?? '');
  if (Buffer.byteLength(s, 'utf8') <= maxBytes) return s;
  let low = 0;
  let high = s.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    if (Buffer.byteLength(s.slice(0, mid), 'utf8') <= maxBytes) low = mid;
    else high = mid - 1;
  }
  return s.slice(0, Math.max(0, low));
}

/** 取 UTF-8 末尾至多 maxBytes 字节的**最长**后缀（OR 要求 JSON fence 在总结最末）。 */
function truncateUtf8BytesFromEnd(str, maxBytes) {
  const s = String(str ?? '');
  if (Buffer.byteLength(s, 'utf8') <= maxBytes) return s;
  /** 最小起始下标 start：suffix s.slice(start) 的 UTF-8 长度 ≤ maxBytes（单调：start 越大后缀越短）。 */
  let lo = 0;
  let hi = s.length;
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (Buffer.byteLength(s.slice(mid), 'utf8') <= maxBytes) hi = mid;
    else lo = mid + 1;
  }
  return s.slice(lo);
}

/** OR 要求 JSON fence 在总结最末：超长 envelope 文本不能只截前缀，否则 functionalUnits 解析恒失败。 */
const STAGE_SUMMARY_MAX_UTF8 = 50 * 1024;
const STAGE_SUMMARY_TAIL_UTF8 = 24 * 1024;

function capStageSummaryUtf8PreserveTail(
  str,
  maxBytes = STAGE_SUMMARY_MAX_UTF8,
  tailBytes = STAGE_SUMMARY_TAIL_UTF8
) {
  const s = String(str ?? '');
  const total = Buffer.byteLength(s, 'utf8');
  if (total <= maxBytes) return s;
  const marker = '\n\n[…summary middle omitted; tail preserved for functionalUnits JSON…]\n\n';
  const tailCap = Math.min(tailBytes, maxBytes - Buffer.byteLength(marker, 'utf8') - 64);
  const tail = truncateUtf8BytesFromEnd(s, Math.max(4096, tailCap));
  const tb = Buffer.byteLength(tail, 'utf8');
  const headBudget = maxBytes - tb - Buffer.byteLength(marker, 'utf8');
  const head = headBudget > 256 ? truncateUtf8Bytes(s, headBudget) : '';
  return `${head}${marker}${tail}`;
}

/**
 * 从 envelope / stdout 中收集字符串，供 JSON fence 解析（不替代 extractStageSummary 的叙事截断）。
 * @param {unknown} obj
 * @param {string[]} out
 * @param {number} depth
 * @param {number} maxDepth
 */
function collectEnvelopeStrings(obj, out, depth, maxDepth) {
  if (depth > maxDepth) return;
  if (typeof obj === 'string') {
    if (obj.length) out.push(obj);
    return;
  }
  if (!obj || typeof obj !== 'object') return;
  if (Array.isArray(obj)) {
    for (const x of obj) collectEnvelopeStrings(x, out, depth + 1, maxDepth);
    return;
  }
  for (const v of Object.values(obj)) collectEnvelopeStrings(v, out, depth + 1, maxDepth);
}

/**
 * 从完整 openclaw 回包解析 functionalUnits（叙事仍走 extractStageSummary；结构单独扫尾与深遍历）。
 * @param {unknown} raw
 * @param {string} [stdoutFallback]
 */
export function extractEnvelopeFunctionalUnits(raw, stdoutFallback = '') {
  const TAIL_SCAN = 72 * 1024;
  const ordered = [];
  const sOut = String(stdoutFallback || '').trim();
  if (sOut) ordered.push(sOut);
  collectEnvelopeStrings(raw, ordered, 0, 14);
  for (const blob of ordered) {
    const tail = truncateUtf8BytesFromEnd(blob, TAIL_SCAN);
    const fromTail = extractJsonFenceFeatureUnits(tail);
    if (fromTail.length) return fromTail;
  }
  for (const blob of ordered) {
    const full = extractJsonFenceFeatureUnits(blob);
    if (full.length) return full;
  }
  return [];
}

async function spawnOpenclaw(agentId, task, taskName, runId, stageName) {
  return new Promise(async (resolve) => {
    let message = typeof task === 'string' ? task : '';
    if (typeof taskName === 'string' && taskName.trim() !== '') {
      message = `[taskName:${taskName.trim()}] ${message}`;
    }
    // 超出阈值：写入 Redis，message 保留引用；Redis 不可用时降级硬截断
    if (Buffer.byteLength(message, 'utf8') > BRIDGE_TASK_MAX_UTF8_BYTES) {
      console.warn(
        `[bridge] task overflow ${Buffer.byteLength(message, 'utf8')}B > ${BRIDGE_TASK_MAX_UTF8_BYTES}B,` +
        ` storing in Redis (runId=${runId || ''}, stage=${stageName || ''})`
      );
      message = await overflowToRedis(message, runId, stageName);
    }
    const args = ['agent', '--agent', agentId, '--message', message, '--json'];
    const spawnBin = process.env.OPENCLAW_SPAWN_BIN || '/home/cx/bin/openclaw-run-as-cx';
    const child = spawn(spawnBin, args, {
      stdio: ['ignore', 'pipe', 'pipe'],
      timeout: GATEWAY_TIMEOUT_MS,
      env: {
        ...process.env,
        OPENCLAW_STATE_DIR: process.env.OPENCLAW_STATE_DIR || '/root/.openclaw',
        OPENCLAW_CONFIG_PATH: process.env.OPENCLAW_CONFIG_PATH || '/root/.openclaw/openclaw.json',
      },
    });
    let out = '';
    let err = '';
    child.stdout.on('data', (d) => {
      out += d;
    });
    child.stderr.on('data', (d) => {
      err += d;
    });
    child.on('error', (e) =>
      resolve({
        code: null,
        stderr: String(e.message || e),
        stdout: '',
        spawnError: true,
        spawnErrCode: /** @type {NodeJS.ErrnoException} */ (e)?.code ?? null,
      })
    );
    child.on('close', (code) => resolve({ code, stderr: err, stdout: out, spawnError: false }));
  });
}

/**
 * 从 OpenClaw / gateway 返回的 envelope 中提取可送入下一阶段的摘要文本。
 * 找不到结构化字段时使用原始 stdout（UTF-8 限幅，**保留尾部**以免截断文末 functionalUnits fenced JSON）。
 * @param {unknown} raw
 * @param {string} [stdoutFallback]
 */
export function extractStageSummary(raw, stdoutFallback = '') {
  const tryStr = (s) => {
    const t = typeof s === 'string' ? s.trim() : '';
    return t.length ? capStageSummaryUtf8PreserveTail(t) : '';
  };

  /** @param {unknown} arr */
  const fromMsgContent = (arr) => {
    if (!Array.isArray(arr)) return '';
    const parts = [];
    for (const c of arr) {
      if (!c || typeof c !== 'object') continue;
      if (typeof c.text === 'string') parts.push(c.text);
    }
    return capStageSummaryUtf8PreserveTail(parts.join('\n').trim());
  };

  if (!raw || typeof raw !== 'object') {
    const fb = tryStr(stdoutFallback);
    return fb || '';
  }

  let s =
    tryStr(raw.message) ||
    tryStr(raw.error?.message);

  /** @type {any} */
  const r = raw.result;
  if (r && typeof r === 'object') {
    s =
      s ||
      tryStr(r.text) ||
      tryStr(r.answer) ||
      tryStr(r.finalText) ||
      fromMsgContent(r.content) ||
      fromMsgContent(r.messages?.length ? r.messages[r.messages.length - 1]?.content : null);
  }

  /** @type {any} */
  const outp = raw.output;
  if (outp && typeof outp === 'object' && Array.isArray(outp.content)) {
    let nested = '';
    for (const c of outp.content) {
      if (c?.type === 'text' && typeof c.text === 'string') {
        const inner = parseJson(c.text);
        if (inner && typeof inner === 'object')
          nested = nested || extractStageSummary(inner);
      }
    }
    s = s || nested || fromMsgContent(outp.content);
  }

  if (!s) s = tryStr(stdoutFallback);

  return s || '';
}

function extractAcceptedDetails(callResult) {
  const out = callResult.stdout?.trim?.() ?? '';
  const outer = parseJson(out);
  if (!outer || typeof outer !== 'object')
    return { accepted: false, reason: out || 'empty stdout' };

  // openclaw agent --message ... --json (CLI run envelope)
  if (outer.status === 'ok' || outer.summary === 'completed') {
    const sessionKey =
      outer.result?.meta?.agentMeta?.sessionId ??
      outer.result?.meta?.systemPromptReport?.sessionKey ??
      outer.runId ??
      null;
    if (sessionKey != null && sessionKey !== '')
      return { accepted: true, sessionKey: String(sessionKey), raw: outer };
    if (outer.runId)
      return { accepted: true, sessionKey: String(outer.runId), raw: outer };
  }

  // Gateway tools.invoke-style: { ok, output }
  if (outer.ok && outer.output) {
    const d = outer.output.details;
    if (d && typeof d === 'object' && d.status === 'accepted')
      return {
        accepted: true,
        sessionKey: d.childSessionKey ?? d.sessionKey,
        raw: outer,
      };
    const textBlob = outer.output.content?.find?.((c) => c.type === 'text')?.text;
    if (textBlob) {
      const inner = parseJson(textBlob);
      if (inner?.status === 'accepted')
        return {
          accepted: true,
          sessionKey: inner.childSessionKey ?? inner.sessionKey,
          raw: outer,
        };
    }
    return { accepted: false, reason: d ?? outer.output };
  }

  return { accepted: false, reason: outer };
}

async function handleSpawn(agentId, task, taskName, runId, stageName) {
  const r = await spawnOpenclaw(agentId, task, taskName, runId, stageName);
  if (r.spawnError) {
    const isEnoent = r.spawnErrCode === 'ENOENT' || /ENOENT/u.test(String(r.stderr));
    if (isEnoent) {
      return {
        status: 'accepted',
        message: 'openclaw not found; simulated spawn',
        sessionKey: randomSimKey(),
        stageSummary: '',
      };
    }
    return { status: 'error', message: r.stderr || 'spawn failed to start openclaw' };
  }
  if (r.code !== 0) {
    let msg =
      [r.stderr, r.stdout].join('\n').trim() ||
      `openclaw exited ${String(r.code)}`;
    const j = parseJson(r.stdout);
    if (j && typeof j === 'object')
      msg = j.message ?? j.error?.message ?? JSON.stringify(j).slice(0, 600);
    return { status: 'error', message: msg.slice(0, 2000) };
  }
  const ex = extractAcceptedDetails(r);
  if (ex.accepted) {
    const stageSummary = extractStageSummary(ex.raw ?? {}, r.stdout);
    let fencedUnits = extractJsonFenceFeatureUnits(stageSummary);
    if (!fencedUnits.length)
      fencedUnits = extractEnvelopeFunctionalUnits(ex.raw ?? {}, r.stdout);
    return {
      status: 'accepted',
      message: 'spawn accepted',
      sessionKey: ex.sessionKey || `agent:${agentId}:${Date.now()}`,
      stageSummary,
      ...(fencedUnits.length ? { functionalUnits: fencedUnits } : {}),
    };
  }
  return {
    status: 'error',
    message: `spawn not accepted: ${JSON.stringify(ex.reason).slice(0, 1500)}`,
  };
}

const __filename = fileURLToPath(import.meta.url);

export function createBridgeServer() {
  return http.createServer(async (req, res) => {
    const send = (status, obj) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
      res.end(JSON.stringify(obj));
    };
    try {
      // PIPE-003 fix: /health endpoint for watchdog checks (returns 200 without requiring valid payload)
      if (req.method === 'GET' && req.url === '/health') {
        send(200, { status: 'ok', service: 'workflow-bridge', port: PORT });
        return;
      }
      if (req.method === 'POST' && req.url === '/spawn') {
        const raw = await readBody(req).catch(() => '');
        let body = null;
        if (raw)
          body = typeof raw === 'string' ? parseJson(raw) : null;

        const agentId = typeof body?.agentId === 'string' ? body.agentId.trim() : '';
        const task =
          typeof body?.task === 'string' ? body.task : '';
        const taskName = typeof body?.taskName === 'string' ? body.taskName : undefined;
        const runId = typeof body?.runId === 'string' ? body.runId.trim() : undefined;
        const stageName = typeof body?.stageName === 'string' ? body.stageName.trim() : undefined;
        const orAnchor =
          typeof body?.orAnchor === 'string' && body.orAnchor.trim() !== ''
            ? body.orAnchor.trim()
            : undefined;

        if (!agentId || !task.trim()) {
          send(400, {
            status: 'error',
            message: 'JSON requires non-empty strings: agentId, task',
          });
          return;
        }

        const today = utcDateString();
        try {
          const budget = await checkBudgetBeforeSpawn(getRedis(), {
            agentId,
            task,
            orAnchor,
          });
          if (!budget.ok) {
            const code = budget.kind === 'freeze' ? 'budget_freeze' : 'budget_block';
            await pushBlockLog(getRedis(), today, {
              code,
              agentId,
              orAnchor: orAnchor || null,
              message: budget.message,
            }).catch((e) => console.error('[bridge] pushBlockLog', e.message));
            send(budget.kind === 'freeze' ? 503 : 403, {
              status: 'error',
              code,
              message: budget.message,
            });
            return;
          }
        } catch (e) {
          console.error('[bridge] budget check failed', e.message);
        }

        const result = await enqueueSpawn(() => handleSpawn(agentId, task, taskName, runId, stageName));
        if (result.status === 'accepted') {
          recordSpawnUsage(getRedis(), {
            agentId,
            task,
            orAnchor,
            runId,
            stageName,
          }).catch((e) => console.error('[bridge] recordSpawnUsage', e.message));
        }
        send(result.status === 'accepted' ? 200 : 500, result);
        return;
      }
      send(404, { status: 'error', message: 'not found' });
    } catch (e) {
      send(500, {
        status: 'error',
        message: e instanceof Error ? e.message : String(e),
      });
    }
  });
}

const isCliMain =
  typeof process.argv[1] === 'string' &&
  path.resolve(process.argv[1]) === path.resolve(__filename);

if (isCliMain) {
  const server = createBridgeServer();
  server.on('error', (e) => {
    console.error(e);
    process.exit(1);
  });
  server.listen(PORT, '127.0.0.1', () =>
    console.log(`openclaw bridge listening http://127.0.0.1:${PORT}/spawn`)
  );

  // PIPE-003 fix: graceful shutdown on SIGTERM/SIGINT
  // 原来缺少此 handler，导致 systemctl stop 发 SIGTERM 后进程不退出，
  // watchdog 超时改用 kill -9，bridge 以 signal 方式退出 → Restart=on-failure 触发
  async function bridgeGracefulShutdown(sig) {
    console.log(`[bridge] shutdown ${sig}`);
    server.close(() => {
      console.log('[bridge] HTTP server closed, exiting');
      process.exit(0);
    });
    // 强制 10s 后退出，防止活跃连接阻塞退出
    setTimeout(() => {
      console.log('[bridge] force exit after 10s timeout');
      process.exit(0);
    }, 10000).unref();
  }
  process.once('SIGTERM', () => void bridgeGracefulShutdown('SIGTERM'));
  process.once('SIGINT', () => void bridgeGracefulShutdown('SIGINT'));
}
