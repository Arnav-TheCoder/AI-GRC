from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

class Settings(BaseSettings):
    database_url: str = "sqlite:///./ai_grc.db"
    upload_dir: str = "./storage"
    max_upload_mb: int = 100
    max_zip_files: int = 5000
    secret_key: str = "development-only-change-this-secret-key"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        extra="ignore"
    )

settings = Settings()