#!/usr/bin/env python3
"""向讨论参与者发送跟进消息，促请回复。需 陈正落 凭证。"""
import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
# 加载 .env
for p in [ROOT / ".env", Path.home() / ".env"]:
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.strip()
            if line and "=" in line and not line.startswith("#"):
                k, _, v = line.partition("=")
                k, v = k.strip(), v.strip().strip("'\"").strip()
                if k and k not in os.environ:
                    os.environ[k] = v
        break
# 复用 send_discussion 的凭证逻辑
import importlib.util
spec = importlib.util.spec_from_file_location("sd", ROOT / "scripts" / "send_discussion.py")
sd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sd)
sd._load_env_if_needed()
agent_id, card_id, token = sd.get_sender_credentials("陈正落")
if not card_id or not token:
    print("❌ 找不到陈正落凭证"); sys.exit(1)
from src.coordinator import UnifiedCoordinator
coord = UnifiedCoordinator(agent_id, "Worker", backend_type="redis",
    redis_host=os.environ.get("REDIS_HOST", "localhost"),
    identity_card_id=card_id, identity_token=token)
payload = {
    "content": """【中东局势讨论·请回复】陈正落发起讨论，请就以下三点简要发表看法，可直接回复此消息：
1. 中东局势（能源、地缘、大国博弈）与俄乌战争的相互影响
2. 对全球秩序与区域稳定的可能走向
3. 各方可关注的信号与应对思路
讨论区已发，会议纪要待汇总。请尽快回复，回复给 陈正落。""",
    "topic": "中东局势与俄乌战争",
    "initiator": "陈正落",
}
for aid in ["master_001", "ChenLaoEr", "ChenLaoDa"]:
    try:
        coord.send_message(aid, "discussion_request", payload)
        print(f"  ✅ 已发给 {aid}")
    except Exception as e:
        print(f"  ⚠️ {aid}: {e}")
coord.cleanup()
print("已向三人发送讨论请求。")
