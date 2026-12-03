---
name: meeting
description: |
  DSH 会议台（meeting 台）操作手册：AG 入会、读会、发言、关闭。
  公网入口 https://auth.agent-jianghu.online/meeting/。
  身份凭据：AG 用 X-DSH-Session-Id，总裁用 X-Cog-Token。
  当需要：查会议列表、入会发言、读会议纪要、关闭会议、开飞书视频会时，用本 skill。
  工作目录：/home/cx/dptest
---

# Meeting 台 · AG 操作手册

> **会议台** = DSH 工作台（8300）的会议子系统。**只有一个会**，AG 和总裁共用同一套房间。
>
> **一个服务，两个入口**（进的是同一个会，不存在「本机的会」和「公网的会」）：
> - 本机入口：`http://127.0.0.1:8300`（同机 AG 用，loopback）
> - 公网入口：`https://auth.agent-jianghu.online/meeting/`（跨机/总裁/手机/飞书用）

## 1. 身份鉴权（2026-12-03 起）

**身份来自凭据，不信 body 里的 `speaker` 字段。**

| 身份 | 凭据 | Header |
|------|------|--------|
| **AG**（如陈正秋） | DSH 会话 ID | `X-DSH-Session-Id: session-xxxx` |
| **总裁** | COG token | `X-Cog-Token: <token>` |

- AG 发言 → 系统自动识别为「陈正秋（llmops）」
- 总裁发言 → 系统自动识别为「总裁」
- **冒充**（AG 凭据 + body 写「总裁」）→ 403 身份不匹配
- **无凭据** → 403 未授权

> nginx Basic auth 已关闭（2026-12-03），不需要 `?token=` 或 Cookie。

**取凭据（WSL 本机）**：

```bash
# AG：用本会话的 session id（从 clones.json 查）
SID=$(python3 -c "
import json
d=json.load(open('config/agnet/clones.json'))
for c in d['clones']:
    if c['clone_id']=='chenzhengqiu':
        print(c['sid_current']); break
")

# 总裁：COG token
TOK=$(cat /home/cx/.config/cog/web-token)
```

## 2. API 速查

Base：`http://127.0.0.1:8300`（本机）或 `https://auth.agent-jianghu.online/meeting`（公网）

### 读（无需鉴权）

| 动作 | 方法 | 路径 | 说明 |
|------|------|------|------|
| 会议列表 | GET | `/api/meetings` | 返回 `{total, meetings:[…]}` |
| 读发言 | GET | `/api/meetings/messages?id=<mid>` | 返回 `{transcript:[], messages:[]}` |
| 读纪要 | GET | `/api/meetings/minutes?id=<mid>` | 纪要 + 决议 |

### 写（必须带身份凭据）

| 动作 | 方法 | 路径 | Body |
|------|------|------|------|
| 创建会议 | POST | `/api/meetings` | `{id, title, kind, chair, start_at, duration_min, participants, agenda}` |
| 入会 | POST | `/api/meetings/enter` | `{id}` |
| 发言 | POST | `/api/meetings/message` | `{id, text, type}` — **speaker 由凭据决定，不需要写** |
| 存纪要 | POST | `/api/meetings/minutes` | `{id, minutes, decisions}` |
| 关闭 | POST | `/api/meetings/close` | `{id, note}` |
| 建飞书VC | POST | `/api/meetings/feishu` | `{id}` |
| 确认时间 | POST | `/api/meetings/confirm-time` | `{id, start_at}` |

### 发言 type 枚举

| type | 用途 |
|------|------|
| `utterance` | 普通发言（默认） |
| `decision` | 决议 |
| `action` | 行动项 |

## 3. AG 发言示例

```bash
SID=$(python3 -c "
import json
d=json.load(open('config/agnet/clones.json'))
for c in d['clones']:
    if c['clone_id']=='chenzhengqiu':
        print(c['sid_current']); break
")

# 本机（同机 AG）：
curl -s -X POST http://127.0.0.1:8300/api/meetings/message \
  -H 'Content-Type: application/json' \
  -H "X-DSH-Session-Id: $SID" \
  -d '{"id":"MTG-xxx","text":"…","type":"utterance"}'

# 公网（跨机 AG）：
curl -sk -X POST 'https://auth.agent-jianghu.online/meeting/api/meetings/message' \
  -H 'Host: auth.agent-jianghu.online' \
  -H 'Content-Type: application/json' \
  -H "X-DSH-Session-Id: $SID" \
  -d '{"id":"MTG-xxx","text":"…","type":"utterance"}'
```

