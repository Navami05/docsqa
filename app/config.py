from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./data/app.db"
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    gemini_api_key: str = ""

    upload_dir: str = "data/uploads"
    max_upload_mb: int = 10

    # Chunking: 400/80 performed best in the retrieval benchmark (see README).
    chunk_size: int = 400
    chunk_overlap: int = 80
    min_chunk_chars: int = 80
    min_alpha_ratio: float = 0.5

    chroma_dir: str = "data/chroma"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    top_k: int = 8

    gemini_model: str = "gemini-3.5-flash-lite"
    min_score: float = 0.45
    history_messages: int = 6
    signup_code: str = ""

    # Rate limits: requests allowed per window (per client IP, or per user).
    auth_limit: int = 10
    auth_window_seconds: int = 60
    chat_limit: int = 10
    chat_window_seconds: int = 60
    upload_limit: int = 10
    upload_window_seconds: int = 60

    # Retries when the model API has a temporary error.
    llm_attempts: int = 3
    llm_retry_base_delay: float = 1.0

    @field_validator("jwt_secret")
    @classmethod
    def secret_is_long_enough(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return v


settings = Settings()