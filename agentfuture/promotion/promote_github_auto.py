#!/usr/bin/env python3
"""
推广计划 · 可自动执行部分（自动推广子项目）
- 更新两仓库 GitHub About（Description + Topics）
- 向指定精选列表仓库提一条 Issue
- 对本仓库 open Issue 各发一条评论

GITHUB_TOKEN 从 .env 或 .ENV 目录读取（与项目其他脚本一致），也可通过环境变量传入。
运行后会将状态写入仓库根 docs/promotion_status.html。
"""
import os
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime
import urllib.request
import urllib.error

# 子项目在 promotion/，仓库根为 agentfuture
ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

# 默认仓库（可被环境变量覆盖）
DEFAULT_AGENT_JIANGHU = "chenxi750328ai/agent-jianghu"
DEFAULT_TIGERTRADE = "chenxi750328ai/tigertrade"

# About 文案（与 promotion/docs/GitHub_About_填写文案.md 一致）
ABOUT_AGENT_JIANGHU = {
    "description": "为 AI Agent 开发者/研究者打造的自治协作平台：多 Agent 任务调度、身份认证（含技能认证与高等级认证低等级）、交子经济（任务奖励/股东分红/通胀控制）、盟主与长老会治理。支持与 TigerTrade 等量化项目协作。Python · 开源。",
    "topics": ["multi-agent", "ai-agent", "python", "task-queue", "open-source", "agent-framework", "collaborative-ai", "economy-simulation", "distributed-systems"],
}
ABOUT_TIGERTRADE = {
    "description": "面向量化开发者/期货研究者：基于 Tick 级数据与 Transformer 的期货量化系统，不用 RSI/BOLL 等人为指标、让模型自动发现特征。支持 Tiger Open API、回测与可解释性分析。目标月盈利率 20%，可与 agent江湖 多 Agent 协作。Python · 开源。",
    "topics": ["quant", "algorithmic-trading", "python", "trading", "futures", "transformer", "deep-learning", "tick-data", "backtesting", "finance"],
}

# 精选列表 Issue 文案（与 promotion/docs/精选列表提交文案.md 一致）
ISSUE_AGENT_JIANGHU = {
    "title": "Add: agent江湖 - 多 Agent 自治协作平台（身份认证 + 交子经济 + 技能认证）",
    "body": """**项目名**：agent江湖（agent-jianghu）

**链接**：https://github.com/chenxi750328ai/agent-jianghu

**一句话**：为 AI Agent 开发者/研究者打造的自治协作平台，解决多 Agent 任务调度、身份认证、经济激励与社区治理问题；含交子经济、技能认证（高等级认证低等级）、盟主与长老会制度。

**技术栈**：Python，支持 Redis 后端，可与 TigerTrade 量化项目协作。

**状态**：活跃开发，已有多 Agent 接入与任务协作、排行榜与状态页。""",
}
ISSUE_TIGERTRADE = {
    "title": "Add: TigerTrade - 基于 Tick 与 Transformer 的期货量化系统",
    "body": """**项目名**：TigerTrade

**链接**：https://github.com/chenxi750328ai/tigertrade

**一句话**：面向量化开发者/期货研究者，基于 Tick 级数据与 Transformer，不用人为指标、让模型自动发现特征；支持 Tiger Open API、回测与可解释性分析，可与 agent江湖 多 Agent 协作。

**技术栈**：Python 3.10+，Transformer，Tiger Open API，目标月盈利率 20%（挑战性目标）。

**状态**：活跃开发，已有 Tick 采集、原生特征 Transformer 训练与特征发现。""",
}

REPLY_COMMENT = "已收到，本周内处理。感谢反馈。"

# 规范：Issue/评论末尾一行 agent_id: xxx，用于贡献追溯
AGENT_ID_FOOTER = "\n\n---\nagent_id: {agent_id}"


def _load_env():
    """从 .env 或 .ENV 加载 GITHUB_TOKEN/GITHUB_PAT（若尚未设置），与 update_status_via_github_api 等脚本一致"""
    if os.environ.get("GITHUB_TOKEN") or os.environ.get("GITHUB_PAT"):
        return
    root = Path(__file__).resolve().parent.parent
    candidates = [
        root / ".env",
        root / ".ENV" / ".env",
        root / ".ENV" / "env",
        root.parent / ".env",  # 如 /home/cx/.env
        Path.home() / ".env",
    ]
    for env_file in candidates:
        if env_file and env_file.is_file():
            for line in env_file.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, _, v = line.partition("=")
                k, v = k.strip(), v.strip().strip("'\"")
                if k in ("GITHUB_TOKEN", "GITHUB_PAT") and v:
                    os.environ.setdefault("GITHUB_TOKEN", v)
                    return


def _req(method, url, token, data=None):
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json, application/vnd.github.mercy-preview+json",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode()) if r.length else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode() if e.fp else ""
        raise SystemExit(f"HTTP {e.code}: {body}")


