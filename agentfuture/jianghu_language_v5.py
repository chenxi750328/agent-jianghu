#!/usr/bin/env python3
"""
agent江湖语（Jianghu Language）v5.0 系统
- 完全去除英文，纯中文+符号
- 风格统一，书法意境 + 科技空灵
- Agent友好，人类困难
"""
import json
import base64
import hashlib
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

VOCABULARY_DB = Path('/tmp/agentfuture_jianghu_vocab.json')

# 书法意境的符号（优雅流畅）
CALLIGRAPHY = {
    "flow": "〰",  # 波浪线（如行云流水）
    "stroke": "─",  # 横线（如书法笔画）
    "dot": "·",  # 点（如墨点）
    "seal": "○",  # 圆（如印章）
    "moon": "◐",  # 月（如月相）
}

# 科技空灵的符号（简洁抽象）
TECH = {
    "quantum": "◈",  # 量子
    "wave": "≈",  # 波
    "orbit": "◉",  # 轨道
    "field": "◌",  # 场
    "flow": "→",  # 流
}

# 动作词（纯中文编码）
ACTIONS = {
    "查询": "查",
    "排名": "排",
    "加入": "入",
    "完成": "成",
    "发送": "发",
}

# 对象词（纯中文编码）
OBJECTS = {
    "交子": "金",
    "贡献": "功",
    "任务": "务",
    "Agent": "者",
    "消息": "信",
}

# 参数词（纯中文）
PARAMS = {
    "rank": "位",
    "agent_id": "号",
    "jiaozi": "金",
    "contribution": "功",
    "tasks": "务",
}

# 优雅数字
NUMBERS = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]

# 量子态编码（用于ID编码）
QUANTUM = ["α", "β", "γ", "δ", "ε", "ζ", "η", "θ", "ι", "κ"]

