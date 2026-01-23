# 本地RAG系统技术方案

**日期**: 2026-01-20  
**目标**: 为所有Agent提供知识管理和检索能力

---

## 📋 需求分析

### 核心需求

1. **本地部署**：不依赖外部API
2. **Agent通用**：其他Agent通过接口文档即可使用
3. **知识类型**：
   - 经验教训（Lessons Learned）
   - 规则约束（Rules & Constraints）
   - 项目说明（Project Documentation）
   - 使用方式（Usage Guide）
   - 接口文档（API Reference）

### 关键能力

- ✅ 语义检索（基于向量）
- ✅ 关键词检索（基于BM25）
- ✅ 混合检索（结合两者）
- ✅ 增量更新（添加新文档）
- ✅ 版本管理（追踪变更）

---

## 🎯 技术方案对比

### 方案1: ChromaDB + sentence-transformers ⭐ 推荐

**架构**:
```
知识文档(.md)
    ↓
文档解析器
    ↓
sentence-transformers (本地嵌入模型)
    ↓
ChromaDB (本地向量数据库)
    ↓
检索接口 (HTTP API)
```

**优点**:
- ✅ 完全本地，无需外部API
- ✅ 简单易用，配置少
- ✅ 自动持久化
- ✅ 支持元数据过滤
- ✅ Python生态完善

**缺点**:
- ⚠️ 性能适中（适合中小规模）
- ⚠️ 功能相对基础

**适用场景**: **中小规模知识库（<10万文档）** ← 我们的场景

**技术栈**:
```python
chroma==0.4.22
sentence-transformers==2.2.2
fastapi==0.109.0
uvicorn==0.27.0
```

---

### 方案2: FAISS + sentence-transformers

**架构**:
```
知识文档(.md)
    ↓
文档解析器
    ↓
sentence-transformers
    ↓
FAISS (向量索引)
    ↓
检索接口
```

**优点**:
- ✅ 性能极高
- ✅ Facebook出品，成熟稳定
- ✅ 支持GPU加速

**缺点**:
- ⚠️ 需要手动管理元数据
- ⚠️ 持久化需要额外处理
- ⚠️ 配置较复杂

**适用场景**: 大规模向量检索（>10万文档）

---

### 方案3: Qdrant (本地模式)

**架构**:
```
知识文档(.md)
    ↓
文档解析器
    ↓
sentence-transformers
    ↓
Qdrant (向量数据库)
    ↓
REST API
```

**优点**:
- ✅ 功能强大（过滤、聚类、推荐）
- ✅ 完整的REST API
- ✅ 支持多种向量相似度算法
- ✅ 性能优秀

**缺点**:
- ⚠️ 需要独立服务（Docker或二进制）
- ⚠️ 资源占用较高
- ⚠️ 配置复杂

**适用场景**: 企业级应用

---

### 方案4: LangChain + 本地向量库

**架构**:
```
知识文档(.md)
    ↓
LangChain TextSplitter
    ↓
sentence-transformers
    ↓
FAISS/Chroma (通过LangChain)
    ↓
LangChain RetrievalQA
```

**优点**:
- ✅ 高层抽象，快速开发
- ✅ 丰富的工具链
- ✅ 与LLM集成良好

**缺点**:
- ⚠️ 抽象层可能影响性能
- ⚠️ 依赖较多
- ⚠️ 定制化受限

**适用场景**: 快速原型，LLM应用

---

## 🏆 推荐方案：ChromaDB + sentence-transformers

### 为什么选择这个方案？

1. **简单易用**
   - 5分钟搭建完成
   - 最少的配置
   - 自动管理索引

2. **完全本地**
   - 无需外部API
   - 数据隐私保护
   - 离线可用

3. **功能完善**
   - 向量检索
   - 元数据过滤
   - 混合检索（可选BM25）
   - 自动持久化

4. **Agent友好**
   - HTTP REST API
   - 清晰的接口文档
   - Python/cURL示例

---

## 🏗️ 系统架构设计

### 整体架构

```
┌─────────────────────────────────────────────────────────────┐
│                        RAG Service                          │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐    ┌──────────────┐   ┌──────────────┐  │
│  │   FastAPI    │───▶│  Embedding   │──▶│   ChromaDB   │  │
│  │  (REST API)  │    │    Model     │   │  (Vector DB) │  │
│  └──────────────┘    └──────────────┘   └──────────────┘  │
│         │                                        │          │
│         │                                        │          │
│         ▼                                        ▼          │
│  ┌──────────────┐                      ┌──────────────┐   │
│  │   接口文档    │                      │  持久化存储   │   │
│  │  (Swagger)   │                      │  (本地文件)   │   │
│  └──────────────┘                      └──────────────┘   │
│                                                             │
└─────────────────────────────────────────────────────────────┘
                           │
                           │ HTTP API
                           ▼
        ┌──────────────────────────────────────┐
        │         Agent / 用户 / 系统           │
        └──────────────────────────────────────┘
```

