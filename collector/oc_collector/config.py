from pathlib import Path
from typing import Any, Dict, List, Optional
import tomllib
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ContainerRule(BaseModel):
    name: str
    match_path: str


class CollectorConfig(BaseSettings):
    """Collector configuration loaded from collector.toml or environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="COLLECTOR_",
        env_file=".env",
        extra="ignore",
    )

    backend_url: str = Field(default="http://127.0.0.1:8000")
    device_token: str = Field(default="")
    collector_version: str = Field(default="0.1.0")
    local_app_data_dir: Optional[str] = Field(default=None)
    control_port: int = Field(default=0, ge=0, le=65535)
    browser_bridge_port: int = Field(default=18765, ge=1, le=65535)
    batch_interval_seconds: int = Field(default=300, ge=1)
    spool_db_path: str = Field(default="spool.db")
    spool_size_cap: int = Field(default=50000, ge=100)  # Max stored un-acked events
    allowlisted_roots: List[str] = Field(default_factory=list)
    denylist: List[str] = Field(
        default_factory=lambda: [
            ".git",
            "node_modules",
            ".env",
            "*.pem",
            "id_rsa",
            ".venv",
            "__pycache__",
        ]
    )
    container_rules: List[ContainerRule] = Field(default_factory=list)
    sampling_intervals: Dict[str, int] = Field(
        default_factory=lambda: {
            "app_focus": 30,
            "idle": 5,
            "git": 30,
            "session_checkpoint": 60,
        }
    )
    ignored_apps: List[str] = Field(default_factory=list)
    private_folders: List[str] = Field(default_factory=list)
    private_apps: List[str] = Field(default_factory=list)
    private_domains: List[str] = Field(default_factory=list)
    working_hours: Optional[str] = Field(default=None)  # e.g. "08:00-19:00" or "08:00-19:00:mon,tue,wed,thu,fri"
    terminal_hook_spool_path: Optional[str] = Field(default="terminal_spool.jsonl")
    idle_threshold_seconds: int = Field(default=300, ge=1)
    consent_file_path: str = Field(default="consent.json")

    @classmethod
    def load_toml(cls, toml_path: Path | str = "collector.toml") -> "CollectorConfig":
        path = Path(toml_path)
        data: Dict[str, Any] = {}
        if path.is_file():
            with open(path, "rb") as f:
                data = tomllib.load(f)
        return cls(**data)
