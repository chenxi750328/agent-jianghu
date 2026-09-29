#!/usr/bin/env node
/**
 * cursor-gateway.js v2 — OpenAI-compatible gateway wrapping the local Cursor CLI
 * (cursor-agent) so DeepSeek Harness (dsh-llm-pi-ai) can list and select
 * Cursor models like any other provider.
 *
 * v2 additions (hot-start / session / context management):
 *  - Persistent DSH-session -> cursor chatId mapping (~/.dsh/cursor-gateway-state.json).
 *  - Session key = sha1(system text + first user text + model): stable across the
 *    rounds of one DSH session, distinct across sessions/models.
 *  - Warm rounds resume the cursor chat via `--resume <chatId>` and send only the
 *    last user message (delta), skipping the full-history prefill.
 *  - Per-session-key serialization so cursor resume semantics are not interleaved.
 *  - LRU cap + expiry on the mapping; resume failure falls back to a fresh chat.
 *
 *   GET  /v1/models           -> model catalog
 *   POST /v1/chat/completions -> non-stream or SSE stream
 *   GET  /healthz             -> liveness
 *   GET  /state               -> session map snapshot (ops)
 *
 * No dependencies: node built-ins only.
 */
'use strict';

const http = require('http');
const { spawn } = require('child_process');
const path = require('path');
const fs = require('fs');
const crypto = require('crypto');
const os = require('os');

const PORT = Number(process.env.CURSOR_GATEWAY_PORT || 45200);
const HOST = process.env.CURSOR_GATEWAY_HOST || '127.0.0.1';
const AGENT_SH = process.env.CURSOR_AGENT_SH || path.join(__dirname, 'cursor-agent.sh');
const WORKSPACE = process.env.CURSOR_GATEWAY_WORKSPACE || __dirname;
const STATE_FILE = process.env.CURSOR_GATEWAY_STATE_FILE || path.join(os.homedir(), '.dsh', 'cursor-gateway-state.json');
const SESSION_TTL_MS = Number(process.env.CURSOR_GATEWAY_SESSION_TTL_MS || 7 * 24 * 3600 * 1000);
const SESSION_MAX = Number(process.env.CURSOR_GATEWAY_SESSION_MAX || 100);
const DEBUG = !!process.env.CURSOR_GATEWAY_DEBUG;

function log(...a) { if (DEBUG) console.log('[cursor-gateway]', ...a); }

/** Cursor CLI may emit independent slices, cumulative prefixes, or full replays. */
function applyAssistantText(acc, t) {
  if (!t) return '';
  if (!acc.content) {
    acc.content = t;
    return t;
  }
  if (t === acc.content || acc.content.startsWith(t)) return '';
  if (t.startsWith(acc.content)) {
    const d = t.slice(acc.content.length);
    acc.content = t;
    return d;
  }
  if (acc.content.includes(t)) return '';
  acc.content += t;
  return t;
}

function finishSse(res, acc, result, model) {
  const usage = result && result.usage
    ? { prompt_tokens: result.usage.inputTokens || 0, completion_tokens: result.usage.outputTokens || 0, total_tokens: (result.usage.inputTokens || 0) + (result.usage.outputTokens || 0) }
    : undefined;
  const authoritative = (result && result.result) || '';
  if (authoritative) {
    if (!acc.content) {
      sse(res, { object: 'chat.completion.chunk', model, choices: [{ index: 0, delta: { content: authoritative }, finish_reason: null }] });
      acc.content = authoritative;
    } else if (authoritative.startsWith(acc.content) && authoritative.length > acc.content.length) {
      sse(res, { object: 'chat.completion.chunk', model, choices: [{ index: 0, delta: { content: authoritative.slice(acc.content.length) }, finish_reason: null }] });
      acc.content = authoritative;
    }
  }
  sse(res, { object: 'chat.completion.chunk', model, choices: [{ index: 0, delta: {}, finish_reason: 'stop' }], usage });
  res.write('data: [DONE]\n\n');
  res.end();
}

