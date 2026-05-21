/**
 * Workflow service entry: Redis-backed engine + HTTP status + WebSocket fan-out.
 */
import Redis from 'ioredis';
import { WebSocketServer } from 'ws';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

import { loadRules, startEngine } from './engine.js';
import * as status from './status.js';
import { scanHeartbeatsOnce } from './monitor/scanner.js';
import { SCAN_INTERVAL_MS } from './monitor/keys.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const RULES_DIR = path.join(__dirname, 'rules');
const PORT = Number(process.env.WORKFLOW_HTTP_PORT || '19801');

function makeRedis() {
  const host = process.env.REDIS_HOST || '127.0.0.1';
  const port = Number(process.env.REDIS_PORT || '6379');
  const password = process.env.REDIS_PASSWORD || undefined;
  console.log('[main] redis', host, port, password ? '(auth)' : '(no auth)');
  return new Redis({ host, port, password, maxRetriesPerRequest: null });
}

async function main() {
  const redis = makeRedis();
  redis.on('error', (e) => console.error('[redis]', e.message));

  status.attachRedis(redis);

  const server = status.createStatusHttpServer(PORT);

  const wss = new WebSocketServer({ server });
  wss.on('connection', (ws, req) => {
    console.log('[ws] client', req.socket.remoteAddress);
    status.registerWebSocket(ws);
    ws.send(JSON.stringify({ type: 'hello', ts: Date.now() }));
  });

  server.on('error', (e) => {
    console.error('[http]', e.message);
    process.exit(1);
  });

  const rules = await loadRules(RULES_DIR);
  console.log('[main] loaded', rules.length, 'rules from', RULES_DIR);

  async function gracefulShutdown(sig) {
    console.log('[main] shutdown', sig);
    await new Promise((res) => server.close(() => res()));
    for (const ws of wss.clients) try {
      ws.close();
    } catch {}
    await new Promise((res) => wss.close(res));
    await redis.quit().catch(() => redis.disconnect());
    process.exit(0);
  }
  process.once('SIGTERM', () => void gracefulShutdown('SIGTERM'));
  process.once('SIGINT', () => void gracefulShutdown('SIGINT'));

  await startEngine({ redis, rules });

  setInterval(() => {
    scanHeartbeatsOnce(redis)
      .then((info) => {
        if (process.env.AG_HEALTH_SCAN_LOG === '1') {
          console.log('[health-scan]', info);
        }
      })
      .catch((e) => console.warn('[health-scan]', e.message));
  }, SCAN_INTERVAL_MS);
}

main().catch((e) => {
  console.error('[fatal]', e);
  process.exit(1);
});
