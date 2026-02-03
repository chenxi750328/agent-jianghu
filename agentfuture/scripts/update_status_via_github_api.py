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
DOCS_PATHS = ["docs/status.html", "docs/agents.json", "docs/tasks.json"]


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
                return json.loads(r.read().decode("utf-8")), None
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

    print("✅ 状态页已通过 GitHub API 更新，约 1～2 分钟后 Pages 生效。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