// ---------------------------------------------------------------------------
// Model catalog. `id` is what DSH lists; `cursorModel` is what cursor-agent
// receives via --model.
// ---------------------------------------------------------------------------
const MODELS = [
  { id: 'cursor-auto',               name: 'Cursor Auto',                cursorModel: 'auto',                  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-xhigh',     name: 'Cursor Grok 4.6 XHigh',      cursorModel: 'cursor-grok-4.6-xhigh', contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-high',      name: 'Cursor Grok 4.6 High',       cursorModel: 'cursor-grok-4.6-high',  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-medium',    name: 'Cursor Grok 4.6 Medium',     cursorModel: 'cursor-grok-4.6-medium', contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.6-low',       name: 'Cursor Grok 4.6 Low',        cursorModel: 'cursor-grok-4.6-low',   contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-grok-4.5-high',      name: 'Cursor Grok 4.5 High',       cursorModel: 'cursor-grok-4.5-high',  contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-composer-2.5',       name: 'Cursor Composer 2.5',        cursorModel: 'composer-2.5',          contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-kimi-k3-high',       name: 'Cursor Kimi K3 High',        cursorModel: 'kimi-k3-high',          contextWindow: 200000, maxTokens: 16384 },
  { id: 'cursor-glm-5.2-high',       name: 'Cursor GLM 5.2 High',        cursorModel: 'glm-5.2-high',          contextWindow: 200000, maxTokens: 16384 },
];

function resolveCursorModel(id) {
  const m = MODELS.find((x) => x.id === id);
  return m ? m.cursorModel : (id || 'auto');
}

// ---------------------------------------------------------------------------
// Session map (persisted). key: hash(system+firstUser+model) -> { chatId, lastSeen }
// ---------------------------------------------------------------------------
let sessionMap = new Map();
try {
  const raw = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'));
  sessionMap = new Map(Object.entries(raw.sessions || {}));
  log(`loaded ${sessionMap.size} sessions from ${STATE_FILE}`);
} catch { log('no state file yet'); }

function persistState() {
  try {
    fs.mkdirSync(path.dirname(STATE_FILE), { recursive: true });
    fs.writeFileSync(STATE_FILE, JSON.stringify({ sessions: Object.fromEntries(sessionMap) }, null, 2));
  } catch (e) { log('persist failed:', e.message); }
}

function pruneState() {
  const now = Date.now();
  for (const [k, v] of sessionMap) {
    if (now - (v.lastSeen || 0) > SESSION_TTL_MS) sessionMap.delete(k);
  }
  if (sessionMap.size > SESSION_MAX) {
    const sorted = [...sessionMap.entries()].sort((a, b) => (a[1].lastSeen || 0) - (b[1].lastSeen || 0));
    while (sessionMap.size > SESSION_MAX) sessionMap.delete(sorted.shift()[0]);
  }
}

// Text of one message's content (string or block array).
function msgText(m) {
  if (!m) return '';
  const c = m.content;
  if (typeof c === 'string') return c;
  if (Array.isArray(c)) return c.filter((x) => x && x.type === 'text').map((x) => x.text || '').join('\n');
  return '';
}

// DSH injects runtime-context / plugin snapshots as user-role messages, and
// their text CHANGES between rounds (file policy, tool snapshots, sizes from
// ~456 to ~25k chars). Hashing "the first user message" therefore produced a
// different key every round -> every request went cold and the gateway never
// reused the Cursor chat. We now derive a MOST-SPECIFIC-FIRST key list and try
// them in order, so a stable identity (system+model, or the first
// human-looking user line) still hits.
function hashKey(model, sys, extra) {
  return crypto.createHash('sha1').update(`${model}\u0000${sys}\u0000${extra}`).digest('hex').slice(0, 20);
}

function isInjectedContext(text) {
  if (!text) return true;
  const t = text.trim();
  if (t.length > 1500) return true;                                  // runtime snapshots are long
  if (/^Current runtime context/i.test(t)) return true;              // file/approval policy snapshot
  if (/^(#|<timestamp>|\[system\])/.test(t)) return true;            // wrapped/plugin forms
  return false;
}

function sessionKeysFor(messages, model) {
  const system = (messages.find((m) => m.role === 'system') || {}).content || '';
  const sys = typeof system === 'string' ? system : JSON.stringify(system);
  const users = messages.filter((m) => m.role === 'user').map(msgText).filter(Boolean);
  const reals = users.filter((t) => !isInjectedContext(t));
  const keys = [];
  const push = (extra) => {
    const k = hashKey(model, sys, extra);
    if (!keys.includes(k)) keys.push(k);
  };
  // Candidate keys, MOST SPECIFIC FIRST. Every candidate must contain real
  // conversation content: a key built from the system prompt alone was tried
  // here and caused ANSWER-LEVEL CORRUPTION — two unrelated sessions sharing a
  // short system prompt resumed each other's Cursor chat, so a question about
  // one conversation was answered from another. Two real user messages make a
  // cross-session collision very unlikely; one is the floor for first rounds.
  if (reals.length >= 2) push(reals[0] + '\u0001' + reals[1]);
  if (reals.length >= 1) push(reals[0]);
  return keys;
}

function sessionKeyFor(messages, model) {
  return sessionKeysFor(messages, model)[0];
}

function lastUserText(messages) {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role !== 'user') continue;
    if (typeof m.content === 'string') return m.content;
    if (Array.isArray(m.content)) {
      const t = m.content.filter((c) => c && c.type === 'text').map((c) => c.text).join('\n');
      if (t) return t;
    }
  }
  return '';
}

// ---------------------------------------------------------------------------
// Prompt rendering (fresh chat only)
// ---------------------------------------------------------------------------
function renderPrompt(messages) {
  const parts = [];
  for (const msg of messages || []) {
    const role = msg.role || 'user';
    let content = '';
    if (typeof msg.content === 'string') content = msg.content;
    else if (Array.isArray(msg.content)) {
      content = msg.content.filter((c) => c && typeof c === 'object' && c.type === 'text').map((c) => c.text).join('\n');
    }
    if (!content) continue;
    parts.push(`<${role}>\n${content}\n</${role}>`);
  }
  return parts.join('\n\n');
}

// ---------------------------------------------------------------------------
// cursor-agent child process
// ---------------------------------------------------------------------------
// Linux caps ONE argv string at 128 KiB (MAX_ARG_STRLEN). A grown DSH history
// renders far past that — spawning with the prompt as an argument therefore
// failed with E2BIG or delivered a truncated prompt, which is why the CLI
// backend "went incoherent" on long sessions while the HTTP bridge stayed
// fine. Above this threshold the prompt is written to a workspace file and the
// argument becomes a short instruction to read it (cursor-agent does not read
// stdin).
const ARGV_SAFE_CHARS = Number(process.env.CURSOR_GATEWAY_ARGV_SAFE_CHARS || 40000);
const PROMPT_DIR = path.join(WORKSPACE, '.cursor-gw');
const PROMPT_KEEP = Number(process.env.CURSOR_GATEWAY_PROMPT_KEEP || 20);

function prunePromptFiles() {
  try {
    const files = fs.readdirSync(PROMPT_DIR)
      .filter((f) => f.startsWith('p-') && f.endsWith('.txt'))
      .map((f) => ({ f, t: fs.statSync(path.join(PROMPT_DIR, f)).mtimeMs }))
      .sort((a, b) => b.t - a.t);
    for (const { f } of files.slice(PROMPT_KEEP)) fs.unlinkSync(path.join(PROMPT_DIR, f));
  } catch { /* best effort */ }
}

function promptToArgument(prompt) {
  if (prompt.length <= ARGV_SAFE_CHARS) return prompt;
  try {
    fs.mkdirSync(PROMPT_DIR, { recursive: true });
    const name = `p-${Date.now().toString(36)}-${crypto.randomBytes(4).toString('hex')}.txt`;
    const file = path.join(PROMPT_DIR, name);
    fs.writeFileSync(file, prompt);
    prunePromptFiles();
    log(`prompt ${prompt.length} chars -> file ${file}`);
    return `请先用 Read 工具完整读取文件 ${file}（该文件是你的完整任务与上下文），然后严格按其中的要求执行。不要只回复确认，直接完成任务。`;
  } catch (e) {
    // fall back to the raw argument; a hard truncation is still better than a
    // spawn-level failure for the caller to reason about.
    log(`prompt file fallback failed: ${e.message}`);
    return prompt;
  }
}

function spawnAgent(cursorModel, prompt, resumeChatId) {
  const args = [
    '-p',
    '--output-format', 'stream-json',
    '--stream-partial-output',
    '--model', cursorModel,
    '--trust',
    '--workspace', WORKSPACE,
  ];
  if (resumeChatId) args.push('--resume', resumeChatId);
  // Ask mode: read-only safety lock for testing (CURSOR_GATEWAY_ASK=1).
  if (process.env.CURSOR_GATEWAY_ASK === '1') args.push('--mode', 'ask');
  args.push(promptToArgument(prompt));
  log(`spawn: --model ${cursorModel}${resumeChatId ? ` --resume ${resumeChatId}` : ''} prompt=${String(prompt).slice(0, 60)}...`);
  return spawn(AGENT_SH, args, { cwd: WORKSPACE, env: { ...process.env }, stdio: ['ignore', 'pipe', 'pipe'] });
}

// ---------------------------------------------------------------------------
// SSE helpers
// ---------------------------------------------------------------------------
function sse(res, obj) { res.write(`data: ${JSON.stringify(obj)}\n\n`); }

// ---------------------------------------------------------------------------
// POST /v1/chat/completions
// ---------------------------------------------------------------------------
function handleChat(req, res) {
  let raw = '';
  req.on('data', (c) => { raw += c; });
  req.on('end', () => {
    let payload;
    try { payload = JSON.parse(raw || '{}'); } catch {
      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: { message: 'invalid JSON body', type: 'invalid_request_error' } }));
      return;
    }

    const stream = !!payload.stream;
    const cursorModel = resolveCursorModel(payload.model);
    const messages = Array.isArray(payload.messages) ? payload.messages : [];
    const keys = sessionKeysFor(messages, cursorModel);
    const key = keys[0];                    // strict key owns new mappings
    const lookupKeys = keys;                // any of them may already map
    const delta = lastUserText(messages); // warm-round prompt
    const freshPrompt = renderPrompt(messages); // cold-round prompt

    const run = async () => {
      let entry = null;
      for (const k of lookupKeys) {
        const e = sessionMap.get(k);
        if (e && e.chatId) { entry = e; break; }
      }
      const resumeId = entry && entry.chatId ? entry.chatId : null;
      // Warm: send only the delta. Cold: full render, then capture chatId.
      const prompt = resumeId ? delta : freshPrompt;
      if (!prompt) {
        res.writeHead(400, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: { message: 'no user content to send' } }));
        return;
      }

      const child = spawnAgent(cursorModel, prompt, resumeId);
      let stderrBuf = '';
      let stdoutBuf = '';
      const acc = { content: '', reasoning: '' };
      let capturedChatId = resumeId;
      let result = null;
      let attempt = 0; // resume failure fallback
      const started = Date.now();

      if (stream) {
        res.writeHead(200, {
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-cache',
          Connection: 'keep-alive',
          'Access-Control-Allow-Origin': '*',
        });
        sse(res, { id: `chatcmpl-${Date.now()}`, object: 'chat.completion.chunk', created: Math.floor(Date.now() / 1000), model: payload.model, choices: [{ index: 0, delta: { role: 'assistant' }, finish_reason: null }] });
      } else {
        res.writeHead(200, { 'Content-Type': 'application/json', 'Access-Control-Allow-Origin': '*' });
      }

      function onLine(line) {
        const trimmed = line.trim();
        if (!trimmed) return;
        let evt;
        try { evt = JSON.parse(trimmed); } catch { return; }
        if (evt.type === 'system' && evt.subtype === 'init' && evt.session_id) {
          capturedChatId = evt.session_id;
        } else if (evt.type === 'assistant') {
          // Prefix-dedup: skip replays, emit deltas, else independent slice.
          const texts = (evt.message && evt.message.content || [])
            .filter((c) => c && c.type === 'text')
            .map((c) => c.text || '');
          for (const t of texts) {
            const d = applyAssistantText(acc, t);
            if (d && stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: d }, finish_reason: null }] });
          }
        } else if (evt.type === 'thinking' && evt.subtype === 'delta' && typeof evt.text === 'string') {
          if (evt.text) {
            acc.reasoning += evt.text;
            if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { reasoning_content: evt.text }, finish_reason: null }] });
          }
        } else if (evt.type === 'result') {
          result = evt;
        }
      }

      child.stdout.on('data', (buf) => {
        stdoutBuf += buf.toString('utf8');
        let idx;
        while ((idx = stdoutBuf.indexOf('\n')) >= 0) {
          const line = stdoutBuf.slice(0, idx);
          stdoutBuf = stdoutBuf.slice(idx + 1);
          onLine(line);
        }
      });
      child.stderr.on('data', (buf) => { stderrBuf += buf.toString('utf8'); });

      const fail = (msg, status) => {
        if (!res.headersSent) res.writeHead(status || 502, { 'Content-Type': 'application/json' });
        if (stream) { sse(res, { error: { message: msg } }); res.end(); }
        else res.end(JSON.stringify({ error: { message: msg, type: 'upstream_error' } }));
      };

      child.on('error', (err) => fail(`spawn failed: ${err.message}`));

      child.on('close', (code) => {
        const ok = result && !result.is_error;
        const elapsed = Date.now() - started;
        if (!ok) {
          // Resume may fail if the server-side chat expired; retry once cold.
          // If we already streamed text, do not replay a second full answer on
          // the same SSE (that is what made the GUI show the reply several times).
          if (resumeId && attempt === 0 && !acc.content) {
            attempt = 1;
            log(`resume ${resumeId} failed (${code}); retrying fresh`);
            sessionMap.delete(key);
            persistState();
            child.kill();
            runColdFallback();
            return;
          }
          if (acc.content && stream) {
            log(`resume ${resumeId || '-'} failed after ${acc.content.length} streamed chars; not cold-replaying`);
            finishSse(res, acc, result, payload.model);
            return;
          }
          fail((result && result.result) || stderrBuf || `cursor-agent exited with code ${code}`, 502);
          return;
        }
        // Success: remember/refresh the mapping.
        if (capturedChatId) {
          for (const k of lookupKeys) sessionMap.set(k, { chatId: capturedChatId, lastSeen: Date.now() });
          pruneState();
          persistState();
          log(`session ${key} -> ${capturedChatId} (${elapsed}ms, warm=${!!resumeId})`);
        }
        if (stream) {
          finishSse(res, acc, result, payload.model);
        } else {
          res.end(JSON.stringify({
            id: `chatcmpl-${Date.now()}`,
            object: 'chat.completion',
            created: Math.floor(Date.now() / 1000),
            model: payload.model,
            choices: [{ index: 0, message: { role: 'assistant', content: (result && result.result) || acc.content || '' }, finish_reason: 'stop' }],
            usage: result && result.usage
              ? { prompt_tokens: result.usage.inputTokens || 0, completion_tokens: result.usage.outputTokens || 0, total_tokens: (result.usage.inputTokens || 0) + (result.usage.outputTokens || 0) }
              : undefined,
          }));
        }
      });

      // Cold fallback run: fresh chat with full prompt, capture chatId.
      function runColdFallback() {
        const child2 = spawnAgent(cursorModel, freshPrompt, null);
        let buf2 = '';
        let stderr2 = '';
        let result2 = null;
        let chatId2 = null;
        const acc2 = { content: '', reasoning: '' };
        child2.stdout.on('data', (b) => {
          buf2 += b.toString('utf8');
          let i;
          while ((i = buf2.indexOf('\n')) >= 0) {
            const line = buf2.slice(0, i); buf2 = buf2.slice(i + 1);
            try {
              const evt = JSON.parse(line.trim());
              if (evt.type === 'system' && evt.subtype === 'init' && evt.session_id) chatId2 = evt.session_id;
              else if (evt.type === 'assistant') {
                const texts = (evt.message && evt.message.content || []).filter((c) => c && c.type === 'text').map((c) => c.text || '');
                for (const t of texts) {
                  const d = applyAssistantText(acc2, t);
                  if (d && stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { content: d }, finish_reason: null }] });
                }
              } else if (evt.type === 'thinking' && evt.subtype === 'delta' && evt.text) {
                acc2.reasoning += evt.text;
                if (stream) sse(res, { object: 'chat.completion.chunk', model: payload.model, choices: [{ index: 0, delta: { reasoning_content: evt.text }, finish_reason: null }] });
              } else if (evt.type === 'result') result2 = evt;
            } catch { /* ignore */ }
          }
        });
        child2.stderr.on('data', (b) => { stderr2 += b.toString('utf8'); });
        child2.on('error', (e) => fail(`spawn failed: ${e.message}`));
        child2.on('close', (code2) => {
          if (!result2 || result2.is_error) {
            fail((result2 && result2.result) || stderr2 || `cursor-agent exited with code ${code2}`, 502);
            return;
          }
          if (chatId2) {
            for (const k of lookupKeys) sessionMap.set(k, { chatId: chatId2, lastSeen: Date.now() });
            pruneState(); persistState();
            log(`session ${key} -> ${chatId2} (cold fallback, ${Date.now() - started}ms)`);
          }
          if (stream) {
            finishSse(res, acc2, result2, payload.model);
          } else {
            res.end(JSON.stringify({ id: `chatcmpl-${Date.now()}`, object: 'chat.completion', created: Math.floor(Date.now() / 1000), model: payload.model, choices: [{ index: 0, message: { role: 'assistant', content: (result2 && result2.result) || acc2.content || '' }, finish_reason: 'stop' }], usage: result2.usage ? { prompt_tokens: result2.usage.inputTokens || 0, completion_tokens: result2.usage.outputTokens || 0, total_tokens: (result2.usage.inputTokens || 0) + (result2.usage.outputTokens || 0) } : undefined }));
          }
        });
      }
    };

    // Per-session serialization: cursor resume must not interleave.
    const prev = runQueues.get(key);
    const next = prev ? prev.then(run, run) : run();
    runQueues.set(key, next);
    next.finally(() => { if (runQueues.get(key) === next) runQueues.delete(key); });
  });
}

