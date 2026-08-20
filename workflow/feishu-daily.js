#!/usr/bin/env node
/**
 * 工作流日报 · 一键发飞书（自定义机器人 Webhook）。
 * 数据来源：看板 HTTP API（OR + 摘要）· 可选 engine 日志文件尾部 · 本机内存概览。
 * Token：当前引擎未回写消耗，本节仅占位说明。
 *
 * 环境变量：
 *   FEISHU_WEBHOOK_URL   必填（与 feishu_alert.js 共用）
 *   WORKFLOW_BOARD_BASE  默认 http://127.0.0.1:19801
 *   WORKFLOW_ENGINE_LOG  可选，engine/std 日志文件路径，用于粗统计当日含 [engine] 的行数
 *   FEISHU_DRY_RUN=1    仅打印 payload，不发飞书
 */
import fs from 'node:fs/promises';
import os from 'node:os';
import { postFeishuWebhook } from './feishu_alert.js';

const BOARD_BASE = (process.env.WORKFLOW_BOARD_BASE || 'http://127.0.0.1:19801').replace(/\/$/, '');
const ENGINE_LOG = process.env.WORKFLOW_ENGINE_LOG || '';
const DRY = String(process.env.FEISHU_DRY_RUN || '').trim() === '1';

function todayYmd(d = new Date()) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${y}-${m}-${day}`;
}

function startOfLocalDay(ts = Date.now()) {
  const d = new Date(ts);
  d.setHours(0, 0, 0, 0);
  return d.getTime();
}

function pct(n, d) {
  if (!d) return '0%';
  return `${Math.round((100 * n) / d)}%`;
}

function trunc(s, n) {
  const t = String(s || '').replace(/\s+/g, ' ').trim();
  if (t.length <= n) return t;
  return `${t.slice(0, n)}…`;
}

async function fetchJson(path) {
  const url = `${BOARD_BASE}${path}`;
  const ac = new AbortController();
  const t = setTimeout(() => ac.abort(), 12000);
  try {
    const r = await fetch(url, {
      headers: { Accept: 'application/json' },
      signal: ac.signal,
    });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } finally {
    clearTimeout(t);
  }
}

async function summarizeEngineLog(ymd) {
  if (!ENGINE_LOG) {
    return { note: `未配置 WORKFLOW_ENGINE_LOG（跳过文件统计）`, engineLinesToday: null };
  }
  let stat;
  try {
    stat = await fs.stat(ENGINE_LOG);
  } catch (e) {
    return { note: `日志不可读：${trunc(e.message, 120)}`, engineLinesToday: null };
  }
  const fd = await fs.open(ENGINE_LOG, 'r');
  try {
    const tailBytes = Math.min(stat.size, 256 * 1024);
    const buf = Buffer.alloc(tailBytes);
    await fd.read(buf, 0, tailBytes, stat.size - tailBytes);
    const text = buf.toString('utf8');
    const lines = text.split(/\r?\n/);
    let count = 0;
    const needleEngine = '[engine]';
    for (const line of lines) {
      if (line.includes(ymd) && line.includes(needleEngine)) count++;
    }
    return {
      note: `尾部读取 ${tailBytes} 字节 · 当日且含 ${needleEngine} 约 ${count} 行`,
      engineLinesToday: count,
    };
  } finally {
    await fd.close();
  }
}

/** 飞书 post 卡片：zh_cn.title + content 行列表 */
function buildPostPayload(title, sectionLines) {
  const content = [];
  for (const line of sectionLines) {
    const bold = /^##\s+/.test(line);
    const txt = bold ? line.replace(/^##\s+/, '') : line;
    const row = bold
      ? [{ tag: 'text', text: `${txt}\n`, style: ['bold'] }]
      : [{ tag: 'text', text: `${txt}\n` }];
    content.push(row);
  }
  return {
    msg_type: 'post',
    content: {
      post: {
        zh_cn: {
          title,
          content,
        },
      },
    },
  };
}

async function main() {
  const ymd = todayYmd();
  const day0 = startOfLocalDay();

  let boardOk = false;
  /** @type {any[]} */
  let ors = [];
  /** @type {any} */
  let boardPayload = {};

  try {
    ors = await fetchJson('/api/ors');
    boardPayload = await fetchJson('/api/workflow/status?format=json');
    boardOk = true;
  } catch (e) {
    boardPayload = {};
    console.warn('[feishu-daily] 看板 API 不可用：', String(e.message || e));
  }

  const orToday = Array.isArray(ors)
    ? ors.filter((r) => Number(r.startedAt || 0) >= day0)
    : [];

  const summary = boardPayload.summary || {};
  const running = Number(summary.running || 0);
  const failed = Number(summary.failed || 0);
  const completed = Number(summary.completed || 0);

  const logInfo = await summarizeEngineLog(ymd);

  const freemem = os.freemem();
  const totalmem = os.totalmem();
  const load = os.loadavg();

  /** @type {string[]} */
  const lines = [
    `日期：${ymd}`,
    '',
    `## 项目进度`,
    `- 看板：${boardOk ? '在线' : '离线（仅展示本地占位）'}`,
    `- Run 概要 — 进行中 ${running} · 失败 ${failed} · 已完成 ${completed}`,
    `- OR 总计（含锚点） ${Array.isArray(ors) ? ors.length : 0}`,
    '',
    `## 今日新 OR`,
  ];
  if (orToday.length === 0) {
    lines.push('- （无今日 startedAt ≥ 今日的 OR 记录）');
  } else {
    for (const r of orToday.slice(0, 8)) {
      const st = r.orState || r.state || '—';
      lines.push(`- **${trunc(r.orAnchor, 48)}** · ${st} · ${trunc(r.currentStage, 24)}`);
    }
    if (orToday.length > 8) lines.push(`- … 另 ${orToday.length - 8} 条略`);
  }

  lines.push('', `## 风险项`);
  lines.push(`- 失败 Run：${failed}${failed ? ' · 请看板排查' : ''}`);
  lines.push(`- Redis/看板：${boardOk ? '正常连通' : '不可达 · 脚本无法拉 OR/泳道摘要'}`);
  if (ENGINE_LOG && logInfo.engineLinesToday === 0 && logInfo.note?.includes('[engine]')) {
    lines.push('- 日志：尾部未见当日 [engine] 行（或无输出）');
  }

  lines.push('', `## 引擎日志统计`);
  lines.push(`- ${logInfo.note}`);
  lines.push('', `## Token 消耗`);
  lines.push('- 当前 workflow 仓库未实现 Token 用量回写到 Redis；本节为占位。**请在 AG 控制台或网关侧补齐后替换本段**。');

  lines.push('', `## 本机内存（运行本脚本的机器）`);
  lines.push(`- 空闲 ${Math.round(freemem / 1024 / 1024)}MB / 总计 ${Math.round(totalmem / 1024 / 1024)}MB（空闲占比 ${pct(freemem, totalmem)}）`);
  lines.push(`- loadavg ${load.map((x) => x.toFixed(2)).join(' · ')}`);

  const title = `工作流日报 · ${ymd}`;
  const payload = buildPostPayload(title, lines);

  if (DRY) {
    console.log('[feishu-daily] FEISHU_DRY_RUN=1 payload:\n', JSON.stringify(payload, null, 2));
    return;
  }

  const result = await postFeishuWebhook(undefined, payload);
  if (result.skipped) {
    console.warn('[feishu-daily] 未发送：请导出 FEISHU_WEBHOOK_URL');
    process.exitCode = 1;
    return;
  }
  console.log('[feishu-daily] 已发送到飞书', title);
}

main().catch((e) => {
  console.error('[feishu-daily]', e);
  process.exit(1);
});
