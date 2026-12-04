"""Embedding model initialization and management."""
from sentence_transformers import SentenceTransformer
from typing import List
import logging

from .config import settings

logger = logging.getLogger("ai_assistant")


class EmbeddingModel:
    """Wrapper for sentence-transformers embedding model."""
    
    def __init__(self):
        """Initialize embedding model."""
        logger.info(f"Loading embedding model: {settings.embedding_model}")
        self.model = SentenceTransformer(settings.embedding_model)
        self.dimension = settings.embedding_dimension
        logger.info(f"✅ Embedding model loaded (dimension: {self.dimension})")
    
    def embed_text(self, text: str) -> List[float]:
        """Embed a single text.
        
        Args:
            text: Text to embed
            
        Returns:
            List of floats (embedding vector)
        """
        embedding = self.model.encode(text, convert_to_numpy=True)
        return embedding.tolist()
    
    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts in batch.
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding vectors
        """
        embeddings = self.model.encode(texts, convert_to_numpy=True)
        return embeddings.tolist()


# Global embedding model instance
_embedding_model = None

def get_embedding_model() -> EmbeddingModel:
    """Get or create global embedding model instance."""
    global _embedding_model
    if _embedding_model is None:
        _embedding_model = EmbeddingModel()
    return _embedding_model
