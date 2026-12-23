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
    # On AppSail, Catalyst adds the CORS headers for domains registered with it. Adding them
    # here as well would repeat Access-Control-Allow-Origin, which browsers reject.
    origins = "" if os.getenv("X_ZOHO_CATALYST_LISTEN_PORT") else os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
    env = os.getenv("APP_ENV", "development")
    return Settings(
        env=env,
        allowed_origins=tuple(o.strip() for o in origins.split(",") if o.strip()),
        diagnostics=os.getenv("DIAGNOSTICS") == "1" and env != "production",
    )
