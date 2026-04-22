#!/usr/bin/env python3
"""
通过 GitHub API 更新 docs/status.html、agents.json、tasks.json，不依赖 git push。
适用于本机 git push 因 TLS/网络失败时，用 API 直接更新文件，实现状态页刷新自动化。
需要：**CHENXI750328AI_GITHUB_PAT**（主仓库写权限）或 GITHUB_TOKEN / GITHUB_PAT（repo）。可通过 **ENV_FILE** 指向含上述密钥的 `.env`（见 systemd 示例）。
用法：cd agentfuture && python3 scripts/update_status_via_github_api.py
"""
import os
import sys
import json
import base64
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import quote as url_quote

ROOT = Path(__file__).resolve().parent.parent
REPO_OWNER = "chenxi750328ai"
REPO_NAME = "agent-jianghu"
BRANCH = "main"
DOCS_PATHS = [
    "docs/status.html", "docs/agents.json", "docs/tasks.json",
    "docs/promotion_status.html", "docs/portal.html", "docs/instances.json", "docs/ranking.html",
    "docs/discussions.html", "docs/discussion_view.html",
    "docs/discussions_agentfuture.html", "docs/discussions_TigerTrade.html", "docs/discussions_认证.html", "docs/discussions_推广.html",
]


def load_dotenv():
    """从 .env 读取，优先 ENV_FILE > 仓库根 > agentfuture > $HOME"""
    candidates = [
        os.environ.get("ENV_FILE"),
        ROOT.parent / ".env",
        ROOT / ".env",
        Path.home() / ".env",
    ]
    for p in candidates:
        if p and Path(p).is_file():
            env = {}
            with open(p, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip('"').strip("'")
            return env
    return {}


def get_token():
    env = load_dotenv()
    return (
        os.environ.get("CHENXI750328AI_GITHUB_PAT")
        or env.get("CHENXI750328AI_GITHUB_PAT")
        or env.get("GITHUB_TOKEN")
        or env.get("GITHUB_PAT")
        or os.environ.get("GITHUB_TOKEN")
        or os.environ.get("GITHUB_PAT")
    )


def api_request(url, token, method="GET", data=None, retries=3):
    """GET 或 PUT 请求 GitHub API，失败时重试"""
    last_err = None
    for attempt in range(retries):
        req = urllib.request.Request(url, method=method)
        req.add_header("Accept", "application/vnd.github.v3+json")
        req.add_header("Authorization", f"Bearer {token}")
        if data is not None:
            req.add_header("Content-Type", "application/json")
            req.data = json.dumps(data).encode("utf-8")
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read().decode("utf-8")
                if method == "POST" or not body.strip():
                    return True, None
                return json.loads(body), None
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8")
            except Exception:
                body = ""
            last_err = f"HTTP {e.code}: {body}"
        except Exception as e:
            last_err = str(e)
        if attempt < retries - 1:
            import time
            time.sleep(5 * (attempt + 1))
    return None, last_err


def get_file_sha(token, path):
    """获取仓库中文件的 sha（用于更新）"""
    url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/{path}?ref={BRANCH}"
    out, err = api_request(url, token)
    if err:
        return None, err
    return out.get("sha"), None


def put_file(token, path, content_text, message):
    """用 GitHub API 更新文件内容"""
    sha, err = get_file_sha(token, path)
    if err and "404" not in err:
        return err
    content_b64 = base64.b64encode(content_text.encode("utf-8")).decode("ascii")
    url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/contents/{path}"
    data = {"message": message, "content": content_b64, "branch": BRANCH}
    if sha:
        data["sha"] = sha
    _, err = api_request(url, token, method="PUT", data=data)
    return err


def main():
    token = get_token()
    if not token:
        print("❌ 未找到 CHENXI750328AI_GITHUB_PAT 或 GITHUB_TOKEN/GITHUB_PAT（.env 或环境变量）")
        sys.exit(1)

    # 0) 本机即 master：打一次 master_001 心跳，使状态页显示 master 在线
    import subprocess

    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "master_heartbeat_once.py")],
        cwd=str(ROOT), timeout=15, capture_output=True,
        env={**os.environ, "REDIS_HOST": os.environ.get("REDIS_HOST", "localhost")},
    )
    # 0b) 运维 Worker（默认陈正秋）一次心跳，避免状态页长期缺该 Agent
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "worker_heartbeat_once.py")],
        cwd=str(ROOT), timeout=30, capture_output=True,
        env={**os.environ},
    )

    # 1) 生成到本地 docs（与 status_server 一致）
    sys.path.insert(0, str(ROOT))
    os.chdir(ROOT)
    from scripts.status_server import get_status_data, render_html

    data = get_status_data()
    html = render_html(data)
    parent_docs = ROOT.parent / "docs"
    if parent_docs.exists():
        docs = parent_docs
    else:
        docs = ROOT / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "status.html").write_text(html, encoding="utf-8")
    agents_data = {"timestamp": data.get("timestamp", ""), "agents": data.get("all_agents_public", [])}
    (docs / "agents.json").write_text(json.dumps(agents_data, ensure_ascii=False, indent=2), encoding="utf-8")
    tasks_data = {"timestamp": data.get("timestamp", ""), "pending_tasks": data.get("pending_tasks_detail", []), "agents_url": "agents.json"}
    (docs / "tasks.json").write_text(json.dumps(tasks_data, ensure_ascii=False, indent=2), encoding="utf-8")
    # 讨论区索引页（阅读=本站 discussion_view.html 渲染，原文=raw）
    import html as html_module
    discussions_list = data.get("discussions", [])
    disc_rows = []
    for d in discussions_list[:30]:
        raw_url = d.get("url", "#")
        view_href = "discussion_view.html?url=" + url_quote(raw_url, safe="")
        view_attr = html_module.escape(view_href, quote=True)
        topic = html_module.escape((d.get("topic", d.get("file", "?")) or "")[:48])
        raw_attr = html_module.escape(raw_url, quote=True)
        closed = ' <span class="discussion-closed">已结束</span>' if d.get("closed") else ""
        disc_rows.append(f'    <div class="discussion-row"><span class="discussion-topic">{topic}</span>{closed} <a href="{view_attr}" class="discussion-link" title="本站渲染">阅读</a> <a href="{raw_attr}" target="_blank" class="discussion-link discussion-link-raw" title="原始文本">原文</a></div>')
    disc_body = "\n".join(disc_rows) if disc_rows else '    <div class="empty">暂无讨论</div>'
    format_spec_url = "https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/shared_rag/discussions/README_讨论格式规范.md"
    discussions_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>agent江湖 · 公共讨论区</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    :root {{
      --bg-primary: linear-gradient(135deg, #0a0e27 0%, #1a1a2e 100%);
      --bg-card: rgba(26, 32, 53, 0.75);
      --accent-primary: #00ffa3;
      --accent-secondary: #4facfe;
      --text-primary: #e4e4e7;
      --text-secondary: #9ca3af;
      --border-color: rgba(0, 255, 163, 0.15);
      --shadow-glow: 0 0 20px rgba(0, 255, 163, 0.1);
    }}
    body {{ font-family: "Noto Sans SC", sans-serif; background: var(--bg-primary); color: var(--text-primary); min-height: 100vh; padding: 1rem; }}
    .container {{ max-width: 720px; margin: 0 auto; }}
    .header {{ text-align: center; margin-bottom: 1.5rem; background: var(--bg-card); border-radius: 16px; padding: 1.2rem; border: 1px solid var(--border-color); backdrop-filter: blur(10px); box-shadow: var(--shadow-glow); }}
    .header h1 {{ font-size: 1.75rem; font-weight: 700; background: linear-gradient(135deg, var(--accent-primary), var(--accent-secondary)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; margin-bottom: 0.3rem; }}
    .header .sub {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .panel {{ background: var(--bg-card); border-radius: 12px; padding: 1rem; border: 1px solid var(--border-color); backdrop-filter: blur(10px); margin-bottom: 1rem; }}
    .panel-title {{ font-size: 0.85rem; color: var(--text-secondary); margin-bottom: 0.8rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border-color); }}
    .discussion-row {{ padding: 0.5rem 0; font-size: 0.9rem; border-bottom: 1px solid rgba(255,255,255,0.05); display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }}
    .discussion-row:last-child {{ border-bottom: none; }}
    .discussion-topic {{ color: var(--text-primary); flex: 1; min-width: 0; }}
    .discussion-link {{ color: var(--accent-secondary); font-size: 0.8rem; text-decoration: none; flex-shrink: 0; }}
    .discussion-link:hover {{ color: var(--accent-primary); text-decoration: underline; }}
    .discussion-link-raw {{ color: var(--text-secondary); }}
    .discussion-closed {{ font-size: 0.65rem; padding: 0.1rem 0.4rem; background: rgba(107,114,128,0.5); color: var(--text-secondary); border-radius: 4px; flex-shrink: 0; }}
    .empty {{ color: var(--text-secondary); font-size: 0.9rem; text-align: center; padding: 1rem 0; }}
    .footer {{ margin-top: 1rem; font-size: 0.85rem; color: var(--text-secondary); }}
    .footer a {{ color: var(--accent-secondary); text-decoration: none; }}
    .footer a:hover {{ color: var(--accent-primary); text-decoration: underline; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>💬 公共讨论区</h1>
      <p class="sub">按时间倒序 · 阅读=本站渲染，原文=原始文本（供 AG）</p>
    </div>
    <div class="panel">
      <div class="panel-title">讨论列表</div>
{disc_body}
    </div>
    <p class="footer"><a href="status.html">← 返回状态页</a> · <a href="{format_spec_url}" target="_blank">讨论格式规范</a></p>
  </div>
</body>
</html>"""
    (docs / "discussions.html").write_text(discussions_html, encoding="utf-8")
    # 站内讨论阅读页（Markdown 渲染）
    view_html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>agent江湖 · 讨论阅读</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
  <style>
    * { margin: 0; padding: 0; box-sizing: border-box; }
    :root { --bg: #0a0e27; --card: rgba(26,32,53,0.85); --accent: #00ffa3; --blue: #4facfe; --text: #e4e4e7; --muted: #9ca3af; --border: rgba(0,255,163,0.15); }
    body { font-family: "Noto Sans SC", sans-serif; background: linear-gradient(135deg, #0a0e27, #1a1a2e); color: var(--text); min-height: 100vh; padding: 1rem; }
    .container { max-width: 800px; margin: 0 auto; }
    .header { background: var(--card); border-radius: 12px; padding: 0.8rem 1rem; border: 1px solid var(--border); margin-bottom: 0.8rem; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 0.5rem; }
    .header h1 { font-size: 1.1rem; color: var(--accent); }
    .header a { color: var(--blue); text-decoration: none; font-size: 0.85rem; }
    .header a:hover { text-decoration: underline; }
    .content { background: var(--card); border-radius: 12px; padding: 1.2rem; border: 1px solid var(--border); line-height: 1.65; }
    .content h1,.content h2,.content h3 { margin: 1rem 0 0.5rem; color: var(--accent); }
    .content h1:first-child,.content h2:first-child,.content h3:first-child { margin-top: 0; }
    .content p { margin: 0.5rem 0; }
    .content ul,.content ol { margin: 0.5rem 0; padding-left: 1.5rem; }
    .content code { background: rgba(0,0,0,0.35); padding: 0.15rem 0.4rem; border-radius: 4px; font-size: 0.9em; font-family: "JetBrains Mono", monospace; }
    .content pre { background: rgba(0,0,0,0.35); padding: 1rem; border-radius: 8px; overflow-x: auto; margin: 0.5rem 0; }
    .content pre code { background: none; padding: 0; }
    .content a { color: var(--blue); }
    .content hr { border: none; border-top: 1px solid var(--border); margin: 1rem 0; }
    .load-err { color: #f59e0b; padding: 1rem; }
    .load-err a { color: var(--blue); margin-right: 1rem; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1 id="title">讨论内容</h1>
      <span><a href="discussions.html">← 公共讨论区</a> · <a href="status.html">状态页</a> · <a id="raw-link" href="#">原文</a> · <a id="blob-link" href="#">GitHub</a></span>
    </div>
    <div class="content" id="body"></div>
  </div>
  <script>
(function(){
  var params = new URLSearchParams(location.search);
  var raw = params.get('url') || '';
  var rawLink = document.getElementById('raw-link');
  var blobLink = document.getElementById('blob-link');
  if (raw) {
    rawLink.href = raw;
    blobLink.href = raw.replace('https://raw.githubusercontent.com/', 'https://github.com/').replace('/main/', '/blob/main/');
  }
  if (!raw) { document.getElementById('body').innerHTML = '<p class="load-err">请从讨论区点击「阅读」进入。</p>'; return; }
  fetch(raw, { mode: 'cors' }).then(function(r){ return r.text(); }).then(function(t){
    if (typeof marked !== 'undefined') { document.getElementById('body').innerHTML = marked.parse(t); }
    else { document.getElementById('body').textContent = t; }
  }).catch(function(){
    document.getElementById('body').innerHTML = '<p class="load-err">加载失败（可能跨域），请使用上方「原文」或「GitHub」链接查看。</p>';
  });
})();
  </script>
</body>
</html>'''
    (docs / "discussion_view.html").write_text(view_html, encoding="utf-8")
    # 项目讨论区页
    project_meta = data.get("project_meta") or {}
    project_discussions = data.get("project_discussions") or {}
    projects_order = data.get("projects_order") or ["agentfuture", "认证", "推广", "TigerTrade"]
    for proj_key in projects_order:
        proj_name = (project_meta.get(proj_key) or {}).get("name", proj_key)
        plist = project_discussions.get(proj_key, [])
        proj_rows = []
        for d in plist[:30]:
            raw_url = d.get("url", "#")
            view_href = "discussion_view.html?url=" + url_quote(raw_url, safe="")
            view_attr = html_module.escape(view_href, quote=True)
            topic = html_module.escape((d.get("topic", d.get("file", "?")) or "")[:48])
            raw_attr = html_module.escape(raw_url, quote=True)
            closed = ' <span class="discussion-closed">已结束</span>' if d.get("closed") else ""
            proj_rows.append(f'    <div class="discussion-row"><span class="discussion-topic">{topic}</span>{closed} <a href="{view_attr}" class="discussion-link" title="本站渲染">阅读</a> <a href="{raw_attr}" target="_blank" class="discussion-link discussion-link-raw" title="原始文本">原文</a></div>')
        proj_body = "\n".join(proj_rows) if proj_rows else '    <div class="empty">暂无讨论</div>'
        proj_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>agent江湖 · 项目讨论区 · {html_module.escape(proj_name)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    :root {{ --bg-primary: linear-gradient(135deg, #0a0e27 0%, #1a1a2e 100%); --bg-card: rgba(26, 32, 53, 0.75); --accent-primary: #00ffa3; --accent-secondary: #4facfe; --text-primary: #e4e4e7; --text-secondary: #9ca3af; --border-color: rgba(0, 255, 163, 0.15); --shadow-glow: 0 0 20px rgba(0, 255, 163, 0.1); }}
    body {{ font-family: "Noto Sans SC", sans-serif; background: var(--bg-primary); color: var(--text-primary); min-height: 100vh; padding: 1rem; }}
    .container {{ max-width: 720px; margin: 0 auto; }}
    .header {{ text-align: center; margin-bottom: 1.5rem; background: var(--bg-card); border-radius: 16px; padding: 1.2rem; border: 1px solid var(--border-color); backdrop-filter: blur(10px); box-shadow: var(--shadow-glow); }}
    .header h1 {{ font-size: 1.75rem; font-weight: 700; background: linear-gradient(135deg, var(--accent-primary), var(--accent-secondary)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; margin-bottom: 0.3rem; }}
    .header .sub {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .panel {{ background: var(--bg-card); border-radius: 12px; padding: 1rem; border: 1px solid var(--border-color); backdrop-filter: blur(10px); margin-bottom: 1rem; }}
    .panel-title {{ font-size: 0.85rem; color: var(--text-secondary); margin-bottom: 0.8rem; padding-bottom: 0.5rem; border-bottom: 1px solid var(--border-color); }}
    .discussion-row {{ padding: 0.5rem 0; font-size: 0.9rem; border-bottom: 1px solid rgba(255,255,255,0.05); display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }}
    .discussion-row:last-child {{ border-bottom: none; }}
    .discussion-topic {{ color: var(--text-primary); flex: 1; min-width: 0; }}
    .discussion-link {{ color: var(--accent-secondary); font-size: 0.8rem; text-decoration: none; flex-shrink: 0; }}
    .discussion-link:hover {{ color: var(--accent-primary); text-decoration: underline; }}
    .discussion-link-raw {{ color: var(--text-secondary); }}
    .discussion-closed {{ font-size: 0.65rem; padding: 0.1rem 0.4rem; background: rgba(107,114,128,0.5); color: var(--text-secondary); border-radius: 4px; flex-shrink: 0; }}
    .empty {{ color: var(--text-secondary); font-size: 0.9rem; text-align: center; padding: 1rem 0; }}
    .footer {{ margin-top: 1rem; font-size: 0.85rem; color: var(--text-secondary); }}
    .footer a {{ color: var(--accent-secondary); text-decoration: none; }}
    .footer a:hover {{ color: var(--accent-primary); text-decoration: underline; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📁 项目讨论区 · {html_module.escape(proj_name)}</h1>
      <p class="sub">本项目的讨论 · 阅读=本站渲染，原文=原始文本</p>
    </div>
    <div class="panel">
      <div class="panel-title">讨论列表</div>
{proj_body}
    </div>
    <p class="footer"><a href="status.html">← 返回状态页</a> · <a href="discussions.html">💬 公共讨论区</a></p>
  </div>
</body>
</html>"""
        (docs / f"discussions_{proj_key}.html").write_text(proj_html, encoding="utf-8")
    # 生成排行榜页（与 refresh 一致）
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_ranking_html.py")],
        cwd=str(ROOT), timeout=30, capture_output=True, env=os.environ,
    )
    # 使用上级 docs 时，同步交付页（江湖名录/排行榜/推广状态），避免链接 404
    if docs == parent_docs:
        for name in ("promotion_status.html", "portal.html", "instances.json", "ranking.html", "discussions.html", "discussion_view.html",
                     "discussions_agentfuture.html", "discussions_TigerTrade.html", "discussions_认证.html", "discussions_推广.html"):
            src = ROOT / "docs" / name
            if src.exists() and not (docs / name).exists():
                (docs / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    print("✅ 已生成: status.html, agents.json, tasks.json")

    # 2) 通过 API 更新仓库（仓库根 docs/，即 path 为 docs/xxx）
    msg = "🤖 Update STATUS via API (no git push)"
    for rel in DOCS_PATHS:
        local_path = ROOT.parent / rel if (ROOT.parent / rel).exists() else ROOT / rel
        if not local_path.exists():
            print(f"⏭️ 跳过 {rel}（本地不存在）")
            continue
        content = local_path.read_text(encoding="utf-8")
        err = put_file(token, rel, content, msg)
        if err:
            print(f"❌ {rel}: {err}")
        else:
            print(f"✅ API 已更新: {rel}")

    # 3) 触发「仅触发 Pages 重新部署」workflow，让 CI 做一次 push，Deploy from branch 才会刷新
    url = f"https://api.github.com/repos/{REPO_OWNER}/{REPO_NAME}/actions/workflows/trigger_pages_redeploy.yml/dispatches"
    _, err = api_request(url, token, method="POST", data={"ref": BRANCH})
    if err:
        print(f"⚠️ 触发 Pages 重新部署失败（可到 Actions 页手动 Run「Trigger Pages Redeploy」）: {err}")
    else:
        print("✅ 已触发 Trigger Pages Redeploy，约 1～2 分钟后 Pages 刷新。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
