#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从三份项目计划中抽取分到陈正落（盟主/Leader/Auto）的任务，刷新 项目计划_陈正落待办.md 的「二、三、四」节。
用法：在 agentfuture 根目录运行 python3 scripts/refresh_chenlaoling_plan_todos.py
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "shared_rag" / "private" / "陈正落" / "项目计划_陈正落待办.md"

PLANS = [
    ("架构与协议演进", ROOT / "docs" / "design" / "项目计划_架构与协议演进.md"),
    ("技术认证", ROOT / "certification" / "docs" / "项目计划_技术认证.md"),
    ("自动推广", ROOT / "promotion" / "docs" / "项目计划_自动推广.md"),
]

# 责任者列包含以下任一即视为陈正落的活
RESPONSIBLE_PAT = re.compile(r"盟主|Leader|Auto|陈正落", re.I)


def parse_md_table_for_tasks(path: Path):
    """解析 md 文件中的任务表（表头含 任务项、责任者），返回 (任务项, 计划时间, 进展, 备注) 列表，仅保留责任者匹配的行。"""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    rows = []
    in_task_table = False
    col_count = 0
    for line in lines:
        if "|" not in line:
            in_task_table = False
            continue
        parts = line.split("|")
        cells = [p.strip() for p in parts][1:-1]  # 去掉首尾空（leading/trailing |）
        if not cells:
            continue
        if "任务项" in cells and "责任者" in cells:
            in_task_table = True
            col_count = len(cells)
            continue
        if in_task_table and len(cells) >= 4:
            if cells[0].strip().startswith("-"):
                continue
            task_name = cells[0]
            responsible = cells[1] if len(cells) > 1 else ""
            start_time = cells[2] if len(cells) > 2 else ""
            end_time = cells[3] if len(cells) > 3 else ""
            progress = cells[8] if len(cells) > 8 else "—"
            remark = cells[9] if len(cells) > 9 else ""
            if RESPONSIBLE_PAT.search(responsible):
                plan_time = f"{start_time}～{end_time}" if end_time and end_time != "—" else start_time
                rows.append((task_name, plan_time, progress or "—", remark or ""))
    return rows


def build_section(name: str, rows: list) -> str:
    if not rows:
        return f"## {name}\n\n（暂无待办或解析未命中）\n\n"
    lines = [
        f"## {name}",
        "",
        "| 任务项 | 计划时间 | 进展 | 备注 |",
        "|--------|----------|------|------|",
    ]
    for task, plan_time, progress, remark in rows:
        # 表格内 | 会破坏格式，替换为全角或去掉
        task_s = task.replace("|", "｜")
        remark_s = (remark or "").replace("|", "｜")[:80]
        lines.append(f"| {task_s} | {plan_time} | {progress} | {remark_s} |")
    lines.extend(["", ""])
    return "\n".join(lines)


def main():
    out_dir = OUT_FILE.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    header = """# 项目计划 · 陈正落待办（每日刷新）

> **用途**：从三份项目计划中汇总分到陈正落（盟主/Leader/认证 Leader/推广 Leader）的条目，供每日例行先读并按优先级推进。**每日刷新** = 本会话开始或每日例行时读本文并核对下方来源计划是否有更新，必要时手工同步或运行 `scripts/refresh_chenlaoling_plan_todos.py`。

---

## 一、来源计划

| 计划 | 路径 | 陈正落角色 |
|------|------|------------|
| 架构与协议演进 | [项目计划_架构与协议演进.md](../../docs/design/项目计划_架构与协议演进.md) | 盟主/Leader（代盟主、江湖项目 Leader） |
| 技术认证 | [项目计划_技术认证.md](../../certification/docs/项目计划_技术认证.md) | 认证项目 Leader（计划内写 Auto） |
| 自动推广 | [项目计划_自动推广.md](../../promotion/docs/项目计划_自动推广.md) | 推广项目 Leader（计划内写 Auto/盟主） |

---

"""

    footer = """
## 五、每日例行约定

- **每天**：恢复身份或开始当日例行时，**先读本文**，再从「二、三、四」中选 1～3 项与本日可支配时间匹配的任务推进；有进展则回写对应项目计划中的「进展」「实际完成时间」列。
- **刷新**：若三份计划有更新（新任务、责任者调整、时间变更），在本文件对应节补全或修正；或运行 `scripts/refresh_chenlaoling_plan_todos.py` 从计划表重新生成本文二、三、四节。

---

*本文件二、三、四节由 scripts/refresh_chenlaoling_plan_todos.py 从项目计划自动生成；一、五节固定。*
"""

    section_titles = ["二、架构与协议演进 · 陈正落待办", "三、技术认证 · 陈正落待办", "四、自动推广 · 陈正落待办"]
    body = ""
    for i, (_, path) in enumerate(PLANS):
        rows = parse_md_table_for_tasks(path)
        body += build_section(section_titles[i], rows)
    OUT_FILE.write_text(header + body + footer, encoding="utf-8")
    print("已刷新:", OUT_FILE)


if __name__ == "__main__":
    main()
