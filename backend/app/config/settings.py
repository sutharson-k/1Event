import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    env: str
    allowed_origins: tuple[str, ...]
    diagnostics: bool


@lru_cache
def get_settings() -> Settings:
    origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
    env = os.getenv("APP_ENV", "development")
    return Settings(
        env=env,
        allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        diagnostics=os.getenv("DIAGNOSTICS") == "1" and env != "production",
    )
