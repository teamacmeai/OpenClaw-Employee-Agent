from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_env_file_path = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    """Application settings, loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=str(_env_file_path) if _env_file_path.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "OpenClaw Employee Activity Agent"
    app_env: str = "development"
    log_level: str = "INFO"
    request_max_bytes: int = 1_048_576
    rate_limit_per_minute: int = 60
    database_url: str = "postgresql://postgres:postgres@localhost:5432/openclaw"
    db_pool_min_size: int = 1
    db_pool_max_size: int = 5

    # Ollama and narrative settings
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"
    ollama_num_ctx: int = 4096
    ollama_num_thread: int = 6
    ollama_temperature: float = 0.1
    ollama_num_predict: int = 300
    ollama_keep_alive: str = "10m"
    ollama_timeout_seconds: float = 60.0
    narrative_enabled: bool = True
    narrative_max_attempts: int = 2

    # Reporting and scheduler settings
    container_label: str = "project"
    heartbeat_interval_hours: int = 2
    eod_time: str = "18:00"
    eod_timezone: str = "Asia/Dhaka"
    daily_llm_cap_per_employee: int = 5

    # Enrollment, notice, and token settings
    notice_file: str = "config/privacy_notice.md"
    user_token_ttl_days: int = 30
    enrollment_code_ttl_hours: int = 24
    enrollment_max_failed_attempts: int = 5
    enroll_rate_limit_per_minute: int = 10

    # Web portal
    web_dist_dir: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
