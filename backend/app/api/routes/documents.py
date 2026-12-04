"""Document upload and search endpoints."""
from fastapi import APIRouter, UploadFile, File, HTTPException
from typing import List
from pathlib import Path
from sqlalchemy import select
import shutil
import logging

from app.api.schemas import DocumentResponse, SearchRequest, SearchResult
from app.core.database import AsyncSessionLocal
from app.core.models import Document
from app.integrations.rag import get_rag_tool

router = APIRouter()
logger = logging.getLogger("ai_assistant")

# Upload directory
UPLOAD_DIR = Path("./data/uploads")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_TYPES = {".pdf", ".txt", ".md", ".markdown"}


@router.post("/upload", response_model=DocumentResponse, status_code=201)
async def upload_document(file: UploadFile = File(...), user_id: int = 1):
    """Upload and ingest a document into the RAG pipeline."""
    # Validate file type
    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"File type {suffix} not supported. Allowed: {ALLOWED_TYPES}"
        )
    
    # Save file to disk
    file_path = UPLOAD_DIR / f"{user_id}_{file.filename}"
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save file: {e}")
    
    # Ingest into RAG pipeline
    rag_tool = get_rag_tool()
    result = await rag_tool.ingest_document(
        file_path=str(file_path),
        user_id=user_id,
        metadata={"original_filename": file.filename}
    )
    
    if not result["success"]:
        # Clean up file on failure
        file_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=result.get("error", "Ingestion failed"))
    
    # Fetch and return saved document record
    async with AsyncSessionLocal() as session:
        result_db = await session.execute(
            select(Document).where(Document.id == result["document_id"])
        )
        doc = result_db.scalar_one()
        
        return DocumentResponse(
            id=doc.id,
            filename=doc.filename,
            file_type=doc.file_type,
            file_size=doc.file_size,
            chunk_count=doc.chunk_count,
            created_at=doc.created_at
        )


@router.get("", response_model=List[DocumentResponse])
async def list_documents(user_id: int = 1):
    """List all uploaded documents for a user."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(Document.created_at.desc())
        )
        docs = result.scalars().all()
        
        return [
            DocumentResponse(
                id=d.id,
                filename=d.filename,
                file_type=d.file_type,
                file_size=d.file_size or 0,
                chunk_count=d.chunk_count or 0,
                created_at=d.created_at
            )
            for d in docs
        ]


@router.delete("/{doc_id}", status_code=204)
async def delete_document(doc_id: int, user_id: int = 1):
    """Delete a document and its vectors."""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Document).where(Document.id == doc_id, Document.user_id == user_id)
        )
        doc = result.scalar_one_or_none()
        
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        
        # Delete from vector store
        from app.core.vector_store import get_vector_store
        vs = get_vector_store()
        vs.delete_by_metadata({"user_id": user_id, "source_file": doc.filename})
        
        # Delete file from disk
        file_path = Path(doc.file_path)
        file_path.unlink(missing_ok=True)
        
        # Delete from database
        await session.delete(doc)
        await session.commit()
        logger.info(f"Document deleted: {doc.filename}")


@router.post("/search", response_model=List[SearchResult])
async def search_documents(request: SearchRequest, user_id: int = 1):
    """Semantic search across user's documents."""
    rag_tool = get_rag_tool()
    results = rag_tool.semantic_search(
        query=request.query,
        user_id=user_id,
        top_k=request.top_k
    )
    
    return [
        SearchResult(
            text=r["text"],
            score=r["score"],
            metadata=r.get("metadata", {})
        )
        for r in results
    ]