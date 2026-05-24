/**
 * Feishu webhook alerts for workflow escalation (optional FEISHU_WEBHOOK_URL).
 */
import fetch from 'node-fetch';

/**
 * 通用飞书自定义机器人 Webhook POST（与 escalation 共用同一套 URL / fetch / 错误处理）。
 * @param {string} [webhookUrl]
 * @param {Record<string, unknown>} payload 飞书要求的 JSON 体，如 `msg_type: text` / `post` 等
 * @returns {Promise<{ ok: true } | { skipped: true }>}
 */
export async function postFeishuWebhook(webhookUrl = process.env.FEISHU_WEBHOOK_URL, payload) {
  if (!webhookUrl) {
    console.warn('[feishu_alert] FEISHU_WEBHOOK_URL unset; skipping webhook');
    return { skipped: true };
  }

  const res = await fetch(webhookUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const t = await res.text().catch(() => '');
    throw new Error(`Feishu webhook HTTP ${res.status}: ${t.slice(0, 500)}`);
  }

  return { ok: true };
}

export async function sendEscalationAlert({
  webhookUrl = process.env.FEISHU_WEBHOOK_URL,
  workflowName,
  workflowId,
  stageName,
  error,
}) {
  const title = `[Workflow Escalation] ${workflowName || workflowId}`;
  const body = [
    `workflowId: ${workflowId}`,
    `stage: ${stageName}`,
    `error: ${String(error?.message || error)}`,
  ].join('\n');

  const out = await postFeishuWebhook(webhookUrl, {
    msg_type: 'text',
    content: { text: `${title}\n${body}` },
  });
  if (out.skipped) return out;

  console.log('[feishu_alert] sent escalation for', workflowId, stageName);
  return { ok: true };
}
