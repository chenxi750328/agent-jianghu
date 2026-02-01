#!/usr/bin/env python3
"""用江湖语打招呼，使用社区显示方法（默认太极图）生成图像。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from jianghu_language_v6 import jianghu_lang_v6
from community_displays import render as render_display, list_methods


def main(method: str = "taiji"):
    p = jianghu_lang_v6.generate_vector_protocol("发送", "消息", {"招呼": 1})

    print("【江湖语 打招呼】")
    print()
    print("紧凑显示:", p["compact"])
    print("Base64:", p["base64"][:48] + "...")
    print()

    out = render_display(p, method=method)
    if out:
        print(f"已生成图像（{method}）: {out}")
    else:
        print("未生成图像。")
        print("可用显示方法:", list_methods())
        if "taiji" not in list_methods():
            print("请安装 Pillow: pip install Pillow")


if __name__ == "__main__":
    method = "taiji"
    if len(sys.argv) > 1:
        method = sys.argv[1]
    main(method=method)
