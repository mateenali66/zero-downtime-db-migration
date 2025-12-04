"""
Configuration management for database migration scripts.
Uses Pydantic for validation and environment variable loading.
"""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseConfig(BaseSettings):
    """Database connection configuration."""

    model_config = SettingsConfigDict(env_prefix="DB_")

    host: str = Field(..., description="Database hostname")
    port: int = Field(default=5432, description="Database port")
    name: str = Field(..., description="Database name")
    username: str = Field(..., description="Database username")
    password: SecretStr = Field(..., description="Database password")
    ssl_mode: str = Field(default="require", description="SSL mode")

    @property
    def connection_string(self) -> str:
        """Generate PostgreSQL connection string."""
        return (
            f"postgresql://{self.username}:{self.password.get_secret_value()}"
            f"@{self.host}:{self.port}/{self.name}?sslmode={self.ssl_mode}"
        )


class DMSConfig(BaseSettings):
    """AWS DMS configuration."""

    model_config = SettingsConfigDict(env_prefix="DMS_")

    replication_task_arn: str = Field(..., description="DMS replication task ARN")
    replication_instance_arn: str = Field(
        ..., description="DMS replication instance ARN"
    )
    aws_region: str = Field(default="us-east-1", description="AWS region")


class MigrationConfig(BaseSettings):
    """Migration settings and thresholds."""

    model_config = SettingsConfigDict(env_prefix="MIGRATION_")

    # Cutover thresholds
    max_replication_lag_seconds: int = Field(
        default=5, description="Maximum allowed replication lag for cutover"
    )
    max_pending_changes: int = Field(
        default=100, description="Maximum pending CDC changes for cutover"
    )
    connection_drain_timeout_seconds: int = Field(
        default=300, description="Timeout for draining connections"
    )

    # Validation settings
    row_count_tolerance_percent: float = Field(
        default=0.0, description="Allowed row count difference percentage"
    )
    checksum_sample_size: int = Field(
        default=10000, description="Number of rows to sample for checksum"
    )
    validation_timeout_seconds: int = Field(
        default=3600, description="Timeout for validation checks"
    )

    # Rollback settings
    rollback_enabled: bool = Field(
        default=True, description="Enable automatic rollback on failure"
    )

    # Alerting
    sns_topic_arn: str | None = Field(
        default=None, description="SNS topic for notifications"
    )
    slack_webhook_url: str | None = Field(
        default=None, description="Slack webhook for notifications"
    )


class Config(BaseSettings):
    """Root configuration combining all settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    source_db: DatabaseConfig = Field(default_factory=DatabaseConfig)
    target_db: DatabaseConfig = Field(default_factory=DatabaseConfig)
    dms: DMSConfig = Field(default_factory=DMSConfig)
    migration: MigrationConfig = Field(default_factory=MigrationConfig)


def load_config() -> Config:
    """Load configuration from environment variables."""
    return Config()
