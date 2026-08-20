import http from 'node:http';
import { describe, expect, test, beforeEach, afterEach } from 'vitest';

import Redis from 'ioredis';

import {
  attachRedis,
  createStatusHttpServer,
} from '../status.js';

function postJson(hostname, port, path, payload) {
  const body = JSON.stringify(payload ?? {});
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        hostname,
        port,
        path,
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(body),
        },
      },
      (res) => {
        let raw = '';
        res.on('data', (c) => {
          raw += c;
        });
        res.on('end', () => {
          let json = {};
          try {
            json = raw ? JSON.parse(raw) : {};
          } catch {
            json = { _raw: raw };
          }
          resolve({ status: res.statusCode, json, raw });
        });
      },
    );
    req.on('error', reject);
    req.end(body);
  });
}

async function redisPingAvailable() {
  try {
    const r = new Redis({
      host: process.env.REDIS_HOST || '127.0.0.1',
      port: Number(process.env.REDIS_PORT || 6379),
      password: process.env.REDIS_PASSWORD || undefined,
      maxRetriesPerRequest: 1,
      connectTimeout: 900,
      lazyConnect: true,
    });
    await r.connect().catch(() => {});
    const p = await r.ping().catch(() => null);
    await r.quit().catch(() => r.disconnect());
    return p === 'PONG';
  } catch {
    return false;
  }
}

const HAS_REDIS = await redisPingAvailable();

describe('POST /api/events (no Redis)', () => {
  let server;
  /** @type {number} */
  let port;

  beforeEach(async () => {
    attachRedis(null);
    server = createStatusHttpServer(0);
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.once('listening', resolve);
    });
    port = /** @type {import('net').AddressInfo} */ (server.address()).port;
  });

  afterEach(async () => {
    await new Promise((res) =>
      server.close(() => res(null)),
    );
    attachRedis(null);
  });

  test('returns 503 json when Redis is not attached', async () => {
    const { status, json } = await postJson('127.0.0.1', port, '/api/events', {
      text: 'hello',
    });
    expect(status).toBe(503);
    expect(json?.error).toBe('redis not attached');
  });
});

describe.skipIf(!HAS_REDIS)('POST /api/events (live Redis)', () => {
  let server;
  /** @type {number} */
  let port;
  let redis;

  beforeEach(async () => {
    process.env.WORKFLOW_STREAM_KEY = 'vitest:workflow:events';
    redis = new Redis({
      host: process.env.REDIS_HOST || '127.0.0.1',
      port: Number(process.env.REDIS_PORT || 6379),
      password: process.env.REDIS_PASSWORD || undefined,
      maxRetriesPerRequest: null,
    });
    attachRedis(redis);
    server = createStatusHttpServer(0);
    await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.once('listening', resolve);
    });
    port = /** @type {import('net').AddressInfo} */ (server.address()).port;
  });

  afterEach(async () => {
    await new Promise((res) =>
      server.close(() => res(null)),
    );
    attachRedis(null);
    if (redis) await redis.quit().catch(() => redis.disconnect());
    delete process.env.WORKFLOW_STREAM_KEY;
  });

  test('accepts valid JSON body when Redis is reachable', async () => {
    const uniq = `${Date.now()}_vitest_or`;
    const { status, json } = await postJson(
      '127.0.0.1',
      port,
      '/api/events',
      {
        text: 'vitest payload',
        source: 'vitest',
        orAnchor: uniq,
      },
    );
    expect(status).toBe(200);
    expect(json?.ok).toBe(true);
    expect(typeof json?.id === 'string' ? json.id : String(json?.id || '')).toBeTruthy();
  });

  test('feat-91：同一 sourceDedupKey 在 FALLBACK 仍活跃时第二次 409', async () => {
    const dedup = `timer|feat91_${Date.now()}`;
    const src = `feat91_no_rule_match_${Date.now()}`;
    const base = {
      text: 'dedup-probe payload unlikely to match any rule regex',
      source: src,
      sourceDedupKey: dedup,
    };
    const r1 = await postJson('127.0.0.1', port, '/api/events', base);
    expect(r1.status).toBe(200);
    const r2 = await postJson('127.0.0.1', port, '/api/events', {
      ...base,
      text: 'second duplicate body',
    });
    expect(r2.status).toBe(409);
    expect(String(r2.json?.busy || '')).toBe('or');
  });

  test('returns 400 for invalid JSON with application/json content type', async () => {
    const bad = '{"broken": ';
    const { status, raw } = await new Promise((resolve, reject) => {
      const req = http.request(
        {
          hostname: '127.0.0.1',
          port,
          path: '/api/events',
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Content-Length': Buffer.byteLength(bad),
          },
        },
        (res) => {
          let rx = '';
          res.on('data', (c) => {
            rx += c;
          });
          res.on('end', () => {
            resolve({ status: res.statusCode, raw: rx });
          });
        },
      );
      req.on('error', reject);
      req.end(bad);
    });
    const parsed = JSON.parse(raw);
    expect(status).toBe(400);
    expect(parsed?.error).toBe('invalid JSON');
  });
});
