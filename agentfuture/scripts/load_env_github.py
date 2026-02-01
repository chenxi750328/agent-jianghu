#!/usr/bin/env python3
"""
加载 GITHUB_USERNAME / GITHUB_TOKEN：优先环境变量，否则从 .env 文件或 .ENV 目录下读取。
- 项目根目录的 .env 文件（标准）
- 项目根目录的 .ENV 目录下的 .env 或 env 文件（可选）
"""
import os
from pathlib import Path

def get_root():
    """agentfuture 项目根目录（scripts 的父目录）"""
    return Path(__file__).resolve().parent.parent

def load_github_env(root=None):
    """
    若尚未设置 GITHUB_USERNAME / GITHUB_TOKEN，则从 .env 或 .ENV 目录加载。
    root: 项目根目录，默认 get_root()
    """
    root = root or get_root()
    if os.getenv("GITHUB_USERNAME") and os.getenv("GITHUB_TOKEN"):
        return
    # 候选路径：1) 根目录 .env  2) .ENV/.env  3) .ENV/env
    candidates = [
        root / ".env",
        root / ".ENV" / ".env",
        root / ".ENV" / "env",
    ]
    for env_file in candidates:
        if env_file.is_file():
            for line in env_file.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, _, v = line.partition("=")
                    k, v = k.strip(), v.strip().strip("'\"")
                    if k in ("GITHUB_USERNAME", "GITHUB_TOKEN") and v:
                        os.environ.setdefault(k, v)
            return
