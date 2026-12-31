from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The shared .env lives in the repository root, whichever folder a command is run from.
_ROOT_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

_DEV_JWT_DEFAULT = "dev_only_secret_change_in_production_min_32_bytes"
_DEV_ENC_DEFAULT = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
_DEV_HASH_DEFAULT = "dev_only_lookup_key_change_in_production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(_ROOT_ENV_FILE, ".env"), env_file_encoding="utf-8", extra="ignore")

    # No default: development mode accepts the public keys above, so it has to be asked for.
    APP_ENV: Literal["development", "test", "staging", "production"] = Field()
    APP_NAME: str = "RideConnect"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./rideconnect_dev.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str = _DEV_JWT_DEFAULT
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Base64 urlsafe 32-byte Fernet key for dev; override via env in production
    DATA_ENCRYPTION_KEY: str = _DEV_ENC_DEFAULT
    # Protects the hashes used to look up SAP IDs and vehicle numbers. Changing it orphans every stored one.
    LOOKUP_HASH_KEY: str = _DEV_HASH_DEFAULT

    ALLOWED_STUDENT_EMAIL_DOMAINS: str = "stu.upes.ac.in,ddn.upes.ac.in,upes.ac.in"
    OTP_EXPIRE_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5

    # Without SMTP_HOST, development prints emails in the server log instead of sending them.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_SECURITY: Literal["starttls", "ssl", "none"] = "starttls"
    EMAIL_FROM: str = ""

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    @field_validator("APP_ENV", mode="before")
    @classmethod
    def ignore_case(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def reject_dev_secrets_in_non_dev(self) -> "Settings":
        if self.APP_ENV not in ("development", "test"):
            if self.JWT_SECRET_KEY == _DEV_JWT_DEFAULT or len(self.JWT_SECRET_KEY) < 32:
                raise ValueError("JWT_SECRET_KEY must be overridden with >= 32 chars in non-development environments")
            if self.DATA_ENCRYPTION_KEY == _DEV_ENC_DEFAULT:
                raise ValueError("DATA_ENCRYPTION_KEY must be overridden in non-development environments")
            if self.LOOKUP_HASH_KEY == _DEV_HASH_DEFAULT or len(self.LOOKUP_HASH_KEY) < 32:
                raise ValueError("LOOKUP_HASH_KEY must be overridden with >= 32 chars in non-development environments")
            if not self.SMTP_HOST:
                raise ValueError("SMTP_HOST must be set in non-development environments")
        if self.SMTP_HOST and not self.EMAIL_FROM:
            raise ValueError("EMAIL_FROM must be set when SMTP_HOST is")
        return self

    @property
    def allowed_domains_list(self) -> list[str]:
        return [d.strip().lower() for d in self.ALLOWED_STUDENT_EMAIL_DOMAINS.split(",") if d.strip()]

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