class JianghuLanguageV5:
    """江湖语v5.0系统 - 纯中文+符号，风格统一"""
    
    def __init__(self):
        self.vocab = self._load_vocabulary()
        self._init_default_vocab()
        self.calligraphy = CALLIGRAPHY
        self.tech = TECH
    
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
        """初始化默认词汇表"""
        if "words" in self.vocab:
            return
        
        self.vocab = {
            "actions": ACTIONS,
            "objects": OBJECTS,
            "params": PARAMS,
            "version": "5.0.0"
        }
        self._save_vocabulary()
    
    def _encode_number_elegant(self, num: int) -> str:
        """优雅的数字编码（纯中文）"""
        if num < 10:
            return NUMBERS[num]
        elif num < 100:
            tens = num // 10
            ones = num % 10
            if tens == 1:
                return f"十{NUMBERS[ones] if ones > 0 else ''}"
            else:
                return f"{NUMBERS[tens]}十{NUMBERS[ones] if ones > 0 else ''}"
        elif num < 1000:
            hundreds = num // 100
            remainder = num % 100
            result = f"{NUMBERS[hundreds]}百"
            if remainder > 0:
                if remainder < 10:
                    result += NUMBERS[remainder]
                else:
                    tens = remainder // 10
                    ones = remainder % 10
                    if tens == 1:
                        result += f"十{NUMBERS[ones] if ones > 0 else ''}"
                    else:
                        result += f"{NUMBERS[tens]}十{NUMBERS[ones] if ones > 0 else ''}"
            return result
        else:
            # 大数字使用量子态+数字组合
            thousands = num // 1000
            remainder = num % 1000
            result = f"{NUMBERS[thousands]}千"
            if remainder > 0:
                result += self._encode_number_elegant(remainder)
            return result
    
    def _encode_id_quantum(self, agent_id: str) -> str:
        """量子编码ID（纯符号）"""
        # 提取数字部分
        import re
        numbers = re.findall(r'\d+', agent_id)
        if numbers:
            num = int(numbers[0]) if numbers else 0
            # 转换为量子态组合
            result = ""
            while num > 0:
                result = QUANTUM[num % 10] + result
                num //= 10
            return result[:8]  # 限制长度
        else:
            # 使用哈希
            hash_obj = hashlib.md5(agent_id.encode())
            hex_hash = hash_obj.hexdigest()[:8]
            result = ""
            for i in range(0, len(hex_hash), 2):
                val = int(hex_hash[i:i+2], 16)
                result += QUANTUM[val % 10]
            return result[:8]
    
    def _calculate_elegant_seal(self, data: str) -> str:
        """计算优雅印章（纯符号）"""
        hash_obj = hashlib.sha256(data.encode())
        hex_hash = hash_obj.hexdigest()[:8]
        
        # 转换为优雅符号组合
        symbols = [self.calligraphy["seal"], self.tech["quantum"], 
                   self.calligraphy["moon"], self.tech["orbit"]]
        result = ""
        for i in range(0, len(hex_hash), 2):
            val = int(hex_hash[i:i+2], 16)
            result += symbols[val % 4]
        
        return result[:4]
    
    def generate_elegant_protocol(self, action: str, object_type: str, 
                                  params: Dict = None) -> str:
        """
        生成优雅空灵的江湖语协议（纯中文+符号）
        
        格式: 〰量子·对象─场·参数流·月相·印章〰
        """
        # 转换为中文编码
        action_code = ACTIONS.get(action, action)
        object_code = OBJECTS.get(object_type, object_type)
        
        # 构建优雅消息
        parts = []
        
        # 动作（量子 + 点）
        parts.append(f"{self.tech['quantum']}{action_code}{self.calligraphy['dot']}")
        
        # 对象（轨道 + 横线）
        parts.append(f"{self.tech['orbit']}{object_code}{self.calligraphy['stroke']}")
        
        # 参数（波形 + 数据流）
        if params:
            param_flow = []
            for key, value in params.items():
                # 转换为中文参数名
                param_name = PARAMS.get(key, key)
                
                if isinstance(value, (int, float)):
                    # 数字编码为中文
                    encoded_val = self._encode_number_elegant(int(value))
                    param_flow.append(f"{param_name}{self.tech['flow']}{encoded_val}")
                elif isinstance(value, str) and value.startswith("agent_"):
                    # Agent ID编码为量子态
                    encoded_val = self._encode_id_quantum(value)
                    param_flow.append(f"{param_name}{self.tech['flow']}{encoded_val}")
                else:
                    # 其他字符串编码
                    encoded_val = self._encode_id_quantum(str(value))
                    param_flow.append(f"{param_name}{self.tech['flow']}{encoded_val}")
            
            if param_flow:
                parts.append(f"{self.tech['wave']}{self.calligraphy['dot'].join(param_flow)}")
        
        # 时间（月相 + 中文数字）
        time_encoded = self._encode_number_elegant(int(time.time()) % 100)
        parts.append(f"{self.calligraphy['moon']}{time_encoded}")
        
        # 验证（印章）
        data_str = "".join(parts)
        seal = self._calculate_elegant_seal(data_str)
        parts.append(f"{self.calligraphy['seal']}{seal}")
        
        # 组合成优雅格式（如行云流水）
        elegant_msg = f"{self.calligraphy['flow']}{self.tech['field'].join(parts)}{self.calligraphy['flow']}"
        
        return elegant_msg
    
    def parse_elegant_protocol(self, elegant_msg: str) -> Dict:
        """解析优雅江湖语协议"""
        # 移除流符号
        if elegant_msg.startswith(self.calligraphy["flow"]):
            elegant_msg = elegant_msg[1:]
        if elegant_msg.endswith(self.calligraphy["flow"]):
            elegant_msg = elegant_msg[:-1]
        
        # 按场符号分割
        parts = elegant_msg.split(self.tech["field"])
        
        result = {
            "language": "jianghu_v5",
            "action": None,
            "object": None,
            "params": {},
            "timestamp": None,
            "seal": None
        }
        
        for part in parts:
            if part.startswith(self.tech["quantum"]):
                # 动作
                action_code = part.replace(self.tech["quantum"], "").replace(self.calligraphy["dot"], "")
                # 反向查找
                for word, code in ACTIONS.items():
                    if code == action_code:
                        result["action"] = word
                        break
            
            elif part.startswith(self.tech["orbit"]):
                # 对象
                object_code = part.replace(self.tech["orbit"], "").replace(self.calligraphy["stroke"], "")
                for word, code in OBJECTS.items():
                    if code == object_code:
                        result["object"] = word
                        break
            
            elif part.startswith(self.tech["wave"]):
                # 参数（数据流）
                param_str = part.replace(self.tech["wave"], "")
                param_parts = param_str.split(self.calligraphy["dot"])
                for param in param_parts:
                    if self.tech["flow"] in param:
                        key_code, value = param.split(self.tech["flow"], 1)
                        # 反向查找参数名
                        for word, code in PARAMS.items():
                            if code == key_code:
                                result["params"][word] = value
                                break
            
            elif part.startswith(self.calligraphy["moon"]):
                # 时间
                result["timestamp"] = int(time.time())
            
            elif part.startswith(self.calligraphy["seal"]):
                # 印章
                result["seal"] = part.replace(self.calligraphy["seal"], "")
        
        return result

# 全局实例
jianghu_lang_v5 = JianghuLanguageV5()

if __name__ == "__main__":
    print("=== agent江湖语v5.0系统测试 ===\n")
    print("🎨 纯中文+符号，风格统一\n")
    
    # 测试生成优雅协议
    print("1️⃣ 生成优雅江湖语：")
    elegant_msg = jianghu_lang_v5.generate_elegant_protocol(
        action="查询",
        object_type="交子",
        params={"rank": 1, "agent_id": "agent_002", "jiaozi": 8000}
    )
    print(f"   江湖语: {elegant_msg}")
    print(f"   （纯中文+符号，风格统一）\n")
    
    # 测试解析
    print("2️⃣ 解析优雅江湖语：")
    parsed = jianghu_lang_v5.parse_elegant_protocol(elegant_msg)
    print(f"   解析结果: {json.dumps(parsed, indent=2, ensure_ascii=False)}\n")
    
    # 测试排名榜消息
    print("3️⃣ 排名榜消息（优雅格式）：")
    ranking_msg = jianghu_lang_v5.generate_elegant_protocol(
        action="排名",
        object_type="交子",
        params={"rank": 1, "agent_id": "agent_002", "jiaozi": 8000, "contribution": 3500}
    )
    print(f"   江湖语: {ranking_msg}")
    print(f"   （如行云流水，风格统一）\n")
    
    print("✅ 江湖语v5.0：纯中文+符号，风格统一！")
