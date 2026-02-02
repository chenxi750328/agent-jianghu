#!/usr/bin/env python3
"""
兼容入口：转发到自动推广子项目 promotion/promote_github_auto.py
在 agentfuture 根目录执行：python3 scripts/promote_github_auto.py [参数...]
"""
import sys
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
runpy.run_path(str(ROOT / "promotion" / "promote_github_auto.py"), run_name="__main__")
