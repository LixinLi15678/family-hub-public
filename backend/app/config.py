"""
Application configuration management
"""
from functools import lru_cache
from typing import Optional
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    
    # Application
    APP_NAME: str = "Family Hub"
    APP_VERSION: str = "3.0.0"
    DEBUG: bool = False
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/family_hub"
    DATABASE_ECHO: bool = False
    
    # JWT Authentication
    JWT_SECRET_KEY: str = "your-super-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    
    # External APIs
    EXCHANGE_RATE_API_URL: str = "https://api.exchangerate.host/latest?base={base}"
    EXCHANGE_RATE_HISTORICAL_API_URL: str = "https://api.exchangerate.host/{date}?base={base}"
    
    # Points system
    POINTS_EXPIRY_DAYS: int = 90

    # Uploads (served under /uploads)
    UPLOAD_DIR: str = "/data/uploads"
    UPLOAD_PUBLIC_BASE_URL: str = "/uploads"
    UPLOAD_MAX_BYTES: int = 10 * 1024 * 1024  # 10MB

    # AI Agent (OpenRouter)
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    AI_AGENT_MODEL: str = "minimax/minimax-m2.5:free"
    AI_AGENT_FALLBACK_MODELS: list[str] = ["tencent/hy3-preview:free", "nvidia/nemotron-3-super-120b-a12b:free"]
    AI_AGENT_REQUEST_TIMEOUT_SECONDS: float = 50.0
    OPENROUTER_MODEL_TIMEOUT_SECONDS: float = 45.0
    OPENROUTER_MODEL_ATTEMPT_TIMEOUT_SECONDS: float = 20.0
    OPENROUTER_CONNECT_TIMEOUT_SECONDS: float = 10.0
    ACCOUNTING_OPENROUTER_API_KEY: str = ""
    ACCOUNTING_AI_MODEL: str = "minimax/minimax-m2.5:free"
    ACCOUNTING_AI_REQUEST_TIMEOUT_SECONDS: float = 35.0
    MAIL_TODO_MANUAL_SYNC_LIMIT: int = 5
    MAIL_TODO_SCHEDULED_SYNC_LIMIT: int = 10
    MAIL_TODO_SCAN_LIMIT: int = 100
    MAIL_TODO_AI_TIMEOUT_SECONDS: float = 8.0
    PLAID_CLIENT_ID: str = ""
    PLAID_SECRET: SecretStr = SecretStr("")
    PLAID_ENV: str = "sandbox"
    FINICITY_PARTNER_ID: str = ""
    FINICITY_PARTNER_SECRET: SecretStr = SecretStr("")
    FINICITY_APP_KEY: SecretStr = SecretStr("")
    TELLER_APPLICATION_ID: str = ""
    TELLER_SIGNING_SECRET: SecretStr = SecretStr("")
    AI_AGENT_CONTEXT_MESSAGE_LIMIT: int = 12
    AI_AGENT_MEMORY_LIMIT: int = 8
    AI_AGENT_CONTEXT_ITEM_LIMIT: int = 30


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


settings = get_settings()
