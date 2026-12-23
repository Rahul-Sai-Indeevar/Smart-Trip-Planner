"""Application configuration and environment validation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL_SCHEMES = ("postgresql://", "postgres://")
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_MODEL_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


class ConfigError(RuntimeError):
    """Raised when required environment configuration is missing or invalid."""


def _read(name: str) -> str:
    return os.getenv(name, "").strip()


def parse_port(raw: str | None = None) -> int:
    """Parse and validate the HTTP port."""
    value = (raw if raw is not None else os.getenv("PORT", "8000")).strip() or "8000"
    try:
        port = int(value)
    except ValueError as exc:
        raise ConfigError(f"PORT must be an integer, got {value!r}.") from exc
    if not 1 <= port <= 65535:
        raise ConfigError("PORT must be between 1 and 65535.")
    return port


def parse_cors_origins(raw: str | None = None) -> list[str]:
    """Return a validated CORS origin list from a comma-separated value."""
    value = (raw if raw is not None else os.getenv("CORS_ORIGINS", "*")).strip() or "*"
    if value == "*":
        return ["*"]

    origins: list[str] = []
    for item in value.split(","):
        origin = item.strip().rstrip("/")
        if not origin:
            continue
        parsed = urlparse(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ConfigError(
                f"Invalid origin in CORS_ORIGINS: {item.strip()!r}. "
                "Use comma-separated origins such as https://example.com."
            )
        origins.append(origin)

    if not origins:
        raise ConfigError("CORS_ORIGINS must be '*' or a comma-separated list of origins.")
    return origins


def parse_gemini_model(raw: str | None = None) -> str:
    """Validate the optional Gemini model override."""
    value = (
        raw if raw is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    ).strip()
    value = value or DEFAULT_GEMINI_MODEL
    if value.startswith("models/"):
        value = value[len("models/") :]
    if not GEMINI_MODEL_PATTERN.fullmatch(value):
        raise ConfigError(
            "GEMINI_MODEL must be a Gemini model ID such as gemini-3.5-flash-lite."
        )
    return value


def parse_database_url(raw: str) -> str:
    """Validate a PostgreSQL connection URL without exposing its credentials."""
    value = raw.strip()
    if not value.startswith(DATABASE_URL_SCHEMES):
        raise ConfigError(
            "DATABASE_URL must start with one of: " + ", ".join(DATABASE_URL_SCHEMES)
        )
    parsed = urlparse(value)
    if not parsed.hostname or not parsed.username or parsed.password is None:
        raise ConfigError(
            "DATABASE_URL must include a username, password and host "
            "(copy the connection string from Supabase)."
        )
    if parsed.path in {"", "/"}:
        raise ConfigError("DATABASE_URL must include a database name in its path.")
    return value


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings. Secrets are never included in repr output."""

    database_url: str = field(repr=False)
    gemini_api_key: str | None = field(repr=False)
    cors_origins: tuple[str, ...]
    port: int
    gemini_model: str = DEFAULT_GEMINI_MODEL

    @classmethod
    def from_env(cls) -> "Settings":
        database_url = _read("DATABASE_URL")
        if not database_url:
            raise ConfigError(
                "Missing required environment variable: DATABASE_URL. "
                "Copy .env.example to .env and add your Supabase PostgreSQL connection string."
            )

        return cls(
            database_url=parse_database_url(database_url),
            gemini_api_key=_read("GEMINI_API_KEY") or None,
            cors_origins=tuple(parse_cors_origins()),
            port=parse_port(),
            gemini_model=parse_gemini_model(),
        )


def get_settings() -> Settings:
    """Load and validate settings on demand."""
    return Settings.from_env()


if __name__ == "__main__":
    try:
        settings = get_settings()
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    print("Configuration OK")
    print("  Database: PostgreSQL connection string validated")
    print(f"  Gemini API key: {'configured' if settings.gemini_api_key else 'not configured'}")
    print(f"  Gemini model: {settings.gemini_model}")
    print(f"  CORS origins: {', '.join(settings.cors_origins)}")
    print(f"  Port: {settings.port}")
