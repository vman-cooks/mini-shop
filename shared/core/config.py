"""Central runtime configuration.
 
`Settings` is a Pydantic Settings model: every field maps to a UPPERCASE
environment variable and can carry a sane local default. Services construct one
instance at start-up and pass it around explicitly (no global mutable state).
"""
 
from __future__ import annotations
 
from functools import lru_cache
from pathlib import Path
 
from pydantic import Field, RedisDsn, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
 
# Repository root (…/shared/core/config.py -> parents[2])
ROOT_DIR = Path(__file__).resolve().parents[2]
 
 
class Settings(BaseSettings):
    """Environment-driven configuration shared by all services."""
 
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
 
    # ----- generic -----
    service_name: str = "fintech-service"
    environment: str = "local"
    log_level: str = "INFO"
    log_json: bool = True
 
    # ----- postgres -----
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "fintech"
    postgres_password: str = "fintech_dev_password"
    postgres_db: str = "orderdb"
    postgres_dsn_override: str | None = Field(default=None, alias="POSTGRES_DSN")
    postgres_pool_size: int = 10
    postgres_max_overflow: int = 20
    postgres_pool_timeout_seconds: int = 30
 
    # ----- redis -----
    redis_url: str = "redis://localhost:6379/0"
    redis_sentinel_hosts: str = ""      # "host1:26379,host2:26379"
    redis_sentinel_master: str = "mymaster"
    redis_cluster_nodes: str = ""       # "host1:6379,host2:6379"
 
    # ----- kafka -----
    kafka_bootstrap_servers: str = "localhost:9094"
    schema_registry_url: str = "http://localhost:8081"
    kafka_consumer_group_suffix: str = "v1"
    contracts_dir: str = "contracts/avro"
 
    # ----- analytics -----
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_user: str = "default"
    clickhouse_password: str = ""
    clickhouse_database: str = "analytics"
    elasticsearch_url: str = "http://localhost:9200"
 
    # ----- observability -----
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_sdk_disabled: bool = False
 
    # ----- JWT / auth -----
    jwt_private_key: str = ""
    jwt_public_key: str = ""
    jwt_issuer: str = "https://auth.fintech.example.com/"
    jwt_audience: str = "fintech-platform"
    jwt_access_token_ttl_seconds: int = 900
 
    # ----- Vault -----
    vault_addr: str = "http://localhost:8200"
    vault_token: str | None = None
    vault_mount: str = "secret"
 
    # ----- Celery -----
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
 
    # ----- outbox relay -----
    outbox_relay_interval_seconds: float = 1.0
    outbox_relay_batch_size: int = 100

    # ----- CORS -----
    cors_origins: str = "http://localhost:3000"

    # computed helpers -------------------------------------------------------

    @field_validator("redis_url")
    @classmethod
    def _validate_redis_url(cls, value: str) -> str:
        # RedisDsn import exercises URL validation semantics early.
        RedisDsn(value)
        return value

    def postgres_dsn(self, database: str | None = None) -> str:
        """Async-SQLAlchemy DSN for the given (or default) database."""

        if self.postgres_dsn_override and database in (None, self.postgres_db):
            return self.postgres_dsn_override
        db = database or self.postgres_db
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{db}"
        )

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def kafka_bootstrap_list(self) -> list[str]:
        return [s.strip() for s in self.kafka_bootstrap_servers.split(",") if s.strip()]

    @property
    def is_local(self) -> bool:
        return self.environment == "local"

    @property
    def abs_contracts_dir(self) -> Path:
        return ROOT_DIR / self.contracts_dir


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide cached Settings."""

    return Settings()









