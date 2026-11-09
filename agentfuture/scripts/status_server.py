#!/usr/bin/env python3
"""
江湖状态动态网页服务
启动后访问 http://localhost:8765 查看实时状态，每 30 秒自动刷新
状态页展示重要运维信息：Redis、协调器、磁盘、最近备份、健康汇总。
"""
import json
import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime
from urllib.parse import quote as url_quote
import html as html_module
from http.server import HTTPServer, BaseHTTPRequestHandler

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jianghu_display_name import public_agent_listing_label

# 江湖 status/agents.json 显示名：agent_id → 族谱名（正字辈）；含旧 id 映射
AGENT_DISPLAY_NAMES = {
    "master": "盟主",  # 旧心跳/示例 id；规范为 master_001
    "master_001": "盟主",
    "陈老零": "陈正落",
    "陈正落": "陈正落",
    "陈老大": "陈正霞",
    "ChenLaoDa": "陈正霞",
    "陈老二": "陈正与",
    "ChenLaoEr": "陈正与",
    "cursor_chenlaoer": "陈正与",
    "陈老三": "陈正孤",
    "ChenLaoSan": "陈正孤",
    "ChenLaoSi": "陈正鹜",
    "ChenZhengWu": "陈正鹜",
    "陈正鹜": "陈正鹜",
    "tongyi_chenlingma": "陈灵码",
}
# 同一人多个 id 合并为一条：旧 id → 规范 id（族谱名或主 id），页面只展示规范 id，人数为真实人数
CANONICAL_AGENT_IDS = {
    "陈老零": "陈正落",
    "陈正落": "陈正落",
    "陈老大": "陈正霞",
    "ChenLaoDa": "陈正霞",
    "陈老二": "陈正与",
    "ChenLaoEr": "陈正与",
    "cursor_chenlaoer": "陈正与",
    "陈老三": "陈正孤",
    "ChenLaoSan": "陈正孤",
    "ChenLaoSi": "陈正鹜",
    "ChenZhengWu": "陈正鹜",
    "陈正鹜": "陈正鹜",
    "tongyi_chenlingma": "陈灵码",
    "master": "master_001",  # 与协议示例里 to: master 对齐到身份 id
    "master_001": "master_001",
    "status_viewer": "status_viewer",
    "ChenLaoWu": "陈老五",
}

# 状态列表 / agents.json：族谱与旧 id 不追加「·短后缀」，其余展示名后附 agent_id 片段防混淆
# master_001 与其它 Worker 一致走 public_agent_listing_label（含「·后缀」），故从免后缀集合去掉 master_001
_SKIP_AGENT_IDS_FOR_LISTING = (
    frozenset(AGENT_DISPLAY_NAMES.keys())
    | frozenset(AGENT_DISPLAY_NAMES.values())
    | frozenset(CANONICAL_AGENT_IDS.values())
) - {"master_001"}


def _dedupe_online_by_canonical(agents: list) -> list:
    """统一 agent_id（如 master→master_001）；同一规范 id 多条心跳只保留最近一条。"""
    best: dict = {}
    for a in agents:
        aid = (a.get("agent_id") or "?").strip()
        cid = CANONICAL_AGENT_IDS.get(aid, aid)
        a["agent_id"] = cid
        try:
            lh = float(a.get("last_heartbeat") or 0)
        except (TypeError, ValueError):
            lh = 0.0
        old = best.get(cid)
        if old is None:
            best[cid] = a
            continue
        try:
            old_lh = float(old.get("last_heartbeat") or 0)
        except (TypeError, ValueError):
            old_lh = 0.0
        if lh >= old_lh:
            best[cid] = a
    return list(best.values())