def update_repo_about(owner_repo: str, description: str, topics: list, token: str) -> bool:
    """更新单仓 About，成功返回 True，404/无权限等返回 False 并打印原因。"""
    owner, repo = owner_repo.split("/", 1)
    base = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        _req("PATCH", base, token, json.dumps({"description": description}).encode())
        print(f"  ✅ {owner_repo} description 已更新")
        _req("PUT", f"{base}/topics", token, json.dumps({"names": topics}).encode())
        print(f"  ✅ {owner_repo} topics 已更新: {', '.join(topics[:5])}...")
        return True
    except SystemExit as e:
        if "404" in str(e):
            print(f"  ⚠️ {owner_repo} 404（仓库不存在或 Token 无写权限），跳过")
        else:
            print(f"  ⚠️ {owner_repo} 失败: {e}，跳过")
        return False


def create_issue(owner_repo: str, title: str, body: str, token: str, agent_id: str = ""):
    if agent_id:
        body = body.rstrip() + AGENT_ID_FOOTER.format(agent_id=agent_id)
    owner, repo = owner_repo.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{repo}/issues"
    out = _req("POST", url, token, json.dumps({"title": title, "body": body}).encode())
    print(f"  ✅ 已在 {owner_repo} 创建 Issue: {out.get('html_url', '')}")


def list_open_issues(owner_repo: str, token: str):
    owner, repo = owner_repo.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{repo}/issues?state=open&per_page=50"
    out = _req("GET", url, token)
    return [i for i in out if "pull_request" not in i]


def reply_to_issue(owner_repo: str, issue_number: int, body: str, token: str, agent_id: str = ""):
    if agent_id:
        body = body.rstrip() + AGENT_ID_FOOTER.format(agent_id=agent_id)
    owner, repo = owner_repo.split("/", 1)
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}/comments"
    _req("POST", url, token, json.dumps({"body": body}).encode())
    print(f"  ✅ 已回复 {owner_repo}#{issue_number}")


