#!/usr/bin/env python3
"""
RAG协调器 - 统一RAG访问接口
支持本地文件和Redis两种后端
"""
from typing import Dict, List, Optional
from .rag_backend import HybridRAGBackend


class RAGCoordinator:
    """
    RAG协调器 - 统一接口
    
    使用方式：
        rag = RAGCoordinator(redis_host="192.168.1.100")
        
        # 创建讨论
        rag.create_discussion("topic_001", "agent1", "策略优化", "内容...")
        
        # 添加回复
        rag.add_reply("topic_001", "agent2", "我同意...")
        
        # 保存知识
        rag.save_knowledge("trading_strategy", "doc_001", "标题", "内容", "agent1")
    """
    
    def __init__(
        self,
        redis_host: Optional[str] = None,
        redis_port: int = 6379,
        local_path: str = "/home/cx/agentfuture/shared_rag"
    ):
        """
        初始化RAG协调器
        
        Args:
            redis_host: Redis服务器地址（None=自动检测）
            redis_port: Redis端口
            local_path: 本地文件路径（备用）
        """
        self.backend = HybridRAGBackend(redis_host, redis_port, local_path)
        self.use_redis = self.backend.use_redis
    
    def create_discussion(
        self,
        topic_id: str,
        initiator: str,
        title: str,
        content: str
    ) -> bool:
        """创建讨论"""
        return self.backend.create_discussion(topic_id, initiator, title, content)
    
    def add_reply(self, topic_id: str, replier: str, content: str) -> bool:
        """添加回复"""
        return self.backend.add_reply(topic_id, replier, content)
    
    def get_discussion(self, topic_id: str) -> Optional[Dict]:
        """获取讨论"""
        return self.backend.get_discussion(topic_id)
    
    def list_discussions(self, limit: int = 20) -> List[Dict]:
        """列出讨论"""
        return self.backend.list_discussions(limit)
    
    def save_knowledge(
        self,
        category: str,
        doc_id: str,
        title: str,
        content: str,
        author: str
    ) -> bool:
        """保存知识文档"""
        if self.use_redis:
            return self.backend.redis_backend.save_knowledge(category, doc_id, title, content, author)
        else:
            # 本地文件
            import time
            from pathlib import Path
            doc_file = Path(self.backend.local_path) / category / f"{doc_id}.md"
            doc_file.parent.mkdir(parents=True, exist_ok=True)
            with open(doc_file, 'w', encoding='utf-8') as f:
                f.write(f"# {title}\n\n")
                f.write(f"作者: {author}\n")
                f.write(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                f.write(content)
            return True
    
    def get_knowledge(self, category: str, doc_id: str) -> Optional[Dict]:
        """获取知识文档"""
        if self.use_redis:
            return self.backend.redis_backend.get_knowledge(category, doc_id)
        else:
            # 本地文件
            from pathlib import Path
            doc_file = Path(self.backend.local_path) / category / f"{doc_id}.md"
            if doc_file.exists():
                return {"content": doc_file.read_text(encoding='utf-8')}
            return None
    
    def list_knowledge(self, category: str, limit: int = 20) -> List[Dict]:
        """列出知识文档"""
        if self.use_redis:
            return self.backend.redis_backend.list_knowledge(category, limit)
        else:
            # 本地文件
            from pathlib import Path
            category_dir = Path(self.backend.local_path) / category
            if not category_dir.exists():
                return []
            files = list(category_dir.glob("*.md"))[:limit]
            docs = []
            for f in files:
                docs.append({
                    "doc_id": f.stem,
                    "content": f.read_text(encoding='utf-8')
                })
            return docs
