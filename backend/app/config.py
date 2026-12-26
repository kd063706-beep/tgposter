from pathlib import Path
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_here_parents = Path(__file__).resolve().parents
_ROOT_ENV = (_here_parents[2] if len(_here_parents) > 2 else _here_parents[-1]) / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", str(_ROOT_ENV)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    panel_bot_token: str = ""
    allowed_user_ids: str = ""

    telegram_api_id: int = 0
    telegram_api_hash: str = ""

    encryption_key: str = ""

    webapp_url: str = "http://localhost:8000"
    database_url: str = "sqlite+aiosqlite:///./data/tgposter.db"
    media_dir: str = "./data/media"

    scheduler_poll_seconds: int = 15

    dev_mode: bool = False
    dev_user_id: int = 0

    @property
    def allowed_ids_set(self) -> set[int]:
        ids: set[int] = set()
        for part in self.allowed_user_ids.split(","):
            part = part.strip()
            if part.isdigit():
                ids.add(int(part))
        return ids

    @property
    def media_path(self) -> Path:
        path = Path(self.media_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @field_validator("scheduler_poll_seconds")
    @classmethod
    def validate_poll(cls, v: int) -> int:
        return max(5, v)


settings = Settings()
