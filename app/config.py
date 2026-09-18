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

    # OpenAI Configuration
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL_MAIN: str = "gpt-4o"  # Main analysis model
    OPENAI_MODEL_FAST: str = "gpt-4o-mini"  # Fast/cheap preprocessing
    OPENAI_TEMPERATURE: float = 0.7
    OPENAI_MAX_TOKENS: int = 2000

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
    settings = get_settings()

    errors = []

    if not settings.OPENAI_API_KEY:
        errors.append("OPENAI_API_KEY is required")

    if errors:
        raise ValueError(f"Configuration errors:\n" + "\n".join(f"  - {e}" for e in errors))

    return True
