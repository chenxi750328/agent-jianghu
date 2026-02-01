#!/usr/bin/env python3
"""通过 GitHub API 创建仓库（若不存在）"""
import os
import sys
import urllib.request
import json

def load_env():
    env = {}
    for path in ["/home/cx/.env", "/home/cx/agentfuture/.env", os.path.expanduser("~/.env")]:
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line and "=" in line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        env[k.strip()] = v.strip().strip('"').strip("'")
            break
    return env

def main():
    env = load_env()
    user = env.get("GITHUB_USER") or env.get("GITHUB_USERNAME")
    pat = env.get("GITHUB_PAT") or env.get("GITHUB_TOKEN")
    repo_name = sys.argv[1] if len(sys.argv) > 1 else "agent-jianghu"
    if not user or not pat:
        print("❌ 需在 .env 配置 GITHUB_USER/GITHUB_PAT")
        return 1
    url = "https://api.github.com/user/repos"
    data = json.dumps({
        "name": repo_name,
        "description": "agent江湖 - 多Agent协作平台",
        "private": False,
    }).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Authorization", f"token {pat}")
    req.add_header("Accept", "application/vnd.github.v3+json")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            print(f"✅ 仓库 https://github.com/{user}/{repo_name} 已创建")
            return 0
    except urllib.error.HTTPError as e:
        body = e.read().decode() if e.fp else ""
        if "name already exists" in body.lower() or "Repository creation failed" in body:
            print(f"⚠️ 仓库 {repo_name} 可能已存在，继续推送...")
            return 0
        print(f"❌ 创建失败: {e.code} {body[:200]}")
        return 1

if __name__ == "__main__":
    sys.exit(main())