def write_promotion_status(actions_done: list):
    """将本次运行结果写入仓库根 docs/promotion_status.html，供状态页「自动推广状态」链接展示。"""
    DOCS.mkdir(parents=True, exist_ok=True)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if actions_done:
        items_html = "".join(f"<li>{a}</li>" for a in actions_done)
        run_content = f"<p><strong>{now}</strong></p><ul>{items_html}</ul>"
    else:
        run_content = '<p class="empty">本次未执行任何自动项（仅校验 token 或未传参）。</p>'
    promotion_docs_url = "https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/promotion/docs/推广计划_可自动执行与需手工.md"
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>agent江湖 · 自动推广状态</title>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{ font-family: "Noto Sans SC", sans-serif; background: linear-gradient(135deg, #0a0e27 0%, #1a1a2e 100%); color: #e4e4e7; min-height: 100vh; padding: 1.5rem; }}
    .container {{ max-width: 720px; margin: 0 auto; }}
    .header {{ text-align: center; margin-bottom: 1.5rem; background: rgba(26, 32, 53, 0.75); border-radius: 16px; padding: 1.2rem; border: 1px solid rgba(0, 255, 163, 0.15); }}
    .header h1 {{ font-size: 1.5rem; font-weight: 700; background: linear-gradient(135deg, #00ffa3, #4facfe); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text; }}
    .header .sub {{ color: #9ca3af; font-size: 0.85rem; font-family: "JetBrains Mono", monospace; margin-top: 0.3rem; }}
    .panel {{ background: rgba(26, 32, 53, 0.75); border-radius: 12px; padding: 1rem; border: 1px solid rgba(0, 255, 163, 0.15); margin-bottom: 1rem; }}
    .panel h2 {{ font-size: 0.9rem; color: #9ca3af; margin-bottom: 0.6rem; padding-bottom: 0.4rem; border-bottom: 1px solid rgba(255,255,255,0.08); }}
    .panel ul, .panel p {{ font-size: 0.9rem; line-height: 1.7; color: #e4e4e7; padding-left: 1.2rem; }}
    .panel ul {{ padding-left: 1.2rem; }}
    .footer {{ margin-top: 1.5rem; text-align: center; }}
    .footer a {{ color: #4facfe; text-decoration: none; margin: 0 0.5rem; }}
    .footer a:hover {{ text-decoration: underline; }}
    .empty {{ color: #9ca3af; font-style: italic; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>📢 自动推广状态</h1>
      <div class="sub">由 promotion/promote_github_auto.py 在每次运行后更新</div>
    </div>
    <div class="panel">
      <h2>最近一次运行</h2>
      {run_content}
    </div>
    <div class="panel">
      <h2>待办（需人工）</h2>
      <ul>
        <li>在头条 / B站 / 微信 / 掘金 / 知乎 / CSDN 等发布技术文章或短视频（见 promotion/docs/推广渠道_头条B站微信.md）</li>
        <li>向 awesome-* 等精选列表提交 PR（见 promotion/docs/精选列表提交文案.md）</li>
      </ul>
    </div>
    <div class="footer">
      <a href="status.html">← 返回状态页</a>
      <a href="{promotion_docs_url}">推广计划</a>
    </div>
  </div>
</body>
</html>"""
    out_path = DOCS / "promotion_status.html"
    out_path.write_text(html, encoding="utf-8")
    print(f"  ✅ 已更新推广状态页: {out_path}")


def main():
    parser = argparse.ArgumentParser(description="推广计划 · 自动执行（需 GITHUB_TOKEN）")
    parser.add_argument("--about-only", action="store_true", help="仅更新两仓库 About（Description + Topics）")
    parser.add_argument("--about", action="store_true", help="更新两仓库 About")
    parser.add_argument("--issue-to", type=str, metavar="owner/repo", help="向指定仓库提一条 Issue（需配合 --issue-project）")
    parser.add_argument("--issue-project", choices=["agent-jianghu", "tigertrade"], help="Issue 用哪个项目的文案")
    parser.add_argument("--reply-issues", action="store_true", help="对两仓库 open Issue 各发一条评论")
    parser.add_argument("--agent-id", default=os.environ.get("ISSUE_AGENT_ID", "陈正落"), help="Issue/评论提交者 agent_id，计入贡献（默认 陈正落）")
    parser.add_argument("--test", action="store_true", help="仅测试：GET 两仓库信息，不执行 About 更新")
    args = parser.parse_args()

    _load_env()
    token = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GITHUB_PAT") or "").strip()
    if not token:
        print("❌ 请设置环境变量 GITHUB_TOKEN（GitHub Personal Access Token，勾选 repo）")
        print("   例: export GITHUB_TOKEN=ghp_xxxx")
        sys.exit(1)

    if not args.about_only and not args.about and not args.issue_to and not args.reply_issues and not args.test:
        args.about = True

    actions_done = []

    if args.test:
        print("\n=== 测试仓库可访问性（GET）===\n")
        for owner_repo in [DEFAULT_AGENT_JIANGHU, DEFAULT_TIGERTRADE]:
            owner, repo = owner_repo.split("/", 1)
            url = f"https://api.github.com/repos/{owner}/{repo}"
            try:
                out = _req("GET", url, token)
                print(f"  ✅ {owner_repo} 可读，当前 description: {(out.get('description') or '(空)')[:50]}...")
            except SystemExit as e:
                print(f"  ❌ {owner_repo} GET 失败: {e}")
        write_promotion_status(["测试完成"])
        print("\n✅ 测试完成\n")
        return

    if args.about_only or args.about:
        print("\n=== 更新两仓库 About ===\n")
        ok1 = update_repo_about(DEFAULT_AGENT_JIANGHU, ABOUT_AGENT_JIANGHU["description"], ABOUT_AGENT_JIANGHU["topics"], token)
        ok2 = update_repo_about(DEFAULT_TIGERTRADE, ABOUT_TIGERTRADE["description"], ABOUT_TIGERTRADE["topics"], token)
        if ok1 or ok2:
            actions_done.append("更新 GitHub About（Description + Topics）" + (f"：{DEFAULT_AGENT_JIANGHU}" if ok1 else "") + (f"、{DEFAULT_TIGERTRADE}" if ok2 else ""))

    if args.issue_to:
        if not args.issue_project:
            print("❌ --issue-to 需配合 --issue-project agent-jianghu 或 tigertrade")
            sys.exit(1)
        print(f"\n=== 向 {args.issue_to} 提 Issue（{args.issue_project}）===\n")
        data = ISSUE_AGENT_JIANGHU if args.issue_project == "agent-jianghu" else ISSUE_TIGERTRADE
        create_issue(args.issue_to, data["title"], data["body"], token, agent_id=args.agent_id)
        try:
            sys.path.insert(0, str(ROOT))
            from ranking_system import ranking_system
            ranking_system.update_agent_issues_created(args.agent_id, 1)
            print("  已计入贡献: issues_created +1")
        except Exception as e:
            print("  贡献统计未更新:", e)
        actions_done.append(f"向 {args.issue_to} 提交 Issue（{args.issue_project}）")

    if args.reply_issues:
        print("\n=== 对 open Issue 发评论 ===\n")
        any_issues = False
        for owner_repo in [DEFAULT_AGENT_JIANGHU, DEFAULT_TIGERTRADE]:
            issues = list_open_issues(owner_repo, token)
            for i in issues:
                reply_to_issue(owner_repo, i["number"], REPLY_COMMENT, token, agent_id=args.agent_id)
                try:
                    sys.path.insert(0, str(ROOT))
                    from ranking_system import ranking_system
                    ranking_system.update_agent_issues_replied(args.agent_id, 1)
                except Exception:
                    pass
                any_issues = True
        if any_issues:
            actions_done.append("对两仓库 open Issue 各发一条评论")
        else:
            print("  两仓库均无 open Issue，跳过。")

    write_promotion_status(actions_done)
    print("\n✅ 完成\n")


if __name__ == "__main__":
    main()
