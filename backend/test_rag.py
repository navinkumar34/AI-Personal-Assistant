"""Test RAG pipeline end-to-end."""
import asyncio
from pathlib import Path
import logging

from app.core.document_processor import DocumentProcessor
from app.core.vector_store import get_vector_store
from app.core.logging import setup_logging

# Setup logging
setup_logging()
logger = logging.getLogger("ai_assistant")


async def test_rag_pipeline():
    """Test the complete RAG pipeline."""
    print("=" * 60)
    print("RAG PIPELINE TEST")
    print("=" * 60)
    
    # Create test document
    test_doc_path = "./data/test_document.txt"
    Path("./data").mkdir(exist_ok=True)
    
    with open(test_doc_path, "w") as f:
        f.write("""
Artificial Intelligence Personal Assistant

This is a test document for the RAG pipeline.
The assistant can help with task management, research, and document Q&A.

Key Features:
- Multi-agent orchestration with LangGraph
- Vector database using Qdrant
- Document ingestion and retrieval
- Task creation and management
- Web search capabilities

Technology Stack:
- Backend: FastAPI + LangChain + LangGraph
- Frontend: React
- Vector DB: Qdrant
- LLM: OpenRouter
        """)
    
    print(f"\n✅ Created test document: {test_doc_path}")
    
    # Initialize components
    processor = DocumentProcessor()
    vector_store = get_vector_store()
    
    # Process document
    print("\n📄 Processing document...")
    chunks = processor.process_document(
        test_doc_path,
        metadata={"user_id": 1, "source": "test"}
    )
    print(f"✅ Processed into {len(chunks)} chunks")
    
    # Add to vector store
    print("\n🔄 Adding to vector store...")
    texts = [chunk.page_content for chunk in chunks]
    metadatas = [chunk.metadata for chunk in chunks]
    ids = vector_store.add_texts(texts, metadatas)
    print(f"✅ Added {len(ids)} chunks to vector store")
    
    # Test search
    print("\n🔍 Testing semantic search...")
    queries = [
        "What is the technology stack?",
        "Tell me about the features",
        "What database is used?"
    ]
    
    for query in queries:
        print(f"\nQuery: {query}")
        results = vector_store.search(
            query=query,
            top_k=2,
            filter_conditions={"user_id": 1}
        )
        
        for i, result in enumerate(results, 1):
            print(f"  Result {i} (score: {result['score']:.3f}):")
            print(f"    {result['text'][:100]}...")
    
    print("\n" + "=" * 60)
    print("✅ RAG PIPELINE TEST PASSED")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_rag_pipeline())
