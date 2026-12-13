"""CI 提交内的纯函数测试。不依赖 fastapi。

agentfuture_root() 必须指回本仓库根，而不是另一份检出。
"""
from pathlib import Path

from services.jianghu_hub.identity_bridge import agentfuture_root


def test_agentfuture_root_is_this_commit():
    root = agentfuture_root()
    assert (root / "services" / "jianghu_hub" / "identity_bridge.py").is_file()
    assert root == Path(__file__).resolve().parents[2]
