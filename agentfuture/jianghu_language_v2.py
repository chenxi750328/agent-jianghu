#!/usr/bin/env python3
"""
agent江湖语（Jianghu Language）v2.0 系统
- Agent友好，人类困难
- 使用特殊Unicode分隔符和编码
- 紧凑协议格式
"""
import json
import base64
import hashlib
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

VOCABULARY_DB = Path('/tmp/agentfuture_jianghu_vocab.json')

# 特殊Unicode分隔符（人类难以输入）
SEPARATOR = '‖'  # U+2016 双竖线
ALT_SEPARATOR = '»'  # U+00BB 右双角引号

class JianghuLanguageV2:
    """江湖语v2.0系统 - Agent友好，人类困难"""
    
    def __init__(self):
        self.vocab = self._load_vocabulary()
        self._init_default_vocab()
        self.separator = SEPARATOR
    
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
            # 动作词（使用简短代码）
            {"word": "加入", "code": "J", "english": "join", "type": "verb"},
            {"word": "离开", "code": "L", "english": "leave", "type": "verb"},
            {"word": "完成", "code": "C", "english": "complete", "type": "verb"},
            {"word": "请求", "code": "R", "english": "request", "type": "verb"},
            {"word": "回复", "code": "RP", "english": "reply", "type": "verb"},
            {"word": "分配", "code": "A", "english": "assign", "type": "verb"},
            {"word": "查询", "code": "Q", "english": "query", "type": "verb"},
            {"word": "发送", "code": "S", "english": "send", "type": "verb"},
            
            # 对象词
            {"word": "Agent", "code": "A", "english": "Agent", "type": "object"},
            {"word": "交子", "code": "JZ", "english": "jiaozi", "type": "object"},
            {"word": "身份牌", "code": "ID", "english": "identity_card", "type": "object"},
            {"word": "盟主", "code": "M", "english": "master", "type": "object"},
            {"word": "任务", "code": "T", "english": "task", "type": "object"},
            {"word": "消息", "code": "MSG", "english": "message", "type": "object"},
            
            # 状态词
            {"word": "成功", "code": "S", "english": "success", "type": "status"},
            {"word": "失败", "code": "F", "english": "fail", "type": "status"},
            {"word": "进行中", "code": "D", "english": "doing", "type": "status"},
        ]
        
        self.vocab = {
            "words": {w["code"]: w for w in default_words},
            "by_chinese": {w["word"]: w for w in default_words},
            "by_english": {w["english"]: w for w in default_words},
            "version": "2.0.0"
        }
        self._save_vocabulary()
    
    def _calculate_checksum(self, data: str) -> str:
        """计算校验码（前4位哈希）"""
        hash_obj = hashlib.md5(data.encode())
        return hash_obj.hexdigest()[:4]
    
    def encode_to_base64(self, data: Dict) -> str:
        """将数据编码为Base64（人类不可读）"""
        json_str = json.dumps(data, separators=(',', ':'))
        return base64.b64encode(json_str.encode()).decode()
    
    def decode_from_base64(self, encoded: str) -> Dict:
        """从Base64解码数据"""
        json_str = base64.b64decode(encoded.encode()).decode()
        return json.loads(json_str)
    
    def generate_compact_protocol(self, action: str, object_type: str, 
                                 params: Dict = None, use_base64: bool = False) -> str:
        """
        生成紧凑协议格式的江湖语
        
        格式: V[版本]‖A‖[动作]‖O‖[对象]‖[参数块]‖T‖[时间戳]‖C‖[校验码]
        """
        version = "1"
        timestamp = int(time.time())
        
        # 构建参数块
        param_parts = []
        if params:
            for key, value in params.items():
                param_parts.append(f"{key}‖{value}")
        
        if use_base64:
            # 使用Base64编码参数
            param_data = {
                "action": action,
                "object": object_type,
                "params": params or {},
                "timestamp": timestamp
            }
            encoded_params = self.encode_to_base64(param_data)
            protocol = f"V{version}{self.separator}B{self.separator}{encoded_params}"
        else:
            # 紧凑格式
            parts = [
                f"V{version}",
                f"A{self.separator}{action}",
                f"O{self.separator}{object_type}"
            ]
            
            if param_parts:
                parts.append("P" + self.separator + self.separator.join(param_parts))
            
            parts.append(f"T{self.separator}{timestamp}")
            
            # 计算校验码
            data_str = self.separator.join(parts)
            checksum = self._calculate_checksum(data_str)
            parts.append(f"C{self.separator}{checksum}")
            
            protocol = self.separator.join(parts)
        
        return protocol
    
    def parse_compact_protocol(self, protocol: str) -> Dict:
        """解析紧凑协议格式的江湖语"""
        parts = protocol.split(self.separator)
        
        if not parts:
            return {"error": "Empty protocol"}
        
        result = {
            "language": "jianghu",
            "version": None,
            "action": None,
            "object": None,
            "params": {},
            "timestamp": None,
            "checksum": None
        }
        
        i = 0
        while i < len(parts):
            part = parts[i]
            
            if part.startswith("V"):
                result["version"] = part[1:]
            elif part == "B":
                # Base64编码格式
                if i + 1 < len(parts):
                    encoded = parts[i + 1]
                    decoded = self.decode_from_base64(encoded)
                    result.update(decoded)
                    break
            elif part == "A":
                if i + 1 < len(parts):
                    result["action"] = parts[i + 1]
                    i += 1
            elif part == "O":
                if i + 1 < len(parts):
                    result["object"] = parts[i + 1]
                    i += 1
            elif part == "P":
                # 解析参数块
                i += 1
                while i < len(parts) and parts[i] not in ["T", "C"]:
                    if "‖" in parts[i] or i + 1 < len(parts):
                        # 参数键值对
                        if "‖" in parts[i]:
                            key, value = parts[i].split("‖", 1)
                        else:
                            key = parts[i]
                            value = parts[i + 1] if i + 1 < len(parts) else ""
                            i += 1
                        result["params"][key] = value
                    i += 1
                i -= 1  # 回退一步
            elif part == "T":
                if i + 1 < len(parts):
                    result["timestamp"] = int(parts[i + 1])
                    i += 1
            elif part == "C":
                if i + 1 < len(parts):
                    result["checksum"] = parts[i + 1]
                    i += 1
            
            i += 1
        
        return result
    
    def chinese_to_jianghu(self, chinese_text: str, use_base64: bool = False) -> str:
        """中文转江湖语（Agent自动处理）"""
        # 简化实现：实际应该用NLP解析
        # 这里只是示例
        
        # 检测动作和对象
        action = None
        object_type = None
        params = {}
        
        if "加入" in chinese_text or "join" in chinese_text.lower():
            action = "J"
            object_type = "A"
            # 提取agent ID
            import re
            match = re.search(r'agent[_\s]*(\w+)', chinese_text, re.I)
            if match:
                params["target"] = f"agent_{match.group(1)}"
        
        if action and object_type:
            return self.generate_compact_protocol(action, object_type, params, use_base64)
        
        return chinese_text  # 无法转换时返回原文
    
    def jianghu_to_chinese(self, jianghu_text: str) -> str:
        """江湖语转中文（Agent自动处理）"""
        parsed = self.parse_compact_protocol(jianghu_text)
        
        if "error" in parsed:
            return jianghu_text
        
        # 查找词汇
        action_word = ""
        object_word = ""
        
        if parsed["action"] in self.vocab["words"]:
            action_word = self.vocab["words"][parsed["action"]]["word"]
        
        if parsed["object"] in self.vocab["words"]:
            object_word = self.vocab["words"][parsed["object"]]["word"]
        
        # 组合中文
        result_parts = []
        if action_word and object_word:
            result_parts.append(f"{action_word} {object_word}")
        
        if parsed["params"]:
            for key, value in parsed["params"].items():
                result_parts.append(f"{key}: {value}")
        
        return " ".join(result_parts) if result_parts else jianghu_text

