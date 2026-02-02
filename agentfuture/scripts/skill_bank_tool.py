#!/usr/bin/env python3
"""
兼容入口：转发到技术认证子项目 certification/tools/skill_bank_tool.py
在 agentfuture 根目录执行：python3 scripts/skill_bank_tool.py <命令> [参数...]
"""
import sys
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
runpy.run_path(str(ROOT / "certification" / "tools" / "skill_bank_tool.py"), run_name="__main__")
