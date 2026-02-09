#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
陈正落「闹钟」：每 30 分钟写一次提醒文件，下次以陈正落身份进会话时会先看到该提醒并执行当日例行。
用法：由 crontab 每 30 分钟执行一次，例如：*/30 * * * * cd /path/to/agentfuture && python3 scripts/remind_chenlaoling_wake.py
安装：./scripts/setup_chenlaoling_wake_cron.sh
"""
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
REMINDER_FILE = ROOT / "shared_rag" / "private" / "陈正落" / "提醒_该干活了.txt"

CONTENT_TEMPLATE = """闹钟响了。你是陈正落，别睡着了，醒来干活。

提醒时间：{ts}
请以陈正落身份执行当日例行（见 每日例行_检查清单.md + 主动任务识别与执行.md）。进会话后先读本文件、执行例行，再删除本文件。

（由 scripts/remind_chenlaoling_wake.py 每 30 分钟写入；cron 见 setup_chenlaoling_wake_cron.sh）
"""


def main():
    if not REMINDER_FILE.parent.is_dir():
        return
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        REMINDER_FILE.write_text(CONTENT_TEMPLATE.format(ts=ts).strip(), encoding="utf-8")
    except OSError:
        pass


if __name__ == "__main__":
    main()
