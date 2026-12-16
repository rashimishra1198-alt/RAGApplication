
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central application configuration."""

    qdrant_url: str = "http://localhost:6333"
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:latest"
    embedding_model: str = "mxbai-embed-large"
    vector_size: int = 1024
    database_url: str = "postgresql+psycopg://releaseguard@localhost:5432/releaseguard"
    qdrant_path: str | None = None
    managed_collection: str = "releaseguard_documents"
    request_timeout: float = Field(default=60, gt=0, le=300)
    max_upload_bytes: int = Field(default=5_000_000, gt=0)
    max_document_chars: int = Field(default=200_000, gt=0)
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    risk_weights: dict[str, float] = {
        "criticality": 25, "change_severity": 15, "requirements": 10,
        "apis": 10, "defects": 25, "coverage_gap": 15
    }
    risk_medium_threshold: int = Field(default=30, ge=1, le=99)
    risk_high_threshold: int = Field(default=65, ge=2, le=100)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
