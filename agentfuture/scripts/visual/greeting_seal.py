#!/usr/bin/env python3
"""用江湖语 v6.0（篆文字符）打招呼，并可生成篆体图片。"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from jianghu_language_v6 import jianghu_lang_v6

def main():
    p = jianghu_lang_v6.generate_vector_protocol("发送", "消息", {"招呼": 1})
    print("【江湖语 v6.0 篆文 打招呼】")
    print()
    print("紧凑显示:", p["compact"])
    print()
    print("可视化显示（篆文字符，可用崇羲篆体等字体查看）:")
    print(p["visualization"])
    print()
    out = jianghu_lang_v6.render_seal_image(p)
    if out:
        print("已生成篆文图片:", out)
    else:
        print("未检测到篆体字体，未生成图片。")
        print("将崇羲篆体 TTF 放入 agentfuture/fonts/ 并命名为 ChongxiSeal.ttf 后可生成。")

if __name__ == "__main__":
    main()
