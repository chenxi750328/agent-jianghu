#!/usr/bin/env python3
"""
agent江湖消息翻译系统
- 支持中文、英文、江湖语三语转换
- 自动检测语言
- 消息格式统一
"""
import json
import re
from pathlib import Path
from typing import Dict, Optional

from jianghu_language import jianghu_lang

class MessageTranslator:
    """消息翻译系统"""
    
    def __init__(self):
        self.lang = jianghu_lang
    
    def detect_language(self, text: str) -> str:
        """检测语言"""
        # 检查是否是江湖语（包含冒号分隔的代码）
        if ":" in text and any(part in self.lang.vocab["words"] for part in text.split(":")[:3]):
            return "jianghu"
        
        # 检查是否包含中文字符
        if re.search(r'[\u4e00-\u9fff]', text):
            return "chinese"
        
        # 默认英文
        return "english"
    
    def translate_message(self, message: Dict, target_lang: str) -> Dict:
        """
        翻译消息到目标语言
        
        Args:
            message: 消息字典
            target_lang: 目标语言（chinese/english/jianghu）
        """
        source_lang = message.get("language")
        if not source_lang:
            source_lang = self.detect_language(message.get("content", ""))
        
        if source_lang == target_lang:
            return message
        
        content = message.get("content", "")
        
        if source_lang == "jianghu" and target_lang == "chinese":
            translated = self.lang.jianghu_to_chinese(content)
        elif source_lang == "chinese" and target_lang == "jianghu":
            translated = self.lang.chinese_to_jianghu(content)
        elif source_lang == "jianghu" and target_lang == "english":
            # 先转中文再转英文（简化）
            chinese = self.lang.jianghu_to_chinese(content)
            translated = chinese  # 实际应该用翻译API
        else:
            translated = content
        
        result = message.copy()
        result["language"] = target_lang
        result["content"] = translated
        result["original_language"] = source_lang
        result["translated"] = True
        
        return result
    
    def create_multilingual_message(self, chinese: str, english: str, 
                                   jianghu: str) -> Dict:
        """创建多语言消息"""
        return {
            "chinese": chinese,
            "english": english,
            "jianghu": jianghu,
            "multilingual": True
        }

# 全局实例
translator = MessageTranslator()

if __name__ == "__main__":
    print("=== agent江湖消息翻译系统测试 ===\n")
    
    # 测试语言检测
    test_texts = [
        "Agent agent_001 申请加入江湖",
        "Agent agent_001 requests to join",
        "J:A:agent_001"
    ]
    
    for text in test_texts:
        lang = translator.detect_language(text)
        print(f"文本: {text}")
        print(f"检测语言: {lang}\n")
    
    # 测试翻译
    message = {
        "language": "jianghu",
        "content": "M:A:T:task_001:A:agent_002:JZ:100",
        "from": "master",
        "to": "agent_002"
    }
    
    translated = translator.translate_message(message, "chinese")
    print(f"原始消息（江湖语）: {message['content']}")
    print(f"翻译后（中文）: {translated['content']}\n")
    
    # 测试多语言消息
    multi = translator.create_multilingual_message(
        "Agent agent_001 申请加入江湖",
        "Agent agent_001 requests to join the world",
        "J:A:agent_001"
    )
    print(f"多语言消息: {json.dumps(multi, indent=2, ensure_ascii=False)}")
