"""Document ingestion and semantic retrieval."""
from typing import Any, Optional
import logging
from pathlib import Path
from app.core.vector_store import get_vector_store
from app.core.document_processor import DocumentProcessor
from app.core.database import AsyncSessionLocal
from app.core.models import Document as DBDocument

logger = logging.getLogger("ai_assistant")


class RAGTool:
    def __init__(self):
        self.vector_store = get_vector_store()
        self.processor = DocumentProcessor()

    async def ingest_document(self, file_path: str, user_id: int,
                              metadata: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        path = Path(file_path)
        file_metadata = dict(metadata or {})
        file_metadata.update({"user_id": user_id, "source_file": path.name})
        try:
            chunks = self.processor.process_document(file_path, file_metadata)
            if not chunks:
                raise ValueError("No text could be extracted from this document")
            ids = self.vector_store.add_texts([c.page_content for c in chunks], [c.metadata for c in chunks])
            async with AsyncSessionLocal() as session:
                doc = DBDocument(user_id=user_id, filename=path.name, file_path=str(path),
                                 file_type=path.suffix.lower(), file_size=path.stat().st_size,
                                 chunk_count=len(chunks), extra_metadata=file_metadata)
                session.add(doc)
                await session.commit()
                await session.refresh(doc)
                return {"success": True, "document_id": doc.id, "filename": path.name,
                        "chunk_count": len(chunks), "vector_ids": ids}
        except Exception as exc:
            logger.exception("Document ingestion failed for %s", path)
            return {"success": False, "error": str(exc)}

    def semantic_search(self, query: str, user_id: int, top_k: int = 5) -> list[dict[str, Any]]:
        if not query.strip(): return []
        try:
            return self.vector_store.search(query=query, top_k=top_k, filter_conditions={"user_id": user_id})
        except Exception:
            logger.exception("Semantic search failed for user %s", user_id)
            raise


_rag_tool: RAGTool | None = None

def get_rag_tool() -> RAGTool:
    global _rag_tool
    if _rag_tool is None: _rag_tool = RAGTool()
    return _rag_tool
