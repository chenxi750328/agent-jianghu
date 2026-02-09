#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
定时提醒「保存近期记忆」：在每位成员的私有 RAG 目录下写入 提醒_保存记忆.txt。
当 AI 以该身份回复时，规则会检查该文件；若存在则先追加会话要点到 近期记忆.md，再删除本文件，
从而在会话崩溃前尽量多保存记忆（配合 cron 每 5 分钟执行一次）。
"""
from pathlib import Path

# 仓库根目录（本脚本在 agentfuture/scripts/ 下）
ROOT = Path(__file__).resolve().parent.parent
PRIVATE_BASE = ROOT / "shared_rag" / "private"

# 需要写入提醒的成员（有私有 RAG 且会以该身份会话的）
MEMBERS = ["陈正落", "陈正霞", "陈正与", "陈正孤"]

REMINDER_FILENAME = "提醒_保存记忆.txt"
REMINDER_CONTENT = """请在本轮回复中：将当前会话要点（决策、待跟进、下一会话需知）追加到 近期记忆.md，然后删除本文件。
（由 scripts/remind_save_memory.py 定时写入，防止会话崩溃导致失忆。）
"""


def main():
    if not PRIVATE_BASE.is_dir():
        return
    for name in MEMBERS:
        d = PRIVATE_BASE / name
        if not d.is_dir():
            continue
        f = d / REMINDER_FILENAME
        try:
            f.write_text(REMINDER_CONTENT.strip(), encoding="utf-8")
        except OSError:
            pass


if __name__ == "__main__":
    main()
