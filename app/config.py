"""
Configuration for StratAssist V2
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings from environment variables"""

    # App Configuration
    APP_NAME: str = "StratAssist V2"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Ollama Configuration (local LLM, no API key needed)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL_MAIN: str = "qwen3.8:27b"  # Main analysis model
    OLLAMA_MODEL_FAST: str = "llama3.2:1b"  # Fast/cheap preprocessing
    OLLAMA_TEMPERATURE: float = 0.7
    OLLAMA_NUM_CTX: int = 8192  # context window tokens - langchain-ollama defaults to Ollama's own default (2048) otherwise
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"  # for GraphRAG retrieval - `ollama pull nomic-embed-text`

    # Database
    DATABASE_URL: str = "sqlite:///stratassist.db"
    SQLALCHEMY_ECHO: bool = False

    # File Storage
    UPLOAD_DIR: str = "./uploads"
    OUTPUT_DIR: str = "./outputs"
    GRAPH_OUTPUT_DIR: str = "./outputs/graphs"
    MAX_UPLOAD_SIZE_MB: int = 100

    # API Configuration
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    CORS_ORIGINS: list = ["*"]

    # Processing Settings
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    BATCH_SIZE: int = 5

    # Playwright Configuration
    PLAYWRIGHT_HEADLESS: bool = True
    PLAYWRIGHT_TIMEOUT: int = 30000  # milliseconds
    RESEARCH_MAX_DEPTH: int = 3  # Max pages to scrape per company

    # LangChain Configuration
    LANGCHAIN_VERBOSE: bool = False
    LANGCHAIN_DEBUG: bool = False

    class Config:
        env_file = ".env"
        case_sensitive = True


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get or initialize settings singleton"""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def validate_settings():
    """Validate all required settings are configured"""
    get_settings()
    return True