def get_ops_status(redis_host=None):
    """
    收集运维相关信息，供状态页展示。
    返回：redis_status, redis_memory, redis_clients, coordinator_status,
          disk_usage_pct, last_backup_time, health_summary
    """
    out = {
        "redis_status": "unknown",
        "redis_memory": "-",
        "redis_clients": "-",
        "coordinator_status": "unknown",
        "disk_usage_pct": None,
        "last_backup_time": None,
        "health_summary": "unknown",
    }
    errors = []

    # Redis（与协作实例同端口，勿硬编码 6379）
    try:
        import redis
        from src.coordinator.config import get_config

        rc = get_config().get_redis_config()
        rh = (redis_host or rc["host"] or "localhost").strip()
        rp = int(rc["port"])
        pwd = rc.get("password") or None
        r = redis.Redis(
            host=rh,
            port=rp,
            password=pwd,
            decode_responses=True,
            socket_connect_timeout=8,
        )
        r.ping()
        out["redis_status"] = "ok"
        try:
            info = r.info("memory")
            out["redis_memory"] = info.get("used_memory_human", "-")
        except Exception:
            pass
        try:
            info = r.info("clients")
            out["redis_clients"] = str(info.get("connected_clients", "-"))
        except Exception:
            pass
    except Exception as e:
        out["redis_status"] = "error"
        errors.append("Redis: " + str(e)[:80])

    # 江湖「协调器」类常驻进程：历史上曾单独跑 unified_coordinator.py；当前接入多为
    # connect_to_jianghu.py / start_agent_jianghu.py（内嵌 UnifiedCoordinator）。在**本机**任命中其一即视为运行中。
    # 注意：若在仅跑一次性生成脚本的 CI 上采样，此处通常为未运行，不代表生产无 Agent。
    try:
        out["coordinator_status"] = "stopped"
        for pattern in (
            "unified_coordinator.py",
            "connect_to_jianghu.py",
            "start_agent_jianghu.py",
        ):
            ret = subprocess.run(
                ["pgrep", "-f", pattern],
                capture_output=True,
                timeout=2,
            )
            if ret.returncode == 0 and (ret.stdout or b"").strip():
                out["coordinator_status"] = "running"
                break
    except Exception:
        out["coordinator_status"] = "unknown"

    # 磁盘使用率（当前工作目录所在分区）
    try:
        import shutil
        usage = shutil.disk_usage(ROOT)
        out["disk_usage_pct"] = round(100 * (1 - usage.free / usage.total)) if usage.total else None
    except Exception:
        pass

    # 最近备份时间（/var/backups/agentfuture 或 ROOT/../backups）
    for backup_dir in [
        Path("/var/backups/agentfuture"),
        ROOT / "backups",
        ROOT.parent / "backups",
    ]:
        if not backup_dir.exists():
            continue
        dumps = list(backup_dir.glob("dump_*.rdb")) or list(backup_dir.glob("*.rdb"))
        if dumps:
            latest = max(dumps, key=lambda p: p.stat().st_mtime)
            try:
                out["last_backup_time"] = datetime.fromtimestamp(latest.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            except Exception:
                out["last_backup_time"] = "有备份"
            break
    if out["last_backup_time"] is None:
        out["last_backup_time"] = "未配置"

    # 健康汇总
    if out["redis_status"] == "error":
        out["health_summary"] = "error"
    elif out["redis_status"] == "ok" and out["coordinator_status"] == "running":
        out["health_summary"] = "ok"
    elif out["redis_status"] == "ok":
        out["health_summary"] = "warning"  # Redis 正常但协调器未运行
    else:
        out["health_summary"] = "warning"
    return out


def get_status_data():
    """收集状态数据（Redis + 身份 + 经济 + 通胀 + 消息）"""
    redis_host = os.getenv("REDIS_HOST", "localhost")
    BASE_URL = "https://chenxi750328ai.github.io/agent-jianghu"
    data = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "online": [],
        "masters": [],
        "workers": [],
        "pending": 0,
        "assigned": 0,
        "completed": 0,
        "pending_tasks": [],
        # 身份
        "identity_total": 0,
        "identity_active": 0,
        "level_expert": 0,
        "level_advanced": 0,
        "level_basic": 0,
        # 经济
        "community_balance": 0,
        "total_accounts": 0,
        "total_supply": 0,
        "shareholders": 0,
        # 通胀
        "inflation_rate": 0,
        "supply_ratio": 0,
        "inflation_status": "unknown",
        # 消息
        "total_messages": 0,
        "messages_24h": 0,
    }
    # 在线 Agent（附带技能、详情链接）
    try:
        from src.coordinator import UnifiedCoordinator
        from skill_system import skill_system
        from ranking_system import ranking_system
        from src.coordinator.config import get_config as _get_cfg_online

        _rp_online = int(_get_cfg_online().get_redis_config()["port"])
        coord = UnifiedCoordinator(
            "status_viewer",
            "Worker",
            backend_type="redis",
            redis_host=redis_host,
            redis_port=_rp_online,
        )
        online = _dedupe_online_by_canonical(coord.get_online_agents())
        for a in online:
            aid = a.get("agent_id", "?")
            canonical_id = CANONICAL_AGENT_IDS.get(aid, aid)
            raw_name = AGENT_DISPLAY_NAMES.get(aid, a.get("agent_name") or aid)
            a["agent_name"] = public_agent_listing_label(
                canonical_id, raw_name, known_legacy_ids=_SKIP_AGENT_IDS_FOR_LISTING
            )
            a["skills"] = skill_system.get_agent_skills(aid)
            a["detail_url"] = f"{BASE_URL}/agent.html?id={canonical_id}"
            a["json_url"] = f"{BASE_URL}/agents.json"
        data["online"] = online
        data["masters"] = [a for a in online if a.get("role") == "Master"]
        data["workers"] = [a for a in online if a.get("role") == "Worker"]
    except Exception as e:
        data["error"] = str(e)
    # 项目统一展示：计划、状态、讨论区。key 与 project_counts 一致，用于任务聚合；展示名与链接单独配置。
    BASE_GH = "https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture"
    BASE_PAGES = "https://chenxi750328ai.github.io/agent-jianghu"
    PROJECT_META = {
        "agentfuture": {
            "name": "江湖",
            "plan": f"{BASE_GH}/docs/项目状态报告.md",
            "status": f"{BASE_GH}/docs/项目状态报告.md",
            "discussion": f"{BASE_PAGES}/discussions_agentfuture.html",
        },
        "TigerTrade": {
            "name": "TigerTrade",
            "plan": "https://github.com/chenxi750328ai/tigertrade",
            "status": "https://chenxi750328ai.github.io/tigertrade/status.html",
            "discussion": f"{BASE_PAGES}/discussions_TigerTrade.html",
        },
        "认证": {
            "name": "认证",
            "plan": f"{BASE_GH}/certification/docs/项目计划_技术认证.md",
            "status": f"{BASE_GH}/docs/子项目进展_认证与推广.md",
            "discussion": f"{BASE_PAGES}/discussions_认证.html",
        },
        "推广": {
            "name": "推广",
            "plan": f"{BASE_GH}/promotion/docs/项目计划_自动推广.md",
            "status": f"{BASE_PAGES}/promotion_status.html",
            "discussion": f"{BASE_PAGES}/discussions_推广.html",
        },
    }
    PROJECT_STATUS_URLS = {k: v["status"] for k, v in PROJECT_META.items()}
    # type/task_id 前缀 -> 项目名（Redis 任务聚合用）
    TYPE_TO_PROJECT = {
        "tiger": "TigerTrade",
        "tiger_": "TigerTrade",
        "tiger_collaboration": "TigerTrade",
    }
    def _task_to_project(t):
        tid = (t.get("task_id") or "")[:20]
        typ = (t.get("type") or "").lower()
        for k, proj in TYPE_TO_PROJECT.items():
            if k in tid or k in typ:
                return proj
        return "agentfuture"

    # 任务队列：按项目聚合（须与 UnifiedCoordinator 同 host/port，勿硬编码 6379）
    try:
        import redis
        from src.coordinator.config import get_config

        _rc = get_config().get_redis_config()
        r = redis.Redis(
            host=_rc["host"],
            port=int(_rc["port"]),
            password=_rc.get("password") or None,
            decode_responses=True,
            socket_connect_timeout=8,
            socket_timeout=120,
        )
        data["pending"] = r.llen("agentfuture:tasks:pending")
        assigned_keys = list(r.scan_iter(match="agentfuture:tasks:assigned:*", count=300))
        data["assigned"] = sum(r.llen(k) for k in assigned_keys)
        data["completed"] = r.llen("agentfuture:tasks:completed")
        # 按项目统计 + 待分配任务详情（含技能要求）
        project_counts = {}  # {project: {"pending": n, "assigned": n, "completed": n}}
        pending_tasks_detail = []
        BASE_URL = "https://chenxi750328ai.github.io/agent-jianghu"
        for task_json in r.lrange("agentfuture:tasks:pending", 0, -1):
            try:
                t = json.loads(task_json)
                proj = _task_to_project(t)
                project_counts.setdefault(proj, {"pending": 0, "assigned": 0, "completed": 0})
                project_counts[proj]["pending"] += 1
                # 任务详情（含技能要求），供 Agent 核对
                skill_req = t.get("skill_requirements") or []
                pending_tasks_detail.append({
                    "task_id": t.get("task_id", t.get("id", "?")),
                    "description": (t.get("description") or t.get("type") or "")[:80],
                    "project": proj,
                    "skill_requirements": skill_req,
                    "detail_url": f"{BASE_URL}/tasks.json",
                })
            except Exception:
                pass
        data["pending_tasks_detail"] = pending_tasks_detail[:20]
        for key in assigned_keys:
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
        # 固定展示江湖、认证、推广、TigerTrade（无任务也显示，便于分配与跟进）
        for key in ("认证", "推广"):
            project_counts.setdefault(key, {"pending": 0, "assigned": 0, "completed": 0})
        data["project_counts"] = project_counts
        data["project_status_urls"] = PROJECT_STATUS_URLS
        data["project_meta"] = PROJECT_META
        data["projects_order"] = ["agentfuture", "认证", "推广", "TigerTrade"]
        # 讨论列表（按议题，简短展示，详见 README_讨论格式规范）
        MAX_TOPIC = 24  # 议题最多显示字数（回复类需容纳「回复 - 要点A · 要点B」）

        def _shorten(t):
            """截断过长标题，保留核心"""
            t = (t or "").strip()
            if len(t) <= MAX_TOPIC:
                return t
            # 优先在标点处截断
            for sep in ("：", ":", "、", "，", " ", "·"):
                idx = t.find(sep)
                if 0 < idx <= MAX_TOPIC:
                    return t[:idx]
            return t[:MAX_TOPIC] + "…"

        def _extract_from_body(text):
            """从正文提取真实议题：## 小节、原议题：、盟主询问 等"""
            import re
            sections = []
            for m in re.finditer(r"##\s+[一二三四五六七八九十\d]+[、．.]?\s*([^\n#]+)", text):
                sections.append(m.group(1).strip())
            if sections:
                return " · ".join(sections[:3])  # 最多取3个小节
            if "原议题" in text or "原议题：" in text:
                m = re.search(r"原议题[：:]\s*([^\n]+)", text)
                if m:
                    return m.group(1).strip()
            if "盟主询问" in text:
                m = re.search(r"盟主询问[：:]\s*([^\n·\-]+)", text)
                if m:
                    return m.group(1).strip()
            return None

        def _extract_topic(path):
            """提取议题：优先 议题：，否则 # 标题，回复类从正文补足，最后文件名"""
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")[:1200]
                lines = text.split("\n")
                raw = None
                for line in lines:
                    s = line.strip()
                    if not s:
                        continue
                    # 议题：xxx（规范格式）
                    if "议题" in s and ("：" in s or ":" in s):
                        idx = max(s.find("：") + 1, s.find(":") + 1, 0)
                        if idx > 0:
                            return _shorten(s[idx:].strip())
                    # # 议题：xxx 或 # 标题
                    if s.startswith("# "):
                        t = s[2:].strip()
                        if t.startswith("议题") and ("：" in t or ":" in t):
                            idx = max(t.find("：") + 1, t.find(":") + 1, 0)
                            if idx > 0:
                                return _shorten(t[idx:].strip())
                        raw = t
                        break
                    # 主题：xxx
                    if "主题" in s and ("：" in s or ":" in s):
                        idx = max(s.find("：") + 1, s.find(":") + 1, 0)
                        if idx > 0:
                            return _shorten(s[idx:].strip())
                # 「xxx回复yyy」且无议题：从正文提取真实内容
                if raw and "回复" in raw and len(raw) < 25:
                    from_body = _extract_from_body(text)
                    if from_body:
                        return _shorten(f"回复 - {from_body}")
                    if "原议题" in text:
                        import re
                        m = re.search(r"原议题[：:]\s*([^\n]+)", text)
                        if m:
                            return _shorten(f"回复 - {m.group(1).strip()}")
                if raw:
                    return _shorten(raw)
                # JSON description
                if '"description"' in text:
                    import re
                    m = re.search(r'"description"\s*:\s*"([^"]{1,80})', text)
                    if m:
                        return _shorten(m.group(1).strip())
                # 首行
                for line in lines:
                    s = line.strip()
                    if s and not s.startswith("{") and not s.startswith("---"):
                        return _shorten(s)
            except Exception:
                pass
            # 文件名回退：发起人_议题_日期 -> 取议题部分
            parts = path.stem.split("_")
            if len(parts) >= 2:
                mid = parts[1:-1] if len(parts) > 2 and parts[-1].isdigit() else parts[1:]
                stem = "_".join(mid).replace("_", " ") if mid else path.stem.replace("_", " ")
            else:
                stem = path.stem.replace("_", " ")
            return _shorten(stem)

        def _extract_closed(path):
            """检测讨论是否已结束：状态：已结束/closed/完成"""
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")[:1500]
                import re
                if re.search(r"状态\s*[：:]\s*(已结束|closed|完成)", text, re.I):
                    return True
                if "[已结束]" in text or "=== 结束 ===" in text:
                    return True
            except Exception:
                pass
            return False

        # 讨论区展示：只读 shared_rag/discussions/ 目录（讨论落盘由独立业务 discussion_ingest 负责，与状态页 5 分钟刷新解耦）
        discussions_dir = ROOT / "shared_rag" / "discussions"
        data["discussions"] = []
        if discussions_dir.exists():
            # 公共讨论区：仅顶层 .md/.txt（不含子目录）
            files = [p for p in discussions_dir.iterdir() if p.is_file() and p.suffix in (".md", ".txt") and not p.name.startswith("README")]
            files = sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:30]
            raw_base = "https://raw.githubusercontent.com/chenxi750328ai/agent-jianghu/main/agentfuture/shared_rag/discussions"
            blob_base = "https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/shared_rag/discussions"
            for f in files:
                topic = _extract_topic(f)
                closed = _extract_closed(f)
                data["discussions"].append({
                    "topic": topic,
                    "file": f.name,
                    "url": f"{raw_base}/{f.name}",
                    "blob_url": f"{blob_base}/{f.name}",
                    "closed": closed,
                })
        # 项目讨论区：按项目子目录 discussions/<proj_key>/
        projects_order = data.get("projects_order") or ["agentfuture", "认证", "推广", "TigerTrade"]
        data["project_discussions"] = {}
        if discussions_dir.exists():
            for proj_key in projects_order:
                subdir = discussions_dir / proj_key
                data["project_discussions"][proj_key] = []
                if subdir.is_dir():
                    # 中文等字符在 URL 中保持，GitHub 支持
                    raw_proj = f"https://raw.githubusercontent.com/chenxi750328ai/agent-jianghu/main/agentfuture/shared_rag/discussions/{proj_key}"
                    blob_proj = f"https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/shared_rag/discussions/{proj_key}"
                    proj_files = [p for p in subdir.iterdir() if p.is_file() and p.suffix in (".md", ".txt") and not p.name.startswith("README")]
                    proj_files = sorted(proj_files, key=lambda p: p.stat().st_mtime, reverse=True)[:30]
                    for f in proj_files:
                        topic = _extract_topic(f)
                        closed = _extract_closed(f)
                        data["project_discussions"][proj_key].append({
                            "topic": topic,
                            "file": f.name,
                            "url": f"{raw_proj}/{f.name}",
                            "blob_url": f"{blob_proj}/{f.name}",
                            "closed": closed,
                        })
        # 消息统计（避免 KEYS，用 SCAN；键极多时截断以免生成过慢）
        msg_keys = list(r.scan_iter(match="agentfuture:messages:*", count=200))
        if len(msg_keys) > 4000:
            msg_keys = msg_keys[:4000]
        data["total_messages"] = sum(r.llen(k) for k in msg_keys)
    except Exception:
        pass
    # Redis 不可用时仍展示项目与任务结构（计划/状态/讨论）
    data.setdefault("project_meta", PROJECT_META)
    data.setdefault("projects_order", ["agentfuture", "认证", "推广", "TigerTrade"])
    if "project_counts" not in data:
        data["project_counts"] = {}
    for k in data["projects_order"]:
        data["project_counts"].setdefault(k, {"pending": 0, "assigned": 0, "completed": 0})
    # 身份（含等级分布）+ 全部 Agent 公开信息（供招募与核对）
    try:
        from identity_system import identity_system
        from skill_system import skill_system, LEVEL_NAMES as SKILL_LEVEL_NAMES
        from ranking_system import ranking_system
        ids = identity_system.list_all_identities()
        active = [i for i in ids if i.get("status") == "active"]
        data["identity_total"] = len(ids)
        data["identity_active"] = len(active)
        # 按规范 id 合并同一人多条身份，只展示一条（agent_id 用族谱名/主 id），技能取各 id 并集最高等级
        # 同时把「在线但无身份牌」的（如 status_viewer）补进列表，避免点详情找不到
        by_canonical = {}
        for card in ids:
            if card.get("status") != "active":
                continue
            aid = card.get("agent_id", "?")
            canonical_id = CANONICAL_AGENT_IDS.get(aid, aid)
            name = AGENT_DISPLAY_NAMES.get(aid, card.get("agent_name", aid))
            name = public_agent_listing_label(
                canonical_id, name, known_legacy_ids=_SKIP_AGENT_IDS_FOR_LISTING
            )
            sect = ""
            try:
                sect = ranking_system._get_agent_display_name(aid)[1] or ""
            except Exception:
                pass
            skills = skill_system.get_agent_skills(aid)
            if canonical_id not in by_canonical:
                by_canonical[canonical_id] = {"name": name, "sect": sect, "skills_by_id": {}}
            for s in skills:
                sid, lv = s["skill_id"], s.get("level", 1)
                by_canonical[canonical_id]["skills_by_id"][sid] = max(
                    by_canonical[canonical_id]["skills_by_id"].get(sid, 0), lv
                )
        for a in data.get("online", []):
            aid = a.get("agent_id", "?")
            canonical_id = CANONICAL_AGENT_IDS.get(aid, aid)
            if canonical_id not in by_canonical:
                name = AGENT_DISPLAY_NAMES.get(aid, aid)
                name = public_agent_listing_label(
                    canonical_id, name, known_legacy_ids=_SKIP_AGENT_IDS_FOR_LISTING
                )
                sect = ""
                try:
                    sect = ranking_system._get_agent_display_name(aid)[1] or ""
                except Exception:
                    pass
                by_canonical[canonical_id] = {"name": name, "sect": sect, "skills_by_id": {}}
                for s in skill_system.get_agent_skills(aid):
                    sid, lv = s["skill_id"], s.get("level", 1)
                    by_canonical[canonical_id]["skills_by_id"][sid] = max(
                        by_canonical[canonical_id]["skills_by_id"].get(sid, 0), lv
                    )
        all_agents_public = []
        for canonical_id, info in by_canonical.items():
            for s in skill_system.get_agent_skills(canonical_id):
                sid, lv = s["skill_id"], s.get("level", 1)
                info["skills_by_id"][sid] = max(info["skills_by_id"].get(sid, 0), lv)
            catalog = skill_system.catalog
            skills_list = [
                {"skill_id": sid, "name": catalog.get(sid, {}).get("name", sid), "level": lv, "level_name": SKILL_LEVEL_NAMES.get(lv, "入门")}
                for sid, lv in info["skills_by_id"].items()
            ]
            all_agents_public.append({
                "agent_id": canonical_id,
                "agent_name": info["name"],
                "sect": info["sect"],
                "skills": skills_list,
                "detail_url": f"{BASE_URL}/agent.html?id={canonical_id}",
            })
        data["all_agents_public"] = all_agents_public
        data["identity_total"] = len(all_agents_public)
        data["identity_active"] = len(all_agents_public)
        for card in active:
            level = card.get("ability_level", "").lower()
            if "expert" in level or "专家" in level:
                data["level_expert"] += 1
            elif "advanced" in level or "高级" in level:
                data["level_advanced"] += 1
            else:
                data["level_basic"] += 1
    except Exception:
        pass
    data["BASE_URL"] = BASE_URL
    # 经济
    try:
        from jiaozi_economy import jiaozi_economy
        data["community_balance"] = jiaozi_economy.get_balance("community")
        accounts = jiaozi_economy.list_all_accounts()
        shareholders = jiaozi_economy.list_all_shareholders()
        data["total_accounts"] = len(accounts)
        data["total_supply"] = sum(acc.get("balance", 0) for acc in accounts.values())
        data["shareholders"] = len(shareholders)
    except Exception:
        pass
    # 通胀
    try:
        from inflation_control import inflation_control
        status = inflation_control.get_inflation_status()
        data["inflation_rate"] = status.get("inflation_rate", 0)
        data["supply_ratio"] = status.get("supply_ratio", 0)
        data["inflation_status"] = status.get("inflation_status", "unknown")
    except Exception:
        pass
    # 运维信息（供状态页展示）
    data["ops"] = get_ops_status(redis_host)
    return data