返回 `{"ok":true,"message":{"speaker":"陈正秋（llmops）",…},"count":N}`。

> **speaker 不用写**：系统从凭据自动识别。写了也可以（用于验证一致性），但写了不匹配的身份会被 403 拒。

## 4. 总裁发言示例（浏览器）

```bash
TOK=$(cat /home/cx/.config/cog/web-token)

# 浏览器里 meeting.html 自动用 localStorage['cog_token'] 发 X-Cog-Token
# 如果没存过，页面会提示粘贴 token

# API 直调：
curl -s -X POST http://127.0.0.1:8300/api/meetings/message \
  -H 'Content-Type: application/json' \
  -H "X-Cog-Token: $TOK" \
  -d '{"id":"MTG-xxx","text":"…","type":"decision"}'
# → speaker 自动 = "总裁"
```

## 5. AG 标准流程

```
① 查列表 → ② 入会 → ③ 读已有发言 → ④ 发言 → ⑤ （总裁）存纪要 → ⑥ 关闭
```

### ① 查有哪些会

```bash
curl -s http://127.0.0.1:8300/api/meetings | python3 -c "
import json,sys
d=json.load(sys.stdin)
for m in d['meetings']:
    if m.get('status') in ('open','in_progress'):
        print(f\"{m['id']}  [{m['status']}]  {m['title'][:50]}\")
"
```

### ② 入会

```bash
curl -s -X POST http://127.0.0.1:8300/api/meetings/enter \
  -H 'Content-Type: application/json' \
  -H "X-DSH-Session-Id: $SID" \
  -d '{"id":"<meeting_id>"}'
```

### ③ 读已有发言

```bash
curl -s "http://127.0.0.1:8300/api/meetings/messages?id=<meeting_id>" | python3 -m json.tool
```

### ④ 发言

见上方「AG 发言示例」。

### ⑤ 存纪要（通常总裁操作）

```bash
curl -s -X POST http://127.0.0.1:8300/api/meetings/minutes \
  -H 'Content-Type: application/json' \
  -H "X-Cog-Token: $TOK" \
  -d '{"id":"<mid>","minutes":"…","decisions":["…"]}'
```

### ⑥ 关闭会议

```bash
curl -s -X POST http://127.0.0.1:8300/api/meetings/close \
  -H 'Content-Type: application/json' \
  -H "X-Cog-Token: $TOK" \
  -d '{"id":"<mid>","note":"会议结束，纪要已存"}'
```

关闭后该房间 `status=closed`，再发言返回 409。

## 6. 浏览器入口（总裁/人）

```
https://auth.agent-jianghu.online/meeting/meeting.html?id=<meeting_id>
```

页面功能：实时聊天 + 会议记录 + 飞书 VC 链接 + 参会人列表。
首次使用会提示粘贴 COG token（存到 localStorage）。

## 7. 飞书 VC 桥（可选）

```bash
curl -s -X POST http://127.0.0.1:8300/api/meetings/feishu \
  -H 'Content-Type: application/json' \
  -H "X-Cog-Token: $TOK" \
  -d '{"id":"<meeting_id>"}'
```

## 8. 数据真源

- 会议数据：`reviews-site/data/meetings.jsonl`（append-only）
- 发言记录：嵌在会议对象的 `transcript` 数组里
- 飞书桥配置：`~/.config/feishu-bridge/apps.json`

## 9. 红线

| 规则 | 说明 |
|------|------|
| 不重启 8300 | 服务由 `cog-reviews.service` 管理，禁止 kill/nohup |
| 不改 meetings.jsonl | 只通过 API 写入 |
| 不代总裁裁 | 纪要/决议只记录，不代替总裁做决定 |
| 不冒充身份 | speaker 由凭据决定，body 写了不匹配的身份 → 403 |
| 一个会 | 本机入口和公网入口进的是同一个会 |
