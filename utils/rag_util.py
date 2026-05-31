"""
本地文件知识库 — 基于关键词匹配的文档检索
替代 ChromaDB，零外部依赖，支持增删查
"""
import os
import re
from pathlib import Path
from typing import Optional

from utils.log_util import log


class RAGKnowledge:
    """本地文件知识库，通过关键词匹配检索相关文档"""

    def __init__(self, rag_dir: Optional[str] = None):
        if rag_dir is None:
            rag_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "rag")
        self.rag_dir = Path(rag_dir)
        self.rag_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, str] = {}
        self._refresh_cache()
        log.info(f"本地知识库初始化完成，共 {len(self._cache)} 份文档")

    def _refresh_cache(self):
        self._cache.clear()
        for f in self.rag_dir.glob("*.txt"):
            try:
                self._cache[f.stem] = f.read_text(encoding="utf-8")
            except Exception:
                pass

    def add_doc(self, doc_id: str, content: str, meta: dict | None = None) -> str:
        path = self.rag_dir / f"{doc_id}.txt"
        header = ""
        if meta:
            header = "\n".join(f"# {k}: {v}" for k, v in meta.items()) + "\n\n"
        path.write_text(header + content, encoding="utf-8")
        self._cache[doc_id] = header + content
        log.info(f"知识库已存储: {doc_id}")
        return str(path)

    def remove_doc(self, doc_id: str) -> bool:
        path = self.rag_dir / f"{doc_id}.txt"
        if path.exists():
            path.unlink()
            self._cache.pop(doc_id, None)
            log.info(f"知识库已删除: {doc_id}")
            return True
        return False

    def search(self, query: str, top_k: int = 3) -> list[str]:
        """基于关键词匹配检索，返回相关性排序的文档片段"""
        if not self._cache:
            return ["知识库为空，请先添加文档"]

        keywords = re.findall(r"[一-鿿]+|[a-zA-Z0-9_]+", query.lower())
        if not keywords:
            keywords = [query.lower().strip()]

        scored: list[tuple[str, int]] = []
        for doc_id, content in self._cache.items():
            content_lower = content.lower()
            score = sum(1 for kw in keywords if kw in content_lower)
            if score > 0:
                scored.append((doc_id, score))

        scored.sort(key=lambda x: x[1], reverse=True)

        if not scored:
            return ["未找到匹配的知识文档，建议检查查询关键词"]

        results: list[str] = []
        for doc_id, score in scored[:top_k]:
            content = self._cache[doc_id]
            snippet = content[:500] + ("..." if len(content) > 500 else "")
            results.append(f"[{doc_id}] (相关性: {score})\n{snippet}")
        return results

    def list_docs(self) -> list[str]:
        return list(self._cache.keys())


rag_knowledge = RAGKnowledge()
