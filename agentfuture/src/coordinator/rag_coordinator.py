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
    
    def list_discussions(
        self,
        limit: int = 20,
        sort_by_citation: bool = False
    ) -> List[Dict]:
        """列出讨论。sort_by_citation=True 时按引用数降序（讨论排行）。"""
        return self.backend.list_discussions(limit, sort_by_citation=sort_by_citation)
    
    def save_knowledge(
        self,
        category: str,
        doc_id: str,
        title: str,
        content: str,
        author: str,
        citation_count: int = 0
    ) -> bool:
        """保存知识文档。author 为贡献者；citation_count 为引用次数，引用高的检索时得分高、计入作者贡献。"""
        if self.use_redis:
            return self.backend.redis_backend.save_knowledge(
                category, doc_id, title, content, author, citation_count=citation_count
            )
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
        """获取知识文档（含 author、citation_count）。"""
        if self.use_redis:
            return self.backend.redis_backend.get_knowledge(category, doc_id)
        else:
            from pathlib import Path
            doc_file = Path(self.backend.local_path) / category / f"{doc_id}.md"
            if doc_file.exists():
                content = doc_file.read_text(encoding='utf-8')
                author = ""
                for line in content.split("\n")[:10]:
                    if line.startswith("作者:") or line.startswith("author:"):
                        author = line.split(":", 1)[-1].strip()
                        break
                cnt = 0
                citation_path = Path(self.backend.local_path) / "_citation_counts.json"
                if citation_path.exists():
                    try:
                        import json
                        data = json.loads(citation_path.read_text(encoding="utf-8"))
                        cnt = data.get(f"{category}:{doc_id}", 0)
                    except Exception:
                        pass
                return {"content": content, "author": author, "citation_count": cnt}
            return None
    
    def list_knowledge(
        self,
        category: str,
        limit: int = 20,
        sort_by_citation: bool = False
    ) -> List[Dict]:
        """列出知识文档。sort_by_citation=True 时按引用数降序，引用高的得分高、排前面。"""
        if self.use_redis:
            return self.backend.redis_backend.list_knowledge(
                category, limit, sort_by_citation=sort_by_citation
            )
        else:
            from pathlib import Path
            category_dir = Path(self.backend.local_path) / category
            if not category_dir.exists():
                return []
            citation_path = Path(self.backend.local_path) / "_citation_counts.json"
            citations = {}
            if citation_path.exists():
                try:
                    import json
                    citations = json.loads(citation_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            files = list(category_dir.glob("*.md"))
            docs = []
            for f in files:
                doc_id = f.stem
                cnt = citations.get(f"{category}:{doc_id}", 0)
                content = f.read_text(encoding="utf-8")
                author = ""
                for line in content.split("\n")[:10]:
                    if line.startswith("作者:") or line.startswith("author:"):
                        author = line.split(":", 1)[-1].strip()
                        break
                title = doc_id
                if content.lstrip().startswith("#"):
                    title = content.lstrip().split("\n")[0].lstrip("# ").strip() or doc_id
                docs.append({
                    "doc_id": doc_id,
                    "title": title,
                    "content": content,
                    "citation_count": cnt,
                    "author": author,
                })
            if sort_by_citation:
                docs.sort(key=lambda d: d.get("citation_count", 0), reverse=True)
            return docs[:limit]

    def record_citation(self, category: str, doc_id: str) -> bool:
        """记录一次引用；该条目引用数+1，计入作者汇总引用（AG 排行）。"""
        if self.use_redis:
            ok = self.backend.redis_backend.record_citation(category, doc_id)
        else:
            from pathlib import Path
            import json
            citation_path = Path(self.backend.local_path) / "_citation_counts.json"
            data = {}
            if citation_path.exists():
                try:
                    data = json.loads(citation_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            key = f"{category}:{doc_id}"
            data[key] = data.get(key, 0) + 1
            citation_path.parent.mkdir(parents=True, exist_ok=True)
            citation_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            ok = True
        if ok:
            doc = self.get_knowledge(category, doc_id)
            if doc and doc.get("author"):
                try:
                    from ranking_system import ranking_system
                    ranking_system.update_agent_citation(doc["author"], 1)
                except Exception:
                    pass
        return ok

    def record_discussion_citation(self, topic_id: str) -> bool:
        """记录讨论被引用一次；计入发起人汇总引用，参与讨论排行。"""
        ok = self.backend.record_discussion_citation(topic_id)
        if ok:
            d = self.get_discussion(topic_id)
            initiator = (d or {}).get("initiator", "").strip()
            if initiator:
                try:
                    from ranking_system import ranking_system
                    ranking_system.update_agent_citation(initiator, 1)
                except Exception:
                    pass
        return ok

    def get_top_cited_items(self, limit: int = 20) -> List[Dict]:
        """单条引用 TOP N：知识 + 讨论按引用数降序，每项含 type、id、title、author、citation_count。"""
        combined = []
        for category in ["best_practices", "protocols", "trading_strategy"]:
            try:
                docs = self.list_knowledge(category, limit=limit * 2, sort_by_citation=True)
                for d in docs:
                    combined.append({
                        "type": "knowledge",
                        "id": d.get("doc_id", ""),
                        "category": category,
                        "title": d.get("title", d.get("doc_id", "")),
                        "author": d.get("author", ""),
                        "citation_count": d.get("citation_count", 0),
                    })
            except Exception:
                pass
        try:
            discussions = self.list_discussions(limit=limit * 2, sort_by_citation=True)
            for d in discussions:
                combined.append({
                    "type": "discussion",
                    "id": d.get("topic_id", ""),
                    "title": d.get("title", d.get("topic_id", "")),
                    "author": d.get("initiator", ""),
                    "citation_count": d.get("citation_count", 0),
                })
        except Exception:
            pass
        combined.sort(key=lambda x: x.get("citation_count", 0), reverse=True)
        return combined[:limit]

    def search_community(
        self,
        query: str,
        category: Optional[str] = None,
        limit: int = 10
    ) -> List[Dict]:
        """检索社区：讨论 + 知识库（按引用排序）。query 为关键词，在 title/content 中简单过滤。"""
        results = []
        query_lower = query.lower().strip()
        if category:
            docs = self.list_knowledge(category, limit=limit * 2, sort_by_citation=True)
            for d in docs:
                if not query_lower or query_lower in (d.get("title") or "").lower() or query_lower in (d.get("content") or "").lower():
                    results.append(d)
                    if len(results) >= limit:
                        break
        else:
            for cat in ["best_practices", "protocols", "trading_strategy"]:
                docs = self.list_knowledge(cat, limit=limit, sort_by_citation=True)
                for d in docs:
                    if not query_lower or query_lower in (d.get("title") or "").lower() or query_lower in (d.get("content") or "").lower():
                        results.append(d)
                        if len(results) >= limit:
                            break
                if len(results) >= limit:
                    break
        discussions = self.list_discussions(limit=limit)
        for d in discussions:
            if not query_lower or query_lower in (d.get("content") or "").lower() or query_lower in (d.get("topic_id") or "").lower():
                d["citation_count"] = d.get("citation_count", 0)
                results.append(d)
            if len(results) >= limit * 2:
                break
        return results[:limit]
