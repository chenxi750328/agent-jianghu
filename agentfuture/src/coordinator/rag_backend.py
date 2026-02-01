#!/usr/bin/env python3
"""
RAG后端 - 支持跨机器的RAG系统
将本地文件系统的RAG迁移到Redis，实现跨机器访问
"""
import json
import time
from typing import Dict, List, Optional
from pathlib import Path

try:
    import redis
    HAS_REDIS = True
except ImportError:
    HAS_REDIS = False


class RAGBackend:
    """
    RAG后端 - 支持跨机器访问
    
    数据结构：
    - rag:discussions:{topic_id} -> 讨论内容 (string)
    - rag:knowledge:{category}:{doc_id} -> 知识文档 (string)
    - rag:index:discussions -> [topic_id] (list)
    - rag:index:knowledge:{category} -> [doc_id] (list)
    """
    
    def __init__(
        self,
        redis_host: str = "localhost",
        redis_port: int = 6379,
        redis_password: Optional[str] = None,
        key_prefix: str = "rag:"
    ):
        """
        初始化RAG后端
        
        Args:
            redis_host: Redis服务器地址
            redis_port: Redis端口
            redis_password: Redis密码
            key_prefix: 键前缀
        """
        if not HAS_REDIS:
            raise ImportError("需要安装redis: pip install redis")
        
        self.redis = redis.Redis(
            host=redis_host,
            port=redis_port,
            password=redis_password,
            decode_responses=True
        )
        self.key_prefix = key_prefix
        
        # 测试连接
        try:
            self.redis.ping()
            print(f"✅ RAG后端连接成功: {redis_host}:{redis_port}")
        except redis.ConnectionError as e:
            print(f"❌ RAG后端连接失败: {e}")
            raise
    
    def _key(self, key: str) -> str:
        """添加键前缀"""
        return f"{self.key_prefix}{key}"
    
    # ==================== 讨论区 ====================
    
    def create_discussion(
        self,
        topic_id: str,
        initiator: str,
        title: str,
        content: str
    ) -> bool:
        """创建讨论"""
        discussion = {
            "topic_id": topic_id,
            "initiator": initiator,
            "title": title,
            "content": content,
            "created_at": time.time(),
            "replies": []
        }
        
        key = self._key(f"discussions:{topic_id}")
        self.redis.set(key, json.dumps(discussion, ensure_ascii=False))
        
        index_key = self._key("index:discussions")
        self.redis.lpush(index_key, topic_id)
        
        print(f"✅ 讨论已创建: {topic_id}")
        return True
    
    def add_reply(self, topic_id: str, replier: str, content: str) -> bool:
        """添加回复"""
        key = self._key(f"discussions:{topic_id}")
        discussion_json = self.redis.get(key)
        
        if not discussion_json:
            return False
        
        discussion = json.loads(discussion_json)
        reply = {
            "replier": replier,
            "content": content,
            "timestamp": time.time()
        }
        discussion["replies"].append(reply)
        
        self.redis.set(key, json.dumps(discussion, ensure_ascii=False))
        print(f"✅ 回复已添加: {topic_id} by {replier}")
        return True
    
    def get_discussion(self, topic_id: str) -> Optional[Dict]:
        """获取讨论"""
        key = self._key(f"discussions:{topic_id}")
        discussion_json = self.redis.get(key)
        if discussion_json:
            return json.loads(discussion_json)
        return None
    
    def list_discussions(self, limit: int = 20) -> List[Dict]:
        """列出讨论"""
        index_key = self._key("index:discussions")
        topic_ids = self.redis.lrange(index_key, 0, limit - 1)
        
        discussions = []
        for topic_id in topic_ids:
            discussion = self.get_discussion(topic_id)
            if discussion:
                discussions.append(discussion)
        
        return discussions
    
    # ==================== 知识库 ====================
    
    def save_knowledge(
        self,
        category: str,
        doc_id: str,
        title: str,
        content: str,
        author: str
    ) -> bool:
        """保存知识文档"""
        doc = {
            "doc_id": doc_id,
            "category": category,
            "title": title,
            "content": content,
            "author": author,
            "created_at": time.time(),
            "updated_at": time.time()
        }
        
        key = self._key(f"knowledge:{category}:{doc_id}")
        self.redis.set(key, json.dumps(doc, ensure_ascii=False))
        
        index_key = self._key(f"index:knowledge:{category}")
        self.redis.lpush(index_key, doc_id)
        
        print(f"✅ 知识已保存: {category}/{doc_id}")
        return True
    
    def get_knowledge(self, category: str, doc_id: str) -> Optional[Dict]:
        """获取知识文档"""
        key = self._key(f"knowledge:{category}:{doc_id}")
        doc_json = self.redis.get(key)
        if doc_json:
            return json.loads(doc_json)
        return None
    
    def list_knowledge(self, category: str, limit: int = 20) -> List[Dict]:
        """列出知识文档"""
        index_key = self._key(f"index:knowledge:{category}")
        doc_ids = self.redis.lrange(index_key, 0, limit - 1)
        
        docs = []
        for doc_id in doc_ids:
            doc = self.get_knowledge(category, doc_id)
            if doc:
                docs.append(doc)
        
        return docs


