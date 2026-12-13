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
    chunk_size: int = 800
    chunk_overlap: int = 150

    chroma_dir: str = "data/chroma"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    top_k: int = 5

    gemini_model: str = "gemini-3.5-flash-lite"
    min_score: float = 0.3
    history_messages: int = 6


settings = Settings()