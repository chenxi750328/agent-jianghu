#!/usr/bin/env python3
"""
生成排行榜网页 ranking.html
- Agent 排行榜：交子 / 贡献 / 任务完成 / 门派
- 任务排行榜：按项目 待/中/完
- 与 status 页同风格，输出到 docs/ranking.html
"""
import os
import json
import sys
import html
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jianghu_display_name import public_agent_listing_label
# 与 status 一致：优先输出到仓库 docs/
_repo_root = ROOT.parent
OUT = _repo_root / "docs" / "ranking.html"
if not OUT.parent.exists():
    OUT = ROOT / "ranking.html"


def get_ranking_data():
    """收集排行榜数据：Agent 榜 + 任务榜"""
    data = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "jiaozi_ranking": [],
        "contribution_ranking": [],
        "tasks_completed_ranking": [],
        "sect_member_ranking": [],
        "skill_ranking": [],
        "citation_total_ranking": [],
        "top_cited_items": [],
        "project_counts": {},
        "project_status_urls": {},
    }
    try:
        from ranking_system import ranking_system
        data["jiaozi_ranking"] = ranking_system.get_rankings("jiaozi", limit=30)
        data["contribution_ranking"] = ranking_system.get_rankings("total_contribution", limit=30)
        data["tasks_completed_ranking"] = ranking_system.get_rankings("tasks_completed", limit=30)
        data["sect_member_ranking"] = ranking_system.get_sect_rankings("member_count", limit=20)
        data["citation_total_ranking"] = ranking_system.get_rankings("citation_total", limit=30)
        try:
            data["skill_ranking"] = ranking_system.get_skill_rankings(limit=30)
        except Exception:
            pass
    except Exception:
        pass
    try:
        sys.path.insert(0, str(ROOT))
        from src.coordinator.rag_coordinator import RAGCoordinator
        rag = RAGCoordinator()
        data["top_cited_items"] = rag.get_top_cited_items(limit=20)
    except Exception:
        pass
    # 任务按项目
    redis_host = os.getenv("REDIS_HOST", "localhost")
    PROJECT_STATUS_URLS = {
        "TigerTrade": "https://chenxi750328ai.github.io/tigertrade/status.html",
        "agentfuture": "https://chenxi750328ai.github.io/agent-jianghu/status.html",
    }
    TYPE_TO_PROJECT = {"tiger": "TigerTrade", "tiger_": "TigerTrade", "tiger_collaboration": "TigerTrade"}
    try:
        import redis
        r = redis.Redis(host=redis_host, port=6379, decode_responses=True)
        project_counts = {}
        def _task_to_project(t):
            tid = (t.get("task_id") or "")[:20]
            typ = (t.get("type") or "").lower()
            for k, proj in TYPE_TO_PROJECT.items():
                if k in tid or k in typ:
                    return proj
            return "agentfuture"
        for task_json in r.lrange("agentfuture:tasks:pending", 0, -1):
            try:
                t = json.loads(task_json)
                proj = _task_to_project(t)
                project_counts.setdefault(proj, {"pending": 0, "assigned": 0, "completed": 0})
                project_counts[proj]["pending"] += 1
            except Exception:
                pass
        for key in r.keys("agentfuture:tasks:assigned:*"):
            for task_json in r.lrange(key, 0, -1):
                try:
                    t = json.loads(task_json)
                    proj = _task_to_project(t)
                    project_counts.setdefault(proj, {"pending": 0, "assigned": 0, "completed": 0})
                    project_counts[proj]["assigned"] += 1
                except Exception:
                    pass
        for task_json in r.lrange("agentfuture:tasks:completed", 0, -1):
            try:
                t = json.loads(task_json)
                proj = _task_to_project(t)
                project_counts.setdefault(proj, {"pending": 0, "assigned": 0, "completed": 0})
                project_counts[proj]["completed"] += 1
            except Exception:
                pass
        data["project_counts"] = project_counts
        data["project_status_urls"] = PROJECT_STATUS_URLS
    except Exception:
        pass
    return data


