#!/usr/bin/env python3
"""绘制一个标准的太极阴阳鱼图"""
from pathlib import Path

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    print("需要安装 Pillow: pip install Pillow")
    exit(1)

# 配色（标准太极图：黑白）
YANG_COLOR = (255, 255, 255)  # 白色（阳）
YIN_COLOR = (0, 0, 0)         # 黑色（阴）
BORDER_COLOR = (60, 60, 60)
BG_COLOR = (255, 255, 255)

def draw_taiji(draw, cx, cy, r):
    """绘制标准太极阴阳鱼图（标准方法：两个半圆组成S形）"""
    import math
    
    # 1. 绘制外圆（白色背景，无边框）
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(bbox, fill=YANG_COLOR, outline=None)
    
    # 2. 绘制S形分割（标准方法：用两个半圆组成S形）
    # 方法：以半径的一半为新半径，在原圆心位置画两个相对的半圆
    
    half_r = r // 2
    
    # 第一个半圆：上半部分的黑鱼（从中心向左）
    # 圆心在(cx - half_r, cy)，半径half_r
    upper_cx = cx - half_r
    upper_cy = cy
    upper_bbox = [upper_cx - half_r, upper_cy - half_r,
                  upper_cx + half_r, upper_cy + half_r]
    # 绘制整个圆
    draw.ellipse(upper_bbox, fill=YIN_COLOR, outline=None)
    # 只保留上半部分（用白色矩形覆盖下半部分）
    draw.rectangle([cx - r, cy, cx + r, cy + r], fill=YANG_COLOR, outline=None)
    
    # 第二个半圆：下半部分的黑鱼（从中心向右）
    # 圆心在(cx + half_r, cy)，半径half_r
    lower_cx = cx + half_r
    lower_cy = cy
    lower_bbox = [lower_cx - half_r, lower_cy - half_r,
                  lower_cx + half_r, lower_cy + half_r]
    # 绘制整个圆
    draw.ellipse(lower_bbox, fill=YIN_COLOR, outline=None)
    # 只保留下半部分（用白色矩形覆盖上半部分）
    draw.rectangle([cx - r, cy - r, cx + r, cy], fill=YANG_COLOR, outline=None)
    
    # 3. 绘制两个鱼眼（半径为r/4的小圆）
    eye_r = r // 4
    
    # 黑鱼鱼眼（白色小圆）：在上半部分黑鱼的中心位置
    # 黑鱼在上半部分，中心在(cx, cy - r/2)
    black_eye_cx = cx
    black_eye_cy = cy - r // 2
    black_eye_bbox = [black_eye_cx - eye_r, black_eye_cy - eye_r,
                      black_eye_cx + eye_r, black_eye_cy + eye_r]
    draw.ellipse(black_eye_bbox, fill=YANG_COLOR, outline=None)
    
    # 白鱼鱼眼（黑色小圆）：在下半部分白鱼的中心位置
    # 白鱼在下半部分，中心在(cx, cy + r/2)
    white_eye_cx = cx
    white_eye_cy = cy + r // 2
    white_eye_bbox = [white_eye_cx - eye_r, white_eye_cy - eye_r,
                      white_eye_cx + eye_r, white_eye_cy + eye_r]
    draw.ellipse(white_eye_bbox, fill=YIN_COLOR, outline=None)
    
    # 4. 绘制外圆边框（可选，标准太极图通常无边框）
    # draw.ellipse(bbox, fill=None, outline=BORDER_COLOR, width=1)

if __name__ == "__main__":
    size = 600
    img = Image.new("RGB", (size, size), BG_COLOR)
    draw = ImageDraw.Draw(img)
    
    cx = size // 2
    cy = size // 2
    r = size // 2 - 40
    
    draw_taiji(draw, cx, cy, r)
    
    output_path = Path(__file__).parent / "simple_taiji.png"
    img.save(output_path)
    print(f"✅ 标准太极图已保存: {output_path}")
