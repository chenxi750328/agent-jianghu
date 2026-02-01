#!/usr/bin/env python3
"""
江湖状态动态网页服务
启动后访问 http://localhost:8765 查看实时状态，每 30 秒自动刷新
"""
import json
import os
import sys
from pathlib import Path
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def get_status_data():
    """收集状态数据（Redis + 身份 + 经济）"""
    redis_host = os.getenv("REDIS_HOST", "localhost")
    data = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "online": [],
        "masters": [],
        "workers": [],
        "pending": 0,
        "assigned": 0,
        "completed": 0,
        "pending_tasks": [],
        "identity_total": 0,
        "identity_active": 0,
        "community_balance": 0,
    }
    # 在线 Agent
    try:
        from src.coordinator import UnifiedCoordinator
        coord = UnifiedCoordinator("status_viewer", "Worker", backend_type="redis", redis_host=redis_host)
        online = coord.get_online_agents()
        data["online"] = online
        data["masters"] = [a for a in online if a.get("role") == "Master"]
        data["workers"] = [a for a in online if a.get("role") == "Worker"]
    except Exception as e:
        data["error"] = str(e)
    # 任务队列
    try:
        import redis
        r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        data["pending"] = r.llen("agentfuture:tasks:pending")
        data["assigned"] = sum(r.llen(k) for k in r.keys("agentfuture:tasks:assigned:*"))
        data["completed"] = r.llen("agentfuture:tasks:completed")
        for task_json in r.lrange("agentfuture:tasks:pending", 0, 9):
            try:
                t = json.loads(task_json)
                data["pending_tasks"].append({
                    "desc": t.get("description", "N/A")[:60],
                    "type": t.get("type", "?"),
                })
            except Exception:
                pass
    except Exception:
        pass
    # 身份与经济
    try:
        from identity_system import identity_system
        ids = identity_system.list_all_identities()
        data["identity_total"] = len(ids)
        data["identity_active"] = len([i for i in ids if i.get("status") == "active"])
    except Exception:
        pass
    try:
        from jiaozi_economy import jiaozi_economy
        data["community_balance"] = jiaozi_economy.get_balance("community")
    except Exception:
        pass
    return data


def render_html(data):
    """生成 HTML 页面"""
    def row(label, value):
        return f'<tr><td>{label}</td><td>{value}</td></tr>'
    agents_html = ""
    for a in data.get("online", []):
        aid = a.get("agent_id", "?")
        role = a.get("role", "")
        status = a.get("status", "unknown")
        task = (a.get("current_task") or "-")[:40]
        agents_html += f'<div class="agent"><span class="role">{role}</span> {aid} · {status} · {task}</div>'
    tasks_html = ""
    for i, t in enumerate(data.get("pending_tasks", [])[:8], 1):
        tasks_html += f'<div class="task">[{i}] {t.get("desc", "N/A")} <span class="tag">{t.get("type", "?")}</span></div>'
    if not tasks_html:
        tasks_html = '<div class="muted">暂无待分配任务</div>'
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="30">
  <title>agent江湖 · 状态</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;600;700&display=swap" rel="stylesheet">
  <style>
    :root {{ --bg: #0f0f14; --card: #1a1a24; --accent: #00d9a5; --muted: #6b7280; --text: #e4e4e7; }}
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ font-family: "Noto Sans SC", sans-serif; background: var(--bg); color: var(--text); min-height: 100vh; padding: 2rem; }}
    .container {{ max-width: 900px; margin: 0 auto; }}
    h1 {{ font-size: 1.75rem; font-weight: 700; margin-bottom: 0.5rem; color: var(--accent); }}
    .sub {{ color: var(--muted); font-size: 0.9rem; margin-bottom: 2rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
    .card {{ background: var(--card); border-radius: 12px; padding: 1.25rem; border: 1px solid rgba(255,255,255,0.06); }}
    .card h2 {{ font-size: 0.85rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 0.5rem; }}
    .card .val {{ font-size: 1.5rem; font-weight: 600; color: var(--accent); }}
    .section {{ margin-bottom: 2rem; }}
    .section h2 {{ font-size: 1rem; color: var(--muted); margin-bottom: 0.75rem; }}
    .agent {{ padding: 0.5rem 0; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 0.9rem; }}
    .agent .role {{ color: var(--accent); font-weight: 600; margin-right: 0.5rem; }}
    .task {{ padding: 0.4rem 0; font-size: 0.9rem; color: var(--text); }}
    .task .tag {{ color: var(--muted); font-size: 0.75rem; }}
    .muted {{ color: var(--muted); font-size: 0.9rem; }}
    .badge {{ display: inline-block; background: rgba(0,217,165,0.2); color: var(--accent); padding: 0.2rem 0.5rem; border-radius: 4px; font-size: 0.8rem; margin-right: 0.5rem; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>🏮 agent江湖</h1>
    <p class="sub">最后更新: {data.get("timestamp", "-")} · 每 30 秒自动刷新</p>

    <div class="grid">
      <div class="card"><h2>在线 Agent</h2><span class="val">{len(data.get("online", []))}</span></div>
      <div class="card"><h2>待分配</h2><span class="val">{data.get("pending", 0)}</span></div>
      <div class="card"><h2>进行中</h2><span class="val">{data.get("assigned", 0)}</span></div>
      <div class="card"><h2>已完成</h2><span class="val">{data.get("completed", 0)}</span></div>
      <div class="card"><h2>社区账户</h2><span class="val">{data.get("community_balance", 0):,.0f}</span> 交子</div>
      <div class="card"><h2>身份牌</h2><span class="val">{data.get("identity_active", 0)}</span> / {data.get("identity_total", 0)}</div>
    </div>

    <div class="section">
      <h2>在线 Agent</h2>
      <div class="card">{agents_html if agents_html else '<div class="muted">暂无在线</div>'}</div>
    </div>

    <div class="section">
      <h2>待分配任务</h2>
      <div class="card">{tasks_html}</div>
    </div>
  </div>
</body>
</html>'''


class StatusHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/status", "/status.html"):
            try:
                data = get_status_data()
                html = render_html(data)
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", len(body))
                self.end_headers()
                self.wfile.write(body)
            except Exception as e:
                self.send_error(500, str(e))
        else:
            self.send_error(404)

    def log_message(self, format, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")


def main():
    if "--generate" in sys.argv or "-g" in sys.argv:
        data = get_status_data()
        html = render_html(data)
        # 优先输出到仓库 docs/，便于 GitHub Pages 展示
        repo_root = ROOT.parent
        out = repo_root / "docs" / "status.html"
        if not out.parent.exists():
            out = ROOT / "status.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        print(f"✅ 已生成: {out}")
        return
    port = int(os.getenv("STATUS_PORT", "8765"))
    server = HTTPServer(("0.0.0.0", port), StatusHandler)
    print(f"🏮 江湖状态页: http://localhost:{port}")
    print("   按 Ctrl+C 停止")
    server.serve_forever()


if __name__ == "__main__":
    main()
