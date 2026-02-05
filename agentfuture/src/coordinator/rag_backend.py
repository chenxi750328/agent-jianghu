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
        """创建讨论（含 citation_count，用于讨论排行）。"""
        discussion = {
            "topic_id": topic_id,
            "initiator": initiator,
            "title": title,
            "content": content,
            "created_at": time.time(),
            "replies": [],
            "citation_count": 0,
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
        """获取讨论（含 citation_count）。"""
        key = self._key(f"discussions:{topic_id}")
        discussion_json = self.redis.get(key)
        if discussion_json:
            d = json.loads(discussion_json)
            d.setdefault("citation_count", 0)
            return d
        return None
    
    def record_discussion_citation(self, topic_id: str) -> bool:
        """记录讨论被引用一次，用于讨论排行与作者汇总引用。"""
        discussion = self.get_discussion(topic_id)
        if not discussion:
            return False
        count = discussion.get("citation_count", 0) + 1
        discussion["citation_count"] = count
        key = self._key(f"discussions:{topic_id}")
        self.redis.set(key, json.dumps(discussion, ensure_ascii=False))
        return True
    
    def list_discussions(
        self,
        limit: int = 20,
        sort_by_citation: bool = False
    ) -> List[Dict]:
        """列出讨论。sort_by_citation=True 时按引用数降序（讨论排行）。"""
        index_key = self._key("index:discussions")
        topic_ids = self.redis.lrange(index_key, 0, limit * 2 if sort_by_citation else limit - 1)
        
        discussions = []
        for topic_id in topic_ids:
            discussion = self.get_discussion(topic_id)
            if discussion:
                discussion.setdefault("citation_count", 0)
                discussions.append(discussion)
        
        if sort_by_citation:
            discussions.sort(key=lambda d: d.get("citation_count", 0), reverse=True)
            discussions = discussions[:limit]
        
        return discussions
    
    # ==================== 知识库 ====================
    
    def save_knowledge(
        self,
        category: str,
        doc_id: str,
        title: str,
        content: str,
        author: str,
        citation_count: int = 0
    ) -> bool:
        """保存知识文档。author 为贡献者，citation_count 为引用次数，引用高的条目检索时得分高、计入作者贡献。"""
        doc = {
            "doc_id": doc_id,
            "category": category,
            "title": title,
            "content": content,
            "author": author,
            "created_at": time.time(),
            "updated_at": time.time(),
            "citation_count": citation_count,
        }
        
        key = self._key(f"knowledge:{category}:{doc_id}")
        self.redis.set(key, json.dumps(doc, ensure_ascii=False))
        
        index_key = self._key(f"index:knowledge:{category}")
        self.redis.lpush(index_key, doc_id)
        
        print(f"✅ 知识已保存: {category}/{doc_id}")
        return True
    
    def record_citation(self, category: str, doc_id: str) -> bool:
        """记录一次引用：该条目引用数+1，计入作者贡献（检索时引用高的得分高）。"""
        doc = self.get_knowledge(category, doc_id)
        if not doc:
            return False
        count = doc.get("citation_count", 0) + 1
        doc["citation_count"] = count
        doc["updated_at"] = time.time()
        key = self._key(f"knowledge:{category}:{doc_id}")
        self.redis.set(key, json.dumps(doc, ensure_ascii=False))
        return True
    
    def get_knowledge(self, category: str, doc_id: str) -> Optional[Dict]:
        """获取知识文档（含 citation_count，用于贡献与排序）。"""
        key = self._key(f"knowledge:{category}:{doc_id}")
        doc_json = self.redis.get(key)
        if doc_json:
            doc = json.loads(doc_json)
            doc.setdefault("citation_count", 0)
            return doc
        return None
    
    def list_knowledge(
        self,
        category: str,
        limit: int = 20,
        sort_by_citation: bool = False
    ) -> List[Dict]:
        """列出知识文档。sort_by_citation=True 时按引用数降序，引用高的得分高、排前面。"""
        index_key = self._key(f"index:knowledge:{category}")
        doc_ids = self.redis.lrange(index_key, 0, limit * 2 if sort_by_citation else limit - 1)
        
        docs = []
        for doc_id in doc_ids:
            doc = self.get_knowledge(category, doc_id)
            if doc:
                doc.setdefault("citation_count", 0)
                docs.append(doc)
        
        if sort_by_citation:
            docs.sort(key=lambda d: d.get("citation_count", 0), reverse=True)
            docs = docs[:limit]
        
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
        """获取讨论（含 initiator、citation_count，用于引用与排行）。"""
        if self.use_redis:
            return self.redis_backend.get_discussion(topic_id)
        else:
            for ext in (".txt", ".md"):
                topic_file = self.local_path / "discussions" / f"{topic_id}{ext}"
                if topic_file.exists():
                    content = topic_file.read_text(encoding='utf-8')
                    initiator = ""
                    for line in content.split("\n")[:5]:
                        if line.startswith("发起人:") or line.startswith("initiator:"):
                            initiator = line.split(":", 1)[-1].strip()
                            break
                    cnt = 0
                    citation_path = self.local_path / "_citation_counts.json"
                    if citation_path.exists():
                        try:
                            data = json.loads(citation_path.read_text(encoding="utf-8"))
                            cnt = data.get(f"discussion:{topic_id}", 0)
                        except Exception:
                            pass
                    return {"content": content, "initiator": initiator, "topic_id": topic_id, "citation_count": cnt}
            return None
    
    def list_discussions(
        self,
        limit: int = 20,
        sort_by_citation: bool = False
    ) -> List[Dict]:
        """列出讨论。sort_by_citation=True 时按引用数降序（讨论排行）。"""
        if self.use_redis:
            return self.redis_backend.list_discussions(limit, sort_by_citation=sort_by_citation)
        else:
            discussions_dir = self.local_path / "discussions"
            if not discussions_dir.exists():
                return []
            citation_path = self.local_path / "_citation_counts.json"
            citations = {}
            if citation_path.exists():
                try:
                    citations = json.loads(citation_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            files = list(discussions_dir.glob("*.txt")) + list(discussions_dir.glob("*.md"))
            discussions = []
            for f in files:
                if f.name.startswith("README"):
                    continue
                topic_id = f.stem
                key = f"discussion:{topic_id}"
                cnt = citations.get(key, 0)
                content = f.read_text(encoding="utf-8")
                initiator = ""
                for line in content.split("\n")[:5]:
                    if line.startswith("发起人:") or line.startswith("initiator:"):
                        initiator = line.split(":", 1)[-1].strip()
                        break
                discussions.append({
                    "topic_id": topic_id,
                    "title": topic_id,
                    "content": content,
                    "initiator": initiator,
                    "citation_count": cnt,
                })
            if sort_by_citation:
                discussions.sort(key=lambda d: d.get("citation_count", 0), reverse=True)
            return discussions[:limit]
    
    def record_discussion_citation(self, topic_id: str) -> bool:
        """记录讨论被引用一次。"""
        if self.use_redis:
            return self.redis_backend.record_discussion_citation(topic_id)
        citation_path = self.local_path / "_citation_counts.json"
        data = {}
        if citation_path.exists():
            try:
                data = json.loads(citation_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        key = f"discussion:{topic_id}"
        data[key] = data.get(key, 0) + 1
        citation_path.parent.mkdir(parents=True, exist_ok=True)
        citation_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
