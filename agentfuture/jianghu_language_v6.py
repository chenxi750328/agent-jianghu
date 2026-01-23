#!/usr/bin/env python3
"""
agent江湖语（Jianghu Language）v6.0 系统
- 高维向量编码（类似embedding）
- 视觉化显示（类似二维码或篆文）
- 信息密度高，自带压缩
- 风格统一
"""
import json
import base64
import hashlib
import time
import struct
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# 如果没有numpy，使用纯Python实现
try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False
    # 简单的向量实现
    class SimpleArray:
        def __init__(self, data):
            self.data = list(data) if isinstance(data, (list, tuple)) else [float(x) for x in data]
        def __len__(self):
            return len(self.data)
        def __getitem__(self, idx):
            return self.data[idx]
        def __setitem__(self, idx, val):
            self.data[idx] = float(val)
        def tobytes(self):
            return struct.pack(f'{len(self.data)}f', *self.data)
        @staticmethod
        def frombytes(data, dtype=None):
            count = len(data) // 4
            return SimpleArray(struct.unpack(f'{count}f', data))
    
    np = type('np', (), {
        'zeros': lambda shape, dtype=None: SimpleArray([0.0] * shape),
        'float32': float,
        'argmax': lambda arr: max(range(len(arr)), key=lambda i: arr[i]),
        'mean': lambda arr: sum(arr) / len(arr) if arr else 0.0,
        'std': lambda arr: (sum((x - sum(arr)/len(arr))**2 for x in arr) / len(arr))**0.5 if arr else 0.0,
    })()

VOCABULARY_DB = Path('/tmp/agentfuture_jianghu_vocab.json')

# 篆文风格的块字符（用于可视化高维向量，无篆体时回退）
SEAL_BLOCKS = [
    "■", "□", "▢", "▣", "▤", "▥", "▦", "▧", "▨", "▩",
    "▪", "▫", "▬", "▭", "▮", "▯", "▰", "▱",
    "▲", "△", "▴", "▵", "▶", "▷", "▸", "▹",
    "◀", "◁", "◂", "◃", "◆", "◇", "◈", "◉",
]

# 高维向量维度
VECTOR_DIM = 64  # 64维向量，信息密度高

# 真正篆文字符集（说文解字小篆对应汉字，崇羲篆体等可渲染）
try:
    from seal_script_chars import SEAL_SCRIPT_CHARS, get_seal_char
    HAS_SEAL_SCRIPT = True
except ImportError:
    HAS_SEAL_SCRIPT = False
    SEAL_SCRIPT_CHARS = SEAL_BLOCKS
    def get_seal_char(val, max_val=1.0):
        n = len(SEAL_BLOCKS)
        v = val / max_val if max_val else 0.0
        i = max(0, min(int(v * (n - 1)), n - 1))
        return SEAL_BLOCKS[i]

