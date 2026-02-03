#!/usr/bin/env python3
"""
通过 GitHub API 更新 docs/status.html、agents.json、tasks.json，不依赖 git push。
适用于本机 git push 因 TLS/网络失败时，用 API 直接更新文件，实现状态页刷新自动化。
需要：GITHUB_TOKEN 或 GITHUB_PAT（repo 权限），可从仓库根或 $HOME 的 .env 读取。
用法：cd agentfuture && python3 scripts/update_status_via_github_api.py
"""
import os
import sys
import json
import base64
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO_OWNER = "chenxi750328ai"
REPO_NAME = "agent-jianghu"
BRANCH = "main"
DOCS_PATHS = ["docs/status.html", "docs/agents.json", "docs/tasks.json", "docs/promotion_status.html", "docs/portal.html", "docs/instances.json", "docs/ranking.html", "docs/discussions.html"]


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
    return env.get("GITHUB_TOKEN") or env.get("GITHUB_PAT") or os.environ.get("GITHUB_TOKEN") or os.environ.get("GITHUB_PAT")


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
        print("❌ 未找到 GITHUB_TOKEN/GITHUB_PAT（.env 或环境变量）")
        sys.exit(1)

    # 0) 本机即 master：打一次 master_001 心跳，使状态页显示 master 在线
    import subprocess
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "master_heartbeat_once.py")],
        cwd=str(ROOT), timeout=15, capture_output=True,
        env={**os.environ, "REDIS_HOST": os.environ.get("REDIS_HOST", "localhost")},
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
    # 讨论区索引页（与 status_server --generate 一致，链接用 raw 避免 404）
    import html as html_module
    discussions_list = data.get("discussions", [])
    disc_lines = []
    for d in discussions_list[:30]:
        topic = html_module.escape(d.get("topic", d.get("file", "?"))[:48], quote=True)
        url = html_module.escape(d.get("url", "#"), quote=True)
        closed = " <span style='color:#6b7280;font-size:0.8rem'>已结束</span>" if d.get("closed") else ""
        disc_lines.append(f"    <li><a href=\"{url}\" target=\"_blank\">{topic}</a>{closed}</li>")
    disc_body = "\n".join(disc_lines) if disc_lines else "    <li>暂无讨论</li>"
    discussions_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent江湖 · 讨论区</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&display=swap" rel="stylesheet">
<style>*{{margin:0;padding:0}}body{{font-family:"Noto Sans SC",sans-serif;background:linear-gradient(135deg,#0a0e27,#1a1a2e);color:#e4e4e7;min-height:100vh;padding:1.5rem}}.container{{max-width:720px;margin:0 auto}}h1{{font-size:1.5rem;margin-bottom:0.5rem;color:#00ffa3}}.sub{{color:#9ca3af;font-size:0.9rem;margin-bottom:1rem}}ul{{list-style:none}}ul li{{padding:0.4rem 0;border-bottom:1px solid rgba(255,255,255,0.06)}}a{{color:#4facfe;text-decoration:none}}a:hover{{text-decoration:underline}}.footer{{margin-top:1.5rem;font-size:0.85rem;color:#9ca3af}}.footer a{{color:#4facfe}}</style>
</head>
<body><div class="container"><h1>💬 讨论区</h1><p class="sub">按时间倒序，点击查看讨论内容（raw 链接，稳定可访问）</p><ul>
{disc_body}
</ul><p class="footer"><a href="status.html">← 返回状态页</a> · <a href="https://raw.githubusercontent.com/chenxi750328ai/agent-jianghu/main/agentfuture/shared_rag/discussions/README_讨论格式规范.md" target="_blank">讨论格式规范</a></p></div></body></html>"""
    (docs / "discussions.html").write_text(discussions_html, encoding="utf-8")
    # 生成排行榜页（与 refresh 一致）
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_ranking_html.py")],
        cwd=str(ROOT), timeout=30, capture_output=True, env=os.environ,
    )
    # 使用上级 docs 时，同步交付页（江湖名录/排行榜/推广状态），避免链接 404
    if docs == parent_docs:
        for name in ("promotion_status.html", "portal.html", "instances.json", "ranking.html", "discussions.html"):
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
