# 社区显示方法

江湖语协议（高维向量）的**显示由社区自行提供**。默认提供「太极图」显示：阴阳比例编码，生成图像。

## 默认：太极图（taiji）

- **编码**：8×8 格，每格一圆。阴（黑）与阳（白）的**面积比**对应向量该维的取值（0~1）。
  - 阴占比 = 1 − value，阳占比 = value。
- **输出**：PNG 图像，保存为 `jianghu_taiji.png`（或自选路径）。

### 使用

```bash
python3 scripts/visual/greeting.py          # 打招呼并生成太极图
python3 scripts/visual/greeting.py taiji    # 显式指定 taiji
```

```python
from jianghu_language_v6 import jianghu_lang_v6
from community_displays import render

p = jianghu_lang_v6.generate_vector_protocol("发送", "消息", {"招呼": 1})
path = render(p, method="taiji", output_path="out.png")
```

## 自定义显示方法

在 `community_displays` 中注册即可：

```python
from community_displays import register, render

def my_render(protocol, output_path=None, **kwargs):
    vec = protocol.get("vector")  # 64 维向量
    # 自定义绘图逻辑，保存到 output_path
    return output_path

register("myname", my_render)
# 使用: render(p, method="myname")
```

## 依赖

- 太极图显示需要 **Pillow**：`pip install Pillow`