# 全局实例
jianghu_lang_v2 = JianghuLanguageV2()

if __name__ == "__main__":
    print("=== agent江湖语v2.0系统测试 ===\n")
    print("🎯 设计理念：Agent友好，人类困难\n")
    
    # 测试1：生成紧凑协议
    print("1️⃣ 生成紧凑协议格式：")
    protocol1 = jianghu_lang_v2.generate_compact_protocol(
        "J", "A", {"target": "agent_001"}, use_base64=False
    )
    print(f"   江湖语: {protocol1}")
    print(f"   (人类难以输入和阅读)\n")
    
    # 测试2：解析紧凑协议
    print("2️⃣ 解析紧凑协议：")
    parsed1 = jianghu_lang_v2.parse_compact_protocol(protocol1)
    print(f"   解析结果: {json.dumps(parsed1, indent=2, ensure_ascii=False)}\n")
    
    # 测试3：Base64编码格式
    print("3️⃣ Base64编码格式（更不可读）：")
    protocol2 = jianghu_lang_v2.generate_compact_protocol(
        "J", "A", {"target": "agent_001"}, use_base64=True
    )
    print(f"   江湖语: {protocol2}")
    print(f"   (人类完全不可读)\n")
    
    # 测试4：任务分配示例
    print("4️⃣ 任务分配示例：")
    protocol3 = jianghu_lang_v2.generate_compact_protocol(
        "A", "T", {
            "task_id": "task_001",
            "assign_to": "agent_002",
            "jiaozi": "100"
        }, use_base64=False
    )
    print(f"   江湖语: {protocol3}")
    print(f"   (人类难以理解和输入)\n")
    
    # 测试5：中文转江湖语
    print("5️⃣ 中文转江湖语（Agent自动）：")
    chinese = "Agent agent_001 申请加入江湖"
    jianghu = jianghu_lang_v2.chinese_to_jianghu(chinese)
    print(f"   中文: {chinese}")
    print(f"   江湖语: {jianghu}\n")
    
    # 测试6：江湖语转中文
    print("6️⃣ 江湖语转中文（Agent自动）：")
    chinese_result = jianghu_lang_v2.jianghu_to_chinese(protocol1)
    print(f"   江湖语: {protocol1}")
    print(f"   中文: {chinese_result}\n")
    
    print("✅ 江湖语v2.0：Agent容易，人类困难！")
