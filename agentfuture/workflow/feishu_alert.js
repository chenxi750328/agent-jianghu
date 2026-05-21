/**
 * Feishu webhook alerts for workflow escalation (optional FEISHU_WEBHOOK_URL).
 */
import fetch from 'node-fetch';

export async function sendEscalationAlert({
  webhookUrl = process.env.FEISHU_WEBHOOK_URL,
  workflowName,
  workflowId,
  stageName,
  error,
}) {
  if (!webhookUrl) {
    console.warn('[feishu_alert] FEISHU_WEBHOOK_URL unset; skipping alert');
    return { skipped: true };
  }

  const title = `[Workflow Escalation] ${workflowName || workflowId}`;
  const body = [
    `workflowId: ${workflowId}`,
    `stage: ${stageName}`,
    `error: ${String(error?.message || error)}`,
  ].join('\n');

  const payload = {
    msg_type: 'text',
    content: { text: `${title}\n${body}` },
  };

  const res = await fetch(webhookUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });

  if (!res.ok) {
    const t = await res.text().catch(() => '');
    throw new Error(`Feishu webhook HTTP ${res.status}: ${t.slice(0, 500)}`);
  }

  console.log('[feishu_alert] sent escalation for', workflowId, stageName);
  return { ok: true };
}