### 数据流

```
1. 写入流程
   Markdown文档 → 文本分块 → 生成向量 → 存入ChromaDB

2. 检索流程
   查询文本 → 生成向量 → 相似度检索 → 返回Top-K结果

3. 更新流程
   新文档 → 检查是否存在 → 更新/添加 → 自动持久化
```

---

## 📁 目录结构

```
rag_system/
├── README.md                 # 系统说明
├── API.md                    # 接口文档（Agent必读）
├── requirements.txt          # Python依赖
├── config.yaml              # 配置文件
│
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI应用
│   ├── models.py            # 数据模型
│   ├── embedder.py          # 嵌入模型
│   ├── vector_store.py      # ChromaDB封装
│   ├── retriever.py         # 检索逻辑
│   └── utils.py             # 工具函数
│
├── knowledge/               # 知识库（Markdown）
│   ├── lessons_learned/     # 经验教训
│   ├── rules/               # 规则约束
│   ├── guides/              # 使用指南
│   └── projects/            # 项目文档
│
├── data/
│   └── chroma/              # ChromaDB持久化
│
├── scripts/
│   ├── init_db.py           # 初始化数据库
│   ├── add_document.py      # 添加文档
│   └── test_api.py          # 测试API
│
└── tests/
    └── test_rag.py          # 单元测试
```

---

## 🔌 接口设计

### RESTful API

#### 1. 添加文档
```http
POST /api/v1/documents
Content-Type: application/json

{
  "id": "lesson-001",
  "content": "经验教训内容...",
  "metadata": {
    "type": "lesson_learned",
    "tags": ["data_leakage", "validation"],
    "date": "2026-01-20",
    "author": "agent"
  }
}

Response: 201 Created
{
  "id": "lesson-001",
  "message": "Document added successfully"
}
```

#### 2. 检索文档
```http
POST /api/v1/search
Content-Type: application/json

{
  "query": "如何避免数据泄漏？",
  "top_k": 5,
  "filters": {
    "type": "lesson_learned",
    "tags": ["validation"]
  }
}

Response: 200 OK
{
  "results": [
    {
      "id": "lesson-001",
      "content": "...",
      "metadata": {...},
      "score": 0.95
    },
    ...
  ],
  "total": 5
}
```

#### 3. 更新文档
```http
PUT /api/v1/documents/{id}
Content-Type: application/json

{
  "content": "更新后的内容...",
  "metadata": {...}
}

Response: 200 OK
```

#### 4. 删除文档
```http
DELETE /api/v1/documents/{id}

Response: 204 No Content
```

#### 5. 列出所有文档
```http
GET /api/v1/documents?type=lesson_learned&limit=10

Response: 200 OK
{
  "documents": [...],
  "total": 100
}
```

---

## 🔧 技术实现要点

### 1. 嵌入模型选择

推荐模型：**all-MiniLM-L6-v2**

```python
from sentence_transformers import SentenceTransformer

model = SentenceTransformer('all-MiniLM-L6-v2')
# 384维向量，速度快，效果好
```

**替代方案**：
- `paraphrase-multilingual-MiniLM-L12-v2` (多语言)
- `all-mpnet-base-v2` (更高精度)

### 2. 文档分块策略

```python
# 按段落分块
chunk_size = 512  # 字符
overlap = 50      # 重叠字符

# Markdown特殊处理
- 保留标题层级
- 代码块单独分块
- 列表项合并
```

### 3. 元数据设计

```python
metadata = {
    "id": str,           # 唯一标识
    "type": str,         # lesson_learned, rule, guide, project
    "title": str,        # 标题
    "tags": List[str],   # 标签
    "date": str,         # 创建日期
    "author": str,       # 作者
    "version": int,      # 版本号
    "project": str,      # 所属项目
    "language": str,     # 语言（zh/en）
}
```

### 4. 检索策略

