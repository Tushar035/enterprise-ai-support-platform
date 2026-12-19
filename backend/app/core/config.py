
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    app_name: str = "Enterprise AI Support Platform API"

    database_url: str

    jwt_secret_key: str

    jwt_algorithm: str = "HS256"

    access_token_expire_minutes: int = 30

    cors_origins: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    redis_url: str = "redis://localhost:6379/0"

    ws_max_connections_per_process: int = 500
    ws_max_message_bytes: int = 16384
    ws_rate_limit_messages: int = 20
    ws_rate_limit_window_seconds: int = 10
    ws_heartbeat_timeout_seconds: int = 60
    ws_global_max_connections: int = 2000
    ws_connection_lease_seconds: int = 45
    ws_connection_renew_seconds: int = 15
    ws_ticket_ttl_seconds: int = 30


settings = Settings()