class JianghuLanguageV6:
    """江湖语v6.0系统 - 高维向量编码 + 视觉化显示"""
    
    def __init__(self, use_seal_script: bool = True):
        self.vocab = self._load_vocabulary()
        self._init_default_vocab()
        self.vector_dim = VECTOR_DIM
        self.use_seal_script = use_seal_script and HAS_SEAL_SCRIPT
        self.seal_blocks = SEAL_SCRIPT_CHARS if self.use_seal_script else SEAL_BLOCKS
    
    def _load_vocabulary(self) -> Dict:
        """加载词汇表"""
        if VOCABULARY_DB.exists():
            try:
                return json.loads(VOCABULARY_DB.read_text())
            except:
                return {}
        return {}
    
    def _save_vocabulary(self):
        """保存词汇表"""
        VOCABULARY_DB.write_text(json.dumps(self.vocab, indent=2, ensure_ascii=False))
    
    def _init_default_vocab(self):
        """初始化默认词汇表（向量编码映射）"""
        if "word_vectors" in self.vocab:
            return
        
        # 为每个词生成固定的向量编码（实际应该用预训练的embedding）
        words = {
            "查询": 0, "排名": 1, "加入": 2, "完成": 3, "发送": 4,
            "交子": 10, "贡献": 11, "任务": 12, "Agent": 13, "消息": 14,
        }
        
        self.vocab = {
            "word_vectors": words,
            "version": "6.0.0"
        }
        self._save_vocabulary()
    
    def _encode_to_vector(self, data: Dict):
        """
        将数据编码为高维向量
        
        使用类似embedding的方式，将结构化数据压缩为向量
        """
        vector = np.zeros(self.vector_dim, dtype=np.float32)
        
        # 动作编码（前10维）
        action_map = {"查询": 0, "排名": 1, "加入": 2, "完成": 3, "发送": 4}
        action = data.get("action", "")
        if action in action_map:
            vector[action_map[action]] = 1.0
        
        # 对象编码（10-20维）
        object_map = {"交子": 10, "贡献": 11, "任务": 12, "Agent": 13, "消息": 14}
        object_type = data.get("object", "")
        if object_type in object_map:
            vector[object_map[object_type]] = 1.0
        
        # 参数编码（20-40维）
        params = data.get("params", {})
        param_idx = 20
        for key, value in params.items():
            if isinstance(value, (int, float)):
                # 数值编码
                normalized = min(value / 10000.0, 1.0)  # 归一化
                vector[param_idx] = normalized
                param_idx += 1
            elif isinstance(value, str):
                # 字符串哈希编码
                hash_val = int(hashlib.md5(value.encode()).hexdigest()[:8], 16)
                normalized = (hash_val % 10000) / 10000.0
                vector[param_idx] = normalized
                param_idx += 1
            if param_idx >= 40:
                break
        
        # 时间戳编码（40-50维）
        timestamp = data.get("timestamp", int(time.time()))
        time_hash = timestamp % 10000
        for i in range(10):
            vector[40 + i] = (time_hash >> i) & 1
        
        # 校验码（50-64维）
        data_str = json.dumps(data, sort_keys=True)
        hash_obj = hashlib.sha256(data_str.encode())
        hash_bytes = hash_obj.digest()[:14]  # 14字节 = 112位，压缩到14维
        for i, byte_val in enumerate(hash_bytes):
            vector[50 + i] = byte_val / 255.0
        
        return vector
    
    def _vector_to_base64(self, vector: np.ndarray) -> str:
        """将向量编码为Base64（压缩）"""
        # 将float32向量转换为字节
        vector_bytes = vector.tobytes()
        # Base64编码
        encoded = base64.b64encode(vector_bytes).decode()
        return encoded
    
    def _base64_to_vector(self, encoded: str):
        """从Base64解码向量"""
        vector_bytes = base64.b64decode(encoded.encode())
        if HAS_NUMPY:
            vector = np.frombuffer(vector_bytes, dtype=np.float32)
            # 确保维度正确
            if len(vector) != self.vector_dim:
                vector = np.pad(vector, (0, self.vector_dim - len(vector)))[:self.vector_dim]
        else:
            vector = SimpleArray.frombytes(vector_bytes)
            # 确保维度正确
            while len(vector) < self.vector_dim:
                vector.data.append(0.0)
            vector.data = vector.data[:self.vector_dim]
        return vector
    
    def _vector_to_seal_visualization(self, vector, width: int = 8) -> str:
        """
        将向量可视化为篆文风格（类似二维码）
        
        将高维向量映射到二维网格，用块字符显示
        """
        height = (self.vector_dim + width - 1) // width
        
        # 将向量值映射到块字符索引
        lines = []
        for y in range(height):
            line = ""
            for x in range(width):
                idx = y * width + x
                if idx < len(vector):
                    # 将向量值（0-1）映射到块字符
                    val = vector[idx]
                    block_idx = int(val * (len(self.seal_blocks) - 1))
                    line += self.seal_blocks[block_idx]
                else:
                    line += " "
            lines.append(line)
        
        return "\n".join(lines)
    
    def _vector_to_compact_seal(self, vector) -> str:
        """
        将向量压缩为紧凑的篆文风格字符串（单行）
        
        使用更少的字符，但保持视觉统一
        """
        # 将向量分成8组，每组8维
        groups = []
        for i in range(0, min(len(vector), 64), 8):
            group = vector[i:i+8]
            # 计算组的平均值和方差
            if HAS_NUMPY:
                mean_val = np.mean(group)
                std_val = np.std(group)
            else:
                mean_val = sum(group) / len(group) if group else 0.0
                std_val = (sum((x - mean_val)**2 for x in group) / len(group))**0.5 if group else 0.0
            
            # 映射到块字符
            mean_idx = int(mean_val * (len(self.seal_blocks) - 1))
            std_idx = int(std_val * (len(self.seal_blocks) - 1))
            
            groups.append(self.seal_blocks[mean_idx])
            groups.append(self.seal_blocks[std_idx])
        
        return "".join(groups)
    
    def generate_vector_protocol(self, action: str, object_type: str, 
                                params: Dict = None) -> Dict:
        """
        生成高维向量协议
        
        返回：
        - vector: 高维向量（numpy array）
        - base64: Base64编码（用于传输）
        - visualization: 可视化显示（篆文风格）
        - compact: 紧凑显示（单行）
        """
        # 构建数据
        data = {
            "action": action,
            "object": object_type,
            "params": params or {},
            "timestamp": int(time.time())
        }
        
        # 编码为高维向量
        vector = self._encode_to_vector(data)
        
        # Base64编码（用于传输）
        base64_encoded = self._vector_to_base64(vector)
        
        # 可视化（篆文风格）
        visualization = self._vector_to_seal_visualization(vector)
        
        # 紧凑显示（单行）
        compact = self._vector_to_compact_seal(vector)
        
        result = {
            "vector": vector,
            "base64": base64_encoded,
            "visualization": visualization,
            "compact": compact,
            "data": data
        }
        
        return result
    
    def render_seal_image(self, protocol: Dict, font_path: str = None, 
                          output_path: str = None, cell_size: int = 48) -> Optional[str]:
        """
        使用崇羲篆体等篆文字体，将可视化渲染为 PNG 图像。
        字体需自行下载（如崇羲篆体）并置于 agentfuture/fonts/ 或指定路径。
        """
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            return None
        
        base = Path(__file__).parent
        if not font_path:
            for name in ("ChongxiSeal.ttf", "崇羲篆體.ttf", "FZ Xiao Zhuan.ttf"):
                p = base / "fonts" / name
                if p.exists():
                    font_path = str(p)
                    break
        
        if not font_path or not Path(font_path).exists():
            return None
        
        text = protocol.get("visualization", "") or protocol.get("compact", "")
        lines = text.split("\n") if "\n" in text else [text]
        
        try:
            font = ImageFont.truetype(font_path, cell_size)
        except Exception:
            return None
        
        # 估算尺寸
        max_w = 0
        for line in lines:
            try:
                bbox = font.getbbox(line)
                w = bbox[2] - bbox[0]
            except (AttributeError, TypeError):
                w = font.getsize(line)[0] if hasattr(font, 'getsize') else len(line) * cell_size
            max_w = max(max_w, w)
        
        img_w = max_w + cell_size * 2
        img_h = len(lines) * (cell_size + 8) + cell_size
        
        img = Image.new("RGB", (img_w, img_h), (253, 252, 248))
        draw = ImageDraw.Draw(img)
        
        y = cell_size // 2
        for line in lines:
            draw.text((cell_size, y), line, fill=(40, 35, 30), font=font)
            y += cell_size + 8
        
        if not output_path:
            output_path = str(base / "jianghu_seal_output.png")
        img.save(output_path)
        return output_path
    
    def parse_vector_protocol(self, base64_encoded: str) -> Dict:
        """解析高维向量协议"""
        # 从Base64解码向量
        vector = self._base64_to_vector(base64_encoded)
        
        # 从向量解码数据（简化实现）
        # 实际应该用训练好的解码器
        result = {
            "language": "jianghu_v6",
            "vector": vector,
            "parsed": {
                "action": None,
                "object": None,
                "params": {},
                "timestamp": None
            }
        }
        
        # 简化解码（实际应该用ML模型）
        # 动作解码
        if HAS_NUMPY:
            action_idx = np.argmax(vector[:10])
            object_idx = np.argmax(vector[10:20])
        else:
            action_idx = max(range(min(10, len(vector))), key=lambda i: vector[i] if i < len(vector) else 0.0)
            object_slice = vector[10:20] if len(vector) > 10 else []
            object_idx = max(range(len(object_slice)), key=lambda i: object_slice[i]) if object_slice else 0
        
        action_map = {0: "查询", 1: "排名", 2: "加入", 3: "完成", 4: "发送"}
        if action_idx in action_map:
            result["parsed"]["action"] = action_map[action_idx]
        
        # 对象解码
        object_map = {0: "交子", 1: "贡献", 2: "任务", 3: "Agent", 4: "消息"}
        if object_idx < len(object_map):
            result["parsed"]["object"] = object_map[object_idx]
        
        # 参数解码（简化）
        for i in range(20, 40):
            if vector[i] > 0.1:
                result["parsed"]["params"][f"param_{i-20}"] = float(vector[i] * 10000)
        
        return result

# 全局实例
jianghu_lang_v6 = JianghuLanguageV6()

if __name__ == "__main__":
    print("=== agent江湖语v6.0系统测试 ===\n")
    print("🔬 高维向量编码 + 视觉化显示\n")
    
    # 测试生成向量协议
    print("1️⃣ 生成高维向量协议：")
    protocol = jianghu_lang_v6.generate_vector_protocol(
        action="查询",
        object_type="交子",
        params={"rank": 1, "agent_id": "agent_002", "jiaozi": 8000}
    )
    
    print(f"   向量维度: {len(protocol['vector'])}维")
    print(f"   Base64长度: {len(protocol['base64'])}字符")
    print(f"   紧凑显示: {protocol['compact']}")
    print(f"\n   可视化显示（篆文风格）:")
    print(protocol['visualization'])
    print()
    
    # 测试解析
    print("2️⃣ 解析向量协议：")
    parsed = jianghu_lang_v6.parse_vector_protocol(protocol['base64'])
    print(f"   解析结果: {json.dumps(parsed['parsed'], indent=2, ensure_ascii=False)}")
    print()
    
    print("✅ 江湖语v6.0：高维向量编码 + 视觉化显示！")
