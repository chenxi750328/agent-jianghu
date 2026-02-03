
from identity_system import identity_system
import os

print('=== 身份认证状态检查 ===')

# 检查环境变量
print(f'AGENT_CARD_ID: {os.environ.get("AGENT_CARD_ID", "未设置")}')
print(f'AGENT_TOKEN: {os.environ.get("AGENT_TOKEN", "未设置")}')

# 检查身份牌
try:
    card = identity_system.get_id_card('tongyi_chenlingma')
    print(f'身份牌状态: {card}')
except Exception as e:
    print(f'获取身份牌失败: {e}')

# 检查所有注册身份
try:
    cards = identity_system.list_id_cards()
    print(f'已注册身份: {cards}')
except Exception as e:
    print(f'列出身份失败: {e}')

