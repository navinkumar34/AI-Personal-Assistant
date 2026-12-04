"""Qdrant vector store operations."""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue
from typing import List, Dict, Any, Optional
import uuid
import logging

from .config import settings
from .embeddings import get_embedding_model

logger = logging.getLogger("ai_assistant")


class VectorStore:
    """Qdrant vector store wrapper."""
    
    def __init__(self):
        """Initialize Qdrant client and ensure collection exists."""
        logger.info(f"Connecting to Qdrant at {settings.qdrant_host}:{settings.qdrant_port}")
        
        self.client = QdrantClient(
            host=settings.qdrant_host,
            port=settings.qdrant_port,
            check_compatibility=False,  # suppress version mismatch warning
        )
        self.collection_name = settings.qdrant_collection_name
        self.embedding_model = get_embedding_model()
        
        # Create collection if it doesn't exist
        self._ensure_collection()
        
        logger.info(f"✅ Vector store ready (collection: {self.collection_name})")
    
    def _ensure_collection(self) -> None:
        """Create collection if it doesn't exist."""
        collections = self.client.get_collections().collections
        collection_names = [c.name for c in collections]
        
        if self.collection_name not in collection_names:
            logger.info(f"Creating collection: {self.collection_name}")
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=settings.embedding_dimension,
                    distance=Distance.COSINE
                )
            )
            logger.info("Collection created successfully")
        else:
            logger.info(f"Collection {self.collection_name} already exists")
    
    def add_texts(
        self,
        texts: List[str],
        metadatas: Optional[List[Dict[str, Any]]] = None
    ) -> List[str]:
        """Add texts to vector store.
        
        Args:
            texts: List of text chunks
            metadatas: Optional metadata for each chunk
            
        Returns:
            List of generated IDs
        """
        if not texts:
            return []
        
        # Generate embeddings
        embeddings = self.embedding_model.embed_texts(texts)
        
        # Prepare metadatas
        if metadatas is None:
            metadatas = [{} for _ in texts]
        
        # Generate IDs
        ids = [str(uuid.uuid4()) for _ in texts]
        
        # Create points
        points = [
            PointStruct(
                id=id_,
                vector=embedding,
                payload={**metadata, "text": text}
            )
            for id_, embedding, text, metadata in zip(ids, embeddings, texts, metadatas)
        ]
        
        # Upsert to Qdrant
        self.client.upsert(
            collection_name=self.collection_name,
            points=points
        )
        
        logger.info(f"Added {len(texts)} texts to vector store")
        return ids
    
    def search(
        self,
        query: str,
        top_k: int = 5,
        filter_conditions: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Semantic search in vector store.
        
        Args:
            query: Search query
            top_k: Number of results
            filter_conditions: Optional metadata filters
            
        Returns:
            List of search results with text, metadata, and score
        """
        # Embed query
        query_vector = self.embedding_model.embed_text(query)
        
        # Build filter
        query_filter = None
        if filter_conditions:
            must_conditions = [
                FieldCondition(
                    key=key,
                    match=MatchValue(value=value)
                )
                for key, value in filter_conditions.items()
            ]
            query_filter = Filter(must=must_conditions)
        
        # Search
        results = self.client.search(
            collection_name=self.collection_name,
            query_vector=query_vector,
            limit=top_k,
            query_filter=query_filter
        )
        
        # Format results
        formatted_results = [
            {
                "text": result.payload.get("text", ""),
                "metadata": {k: v for k, v in result.payload.items() if k != "text"},
                "score": result.score
            }
            for result in results
        ]
        
        logger.info(f"Found {len(formatted_results)} results for query")
        return formatted_results
    
    def delete_by_metadata(
        self,
        filter_conditions: Dict[str, Any]
    ) -> int:
        """Delete vectors by metadata filter.
        
        Args:
            filter_conditions: Metadata conditions for deletion
            
        Returns:
            Number of deleted vectors
        """
        must_conditions = [
            FieldCondition(
                key=key,
                match=MatchValue(value=value)
            )
            for key, value in filter_conditions.items()
        ]
        query_filter = Filter(must=must_conditions)
        
        # Delete matching points
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=query_filter
        )
        
        logger.info(f"Deleted vectors matching filter: {filter_conditions}")
        return 0  # Qdrant doesn't return count


# Global vector store instance
_vector_store = None

def get_vector_store() -> VectorStore:
    """Get or create global vector store instance."""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
