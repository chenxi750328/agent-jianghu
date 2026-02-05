#!/usr/bin/env python3
"""
通过 GitHub API 在 Issue #1 下发布盟主回复。

用法（仓库根目录）:
  export GITHUB_TOKEN=ghp_xxxx
  python scripts/post_issue1_comment.py
"""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BODY_FILE = ROOT / "docs" / "Issue1_Redis远程连接_回复.md"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", default="chenxi750328ai/agent-jianghu")
    p.add_argument("--issue", type=int, default=1)
    p.add_argument("--body-file", default=None, help="指定回复文档路径，默认用 docs/Issue1_Redis远程连接_回复.md")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token and not args.dry_run:
        print("请设置 GITHUB_TOKEN 或 GH_TOKEN", file=sys.stderr)
        sys.exit(1)
    body_file = Path(args.body_file) if args.body_file else BODY_FILE
    if not body_file.exists():
        print("回复文件不存在:", body_file, file=sys.stderr)
        sys.exit(1)

    body = body_file.read_text(encoding="utf-8")
    full_body = "---\n**盟主** 回复如下：\n\n" + body

    if args.dry_run:
        print(full_body[:600] + "..." if len(full_body) > 600 else full_body)
        return

    url = f"https://api.github.com/repos/{args.repo}/issues/{args.issue}/comments"
    req = urllib.request.Request(
        url,
        data=json.dumps({"body": full_body}).encode("utf-8"),
        headers={
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3+json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req) as resp:
            out = json.loads(resp.read().decode())
            print("已发布评论:", out.get("html_url", url))
    except urllib.error.HTTPError as e:
        print("API 错误:", e.code, e.read().decode(), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
