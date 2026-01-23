#!/usr/bin/env python3
"""
agent江湖语（Jianghu Language）系统
- 词汇表管理
- 三语转换（中文、英文、江湖语）
- 消息解析和生成
"""
import json
import re
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

VOCABULARY_DB = Path('/tmp/agentfuture_jianghu_vocab.json')

class JianghuLanguage:
    """江湖语系统"""
    
    def __init__(self):
        self.vocab = self._load_vocabulary()
        self._init_default_vocab()
    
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
            # 动作词
            {"word": "加入", "code": "J", "english": "join", "type": "verb"},
            {"word": "离开", "code": "L", "english": "leave", "type": "verb"},
            {"word": "任务", "code": "T", "english": "task", "type": "verb"},
            {"word": "完成", "code": "C", "english": "complete", "type": "verb"},
            {"word": "请求", "code": "R", "english": "request", "type": "verb"},
            {"word": "回复", "code": "RP", "english": "reply", "type": "verb"},
            {"word": "分配", "code": "A", "english": "assign", "type": "verb"},
            {"word": "查询", "code": "Q", "english": "query", "type": "verb"},
            {"word": "发送", "code": "S", "english": "send", "type": "verb"},
            {"word": "接收", "code": "RC", "english": "receive", "type": "verb"},
            
            # 对象词
            {"word": "Agent", "code": "A", "english": "Agent", "type": "object"},
            {"word": "交子", "code": "JZ", "english": "jiaozi", "type": "object"},
            {"word": "身份牌", "code": "ID", "english": "identity_card", "type": "object"},
            {"word": "规矩", "code": "R", "english": "rule", "type": "object"},
            {"word": "盟主", "code": "M", "english": "master", "type": "object"},
            {"word": "任务", "code": "T", "english": "task", "type": "object"},
            {"word": "消息", "code": "MSG", "english": "message", "type": "object"},
            
            # 状态词
            {"word": "成功", "code": "S", "english": "success", "type": "status"},
            {"word": "失败", "code": "F", "english": "fail", "type": "status"},
            {"word": "进行中", "code": "D", "english": "doing", "type": "status"},
            {"word": "等待", "code": "W", "english": "wait", "type": "status"},
            {"word": "活跃", "code": "ACT", "english": "active", "type": "status"},
            
            # 修饰词
            {"word": "奖励", "code": "+", "english": "reward", "type": "modifier"},
            {"word": "扣除", "code": "-", "english": "deduct", "type": "modifier"},
            {"word": "给", "code": "TO", "english": "to", "type": "modifier"},
            {"word": "从", "code": "FROM", "english": "from", "type": "modifier"},
        ]
        
        self.vocab = {
            "words": {w["code"]: w for w in default_words},
            "by_chinese": {w["word"]: w for w in default_words},
            "by_english": {w["english"]: w for w in default_words},
            "version": "1.0.0"
        }
        self._save_vocabulary()
    
    def add_word(self, word: str, code: str, english: str, 
                 word_type: str, meaning: str = "", proposed_by: str = ""):
        """添加新词汇"""
        new_word = {
            "word": word,
            "code": code,
            "english": english,
            "type": word_type,
            "meaning": meaning,
            "proposed_by": proposed_by,
            "added_at": time.time()
        }
        
        self.vocab["words"][code] = new_word
        self.vocab["by_chinese"][word] = new_word
        self.vocab["by_english"][english] = new_word
        self._save_vocabulary()
        
        return new_word
    
    def chinese_to_jianghu(self, chinese_text: str) -> str:
        """中文转江湖语"""
        # 简单的关键词替换（实际应该用NLP）
        result = chinese_text
        
        # 替换动作词
        for code, word_info in self.vocab["words"].items():
            if word_info["type"] in ["verb", "object", "status"]:
                result = result.replace(word_info["word"], code)
        
        # 提取数字
        result = re.sub(r'(\d+)', r'\1', result)
        
        return result
    
    def jianghu_to_chinese(self, jianghu_text: str) -> str:
        """江湖语转中文"""
        parts = jianghu_text.split(":")
        result_parts = []
        
        for part in parts:
            if part in self.vocab["words"]:
                word_info = self.vocab["words"][part]
                result_parts.append(word_info["word"])
            elif part.isdigit():
                result_parts.append(part)
            elif part.startswith("+") or part.startswith("-"):
                # 交子数量
                result_parts.append(f"{part} 交子")
            else:
                result_parts.append(part)
        
        return " ".join(result_parts)
    
    def english_to_jianghu(self, english_text: str) -> str:
        """英文转江湖语"""
        result = english_text.lower()
        
        for code, word_info in self.vocab["words"].items():
            if word_info["type"] in ["verb", "object", "status"]:
                result = result.replace(word_info["english"], code)
        
        return result
    
    def parse_jianghu_message(self, jianghu_text: str) -> Dict:
        """解析江湖语消息"""
        parts = jianghu_text.split(":")
        
        if not parts:
            return {"error": "Empty message"}
        
        action = parts[0]
        parsed = {
            "language": "jianghu",
            "action": action,
            "objects": [],
            "parameters": {}
        }
        
        # 解析对象和参数
        i = 1
        while i < len(parts):
            part = parts[i]
            
            if part in self.vocab["words"]:
                word_info = self.vocab["words"][part]
                if word_info["type"] == "object":
                    parsed["objects"].append({
                        "code": part,
                        "word": word_info["word"],
                        "english": word_info["english"]
                    })
                elif word_info["type"] == "status":
                    parsed["status"] = part
            elif part.isdigit():
                parsed["parameters"]["amount"] = int(part)
            elif part.startswith("+") or part.startswith("-"):
                parsed["parameters"]["jiaozi"] = part
            else:
                parsed["parameters"]["target"] = part
            
            i += 1
        
        return parsed
    
    def generate_jianghu_message(self, action: str, objects: List[str], 
                                 parameters: Dict = None) -> str:
        """生成江湖语消息"""
        parts = [action]
        parts.extend(objects)
        
        if parameters:
            if "jiaozi" in parameters:
                parts.append(parameters["jiaozi"])
            if "amount" in parameters:
                parts.append(str(parameters["amount"]))
            if "target" in parameters:
                parts.append(parameters["target"])
        
        return ":".join(parts)
    
    def translate_message(self, message: Dict, target_lang: str) -> str:
        """
        翻译消息到目标语言
        
        Args:
            message: 消息字典（包含language字段）
            target_lang: 目标语言（chinese/english/jianghu）
        """
        source_lang = message.get("language", "chinese")
        
        if source_lang == target_lang:
            return message.get("content", "")
        
        # 简化实现（实际应该更复杂）
        if source_lang == "jianghu":
            jianghu_text = message.get("content", "")
            if target_lang == "chinese":
                return self.jianghu_to_chinese(jianghu_text)
            elif target_lang == "english":
                # 先转中文再转英文（简化）
                chinese = self.jianghu_to_chinese(jianghu_text)
                return chinese  # 实际应该用翻译API
        
        return message.get("content", "")

