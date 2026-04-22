"""
在 Hub 进程内加载仓库根下的 identity_system（与 management_tools 注册链一致）。

要求：uvicorn 的 --app-dir 为 **agentfuture 仓库根**（含 identity_system.py、.data/ 可写）。
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_agentfuture_root: Path | None = None


def agentfuture_root() -> Path:
    global _agentfuture_root
    if _agentfuture_root is None:
        # 本文件: agentfuture/services/jianghu_hub/identity_bridge.py
        _agentfuture_root = Path(__file__).resolve().parent.parent.parent
    return _agentfuture_root


def ensure_sys_path() -> None:
    root = str(agentfuture_root())
    if root not in sys.path:
        sys.path.insert(0, root)


def get_identity_system() -> Any:
    """返回 identity_system 单例；导入失败则抛 RuntimeError。"""
    ensure_sys_path()
    try:
        from identity_system import identity_system as _ids
    except ImportError as e:
        raise RuntimeError(
            "无法加载 identity_system：请确认 Hub 在 agentfuture 根目录启动（uvicorn --app-dir <repo根>），"
            "且已安装 identity 相关依赖。"
        ) from e
    return _ids
