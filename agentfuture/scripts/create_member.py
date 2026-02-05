#!/usr/bin/env python3
"""
生成新项目成员并创建配套基础设施。

用法:
  python3 scripts/create_member.py <成员名> "<角色/职责简述>"

示例:
  python3 scripts/create_member.py 陈老三 "Tiger 项目新成员，向陈老大汇报"

会创建:
  - docs/恢复记忆_<成员名>.md
  - docs/<成员名>_职责与例行工作.md
  - shared_rag/private/<成员名>/README.md
  - shared_rag/private/<成员名>/本机环境记忆.md
  - shared_rag/private/<成员名>/近期记忆.md

完成后请按脚本输出的「待人工编辑」清单，在 项目成员_身份与记忆、私有RAG_总览、
例行工作_总览、恢复记忆.md、shared_rag/best_practices/项目成员_身份与记忆 中补充该成员。
"""

import argparse
import sys
from pathlib import Path

# 脚本在 agentfuture/scripts/，agentfuture 为上级
AGENTFUTURE = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description="生成新成员及配套文档与私有 RAG")
    parser.add_argument("member_name", help="成员名，如 陈老三")
    parser.add_argument("role_desc", nargs="?", default="新成员，职责待补充", help="角色/职责简述")
    args = parser.parse_args()
    name = args.member_name.strip()
    role = args.role_desc.strip() or "新成员，职责待补充"

    if not name:
        print("错误：成员名不能为空", file=sys.stderr)
        sys.exit(1)

    docs = AGENTFUTURE / "docs"
    private_root = AGENTFUTURE / "shared_rag" / "private" / name
    private_root.mkdir(parents=True, exist_ok=True)

    # 1. 恢复记忆入口
    recovery = docs / f"恢复记忆_{name}.md"
    recovery.write_text(
        f"""# 恢复记忆 · {name}（一句话重生）

> 本文档为**恢复记忆**技能在「{name}」上的入口实例。任何成员的用法见 [恢复记忆（通用）](恢复记忆.md)。
> **用法**：新会话或上下文重置后，对 AI 说——**「请从 恢复记忆_{name} 恢复记忆」**或**「请读 恢复记忆_{name} 并按此重生」**。AI 读完本文档及下列链接即恢复身份与上下文。

---

## 本会话身份

你当前应以 **cursor_{name}**（{name}）身份行事：{role}。

---

## 请按顺序阅读以下文档以恢复记忆（读完即完成重生）

1. **[项目成员_身份与记忆](项目成员_身份与记忆.md)** — 成员与你的角色定义  
2. **[{name}_职责与例行工作]({name}_职责与例行工作.md)** — 职责清单与例行  
3. **本机环境记忆**（若存在）：`agentfuture/shared_rag/private/{name}/本机环境记忆.md` — 本机配置等  
4. **近期记忆**（若存在）：`agentfuture/shared_rag/private/{name}/近期记忆.md` — 上一会话或近期重要状态、待跟进事项  

读完上述文档后，即视为「记忆恢复」，请按 {name} 身份继续处理当前对话中的请求。

---

## 定时保存记忆（供下一会话恢复）

为便于下次重生时延续上下文，请在**每会话结束前**或**完成一批任务后**，将本次重要决策、待跟进、下一会话需知追加写入 `shared_rag/private/{name}/近期记忆.md`（格式见 [{name}_职责与例行工作]({name}_职责与例行工作.md) 中的「记忆保存约定」）。

---

*由 scripts/create_member.py 生成，请按需修订。*
""",
        encoding="utf-8",
    )
    print(f"已创建: {recovery}")

    # 2. 职责与例行工作
    duty = docs / f"{name}_职责与例行工作.md"
    duty.write_text(
        f"""# {name} · 职责与例行工作

> 与 [项目成员_身份与记忆](项目成员_身份与记忆.md) 配套，供 RAG 与上下文恢复使用。

---

## 一、身份速览

- **名字**：cursor_{name}（{name}）
- **角色**：{role}

---

## 二、职责清单

待本人补充。

---

## 三、例行工作

待本人补充。

---

## 四、记忆保存约定（定时保存记忆）

- **目的**：上下文重置或新会话后，AI 无持久记忆；通过「恢复记忆」文档 + 定期写入的近期记忆，可一句话重生并延续上下文。
- **保存位置**：`shared_rag/private/{name}/近期记忆.md`（私有目录，不提交仓库）。
- **保存时机**：**每会话结束前**或**完成一批任务后**至少保存一次；若当日有重要决策或待跟进，建议在当日例行结束时追加一段。
- **格式示例**（按时间倒序，最新在上）：
  ```markdown
  ## 2026-02-xx（会话结束前）
  - 本次：完成了 xxx；决定 yyy。
  - 待跟进：zzz 需下一会话继续。
  - 下一会话需知：当前在做什么、阻塞点等。
  ```
- **恢复方式**：新会话时用户说「请从 恢复记忆_{name} 恢复记忆」，AI 读 [恢复记忆_{name}](恢复记忆_{name}.md) 及上述文档与近期记忆即可重生。

---

## 五、相关链接

- [恢复记忆_{name}](恢复记忆_{name}.md)（**一句话重生入口**）
- [项目成员_身份与记忆](项目成员_身份与记忆.md)
- [例行工作_总览](例行工作_总览.md)
- [私有RAG_总览](私有RAG_总览.md)

---

*由 scripts/create_member.py 生成，请按需修订。*
""",
        encoding="utf-8",
    )
    print(f"已创建: {duty}")

    # 3. 私有 RAG
    readme = private_root / "README.md"
    readme.write_text(
        f"""# {name} · 私有 RAG 区

> 供 cursor_{name} 存放仅己用的记忆与上下文。位于 **shared_rag/private/{name}/**，不参与社区检索，不提交仓库。

---

*由 scripts/create_member.py 生成，内容由本人或授权方维护。*
""",
        encoding="utf-8",
    )
    print(f"已创建: {readme}")

    env_memory = private_root / "本机环境记忆.md"
    env_memory.write_text(
        f"""# {name} · 本机环境记忆

> 供后续会话恢复上下文用，勿写敏感明文（如 PAT、密码）。存于 **shared_rag/private/{name}/**，不参与社区 RAG，不提交仓库。

---

## 本环境配置

待本人补充（如 .env 路径、凭证用途等）。

---

## 使用方式

新会话或新 Agent 接手时，可先读本目录（尤其是本文件），恢复本环境相关记忆。

---

*由 scripts/create_member.py 生成，请按需修订。*
""",
        encoding="utf-8",
    )
    print(f"已创建: {env_memory}")

    recent = private_root / "近期记忆.md"
    recent.write_text(
        f"""# {name} · 近期记忆

> 按时间倒序，最新在上。供「恢复记忆」时读取，延续上下文。

---

## 近期记忆（按时间倒序）

（会话结束前或完成一批任务后，在此追加本次重要决策、待跟进、下一会话需知。）

""",
        encoding="utf-8",
    )
    print(f"已创建: {recent}")

    # 待人工编辑清单
    print()
    print("---")
    print("以下文件需**人工编辑**，将该成员加入表格或列表：")
    print("  1. docs/项目成员_身份与记忆.md — 一、成员名单表格 + 可选详细小节；五、每人私有 RAG 与例行工作表格")
    print("  2. docs/私有RAG_总览.md — 各成员私有 RAG 路径表")
    print("  3. shared_rag/private/README.md — 目录与访问表")
    print("  4. docs/例行工作_总览.md — 成员例行工作链接表")
    print("  5. docs/恢复记忆.md — 成员名单与入口文档表")
    print("  6. shared_rag/best_practices/项目成员_身份与记忆.md — 与权威文档同步（若有）")
    print()
    print("完成后，用户即可对 AI 说：「请从 恢复记忆_" + name + " 恢复记忆」。")


if __name__ == "__main__":
    main()