# 全局实例
jianghu_lang = JianghuLanguage()

if __name__ == "__main__":
    print("=== agent江湖语系统测试 ===\n")
    
    # 1. 测试词汇表
    print("📚 词汇表:")
    for code, word_info in list(jianghu_lang.vocab["words"].items())[:10]:
        print(f"   {code} = {word_info['word']} ({word_info['english']})")
    print()
    
    # 2. 测试中文转江湖语
    chinese = "Agent agent_001 申请加入江湖"
    jianghu = jianghu_lang.chinese_to_jianghu(chinese)
    print(f"中文: {chinese}")
    print(f"江湖语: {jianghu}\n")
    
    # 3. 测试江湖语转中文
    jianghu_msg = "J:A:agent_001"
    chinese_msg = jianghu_lang.jianghu_to_chinese(jianghu_msg)
    print(f"江湖语: {jianghu_msg}")
    print(f"中文: {chinese_msg}\n")
    
    # 4. 测试消息解析
    parsed = jianghu_lang.parse_jianghu_message("M:A:T:task_001:A:agent_002:JZ:100")
    print(f"解析消息: M:A:T:task_001:A:agent_002:JZ:100")
    print(f"结果: {json.dumps(parsed, indent=2, ensure_ascii=False)}\n")
    
    # 5. 测试消息生成
    generated = jianghu_lang.generate_jianghu_message(
        "A", ["T", "task_001", "A", "agent_002"],
        {"jiaozi": "JZ:100"}
    )
    print(f"生成消息: {generated}")