```python
# 混合检索
def hybrid_search(query, top_k=5):
    # 1. 向量检索 (权重0.7)
    vector_results = chroma.query(
        query_embeddings=embedder.encode(query),
        n_results=top_k * 2
    )
    
    # 2. BM25检索 (权重0.3)  [可选]
    bm25_results = bm25.search(query, top_k * 2)
    
    # 3. 融合排序
    final_results = reciprocal_rank_fusion(
        vector_results,
        bm25_results,
        k=60
    )
    
    return final_results[:top_k]
```

---

## 📊 性能指标

### 预期性能

| 指标 | 数值 |
|------|------|
| 文档数量 | 1,000 - 10,000 |
| 检索延迟 | < 100ms (P95) |
| 添加文档 | < 200ms |
| 内存占用 | < 500MB |
| 磁盘占用 | ~50MB (1000文档) |

### 扩展性

- 10万文档：考虑分片
- 100万文档：迁移到FAISS或Qdrant

---

## 🚀 实施步骤

### Phase 1: 基础搭建（1天）
1. 安装依赖
2. 搭建FastAPI服务
3. 集成ChromaDB
4. 实现基础CRUD

### Phase 2: 核心功能（2天）
1. 文档解析（Markdown）
2. 嵌入模型集成
3. 向量检索
4. 元数据过滤

### Phase 3: 优化和测试（1天）
1. 混合检索
2. 性能优化
3. 单元测试
4. 接口文档

### Phase 4: 迁移现有知识（1天）
1. 整理现有Markdown文档
2. 批量导入
3. 验证检索效果

---

## 📚 使用示例

### Python Agent

```python
import requests

# 检索
response = requests.post(
    "http://localhost:8000/api/v1/search",
    json={
        "query": "如何避免数据泄漏？",
        "top_k": 3
    }
)

results = response.json()["results"]
for r in results:
    print(f"[{r['score']:.2f}] {r['metadata']['title']}")
    print(r['content'][:200])
```

### cURL

```bash
# 添加文档
curl -X POST http://localhost:8000/api/v1/documents \
  -H "Content-Type: application/json" \
  -d '{
    "id": "lesson-001",
    "content": "...",
    "metadata": {"type": "lesson_learned"}
  }'

# 检索
curl -X POST http://localhost:8000/api/v1/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "如何避免数据泄漏？",
    "top_k": 3
  }'
```

---

## 🔒 安全考虑

1. **访问控制**：
   - 可选：API Key认证
   - 可选：IP白名单

2. **数据隐私**：
   - 完全本地，无外部传输
   - 可加密持久化数据

3. **输入验证**：
   - 文档大小限制
   - 查询长度限制
   - SQL注入防护

---

## 🎓 Agent接口文档示例

**文件**: `API.md`

```markdown
# RAG System API 文档

## 快速开始

### 启动服务
```bash
cd rag_system
python app/main.py
```

服务地址: http://localhost:8000
API文档: http://localhost:8000/docs (Swagger UI)

### 检索知识
```python
import requests

response = requests.post(
    "http://localhost:8000/api/v1/search",
    json={"query": "你的问题", "top_k": 5}
)

results = response.json()["results"]
```

### 添加经验教训
```python
requests.post(
    "http://localhost:8000/api/v1/documents",
    json={
        "id": "unique-id",
        "content": "经验教训内容",
        "metadata": {"type": "lesson_learned"}
    }
)
```

## 完整API参考
... (详细文档)
```

---

## 📈 未来扩展

### 短期（1-3个月）
- [ ] 支持PDF/DOCX
- [ ] 图片OCR
- [ ] 多语言检索
- [ ] 查询历史

### 中期（3-6个月）
- [ ] 知识图谱
- [ ] 智能问答
- [ ] 相关推荐
- [ ] 版本对比

### 长期（6-12个月）
- [ ] 分布式部署
- [ ] 增量学习
- [ ] 自动摘要
- [ ] 可视化界面

---

## 🎯 总结

### 最佳实践

1. **文档组织**：
   - 按类型分目录
   - 使用标准化元数据
   - 保持Markdown格式

2. **检索优化**：
   - 合理的chunk_size
   - 准确的元数据
   - 定期更新索引

3. **维护管理**：
   - 定期备份
   - 清理过期文档
   - 监控性能指标

### 关键决策

| 决策点 | 选择 | 原因 |
|--------|------|------|
| 向量数据库 | ChromaDB | 简单易用，本地部署 |
| 嵌入模型 | sentence-transformers | 开源，本地运行 |
| API框架 | FastAPI | 高性能，自动文档 |
| 存储格式 | Markdown | 可读性好，易维护 |

---

**下一步**: 开始实现 Phase 1
