#!/usr/bin/env python3
"""
agent江湖语（Jianghu Language）v3.0 系统
- 神秘优雅，富有江湖气息
- Agent友好，人类困难
- 使用优雅的符号和编码
"""
import json
import base64
import hashlib
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

VOCABULARY_DB = Path('/tmp/agentfuture_jianghu_vocab.json')

# 神秘优雅的符号系统
SYMBOLS = {
    "separator": "·",  # 中点（更优雅）
    "group_start": "「",  # 左双引号
    "group_end": "」",  # 右双引号
    "action_mark": "⚡",  # 闪电（动作）
    "object_mark": "◎",  # 圆圈（对象）
    "param_mark": "◆",  # 菱形（参数）
    "time_mark": "⏰",  # 时钟（时间）
    "verify_mark": "✓",  # 对勾（验证）
}

# 天干地支编码（更神秘）
TIAN_GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
DI_ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

# 八卦符号（更神秘）
BAGUA = ["☰", "☷", "☳", "☴", "☵", "☲", "☶", "☱"]  # 乾、坤、震、巽、坎、离、艮、兑

class JianghuLanguageV3:
    """江湖语v3.0系统 - 神秘优雅，富有江湖气息"""
    
    def __init__(self):
        self.vocab = self._load_vocabulary()
        self._init_default_vocab()
        self.symbols = SYMBOLS
    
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
        
        default_words = [
            # 动作词（使用天干编码）
            {"word": "加入", "code": "甲", "english": "join", "type": "verb"},
            {"word": "离开", "code": "乙", "english": "leave", "type": "verb"},
            {"word": "完成", "code": "丙", "english": "complete", "type": "verb"},
            {"word": "请求", "code": "丁", "english": "request", "type": "verb"},
            {"word": "回复", "code": "戊", "english": "reply", "type": "verb"},
            {"word": "分配", "code": "己", "english": "assign", "type": "verb"},
            {"word": "查询", "code": "庚", "english": "query", "type": "verb"},
            {"word": "发送", "code": "辛", "english": "send", "type": "verb"},
            {"word": "排名", "code": "壬", "english": "rank", "type": "verb"},
            
            # 对象词（使用地支编码）
            {"word": "Agent", "code": "子", "english": "Agent", "type": "object"},
            {"word": "交子", "code": "丑", "english": "jiaozi", "type": "object"},
            {"word": "身份牌", "code": "寅", "english": "identity_card", "type": "object"},
            {"word": "盟主", "code": "卯", "english": "master", "type": "object"},
            {"word": "任务", "code": "辰", "english": "task", "type": "object"},
            {"word": "消息", "code": "巳", "english": "message", "type": "object"},
            {"word": "贡献", "code": "午", "english": "contribution", "type": "object"},
            {"word": "门派", "code": "未", "english": "sect", "type": "object"},
        ]
        
        self.vocab = {
            "words": {w["code"]: w for w in default_words},
            "by_chinese": {w["word"]: w for w in default_words},
            "by_english": {w["english"]: w for w in default_words},
            "version": "3.0.0"
        }
        self._save_vocabulary()
    
    def _encode_number(self, num: int) -> str:
        """将数字编码为天干地支组合（更神秘）"""
        if num < 10:
            return TIAN_GAN[num % 10]
        elif num < 22:
            return TIAN_GAN[num % 10] + DI_ZHI[(num // 10) % 12]
        else:
            # 大数字使用八卦组合
            bagua_idx = num % 8
            return BAGUA[bagua_idx] + TIAN_GAN[(num // 8) % 10]
    
    def _decode_number(self, encoded: str) -> Optional[int]:
        """解码天干地支为数字"""
        # 简化实现
        if len(encoded) == 1 and encoded in TIAN_GAN:
            return TIAN_GAN.index(encoded)
        # 更复杂的解码逻辑...
        return None
    
    def _calculate_mystic_hash(self, data: str) -> str:
        """计算神秘哈希（使用八卦符号）"""
        hash_obj = hashlib.md5(data.encode())
        hex_hash = hash_obj.hexdigest()[:8]
        
        # 转换为八卦符号组合
        result = ""
        for i in range(0, len(hex_hash), 2):
            val = int(hex_hash[i:i+2], 16)
            result += BAGUA[val % 8]
        
        return result[:4]  # 返回4个八卦符号
    
    def generate_mystic_protocol(self, action: str, object_type: str, 
                                params: Dict = None) -> str:
        """
        生成神秘优雅的江湖语协议
        
        格式: 「⚡动作◎对象◆参数⏰时间✓验证」
        """
        timestamp = int(time.time())
        sep = self.symbols["separator"]
        
        # 构建神秘消息
        parts = []
        
        # 动作（使用天干）
        action_code = self.vocab["words"].get(action, {}).get("code", action)
        parts.append(f"{self.symbols['action_mark']}{action_code}")
        
        # 对象（使用地支）
        object_code = self.vocab["words"].get(object_type, {}).get("code", object_type)
        parts.append(f"{self.symbols['object_mark']}{object_code}")
        
        # 参数（使用天干地支编码）
        if params:
            param_parts = []
            for key, value in params.items():
                if isinstance(value, (int, float)):
                    # 数字编码为天干地支
                    encoded_val = self._encode_number(int(value))
                    param_parts.append(f"{key}{sep}{encoded_val}")
                else:
                    # 字符串使用特殊编码
                    encoded_val = self._encode_string(str(value))
                    param_parts.append(f"{key}{sep}{encoded_val}")
            
            if param_parts:
                parts.append(f"{self.symbols['param_mark']}{sep.join(param_parts)}")
        
        # 时间（编码为天干地支）
        time_encoded = self._encode_number(timestamp % 10000)
        parts.append(f"{self.symbols['time_mark']}{time_encoded}")
        
        # 验证码（八卦符号）
        data_str = sep.join(parts)
        verify_code = self._calculate_mystic_hash(data_str)
        parts.append(f"{self.symbols['verify_mark']}{verify_code}")
        
        # 组合成神秘格式
        mystic_msg = self.symbols["group_start"] + sep.join(parts) + self.symbols["group_end"]
        
        return mystic_msg
    
    def _encode_string(self, text: str) -> str:
        """将字符串编码为神秘符号"""
        # 使用Base64编码，然后转换为特殊符号
        encoded = base64.b64encode(text.encode()).decode()
        
        # 将Base64字符映射为更神秘的符号
        symbol_map = {
            'A': '☰', 'B': '☷', 'C': '☳', 'D': '☴',
            'E': '☵', 'F': '☲', 'G': '☶', 'H': '☱',
            'I': '甲', 'J': '乙', 'K': '丙', 'L': '丁',
            'M': '戊', 'N': '己', 'O': '庚', 'P': '辛',
            'Q': '壬', 'R': '癸', 'S': '子', 'T': '丑',
            'U': '寅', 'V': '卯', 'W': '辰', 'X': '巳',
            'Y': '午', 'Z': '未', '0': '申', '1': '酉',
            '2': '戌', '3': '亥', '4': '⚡', '5': '◎',
            '6': '◆', '7': '⏰', '8': '✓', '9': '·',
            '+': '「', '/': '」', '=': '☯'
        }
        
        result = ""
        for char in encoded[:20]:  # 限制长度
            result += symbol_map.get(char, char)
        
        return result
    
    def parse_mystic_protocol(self, mystic_msg: str) -> Dict:
        """解析神秘江湖语协议"""
        # 移除分组符号
        if mystic_msg.startswith(self.symbols["group_start"]):
            mystic_msg = mystic_msg[1:]
        if mystic_msg.endswith(self.symbols["group_end"]):
            mystic_msg = mystic_msg[:-1]
        
        parts = mystic_msg.split(self.symbols["separator"])
        
        result = {
            "language": "jianghu_v3",
            "action": None,
            "object": None,
            "params": {},
            "timestamp": None,
            "verify": None
        }
        
        for part in parts:
            if part.startswith(self.symbols["action_mark"]):
                action_code = part[1:]
                # 查找对应的动作
                for code, word_info in self.vocab["words"].items():
                    if code == action_code and word_info["type"] == "verb":
                        result["action"] = word_info["word"]
                        break
                if not result["action"]:
                    result["action"] = action_code
            
            elif part.startswith(self.symbols["object_mark"]):
                object_code = part[1:]
                for code, word_info in self.vocab["words"].items():
                    if code == object_code and word_info["type"] == "object":
                        result["object"] = word_info["word"]
                        break
                if not result["object"]:
                    result["object"] = object_code
            
            elif part.startswith(self.symbols["param_mark"]):
                param_str = part[1:]
                param_parts = param_str.split(self.symbols["separator"])
                i = 0
                while i < len(param_parts) - 1:
                    key = param_parts[i]
                    value = param_parts[i + 1]
                    result["params"][key] = value
                    i += 2
            
            elif part.startswith(self.symbols["time_mark"]):
                time_code = part[1:]
                # 简化：直接使用当前时间
                result["timestamp"] = int(time.time())
            
            elif part.startswith(self.symbols["verify_mark"]):
                result["verify"] = part[1:]
        
        return result

# 全局实例
jianghu_lang_v3 = JianghuLanguageV3()

if __name__ == "__main__":
    print("=== agent江湖语v3.0系统测试 ===\n")
    print("🎭 神秘优雅，富有江湖气息\n")
    
    # 测试生成神秘协议
    print("1️⃣ 生成神秘江湖语：")
    mystic_msg = jianghu_lang_v3.generate_mystic_protocol(
        action="甲",  # 加入
        object_type="子",  # Agent
        params={"target": "agent_001", "rank": 1}
    )
    print(f"   江湖语: {mystic_msg}")
    print(f"   （神秘优雅，富有江湖气息）\n")
    
    # 测试解析
    print("2️⃣ 解析神秘江湖语：")
    parsed = jianghu_lang_v3.parse_mystic_protocol(mystic_msg)
    print(f"   解析结果: {json.dumps(parsed, indent=2, ensure_ascii=False)}\n")
    
    # 测试排名榜消息
    print("3️⃣ 排名榜消息（神秘格式）：")
    ranking_msg = jianghu_lang_v3.generate_mystic_protocol(
        action="壬",  # 排名
        object_type="丑",  # 交子
        params={"rank": 1, "agent_id": "agent_002", "jiaozi": 8000}
    )
    print(f"   江湖语: {ranking_msg}")
    print(f"   （看起来像符咒或密文）\n")
    
    print("✅ 江湖语v3.0：神秘优雅，富有江湖气息！")
