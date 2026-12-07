from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Language Exchange API"
    debug: bool = False

    secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    redis_url: str = "redis://localhost:6379/0"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = ""
    postgres_user: str = ""
    postgres_password_file: str = ""

    # WebSocket: see docs/WS_PROTOCOL.md
    ws_auth_timeout_seconds: float = 5
    ws_heartbeat_interval_seconds: float = 25
    ws_heartbeat_timeout_seconds: float = 60

    # Chat (BE-07): how long a partner who lost every tab may take to come back.
    chat_reconnect_grace_seconds: float = 30

    # Translation (BE-13, app/services/translation.py). Empty provider = off.
    translation_provider: str = ""  # libretranslate | deepl
    libretranslate_url: str = ""
    libretranslate_api_key: str = ""
    deepl_api_key: str = ""
    deepl_api_url: str = "https://api-free.deepl.com"
    translation_timeout_seconds: float = 10
    translation_cache_ttl_seconds: int = 30 * 24 * 3600

    frontend_url: str = "https://localhost"
    cors_origins: list[str] = []

    # OAuth 2.0 (BE-03, docs/OAUTH.md). A provider is offered only when both values are set.
    google_client_id: str = ""
    google_client_secret: str = ""
    github_client_id: str = ""
    github_client_secret: str = ""
    fortytwo_client_id: str = ""
    fortytwo_client_secret: str = ""
    # Public origin the browser reaches the API on (through nginx). Provider
    # callback: <origin>/api/v1/auth/oauth/<provider>/callback. Empty = FRONTEND_URL.
    oauth_redirect_base_url: str = ""
    # Frontend page that receives ?ticket=... or ?error=... after an OAuth login.
    oauth_frontend_callback_path: str = "/oauth/callback"
    oauth_http_timeout_seconds: float = 10

    upload_dir: str = "/app/uploads"
    max_upload_mb: int = 10
    rate_limit_per_minute: int = 60

    @property
    def oauth_public_base_url(self) -> str:
        return (self.oauth_redirect_base_url or self.frontend_url).rstrip("/")

    @property
    def allowed_origins(self) -> list[str]:
        return list({self.frontend_url, *self.cors_origins})

    @property
    def database_url(self) -> str:
        password = Path(self.postgres_password_file).read_text().strip()
        return (
            f"postgresql+psycopg://{self.postgres_user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