const runQueues = new Map();

// ---------------------------------------------------------------------------
// Router
// ---------------------------------------------------------------------------
const server = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type, Authorization');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  if (req.method === 'OPTIONS') { res.writeHead(204); res.end(); return; }

  const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
  if (req.method === 'GET' && url.pathname === '/v1/models') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ object: 'list', data: MODELS.map((m) => ({ id: m.id, object: 'model', created: 0, owned_by: 'cursor-cli', contextWindow: m.contextWindow, maxTokens: m.maxTokens })) }));
    return;
  }
  if (req.method === 'POST' && url.pathname === '/v1/chat/completions') { handleChat(req, res); return; }
  if (req.method === 'GET' && url.pathname === '/state') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ count: sessionMap.size, sessions: Object.fromEntries(sessionMap) }, null, 2));
    return;
  }
  if (req.method === 'GET' && url.pathname === '/healthz') { res.writeHead(200, { 'Content-Type': 'text/plain' }); res.end('ok'); return; }
  res.writeHead(404, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify({ error: { message: `not found: ${req.method} ${url.pathname}` } }));
});

server.listen(PORT, HOST, () => {
  console.log(`[cursor-gateway] v2 listening on http://${HOST}:${PORT} (agent: ${AGENT_SH}, state: ${STATE_FILE})`);
});

process.on('SIGINT', () => process.exit(0));
process.on('SIGTERM', () => process.exit(0));