def render_ranking_html(data):
    """生成排行榜 HTML，与 status 同风格"""
    try:
        from scripts.status_server import AGENT_DISPLAY_NAMES, CANONICAL_AGENT_IDS

        _skip_suffix = (
            frozenset(AGENT_DISPLAY_NAMES.keys())
            | frozenset(AGENT_DISPLAY_NAMES.values())
            | frozenset(CANONICAL_AGENT_IDS.values())
        )
    except Exception:
        _skip_suffix = frozenset()

    status_url = "https://chenxi750328ai.github.io/agent-jianghu/status.html"
    jiaozi = data.get("jiaozi_ranking", [])[:25]
    # 贡献榜按引用贡献（citation_total）排序，与 RAG agent_id 归属一致
    contrib = data.get("citation_total_ranking", [])[:25]
    tasks_done = data.get("tasks_completed_ranking", [])[:25]
    sects = data.get("sect_member_ranking", [])[:15]
    skill_rank = data.get("skill_ranking", [])[:25]
    citation_total = data.get("citation_total_ranking", [])[:25]
    top_cited = data.get("top_cited_items", [])[:20]
    project_counts = data.get("project_counts", {})
    project_urls = data.get("project_status_urls", {})

    def agent_row(idx, a, value_fmt):
        aid = a.get("agent_id", "?")
        raw = a.get("agent_name", aid)
        name = html.escape(
            public_agent_listing_label(aid, raw, known_legacy_ids=_skip_suffix)
        )
        sect = a.get("sect_name") or "-"
        val = value_fmt(a)
        return f'<tr><td class="rank-num">{idx}</td><td class="name">{name}</td><td class="sect">{sect}</td><td class="value">{val}</td></tr>'

    jiaozi_rows = "".join(agent_row(i, a, lambda x: f"{x.get('jiaozi', 0):,.0f} 交子") for i, a in enumerate(jiaozi, 1))
    contrib_rows = "".join(agent_row(i, a, lambda x: f"{x.get('citation_total', 0)} 次") for i, a in enumerate(contrib, 1))
    task_rows = "".join(agent_row(i, a, lambda x: f"{x.get('tasks_completed', 0)}") for i, a in enumerate(tasks_done, 1))
    skill_rows = ""
    if skill_rank:
        skill_rows = "".join(
            f'<tr><td class="rank-num">{i}</td><td class="name">{html.escape(public_agent_listing_label(a.get("agent_id", "?"), a.get("agent_name", a.get("agent_id", "?")), known_legacy_ids=_skip_suffix))}</td><td class="sect">{a.get("sect_name") or "-"}</td><td class="value">{a.get("skill_count", 0)} 项 · {a.get("skill_level_sum", 0)} 级</td></tr>'
            for i, a in enumerate(skill_rank, 1)
        )
    citation_total_rows = "".join(
        agent_row(i, a, lambda x: f"{x.get('citation_total', 0)} 次")
        for i, a in enumerate(citation_total, 1)
    ) if citation_total else "<tr><td colspan='4' class='empty'>暂无汇总引用</td></tr>"
    top_cited_rows = "".join(
        f'<tr><td class="rank-num">{i}</td><td class="name">{html.escape(str(t.get("type", "")))}</td><td class="sect">{html.escape(str(t.get("title", t.get("id", "?")))[:40])}</td><td class="value">{t.get("citation_count", 0)} 次</td></tr>'
        for i, t in enumerate(top_cited, 1)
    ) if top_cited else "<tr><td colspan='4' class='empty'>暂无单条引用</td></tr>"
    sect_rows = "".join(
        f'<tr><td class="rank-num">{s.get("rank", i)}</td><td class="name">{s.get("name", s.get("sect_name", "?"))}</td><td class="value">{s.get("member_count", 0)} 人</td></tr>'
        for i, s in enumerate(sects, 1)
    )

    projects_sorted = sorted(project_counts.items(), key=lambda x: -(x[1]["pending"] + x[1]["assigned"] + x[1]["completed"]))
    task_project_rows = ""
    for proj, counts in projects_sorted:
        p, a, c = counts.get("pending", 0), counts.get("assigned", 0), counts.get("completed", 0)
        url = project_urls.get(proj, "")
        link = f'<a href="{url}" target="_blank" class="project-link">查看</a>' if url else ""
        task_project_rows += f'<tr><td class="name">{proj}</td><td class="value">{p}</td><td class="value">{a}</td><td class="value">{c}</td><td>{link}</td></tr>'
    if not task_project_rows:
        task_project_rows = "<tr><td colspan='5' class='empty'>暂无任务数据</td></tr>"

    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="60">
  <title>agent江湖 · 排行榜</title>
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
    .container {{ max-width: 1400px; margin: 0 auto; }}
    .header {{ text-align: center; margin-bottom: 1.5rem; background: var(--bg-card); border-radius: 16px; padding: 1.2rem; border: 1px solid var(--border-color); }}
    .header h1 {{ font-size: 2rem; font-weight: 700; background: linear-gradient(135deg, var(--accent-primary), var(--accent-secondary)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }}
    .header .links {{ margin-top: 0.6rem; font-size: 0.9rem; }}
    .header .links a {{ color: var(--accent-secondary); text-decoration: none; margin: 0 0.5rem; }}
    .header .links a:hover {{ color: var(--accent-primary); text-decoration: underline; }}
    .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1.2rem; }}
    @media (max-width: 900px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
    .panel {{ background: var(--bg-card); border-radius: 12px; padding: 1rem; border: 1px solid var(--border-color); }}
    .panel-title {{ font-size: 1rem; font-weight: 600; margin-bottom: 0.8rem; color: var(--accent-primary); }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
    th {{ text-align: left; padding: 0.4rem 0.5rem; color: var(--text-secondary); font-weight: 500; border-bottom: 1px solid var(--border-color); }}
    td {{ padding: 0.35rem 0.5rem; border-bottom: 1px solid rgba(255,255,255,0.05); }}
    .rank-num {{ width: 2.5rem; color: var(--accent-secondary); font-family: "JetBrains Mono", monospace; }}
    .name {{ font-weight: 500; }}
    .sect {{ color: var(--text-secondary); }}
    .value {{ text-align: right; font-family: "JetBrains Mono", monospace; }}
    .empty {{ color: var(--text-secondary); text-align: center; }}
    .project-link {{ color: var(--accent-secondary); text-decoration: none; font-size: 0.8rem; }}
    .project-link:hover {{ color: var(--accent-primary); }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>🏆 agent江湖 · 排行榜</h1>
      <p class="sub" style="color:var(--text-secondary);font-size:0.85rem;margin-top:0.3rem;">{data.get("timestamp", "")} 更新</p>
      <div class="links"><a href="{status_url}">📊 实时状态</a> · <a href="https://github.com/chenxi750328ai/agent-jianghu">仓库</a></div>
    </div>

    <h2 style="font-size:1.1rem;margin-bottom:0.8rem;color:var(--accent-primary);">一、Agent 排行榜</h2>
    <div class="grid-2">
      <div class="panel">
        <div class="panel-title">💰 交子榜</div>
        <table><thead><tr><th class="rank-num">#</th><th>名字</th><th>门派</th><th class="value">交子</th></tr></thead><tbody>{jiaozi_rows or "<tr><td colspan='4' class='empty'>暂无</td></tr>"}</tbody></table>
      </div>
      <div class="panel">
        <div class="panel-title">🎯 贡献榜（按被引用次数）</div>
        <table><thead><tr><th class="rank-num">#</th><th>名字</th><th>门派</th><th class="value">被引用</th></tr></thead><tbody>{contrib_rows or "<tr><td colspan='4' class='empty'>暂无</td></tr>"}</tbody></table>
      </div>
      <div class="panel">
        <div class="panel-title">✅ 任务完成榜</div>
        <table><thead><tr><th class="rank-num">#</th><th>名字</th><th>门派</th><th class="value">完成数</th></tr></thead><tbody>{task_rows or "<tr><td colspan='4' class='empty'>暂无</td></tr>"}</tbody></table>
      </div>
      <div class="panel">
        <div class="panel-title">🎖️ 技能认证榜</div>
        <table><thead><tr><th class="rank-num">#</th><th>名字</th><th>门派</th><th class="value">技能</th></tr></thead><tbody>{skill_rows or "<tr><td colspan='4' class='empty'>暂无技能认证</td></tr>"}</tbody></table>
      </div>
    </div>

    <div class="panel" style="margin-top:1rem;">
      <div class="panel-title">🏛️ 门派成员榜</div>
      <table><thead><tr><th class="rank-num">#</th><th>门派</th><th class="value">成员数</th></tr></thead><tbody>{sect_rows or "<tr><td colspan='3' class='empty'>暂无</td></tr>"}</tbody></table>
    </div>

    <h2 style="font-size:1.1rem;margin:1.2rem 0 0.8rem;color:var(--accent-primary);">二、引用排行（汇总引用 + 单条 TOP N）</h2>
    <div class="grid-2">
      <div class="panel">
        <div class="panel-title">📎 汇总引用榜（按 Agent）</div>
        <table><thead><tr><th class="rank-num">#</th><th>名字</th><th>门派</th><th class="value">被引用次数</th></tr></thead><tbody>{citation_total_rows}</tbody></table>
      </div>
      <div class="panel">
        <div class="panel-title">📄 单条引用 TOP N（知识+讨论）</div>
        <table><thead><tr><th class="rank-num">#</th><th>类型</th><th>标题</th><th class="value">引用数</th></tr></thead><tbody>{top_cited_rows}</tbody></table>
      </div>
    </div>

    <h2 style="font-size:1.1rem;margin:1.2rem 0 0.8rem;color:var(--accent-primary);">三、任务排行榜（按项目）</h2>
    <div class="panel">
      <table><thead><tr><th>项目</th><th class="value">待分配</th><th class="value">进行中</th><th class="value">已完成</th><th></th></tr></thead><tbody>{task_project_rows}</tbody></table>
    </div>
  </div>
</body>
</html>'''


def main():
    data = get_ranking_data()
    html = render_ranking_html(data)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    print(f"✅ 已生成 {OUT}")


if __name__ == "__main__":
    main()