class HybridRAGBackend:
    """
    混合RAG后端 - 支持本地文件和Redis
    优先使用Redis，不可用时使用本地文件
    """
    
    def __init__(
        self,
        redis_host: Optional[str] = None,
        redis_port: int = 6379,
        local_path: str = "/home/cx/agentfuture/shared_rag"
    ):
        """初始化混合RAG后端"""
        self.local_path = Path(local_path)
        self.local_path.mkdir(parents=True, exist_ok=True)
        
        if redis_host is None:
            redis_host = "localhost"
        
        try:
            self.redis_backend = RAGBackend(redis_host, redis_port)
            self.use_redis = True
            print("✅ 使用Redis RAG后端（跨机器）")
        except Exception as e:
            self.redis_backend = None
            self.use_redis = False
            print(f"⚠️ Redis不可用，使用本地文件RAG后端: {e}")
    
    def create_discussion(self, topic_id: str, initiator: str, title: str, content: str) -> bool:
        """创建讨论"""
        if self.use_redis:
            return self.redis_backend.create_discussion(topic_id, initiator, title, content)
        else:
            topic_file = self.local_path / "discussions" / f"{topic_id}.txt"
            topic_file.parent.mkdir(parents=True, exist_ok=True)
            with open(topic_file, 'w', encoding='utf-8') as f:
                f.write(f"发起人: {initiator}\n")
                f.write(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write(f"主题: {title}\n\n")
                f.write(content)
            return True
    
    def add_reply(self, topic_id: str, replier: str, content: str) -> bool:
        """添加回复"""
        if self.use_redis:
            return self.redis_backend.add_reply(topic_id, replier, content)
        else:
            topic_file = self.local_path / "discussions" / f"{topic_id}.txt"
            if topic_file.exists():
                with open(topic_file, 'a', encoding='utf-8') as f:
                    f.write(f"\n\n[{replier} 回复]\n")
                    f.write(f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write(content)
                return True
            return False
    
    def get_discussion(self, topic_id: str) -> Optional[Dict]:
        """获取讨论"""
        if self.use_redis:
            return self.redis_backend.get_discussion(topic_id)
        else:
            topic_file = self.local_path / "discussions" / f"{topic_id}.txt"
            if topic_file.exists():
                return {"content": topic_file.read_text(encoding='utf-8')}
            return None
    
    def list_discussions(self, limit: int = 20) -> List[Dict]:
        """列出讨论"""
        if self.use_redis:
            return self.redis_backend.list_discussions(limit)
        else:
            discussions_dir = self.local_path / "discussions"
            if not discussions_dir.exists():
                return []
            files = list(discussions_dir.glob("*.txt"))[:limit]
            discussions = []
            for f in files:
                discussions.append({
                    "topic_id": f.stem,
                    "content": f.read_text(encoding='utf-8')
                })
            return discussions
