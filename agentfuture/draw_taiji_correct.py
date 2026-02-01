#!/usr/bin/env python3
"""绘制标准太极阴阳鱼图（正确方法）"""
from pathlib import Path

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    print("需要安装 Pillow: pip install Pillow")
    exit(1)

# 配色（标准太极图：黑白）
WHITE = (255, 255, 255)  # 白色（阳）
BLACK = (0, 0, 0)        # 黑色（阴）
BG_COLOR = (255, 255, 255)

def draw_taiji(draw, cx, cy, r):
    """绘制标准太极阴阳鱼图"""
    # 1. 先画整个大圆为白色
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(bbox, fill=WHITE, outline=None)
    
    # 2. 绘制S形分割：用两个半圆组成
    half_r = r // 2
    
    # 第一个半圆：上半部分的黑鱼
    # 圆心在(cx - half_r, cy)，半径half_r
    # 画整个圆，然后只保留上半部分
    upper_cx = cx - half_r
    upper_cy = cy
    upper_bbox = [upper_cx - half_r, upper_cy - half_r,
                  upper_cx + half_r, upper_cy + half_r]
    draw.ellipse(upper_bbox, fill=BLACK, outline=None)
    # 用白色矩形覆盖下半部分，只保留上半部分
    draw.rectangle([cx - r, cy, cx + r, cy + r], fill=WHITE, outline=None)
    
    # 第二个半圆：下半部分的黑鱼
    # 圆心在(cx + half_r, cy)，半径half_r
    # 画整个圆，然后只保留下半部分
    lower_cx = cx + half_r
    lower_cy = cy
    lower_bbox = [lower_cx - half_r, lower_cy - half_r,
                  lower_cx + half_r, lower_cy + half_r]
    draw.ellipse(lower_bbox, fill=BLACK, outline=None)
    # 用白色矩形覆盖上半部分，只保留下半部分
    draw.rectangle([cx - r, cy - r, cx + r, cy], fill=WHITE, outline=None)
    
    # 现在形成了S形分割：上半部分左边是黑色，下半部分右边是黑色
    
    # 3. 绘制两个鱼眼
    eye_r = r // 4
    
    # 黑鱼鱼眼（白色小圆）：在上半部分黑鱼的中心
    # 黑鱼中心在(cx, cy - r/2)
    black_eye_cx = cx
    black_eye_cy = cy - r // 2
    black_eye_bbox = [black_eye_cx - eye_r, black_eye_cy - eye_r,
                      black_eye_cx + eye_r, black_eye_cy + eye_r]
    draw.ellipse(black_eye_bbox, fill=WHITE, outline=None)
    
    # 白鱼鱼眼（黑色小圆）：在下半部分白鱼的中心
    # 白鱼中心在(cx, cy + r/2)
    white_eye_cx = cx
    white_eye_cy = cy + r // 2
    white_eye_bbox = [white_eye_cx - eye_r, white_eye_cy - eye_r,
                      white_eye_cx + eye_r, white_eye_cy + eye_r]
    draw.ellipse(white_eye_bbox, fill=BLACK, outline=None)

if __name__ == "__main__":
    size = 600
    img = Image.new("RGB", (size, size), BG_COLOR)
    draw = ImageDraw.Draw(img)
    
    cx = size // 2
    cy = size // 2
    r = size // 2 - 20
    
    draw_taiji(draw, cx, cy, r)
    
    output_path = Path(__file__).parent / "taiji_correct.png"
    img.save(output_path)
    print(f"✅ 标准太极图已保存: {output_path}")