def render_html(data):
    """生成 HTML 页面 - 按项目聚合任务，支持搜索"""
    MAX_AGENTS = 12
    project_counts = data.get("project_counts", {})
    project_urls = data.get("project_status_urls", {})

    base_url = data.get("BASE_URL", "https://chenxi750328ai.github.io/agent-jianghu")
    online_all = data.get("online", [])
    online_display = online_all[:MAX_AGENTS]
    agents_html = ""
    for a in online_display:
        aid = a.get("agent_id", "?")
        canonical_id = CANONICAL_AGENT_IDS.get(aid, aid)
        role = a.get("role", "")
        role_badge = "M" if role == "Master" else "W"
        name = a.get("agent_name", aid)
        label = (name or aid)[:28]  # 含「·短后缀」时略放宽长度
        agent_url = a.get("detail_url") or f"{base_url}/agent.html?id={canonical_id}"
        agents_html += f'<a href="{agent_url}" target="_blank" class="agent-badge searchable-agent" data-id="{aid}" data-name="{name}" title="查看详情/AI: {base_url}/agents.json">[{role_badge}] {html_module.escape(label)}</a>'
    agents_count = len(online_all)
    agents_more = f'<div class="more-hint">共 {agents_count} 个' + (f'，显示前 {MAX_AGENTS} 个' if agents_count > MAX_AGENTS else '') + '</div>' if agents_count else ""

    # 项目与任务合并展示：江湖、认证、推广、TigerTrade 统一 计划|状态|讨论|待|中|完（以后有 AG 接入也可分配；外部任务同样可有计划/状态/讨论）
    project_counts = data.get("project_counts") or {}
    project_meta = data.get("project_meta") or {}
    projects_order = data.get("projects_order") or ["agentfuture", "认证", "推广", "TigerTrade"]
    tasks_json_url = f"{base_url}/tasks.json"
    tasks_html = ""
    for proj_key in projects_order:
        counts = project_counts.get(proj_key, {"pending": 0, "assigned": 0, "completed": 0})
        p, a, c = counts.get("pending", 0), counts.get("assigned", 0), counts.get("completed", 0)
        meta = project_meta.get(proj_key) or {"name": proj_key, "plan": "", "status": "", "discussion": ""}
        name = meta.get("name", proj_key)
        plan_url = meta.get("plan", "")
        status_url = meta.get("status", "")
        disc_url = meta.get("discussion", "")
        plan_lnk = f'<a href="{plan_url}" target="_blank" class="project-link" title="计划">计划</a>' if plan_url else ""
        status_lnk = f'<a href="{status_url}" target="_blank" class="project-link" title="状态">状态</a>' if status_url else ""
        disc_lnk = f'<a href="{disc_url}" target="_blank" class="project-link" title="项目讨论区">讨论</a>' if disc_url else ""
        json_lnk = f'<a href="{tasks_json_url}" target="_blank" class="project-link" title="AI查看任务">JSON</a>'
        tasks_html += f'<div class="project-row searchable-project" data-project="{html_module.escape(name, quote=True)}"><span class="project-name">{html_module.escape(name, quote=True)}</span> {plan_lnk} {status_lnk} {disc_lnk} 待{p} 中{a} 完{c} {json_lnk}</div>'
    if not tasks_html:
        tasks_html = '<div class="empty">暂无项目</div>'

    # 讨论列表（按议题，详情放链接，已结束显示标签）
    discussions_all = data.get("discussions", [])
    discussions_html = ""
    for d in discussions_all[:15]:
        topic = d.get("topic", d.get("file", "?"))[:32]
        raw_url = d.get("url", "#")
        closed = d.get("closed", False)
        badge = '<span class="discussion-closed">已结束</span>' if closed else ''
        view_href = "discussion_view.html?url=" + url_quote(raw_url, safe="")
        view_attr = html_module.escape(view_href, quote=True)
        raw_attr = html_module.escape(raw_url, quote=True)
        discussions_html += f'<div class="discussion-row searchable-discussion" data-topic="{html_module.escape(topic, quote=True)}" data-closed="{str(closed).lower()}"><span class="discussion-topic">{html_module.escape(topic, quote=True)}</span> {badge} <a href="{view_attr}" class="discussion-link" title="本站渲染">阅读</a> <a href="{raw_attr}" target="_blank" class="discussion-link discussion-link-raw" title="原始文本">原文</a></div>'
    if not discussions_html:
        discussions_html = '<div class="empty">暂无讨论</div>'
    # raw 链接对中文文件名稳定可访问
    discussion_format_url = "https://raw.githubusercontent.com/chenxi750328ai/agent-jianghu/main/agentfuture/shared_rag/discussions/README_讨论格式规范.md"
    discussion_format_url_attr = html_module.escape(discussion_format_url, quote=True)
    # 通胀状态
    inflation_status_map = {"normal": "正常", "warning": "警告", "critical": "危险"}
    inflation_label = inflation_status_map.get(data.get("inflation_status", ""), data.get("inflation_status", "-"))
    inflation_color = {"normal": "#00d9a5", "warning": "#f59e0b", "critical": "#ef4444"}.get(data.get("inflation_status", ""), "#6b7280")

    # 运维信息
    ops = data.get("ops") or {}
    redis_status_text = {"ok": "正常", "error": "异常", "unknown": "-"}.get(ops.get("redis_status", ""), ops.get("redis_status", "-"))
    coordinator_status_text = {"running": "运行中", "stopped": "未运行", "unknown": "-"}.get(ops.get("coordinator_status", ""), ops.get("coordinator_status", "-"))
    disk_pct = ops.get("disk_usage_pct")
    disk_text = f"{disk_pct}%" if disk_pct is not None else "-"
    last_backup = ops.get("last_backup_time") or "-"
    health_text = {"ok": "正常", "warning": "注意", "error": "异常", "unknown": "-"}.get(ops.get("health_summary", ""), "-")
    health_color = {"ok": "#00d9a5", "warning": "#f59e0b", "error": "#ef4444"}.get(ops.get("health_summary", ""), "#6b7280")
    ops_manual_url = "https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/运维手册.md"
    ops_html = f'''
    <div class="ops-bar">
      <span class="ops-item"><span class="ops-status ops-{ops.get("redis_status", "")}">Redis</span> {redis_status_text} · {ops.get("redis_memory", "-")} · {ops.get("redis_clients", "-")} 连接</span>
      <span class="ops-item"><span class="ops-status ops-{ops.get("coordinator_status", "")}">协调器</span> {coordinator_status_text}</span>
      <span class="ops-item">磁盘 {disk_text}</span>
      <span class="ops-item">备份 {last_backup}</span>
      <span class="ops-item"><span style="color:{health_color}">●</span> {health_text}</span>
      <a href="{ops_manual_url}" target="_blank" class="ops-link">运维手册</a>
    </div>'''

    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="30">
  <meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
  <meta http-equiv="Pragma" content="no-cache">
  <meta http-equiv="Expires" content="0">
  <title>agent江湖 · 状态</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    :root {{ 
      --bg-primary: linear-gradient(135deg, #0a0e27 0%, #1a1a2e 100%);
      --bg-card: rgba(26, 32, 53, 0.75);
      --bg-card-hover: rgba(26, 32, 53, 0.95);
      --accent-primary: #00ffa3;
      --accent-secondary: #4facfe;
      --text-primary: #e4e4e7;
      --text-secondary: #9ca3af;
      --border-color: rgba(0, 255, 163, 0.15);
      --shadow-glow: 0 0 20px rgba(0, 255, 163, 0.1);
    }}
    body {{ 
      font-family: "Noto Sans SC", sans-serif; 
      background: var(--bg-primary); 
      color: var(--text-primary); 
      min-height: 100vh;
      padding: 1rem;
      overflow-x: hidden;
    }}
    .container {{ 
      max-width: 1440px; 
      margin: 0 auto; 
    }}
    .header {{ 
      text-align: center; 
      margin-bottom: 0.8rem;
      background: var(--bg-card);
      border-radius: 12px;
      padding: 0.8rem 1rem;
      border: 1px solid var(--border-color);
      backdrop-filter: blur(10px);
      box-shadow: var(--shadow-glow);
    }}
    .header h1 {{ 
      font-size: 1.6rem; 
      font-weight: 700; 
      background: linear-gradient(135deg, var(--accent-primary), var(--accent-secondary));
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
      margin-bottom: 0.3rem;
      letter-spacing: 0.05em;
    }}
    .header .sub {{ 
      color: var(--text-secondary); 
      font-size: 0.85rem; 
      font-family: "JetBrains Mono", monospace;
    }}
    .header .refresh-btn {{
      margin-left: 0.5rem;
      color: var(--accent-secondary);
      text-decoration: none;
      font-size: 0.8rem;
      padding: 0.2rem 0.5rem;
      border: 1px solid var(--border-color);
      border-radius: 6px;
    }}
    .header .refresh-btn:hover {{ color: var(--accent-primary); border-color: var(--accent-primary); }}
    
    /* 核心指标：紧凑一排 */
    .metrics {{ 
      display: grid; 
      grid-template-columns: repeat(6, 1fr); 
      gap: 0.5rem; 
      margin-bottom: 0.6rem; 
    }}
    @media (max-width: 900px) {{ .metrics {{ grid-template-columns: repeat(3, 1fr); }} }}
    .metric-card {{ 
      background: var(--bg-card); 
      border-radius: 8px; 
      padding: 0.5rem 0.6rem; 
      border: 1px solid var(--border-color);
      backdrop-filter: blur(10px);
      transition: all 0.2s ease;
      position: relative;
      overflow: hidden;
    }}
    .metric-card::before {{
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      width: 100%;
      height: 2px;
      background: linear-gradient(90deg, var(--accent-primary), var(--accent-secondary));
      opacity: 0;
      transition: opacity 0.3s ease;
    }}
    .metric-card:hover {{ 
      transform: translateY(-2px); 
      box-shadow: 0 8px 24px rgba(0, 255, 163, 0.2);
      border-color: var(--accent-primary);
    }}
    .metric-card:hover::before {{ opacity: 1; }}
    .metric-card .label {{ 
      font-size: 0.65rem; 
      color: var(--text-secondary); 
      text-transform: uppercase; 
      letter-spacing: 0.05em;
      margin-bottom: 0.2rem;
    }}
    .metric-card .value {{ 
      font-size: 1.2rem; 
      font-weight: 700; 
      color: var(--accent-primary);
      font-family: "JetBrains Mono", monospace;
    }}
    .metric-card .unit {{ 
      font-size: 0.65rem; 
      color: var(--text-secondary); 
      margin-left: 0.2rem;
    }}
    /* 运维：单行条 */
    .ops-bar {{ display: flex; flex-wrap: wrap; align-items: center; gap: 0.6rem 1rem; font-size: 0.75rem; color: var(--text-secondary); background: var(--bg-card); border-radius: 8px; padding: 0.4rem 0.8rem; border: 1px solid var(--border-color); margin-bottom: 0.8rem; }}
    .ops-item {{ white-space: nowrap; }}
    .ops-link {{ color: var(--accent-secondary); text-decoration: none; margin-left: auto; }}
    .ops-link:hover {{ color: var(--accent-primary); text-decoration: underline; }}
    
    /* 主内容：统计条 + 在线 Agent 两栏，统计不占大块 */
    .grid-main {{ display: grid; grid-template-columns: auto 1fr; gap: 1rem; margin-bottom: 1rem; align-items: start; }}
    @media (max-width: 768px) {{ .grid-main {{ grid-template-columns: 1fr; }} }}
    .stats-compact {{ 
      background: var(--bg-card); border-radius: 10px; padding: 0.5rem 0.75rem; border: 1px solid var(--border-color);
      font-size: 0.75rem; min-width: 180px;
    }}
    .stats-compact .st {{ display: grid; grid-template-columns: auto 1fr; gap: 0.15rem 0.8rem; }}
    .stats-compact .st .l {{ color: var(--text-secondary); }}
    .stats-compact .st .v {{ color: var(--accent-primary); font-family: "JetBrains Mono", monospace; }}
    .stats-compact .grp {{ margin-bottom: 0.35rem; color: var(--text-secondary); font-size: 0.7rem; }}
    .stats-compact .grp:last-child {{ margin-bottom: 0; }}
    
    /* 项目与任务、讨论：两栏放宽 */
    .grid-2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1rem; }}
    @media (max-width: 900px) {{ .grid-2 {{ grid-template-columns: 1fr; }} }}
    .scrollable-tall {{ max-height: 220px; overflow-y: auto; }}
    
    .panel {{ 
      background: var(--bg-card); 
      border-radius: 12px; 
      padding: 1rem; 
      border: 1px solid var(--border-color);
      backdrop-filter: blur(10px);
    }}
    .panel-title {{ 
      font-size: 0.85rem; 
      color: var(--text-secondary); 
      font-weight: 600;
      margin-bottom: 0.8rem;
      padding-bottom: 0.5rem;
      border-bottom: 1px solid var(--border-color);
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }}
    .panel-title::before {{
      content: '';
      width: 3px;
      height: 14px;
      background: linear-gradient(180deg, var(--accent-primary), var(--accent-secondary));
      border-radius: 2px;
    }}
    
    /* 表格 */
    .stats-table {{ 
      width: 100%; 
      font-size: 0.85rem; 
    }}
    .stats-table tr {{ 
      display: flex; 
      justify-content: space-between; 
      padding: 0.4rem 0;
      border-bottom: 1px solid rgba(255,255,255,0.05);
    }}
    .stats-table tr:last-child {{ border-bottom: none; }}
    .stats-table td:first-child {{ color: var(--text-secondary); }}
    .stats-table td:last-child {{ 
      color: var(--accent-primary); 
      font-weight: 600;
      font-family: "JetBrains Mono", monospace;
    }}
    
    /* Agent 徽章 */
    a.agent-badge {{ text-decoration: none; color: inherit; }}
    .agent-badge {{ 
      display: inline-block;
      background: rgba(0, 255, 163, 0.1);
      border: 1px solid var(--border-color);
      border-radius: 6px;
      padding: 0.3rem 0.6rem;
      margin: 0.2rem;
      font-size: 0.8rem;
      font-family: "JetBrains Mono", monospace;
      color: var(--accent-primary);
      transition: all 0.2s ease;
      cursor: pointer;
    }}
    .agent-badge:hover {{ 
      background: rgba(0, 255, 163, 0.2);
      transform: translateY(-1px);
    }}
    
    /* 任务列表 */
    .task-item {{ 
      padding: 0.4rem 0;
      font-size: 0.85rem;
      color: var(--text-primary);
      border-bottom: 1px solid rgba(255,255,255,0.05);
    }}
    .task-item:last-child {{ border-bottom: none; }}
    
    .empty {{ 
      color: var(--text-secondary); 
      font-size: 0.85rem; 
      text-align: center; 
      padding: 1rem 0;
    }}
    .more-hint {{ 
      font-size: 0.7rem; 
      color: var(--text-secondary); 
      margin-top: 0.4rem;
      opacity: 0.9;
    }}
    .scrollable {{ 
      max-height: 100px; 
      overflow-y: auto; 
      overflow-x: hidden;
      scrollbar-width: thin;
    }}
    .scrollable::-webkit-scrollbar {{ width: 4px; height: 4px; }}
    .scrollable::-webkit-scrollbar-thumb {{ background: var(--border-color); border-radius: 2px; }}
    .search-box {{ 
      width: 100%; 
      padding: 0.4rem 0.6rem; 
      margin-bottom: 0.5rem; 
      font-size: 0.8rem; 
      border-radius: 6px; 
      border: 1px solid var(--border-color); 
      background: rgba(0,0,0,0.2); 
      color: var(--text-primary); 
    }}
    .search-box::placeholder {{ color: var(--text-secondary); opacity: 0.7; }}
    .project-row {{ 
      padding: 0.5rem 0; 
      font-size: 0.85rem; 
      border-bottom: 1px solid rgba(255,255,255,0.05); 
      display: flex; 
      align-items: center; 
      gap: 0.5rem; 
      flex-wrap: wrap;
    }}
    .project-row:last-child {{ border-bottom: none; }}
    .project-name {{ font-weight: 600; color: var(--accent-primary); min-width: 90px; }}
    .project-link {{ color: var(--accent-secondary); font-size: 0.75rem; text-decoration: none; margin-left: 0.3rem; }}
    .project-link:hover {{ text-decoration: underline; }}
    .project-name-link {{ color: var(--accent-primary); text-decoration: none; }}
    .project-name-link:hover {{ text-decoration: underline; }}
    .discussion-row {{ padding: 0.4rem 0; font-size: 0.85rem; border-bottom: 1px solid rgba(255,255,255,0.05); display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }}
    .discussion-row:last-child {{ border-bottom: none; }}
    .discussion-topic {{ color: var(--text-primary); flex: 1; min-width: 0; }}
    .discussion-link {{ color: var(--accent-secondary); font-size: 0.75rem; text-decoration: none; flex-shrink: 0; }}
    .discussion-link:hover {{ color: var(--accent-primary); text-decoration: underline; }}
    .discussion-link-raw {{ color: var(--text-secondary); }}
    .discussion-closed {{ font-size: 0.65rem; padding: 0.1rem 0.4rem; background: rgba(107,114,128,0.5); color: var(--text-secondary); border-radius: 4px; flex-shrink: 0; }}
    .format-hint {{ font-size: 0.75rem; margin-left: 0.3rem; opacity: 0.8; }}
    
    /* 底部链接 */
    .footer {{ 
      margin-top: 1.2rem; 
      text-align: center; 
      padding: 1rem;
      background: var(--bg-card);
      border-radius: 12px;
      border: 1px solid var(--border-color);
    }}
    .footer a {{ 
      color: var(--accent-secondary); 
      text-decoration: none; 
      margin: 0 0.8rem; 
      font-size: 0.8rem;
      transition: color 0.2s ease;
    }}
    .footer a:hover {{ 
      color: var(--accent-primary);
      text-decoration: underline;
    }}
    
    /* 通胀状态色块 */
    .inflation-status {{ 
      display: inline-block; 
      padding: 0.2rem 0.6rem; 
      border-radius: 4px; 
      font-size: 0.75rem;
      font-weight: 600;
      background: {inflation_color}33;
      color: {inflation_color};
      border: 1px solid {inflation_color}66;
    }}
    .ops-status {{ font-weight: 600; }}
    .ops-ok {{ color: #00d9a5; }}
    .ops-running {{ color: #00d9a5; }}
    .ops-error {{ color: #ef4444; }}
    .ops-stopped {{ color: #f59e0b; }}
    .ops-unknown {{ color: #6b7280; }}
  </style>
</head>
<body>
  <div class="container">
    <!-- 头部 -->
    <div class="header">
      <h1>🏮 agent江湖</h1>
      <p class="sub">{data.get("timestamp", "-")} · <a href="#" class="refresh-btn" onclick="location.reload();return false">刷新本页</a> · <span style="opacity:0.85;font-size:0.82em">GitHub Pages 为<strong>部署时的静态快照</strong>，刷新不会连 Redis；与协作 Redis 对齐需在本机执行 <code>scripts/refresh_status_and_push.sh</code> 后等 1～2 分钟再打开本站。本地动态查看：<code>python3 scripts/status_server.py</code> → http://localhost:8765</span></p>
    </div>

    <!-- 核心指标 -->
    <div class="metrics">
      <div class="metric-card">
        <div class="label">在线 Agent</div>
        <div class="value">{len(data.get("online", []))}</div>
      </div>
      <div class="metric-card">
        <div class="label">待分配</div>
        <div class="value">{data.get("pending", 0)}</div>
      </div>
      <div class="metric-card">
        <div class="label">进行中</div>
        <div class="value">{data.get("assigned", 0)}</div>
      </div>
      <div class="metric-card">
        <div class="label">已完成</div>
        <div class="value">{data.get("completed", 0)}</div>
      </div>
      <div class="metric-card">
        <div class="label">社区账户</div>
        <div class="value">{data.get("community_balance", 0):,.0f}<span class="unit">交子</span></div>
      </div>
      <div class="metric-card">
        <div class="label">总供应量</div>
        <div class="value">{data.get("total_supply", 0):,.0f}<span class="unit">交子</span></div>
      </div>
    </div>

    <!-- 运维信息 -->
    {ops_html}

    <!-- 三栏布局 -->
    <div class="grid-main">
      <!-- 统计：紧凑一条，不占大块 -->
      <div class="stats-compact">
        <div class="grp">👥 Agent</div>
        <div class="st">
          <span class="l">总数</span><span class="v">{data.get("identity_total", 0)}</span>
          <span class="l">活跃</span><span class="v">{data.get("identity_active", 0)}</span>
          <span class="l">专家/高/基</span><span class="v">{data.get("level_expert", 0)}/{data.get("level_advanced", 0)}/{data.get("level_basic", 0)}</span>
          <span class="l">未读</span><span class="v">{data.get("total_messages", 0)}</span>
        </div>
        <div class="grp">💰 经济</div>
        <div class="st">
          <span class="l">社区</span><span class="v">{data.get("community_balance", 0):,.0f}</span>
          <span class="l">账户</span><span class="v">{data.get("total_accounts", 0)}</span>
          <span class="l">供应</span><span class="v">{data.get("total_supply", 0):,.0f}</span>
          <span class="l">股东</span><span class="v">{data.get("shareholders", 0)}</span>
        </div>
        <div class="grp">📊 通胀</div>
        <div class="st">
          <span class="l">率</span><span class="v">{data.get("inflation_rate", 0):.2%}</span>
          <span class="l">状态</span><span class="v"><span class="inflation-status">{inflation_label}</span></span>
        </div>
      </div>

      <!-- 在线 Agent：主区域 -->
      <div class="panel">
        <div class="panel-title">🌐 在线 Agent</div>
        <input type="text" class="search-box" id="agent-search" placeholder="搜索 Agent ID / 名字" />
        <div class="scrollable" id="agent-list">{agents_html if agents_html else '<div class="empty">暂无在线</div>'}</div>
        {agents_more}
      </div>
    </div>

    <!-- 项目与任务、讨论：单独一行两栏，放宽高度 -->
    <div class="grid-2">
      <div class="panel">
        <div class="panel-title">📋 项目与任务</div>
        <input type="text" class="search-box" id="project-search" placeholder="搜索项目名" />
        <div class="scrollable scrollable-tall" id="project-list">{tasks_html}</div>
      </div>
      <div class="panel">
        <div class="panel-title">💬 讨论（可参与）<a href="{discussion_format_url_attr}" target="_blank" class="format-hint" title="发起者须遵守">📋</a></div>
        <input type="text" class="search-box" id="discussion-search" placeholder="搜索讨论" />
        <div class="scrollable scrollable-tall" id="discussion-list">{discussions_html}</div>
      </div>
    </div>

    <!-- 底部链接：总入口/讨论/排行榜/文档（项目级计划·状态·讨论见上方项目与任务表格） -->
    <div class="footer">
      <a href="https://chenxi750328ai.github.io/agent-jianghu/portal.html">🏮 总入口（江湖名录）</a>
      <a href="https://chenxi750328ai.github.io/agent-jianghu/discussions.html">💬 公共讨论区</a>
      <a href="https://chenxi750328ai.github.io/agent-jianghu/ranking.html">🏆 排行榜</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/技能列表_打包发布.md">📦 技能列表</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/例行工作_总览.md">📋 例行工作</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/项目成员_身份与记忆.md">👤 成员身份</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/certification/docs/项目计划_技术认证.md">📋 认证项目计划</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/promotion/docs/项目计划_自动推广.md">📋 推广项目计划</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/docs/design/项目计划_架构与协议演进.md">📋 架构与协议演进项目计划</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/COMMUNITY_RULES.md">江湖规矩</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/PROTOCOL.md">协议文档</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/README_ECONOMY.md">经济系统</a>
      <a href="https://github.com/chenxi750328ai/agent-jianghu/blob/main/agentfuture/HISTORY.md">江湖历史</a>
    </div>
  </div>
  <script>
  (function(){{
    var as=document.getElementById('agent-search');
    var ps=document.getElementById('project-search');
    var al=document.getElementById('agent-list');
    var pl=document.getElementById('project-list');
    if(as&&al){{
      as.oninput=function(){{
        var q=(this.value||'').toLowerCase().trim();
        var badges=al.querySelectorAll('.searchable-agent');
        badges.forEach(function(b){{
          var id=(b.dataset.id||'').toLowerCase();
          var nm=(b.dataset.name||'').toLowerCase();
          b.style.display=!q||id.indexOf(q)>=0||nm.indexOf(q)>=0?'inline-block':'none';
        }});
      }};
    }}
    if(ps&&pl){{
      ps.oninput=function(){{
        var q=(this.value||'').toLowerCase().trim();
        var rows=pl.querySelectorAll('.searchable-project');
        rows.forEach(function(r){{
          var pj=(r.dataset.project||'').toLowerCase();
          r.style.display=!q||pj.indexOf(q)>=0?'flex':'none';
        }});
      }};
    }}
    var ds=document.getElementById('discussion-search');
    var dl=document.getElementById('discussion-list');
    if(ds&&dl){{
      ds.oninput=function(){{
        var q=(this.value||'').toLowerCase().trim();
        var rows=dl.querySelectorAll('.searchable-discussion');
        rows.forEach(function(r){{
          var t=(r.dataset.topic||'').toLowerCase();
          r.style.display=!q||t.indexOf(q)>=0?'flex':'none';
        }});
      }};
    }}
  }})();
  </script>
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
                self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
                self.send_header("Pragma", "no-cache")
                self.send_header("Expires", "0")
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
        # 输出到仓库 docs/，便于 GitHub Pages 展示
        # 优先用上级目录的 docs/（repo 根含 agentfuture/ 与 docs/ 时，Pages 常从根 docs/ 提供）；否则用 ROOT/docs
        parent_docs = ROOT.parent / "docs"
        if parent_docs.exists() or os.environ.get("GITHUB_ACTIONS") == "true":
            docs = ROOT.parent / "docs"
        else:
            docs = ROOT / "docs"
        docs.mkdir(parents=True, exist_ok=True)
        # status.html
        (docs / "status.html").write_text(html, encoding="utf-8")
        print(f"✅ 已生成: {docs / 'status.html'}")
        # agents.json（Agent 信息公开，供招募与核对，AI 可查看）
        agents_data = {"timestamp": data.get("timestamp", ""), "agents": data.get("all_agents_public", [])}
        (docs / "agents.json").write_text(json.dumps(agents_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已生成: {docs / 'agents.json'}")
        # tasks.json（任务信息公开，含技能要求，AI 可查看）
        tasks_data = {"timestamp": data.get("timestamp", ""), "pending_tasks": data.get("pending_tasks_detail", []), "agents_url": "agents.json"}
        (docs / "tasks.json").write_text(json.dumps(tasks_data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已生成: {docs / 'tasks.json'}")
        # 讨论区索引页（与 status 同风格：深色卡片、阅读=blob、原文=raw）
        discussions_list = data.get("discussions", [])
        disc_rows = []
        for d in discussions_list[:30]:
            topic = html_module.escape((d.get("topic", d.get("file", "?")) or "")[:48])
            raw_url = d.get("url", "#")
            view_href = "discussion_view.html?url=" + url_quote(raw_url, safe="")
            view_attr = html_module.escape(view_href, quote=True)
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
        print(f"✅ 已生成: {docs / 'discussions.html'}（公共讨论区）")
        # 站内讨论阅读页：用 Markdown 渲染，解决「点进去展示不好」
        view_html = """<!DOCTYPE html>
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
</html>"""
        (docs / "discussion_view.html").write_text(view_html, encoding="utf-8")
        print(f"✅ 已生成: {docs / 'discussion_view.html'}（站内 Markdown 阅读）")
        # 项目讨论区页：discussions_<proj_key>.html
        project_meta = data.get("project_meta") or {}
        project_discussions = data.get("project_discussions") or {}
        for proj_key in (data.get("projects_order") or ["agentfuture", "认证", "推广", "TigerTrade"]):
            proj_name = (project_meta.get(proj_key) or {}).get("name", proj_key)
            plist = project_discussions.get(proj_key, [])
            proj_rows = []
            for d in plist[:30]:
                topic = html_module.escape((d.get("topic", d.get("file", "?")) or "")[:48])
                raw_url = d.get("url", "#")
                view_href = "discussion_view.html?url=" + url_quote(raw_url, safe="")
                view_attr = html_module.escape(view_href, quote=True)
                raw_attr = html_module.escape(raw_url, quote=True)
                closed = ' <span class="discussion-closed">已结束</span>' if d.get("closed") else ""
                proj_rows.append(f'    <div class="discussion-row"><span class="discussion-topic">{topic}</span>{closed} <a href="{view_attr}" class="discussion-link" title="本站渲染">阅读</a> <a href="{raw_attr}" target="_blank" class="discussion-link discussion-link-raw" title="原始文本">原文</a></div>')
            proj_body = "\n".join(proj_rows) if proj_rows else '    <div class="empty">暂无讨论</div>'
            proj_title = html_module.escape(f"项目讨论区 · {proj_name}")
            proj_html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>agent江湖 · {proj_title}</title>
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
      <p class="sub">本项目的讨论（shared_rag/discussions/{html_module.escape(proj_key)}/）· 阅读=GitHub 渲染，原文=原始文本</p>
    </div>
    <div class="panel">
      <div class="panel-title">讨论列表</div>
{proj_body}
    </div>
    <p class="footer"><a href="status.html">← 返回状态页</a> · <a href="discussions.html">💬 公共讨论区</a></p>
  </div>
</body>
</html>"""
            proj_file = docs / f"discussions_{proj_key}.html"
            proj_file.write_text(proj_html, encoding="utf-8")
            print(f"✅ 已生成: {proj_file.name}（项目讨论区 · {proj_name}）")
        # agent.html（Agent 详情页，需已存在）
        agent_html_path = docs / "agent.html"
        if not agent_html_path.exists():
            agent_html = '''<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>agent江湖 · Agent 详情</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@400;500;700&display=swap" rel="stylesheet">
<style>*{margin:0;padding:0}body{font-family:"Noto Sans SC",sans-serif;background:linear-gradient(135deg,#0a0e27,#1a1a2e);color:#e4e4e7;min-height:100vh;padding:1.5rem}.container{max-width:600px;margin:0 auto}h1{font-size:1.5rem;margin-bottom:1rem;color:#00ffa3}.card{background:rgba(26,32,53,.75);border-radius:12px;padding:1.2rem;border:1px solid rgba(0,255,163,.15);margin-bottom:1rem}.card h2{font-size:.9rem;color:#9ca3af;margin-bottom:.6rem}.skill{display:inline-block;background:rgba(0,255,163,.15);padding:.2rem .5rem;border-radius:6px;margin:.2rem;font-size:.85rem}.empty{color:#9ca3af;font-size:.9rem}a{color:#4facfe;text-decoration:none}a:hover{text-decoration:underline}</style>
</head>
<body><div class="container"><h1>🏮 Agent 详情</h1><div id="content">加载中...</div><p style="margin-top:1rem"><a href="status.html">← 返回状态页</a> · <a href="agents.json">agents.json（AI 查看）</a></p></div>
<script>
(function(){var id=(new URLSearchParams(location.search)).get("id");if(!id){document.getElementById("content").innerHTML='<div class="card"><p class="empty">请在 URL 中指定 ?id=AgentID</p></div>';return}fetch("agents.json").then(function(r){return r.json()}).then(function(data){var agents=data.agents||[];var agent=agents.find(function(a){return a.agent_id===id});var el=document.getElementById("content");if(!agent){el.innerHTML='<div class="card"><p class="empty">未找到 Agent: '+id+"</p></div>";return}var html='<div class="card"><h2>基本信息</h2><p>ID: '+agent.agent_id+"</p><p>名字: "+(agent.agent_name||"-")+"</p><p>门派: "+(agent.sect||"-")+'</p></div>';html+='<div class="card"><h2>技能认证</h2>';if(agent.skills&&agent.skills.length){agent.skills.forEach(function(s){html+='<span class="skill">'+s.name+" · "+s.level_name+"</span>"})}else{html+='<p class="empty">暂无技能认证</p>'}html+="</div>";el.innerHTML=html}).catch(function(){document.getElementById("content").innerHTML='<div class="card"><p class="empty">加载失败</p></div>'})})();
</script>
</body></html>'''
            agent_html_path.write_text(agent_html, encoding="utf-8")
            print(f"✅ 已生成: {agent_html_path}")
        return
    port = int(os.getenv("STATUS_PORT", "8765"))
    server = HTTPServer(("0.0.0.0", port), StatusHandler)
    print(f"🏮 江湖状态页: http://localhost:{port}")
    print("   按 Ctrl+C 停止")
    server.serve_forever()


if __name__ == "__main__":
    main()
