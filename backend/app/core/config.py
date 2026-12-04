from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
from pydantic import Field, model_validator
from functools import lru_cache

class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # ==================
    # LLM Configuration
    # ==================
    openrouter_api_key: str
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    model_name: str = "meta-llama/llama-3.2-3b-instruct:free"
    llm_max_tokens: int = Field(default=2000, ge=256)
    
    # ==================
    # Qdrant Configuration
    # ==================
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_collection_name: str = "personal_assistant_docs"
    
    # ==================
    # Redis Configuration
    # ==================
    redis_url: str = "redis://localhost:6379"
    redis_db: int = 0
    
    # ==================
    # Database Configuration  
    # ==================
    database_url: str = "sqlite+aiosqlite:///./data/app.db"
    
    # ==================
    # Application Settings
    # ==================
    environment: str = "development"
    # IANA timezone used to resolve "today"/"tomorrow" and to validate event times.
    app_timezone: str = "UTC"
    log_level: str = "INFO"
    debug: bool = True
    
    # ==================
    # Google APIs (Optional)
    # ==================
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None
    google_redirect_uri: Optional[str] = None
    
    # ==================
    # Embedding Configuration
    # ==================
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimension: int = 384
    
    # ==================
    # Search Configuration
    # ==================
    max_search_results: int = Field(default=5, ge=3)
    search_timeout: int = Field(default=10, ge=5)
    
    # ==================
    # RAG Configuration
    # ==================
    chunk_size: int = Field(default=800, gt=0)
    chunk_overlap: int = Field(default=120, ge=0)
    top_k_results: int = Field(default=5, gt=0)

    @model_validator(mode="after")
    def validate_chunking_params(self):
        if self.chunk_size <= self.chunk_overlap:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        validate_default=True
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached application settings instance."""
    return Settings()

settings = get_settings()