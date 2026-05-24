/**
 * ACP 会话池：2 槽位、claim/release 协调、20min 过期、持久化 ~/.openclaw/state/acp-sessions.json
 * @typedef {'available' | 'busy'} SlotStatus
 * @typedef {{ sessionId: string | null, status: SlotStatus, createdAt: number, lastUsedAt: number }} Slot
 * @typedef {{ version: number, pools: Record<string, Slot[]>, leases: Record<string, { poolKey: string, slotIndex: number }> }} State
 */

import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';

export const ACP_SESSION_EXPIRY_MS = 20 * 60 * 1000;
export const ACP_POOL_SLOTS = 2;
const STATE_VERSION = 1;
const LOCK_RETRY = 800;
const LOCK_SPIN_MS = 5;
const CLAIM_WAIT_ATTEMPTS = 2000;
const CLAIM_WAIT_SPIN_MS = 10;

function defaultStatePath() {
  return path.join(os.homedir(), '.openclaw', 'state', 'acp-sessions.json');
}

export function getAcpSessionsStatePath() {
  return process.env.ACP_SESSIONS_STATE_PATH || defaultStatePath();
}

function ensureDirForFile(filePath) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
}

function spinWait(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    /* busy */
  }
}

/**
 * @param {string} filePath
 * @param {(raw: string | null) => string | null} mutator return null → no write (no-op)
 */
function withStateLock(filePath, mutator) {
  ensureDirForFile(filePath);
  const lockPath = `${filePath}.lock`;
  let acquired = false;
  let lockFd;
  for (let i = 0; i < LOCK_RETRY; i++) {
    try {
      lockFd = fs.openSync(lockPath, 'wx');
      acquired = true;
      break;
    } catch (e) {
      if (/** @type {NodeJS.ErrnoException} */ (e).code !== 'EEXIST') throw e;
      spinWait(LOCK_SPIN_MS);
    }
  }
  if (!acquired) throw new Error('acp-sessions: lock timeout');
  try {
    let raw = null;
    try {
      raw = fs.readFileSync(filePath, 'utf8');
    } catch (e) {
      if (/** @type {NodeJS.ErrnoException} */ (e).code !== 'ENOENT') throw e;
    }
    const next = mutator(raw);
    if (next === null) return;
    const tmp = `${filePath}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.tmp`;
    fs.writeFileSync(tmp, next, 'utf8');
    fs.renameSync(tmp, filePath);
  } finally {
    try {
      fs.closeSync(lockFd);
    } catch {}
    try {
      fs.unlinkSync(lockPath);
    } catch {}
  }
}

/**
 * @param {string | null} raw
 * @returns {State}
 */
function parseState(raw) {
  if (!raw || !raw.trim()) {
    return { version: STATE_VERSION, pools: {}, leases: {} };
  }
  try {
    const j = JSON.parse(raw);
    if (!j || typeof j !== 'object') return { version: STATE_VERSION, pools: {}, leases: {} };
    return {
      version: typeof j.version === 'number' ? j.version : STATE_VERSION,
      pools: typeof j.pools === 'object' && j.pools !== null ? j.pools : {},
      leases: typeof j.leases === 'object' && j.leases !== null ? j.leases : {},
    };
  } catch {
    return { version: STATE_VERSION, pools: {}, leases: {} };
  }
}

/**
 * @param {State} state
 * @param {string} poolKey
 * @returns {Slot[]}
 */
function ensurePoolSlots(state, poolKey) {
  let slots = state.pools[poolKey];
  if (!Array.isArray(slots)) slots = [];
  while (slots.length < ACP_POOL_SLOTS) {
    slots.push({
      sessionId: null,
      status: 'available',
      createdAt: 0,
      lastUsedAt: 0,
    });
  }
  if (slots.length > ACP_POOL_SLOTS) slots = slots.slice(0, ACP_POOL_SLOTS);
  state.pools[poolKey] = slots;
  return slots;
}

/**
 * 若 lastUsed 超过过期时间则丢弃 sessionId（预防性冷启动）
 * @param {Slot} slot
 * @param {number} now
 */
function expireSlotIfNeeded(slot, now) {
  if (!slot.sessionId) return;
  if (now - slot.lastUsedAt > ACP_SESSION_EXPIRY_MS) {
    slot.sessionId = null;
    slot.createdAt = 0;
    slot.lastUsedAt = 0;
  }
}

/**
 * @param {string} poolKey
 * @returns {{ leaseId: string, resumeSessionId: string | null, slotIndex: number }}
 */
export function claim(poolKey = 'cursor') {
  const filePath = getAcpSessionsStatePath();
  const now = Date.now();
  const leaseId = crypto.randomUUID();

  for (let w = 0; w < CLAIM_WAIT_ATTEMPTS; w++) {
    let result = null;
    withStateLock(filePath, (raw) => {
      const state = parseState(raw);
      const slots = ensurePoolSlots(state, poolKey);
      for (const s of slots) expireSlotIfNeeded(s, now);

      const idx = slots.findIndex((s) => s.status === 'available');
      if (idx < 0) {
        result = null;
        return null;
      }

      const slot = slots[idx];
      const resume =
        slot.sessionId && now - slot.lastUsedAt <= ACP_SESSION_EXPIRY_MS ? slot.sessionId : null;

      slot.status = 'busy';
      slot.lastUsedAt = now;
      state.leases[leaseId] = { poolKey, slotIndex: idx };
      result = {
        leaseId,
        resumeSessionId: resume,
        slotIndex: idx,
      };
      return JSON.stringify({ ...state, version: STATE_VERSION }, null, 0);
    });

    if (result) return result;
    spinWait(CLAIM_WAIT_SPIN_MS);
  }

  throw new Error('acp-sessions: pool saturated (all slots busy)');
}

/**
 * @param {string} leaseId
 */
function mutateLease(leaseId, fn) {
  const filePath = getAcpSessionsStatePath();
  withStateLock(filePath, (raw) => {
    const state = parseState(raw);
    const meta = state.leases[leaseId];
    if (!meta) return raw ?? JSON.stringify({ version: STATE_VERSION, pools: {}, leases: {} });
    const slots = ensurePoolSlots(state, meta.poolKey);
    const slot = slots[meta.slotIndex];
    if (slot) fn(slot, state, meta);
    return JSON.stringify({ ...state, version: STATE_VERSION }, null, 0);
  });
}

/**
 * 槽位恢复为可分配；保留 sessionId 供热启动复用
 * @param {string} leaseId
 */
export function release(leaseId) {
  mutateLease(leaseId, (slot, state) => {
    slot.status = 'available';
    delete state.leases[leaseId];
  });
}

/**
 * 与 release 相同语义：忙标记回收，会话仍留在池中
 * @param {string} leaseId
 */
export function releaseBusy(leaseId) {
  release(leaseId);
}

/**
 * SESSION_EXPIRED 等：丢弃该槽位上的 sessionId
 * @param {string} leaseId
 */
export function invalidateLeaseSession(leaseId) {
  mutateLease(leaseId, (slot) => {
    slot.sessionId = null;
    slot.createdAt = 0;
  });
}

/**
 * 成功 new/load 后写回 Cursor 返回的 sessionId
 * @param {string} leaseId
 * @param {string} sessionId
 */
export function persistSessionForLease(leaseId, sessionId) {
  const sid = typeof sessionId === 'string' ? sessionId.trim() : '';
  if (!sid) return;
  const now = Date.now();
  mutateLease(leaseId, (slot) => {
    slot.sessionId = sid;
    slot.createdAt = now;
    slot.lastUsedAt = now;
  });
}
