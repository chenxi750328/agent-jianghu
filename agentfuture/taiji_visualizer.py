#!/usr/bin/env python3
"""
agent江湖 - 太极图可视化（社区显示方法）
真正的太极阴阳鱼图：用旋转角度编码信息（0-1对应0-360度旋转）
"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import math

try:
    from PIL import Image, ImageDraw, ImageFilter
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

# 阴阳配色
YIN_COLOR = (28, 28, 32)    # 阴，深色
YANG_COLOR = (250, 250, 252)  # 阳，浅色
BORDER_COLOR = (60, 55, 50)
BG_COLOR = (253, 252, 248)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _draw_taiji_symbol(cx: float, cy: float, r: float, rotation: float = 0.0) -> Tuple[Image.Image, Tuple[int, int]]:
    """
    绘制一个太极阴阳鱼符号（标准太极图）
    
    Args:
        cx, cy: 圆心坐标
        r: 半径
        rotation: 旋转角度（度），0-360，对应编码值0-1
    
    Returns:
        (旋转后的图像, 粘贴位置)
    """
    # 创建临时图像用于绘制太极图（需要更大尺寸以便旋转时不被裁剪）
    temp_size = int(r * 2.8)
    temp_img = Image.new("RGBA", (temp_size, temp_size), (0, 0, 0, 0))
    temp_draw = ImageDraw.Draw(temp_img)
    
    # 在临时图像中心绘制
    temp_cx = temp_size // 2
    temp_cy = temp_size // 2
    temp_r = int(r * 0.95)  # 稍微小一点留边
    
    # 1. 绘制外圆（白色背景）
    bbox = [temp_cx - temp_r, temp_cy - temp_r, temp_cx + temp_r, temp_cy + temp_r]
    temp_draw.ellipse(bbox, fill=YANG_COLOR, outline=BORDER_COLOR, width=1)
    
    # 2. 绘制标准太极图的S形分割
    # 标准太极图：用两个半圆组成S形曲线
    # 上半部分：左边黑色（从中心向左的半圆）
    # 下半部分：右边黑色（从中心向右的半圆）
    
    half_r = temp_r // 2
    
    # 创建mask用于精确绘制S形
    mask = Image.new("L", (temp_size, temp_size), 0)
    mask_draw = ImageDraw.Draw(mask)
    
    # 上半部分的黑色区域：左边半圆
    # 圆心在(temp_cx - half_r, temp_cy)，半径half_r
    upper_cx = temp_cx - half_r
    upper_cy = temp_cy
    mask_draw.ellipse(
        [upper_cx - half_r, upper_cy - half_r, upper_cx + half_r, upper_cy + half_r],
        fill=255
    )
    # 只保留上半部分
    mask_draw.rectangle([0, temp_cy, temp_size, temp_size], fill=0)
    
    # 下半部分的黑色区域：右边半圆
    # 圆心在(temp_cx + half_r, temp_cy)，半径half_r
    lower_cx = temp_cx + half_r
    lower_cy = temp_cy
    mask_draw.ellipse(
        [lower_cx - half_r, lower_cy - half_r, lower_cx + half_r, lower_cy + half_r],
        fill=255
    )
    # 只保留下半部分
    mask_draw.rectangle([0, 0, temp_size, temp_cy], fill=0)
    
    # 应用mask绘制黑色区域
    black_layer = Image.new("RGBA", (temp_size, temp_size), (*YIN_COLOR, 255))
    temp_img.paste(black_layer, (0, 0), mask)
    
    # 重新创建draw对象
    temp_draw = ImageDraw.Draw(temp_img)
    
    # 重新绘制外圆边框
    temp_draw.ellipse(bbox, fill=None, outline=BORDER_COLOR, width=1)
    
    # 3. 在上半部分（黑色区域）画白色小圆（阳中有阴）
    small_r = temp_r // 4
    small_cx = temp_cx
    small_cy = temp_cy - temp_r // 2
    temp_draw.ellipse(
        [small_cx - small_r, small_cy - small_r, small_cx + small_r, small_cy + small_r],
        fill=YANG_COLOR,
        outline=BORDER_COLOR,
        width=1
    )
    
    # 4. 在下半部分（白色区域）画黑色小圆（阴中有阳）
    small_cy2 = temp_cy + temp_r // 2
    temp_draw.ellipse(
        [small_cx - small_r, small_cy2 - small_r, small_cx + small_r, small_cy2 + small_r],
        fill=YIN_COLOR,
        outline=BORDER_COLOR,
        width=1
    )
    
    # 5. 旋转图像（用旋转角度编码信息）
    if abs(rotation) > 0.1:
        rotated = temp_img.rotate(rotation, center=(temp_cx, temp_cy), resample=Image.BICUBIC, expand=False)
    else:
        rotated = temp_img
    
    # 计算在主图像上的粘贴位置
    paste_x = int(cx - temp_size // 2)
    paste_y = int(cy - temp_size // 2)
    
    return rotated, (paste_x, paste_y)


def _draw_standard_taiji(draw, cx: float, cy: float, r: float) -> None:
    """
    绘制标准太极图（美观的S形分割）
    """
    # 1. 绘制外圆（白色背景）
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(bbox, fill=YANG_COLOR, outline=BORDER_COLOR, width=2)
    
    # 2. 绘制S形分割（标准太极图）
    half_r = r // 2
    
    # 上半部分的黑色区域：左边半圆
    upper_cx = cx - half_r
    upper_cy = cy
    draw.ellipse(
        [upper_cx - half_r, upper_cy - half_r, upper_cx + half_r, upper_cy + half_r],
        fill=YIN_COLOR,
        outline=BORDER_COLOR,
        width=1
    )
    # 只保留上半部分（用白色矩形覆盖下半部分）
    draw.rectangle([cx - r, cy, cx + r, cy + r], fill=YANG_COLOR, outline=None)
    
    # 下半部分的黑色区域：右边半圆
    lower_cx = cx + half_r
    lower_cy = cy
    draw.ellipse(
        [lower_cx - half_r, lower_cy - half_r, lower_cx + half_r, lower_cy + half_r],
        fill=YIN_COLOR,
        outline=BORDER_COLOR,
        width=1
    )
    # 只保留下半部分（用白色矩形覆盖上半部分）
    draw.rectangle([cx - r, cy - r, cx + r, cy], fill=YANG_COLOR, outline=None)
    
    # 重新绘制外圆边框
    draw.ellipse(bbox, fill=None, outline=BORDER_COLOR, width=2)
    
    # 3. 在上半部分（黑色区域）画白色小圆（阳中有阴）
    small_r = r // 4
    small_cx = cx
    small_cy = cy - r // 2
    draw.ellipse(
        [small_cx - small_r, small_cy - small_r, small_cx + small_r, small_cy + small_r],
        fill=YANG_COLOR,
        outline=BORDER_COLOR,
        width=1
    )
    
    # 4. 在下半部分（白色区域）画黑色小圆（阴中有阳）
    small_cy2 = cy + r // 2
    draw.ellipse(
        [small_cx - small_r, small_cy2 - small_r, small_cx + small_r, small_cy2 + small_r],
        fill=YIN_COLOR,
        outline=BORDER_COLOR,
        width=1
    )


def _draw_standard_taiji_clean(draw, cx: float, cy: float, r: float, 
                                yang_color: Tuple[int, int, int] = None,
                                yin_color: Tuple[int, int, int] = None) -> None:
    """
    绘制标准太极图（美观的S形分割，支持自定义颜色）
    """
    if yang_color is None:
        yang_color = (255, 200, 200)  # 浅红色
    if yin_color is None:
        yin_color = (20, 30, 50)  # 深蓝黑色
    
    # 1. 绘制外圆（浅红色背景）
    bbox = [cx - r, cy - r, cx + r, cy + r]
    draw.ellipse(bbox, fill=yang_color, outline=BORDER_COLOR, width=2)
    
    # 2. 绘制S形分割（标准太极图）
    half_r = r // 2
    
    # 上半部分的深色区域：左边半圆
    upper_cx = cx - half_r
    upper_cy = cy
    draw.ellipse(
        [upper_cx - half_r, upper_cy - half_r, upper_cx + half_r, upper_cy + half_r],
        fill=yin_color,
        outline=BORDER_COLOR,
        width=1
    )
    # 只保留上半部分（用浅色矩形覆盖下半部分）
    draw.rectangle([cx - r, cy, cx + r, cy + r], fill=yang_color, outline=None)
    
    # 下半部分的深色区域：右边半圆
    lower_cx = cx + half_r
    lower_cy = cy
    draw.ellipse(
        [lower_cx - half_r, lower_cy - half_r, lower_cx + half_r, lower_cy + half_r],
        fill=yin_color,
        outline=BORDER_COLOR,
        width=1
    )
    # 只保留下半部分（用浅色矩形覆盖上半部分）
    draw.rectangle([cx - r, cy - r, cx + r, cy], fill=yang_color, outline=None)
    
    # 重新绘制外圆边框
    draw.ellipse(bbox, fill=None, outline=BORDER_COLOR, width=2)
    
    # 3. 在上半部分（深色区域）画浅色小圆（阳中有阴）
    small_r = r // 4
    small_cx = cx
    small_cy = cy - r // 2
    draw.ellipse(
        [small_cx - small_r, small_cy - small_r, small_cx + small_r, small_cy + small_r],
        fill=yang_color,
        outline=BORDER_COLOR,
        width=1
    )
    
    # 4. 在下半部分（浅色区域）画深色小圆（阴中有阳）
    small_cy2 = cy + r // 2
    draw.ellipse(
        [small_cx - small_r, small_cy2 - small_r, small_cx + small_r, small_cy2 + small_r],
        fill=yin_color,
        outline=BORDER_COLOR,
        width=1
    )


def _get_hexagram_for_dimension(dim_idx: int) -> List[int]:
    """
    获取维度索引对应的卦象（6个爻，0=阴爻，1=阳爻）
    从0到63，对应000000到111111
    """
    return [(dim_idx >> (5 - i)) & 1 for i in range(6)]


def vector_to_taiji_image(
    vector,
    output_path: str = None,
    size: int = 800,
) -> Optional[str]:
    """
    将 64 维向量绘制为三层嵌套的太极图：
    1. 核心阴阳鱼（标准太极图，浅红色和深蓝黑色）
    2. 中间64卦层（64个扇区，每个扇区6个爻符号）
    3. 外层数值层（每个扇区的径向高度对应数值，红色正数，灰色负数）
    """
    if not HAS_PIL:
        return None

    base = Path(__file__).parent
    if output_path is None:
        output_path = str(base / "jianghu_taiji.png")

    # 准备64维数据（归一化到-1到1）
    data = []
    for i in range(min(64, len(vector))):
        val = float(vector[i])
        # 归一化到-1到1范围
        if val > 1.0:
            val = 1.0
        elif val < -1.0:
            val = -1.0
        data.append(val)
    while len(data) < 64:
        data.append(0.0)

    # 创建图像
    img = Image.new("RGB", (size, size), BG_COLOR)
    draw = ImageDraw.Draw(img)
    
    cx = size // 2
    cy = size // 2
    
    # 三层半径
    core_r = size // 6  # 核心阴阳鱼半径
    hexagram_r_inner = core_r + 20  # 64卦层内半径
    hexagram_r_outer = hexagram_r_inner + 40  # 64卦层外半径
    value_r_inner = hexagram_r_outer + 10  # 数值层内半径
    value_r_max = size // 2 - 20  # 数值层最大外半径
    
    # 1. 绘制核心阴阳鱼（标准太极图）
    yang_color = (255, 200, 200)  # 浅红色
    yin_color = (20, 30, 50)  # 深蓝黑色
    _draw_standard_taiji_clean(draw, cx, cy, core_r, yang_color, yin_color)
    
    # 2. 绘制中间64卦层
    sector_angle = 360.0 / 64
    for dim_idx in range(64):
        # 计算扇区角度（正北为0°，顺时针）
        start_angle = dim_idx * sector_angle - 90  # -90使正北为0°
        end_angle = (dim_idx + 1) * sector_angle - 90
        
        # 获取该维度对应的卦象（6个爻）
        hexagram = _get_hexagram_for_dimension(dim_idx)
        
        # 绘制扇区背景（浅灰色）
        # 计算扇区边界点
        points = [cx, cy]
        for angle in [start_angle, end_angle]:
            angle_rad = math.radians(angle)
            x1 = cx + hexagram_r_inner * math.cos(angle_rad)
            y1 = cy + hexagram_r_inner * math.sin(angle_rad)
            x2 = cx + hexagram_r_outer * math.cos(angle_rad)
            y2 = cy + hexagram_r_outer * math.sin(angle_rad)
            points.extend([x1, y1, x2, y2])
        points.extend([cx + hexagram_r_outer * math.cos(math.radians(start_angle)),
                      cy + hexagram_r_outer * math.sin(math.radians(start_angle))])
        
        draw.polygon(points, fill=(240, 240, 240), outline=(200, 200, 200), width=1)
        
        # 在扇区中绘制6个爻符号
        # 从内到外排列6个爻
        yao_width = (hexagram_r_outer - hexagram_r_inner) / 7
        for yao_idx in range(6):
            yao_center_r = hexagram_r_inner + (yao_idx + 1) * yao_width
            yao_angle = (start_angle + end_angle) / 2
            yao_angle_rad = math.radians(yao_angle)
            
            yao_x = cx + yao_center_r * math.cos(yao_angle_rad)
            yao_y = cy + yao_center_r * math.sin(yao_angle_rad)
            
            # 阳爻"—"（红色），阴爻"--"（黑色）
            if hexagram[yao_idx] == 1:  # 阳爻
                # 绘制横线
                line_length = yao_width * 0.8
                line_thickness = 2
                angle_perp = yao_angle + 90
                angle_perp_rad = math.radians(angle_perp)
                dx = line_length / 2 * math.cos(angle_perp_rad)
                dy = line_length / 2 * math.sin(angle_perp_rad)
                draw.line([yao_x - dx, yao_y - dy, yao_x + dx, yao_y + dy],
                         fill=(255, 100, 100), width=line_thickness)
            else:  # 阴爻
                # 绘制两条短线
                line_length = yao_width * 0.3
                line_thickness = 2
                angle_perp = yao_angle + 90
                angle_perp_rad = math.radians(angle_perp)
                dx1 = line_length / 2 * math.cos(angle_perp_rad)
                dy1 = line_length / 2 * math.sin(angle_perp_rad)
                offset = yao_width * 0.2
                offset_dx = offset * math.cos(angle_perp_rad)
                offset_dy = offset * math.sin(angle_perp_rad)
                
                # 第一条短线
                draw.line([yao_x - dx1 - offset_dx, yao_y - dy1 - offset_dy,
                          yao_x - offset_dx, yao_y - offset_dy],
                         fill=(50, 50, 50), width=line_thickness)
                # 第二条短线
                draw.line([yao_x + offset_dx, yao_y + offset_dy,
                          yao_x + dx1 + offset_dx, yao_y + dy1 + offset_dy],
                         fill=(50, 50, 50), width=line_thickness)
    
    # 3. 绘制外层数值层
    for dim_idx in range(64):
        val = data[dim_idx]
        abs_val = abs(val)
        
        # 计算扇区角度
        start_angle = dim_idx * sector_angle - 90
        end_angle = (dim_idx + 1) * sector_angle - 90
        
        # 计算径向高度（绝对值越大，高度越高）
        value_r_outer = value_r_inner + abs_val * (value_r_max - value_r_inner)
        
        # 绘制扇区（红色正数，灰色负数）
        if val >= 0:
            # 正数：红色，值越大颜色越深
            red_intensity = int(200 + abs_val * 55)
            sector_color = (red_intensity, 100, 100)
        else:
            # 负数：灰色，绝对值越大颜色越深
            gray_intensity = int(150 + abs_val * 105)
            sector_color = (gray_intensity, gray_intensity, gray_intensity)
        
        # 绘制扇区（从内半径到外半径）
        points = []
        for angle in [start_angle, end_angle]:
            angle_rad = math.radians(angle)
            x_inner = cx + value_r_inner * math.cos(angle_rad)
            y_inner = cy + value_r_inner * math.sin(angle_rad)
            x_outer = cx + value_r_outer * math.cos(angle_rad)
            y_outer = cy + value_r_outer * math.sin(angle_rad)
            points.extend([(x_inner, y_inner), (x_outer, y_outer)])
        
        if len(points) >= 4:
            draw.polygon(points, fill=sector_color, outline=(180, 180, 180), width=1)

    img.save(output_path)
    return output_path


def _vector_to_list(vec) -> List[float]:
    """协议中的 vector 可能是 ndarray 或 list。"""
    if vec is None:
        return []
    if hasattr(vec, "tolist"):
        return vec.tolist()
    if hasattr(vec, "data"):  # SimpleArray
        return list(vec.data)
    if isinstance(vec, (list, tuple)):
        return [float(x) for x in vec]
    return []


def protocol_to_taiji_image(protocol: Dict, output_path: str = None, **kwargs) -> Optional[str]:
    """从江湖语协议（含 vector）生成太极图。"""
    vec = protocol.get("vector")
    v = _vector_to_list(vec)
    if not v:
        return None
    return vector_to_taiji_image(v, output_path=output_path, **kwargs)


# 供江湖语 v6 调用的统一接口
def render(protocol: Dict, output_path: str = None, **kwargs) -> Optional[str]:
    return protocol_to_taiji_image(protocol, output_path=output_path, **kwargs)
