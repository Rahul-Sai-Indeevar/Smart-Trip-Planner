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


def _bounded_number_env(
    name: str,
    default: str,
    *,
    minimum: float,
    maximum: float,
    integer: bool,
) -> float:
    raw = _read(name) or default
    try:
        value = int(raw) if integer else float(raw)
    except ValueError as exc:
        kind = "integer" if integer else "number"
        raise ConfigError(f"{name} must be a {kind} between {minimum:g} and {maximum:g}.") from exc
    if not minimum <= float(value) <= maximum:
        raise ConfigError(f"{name} must be between {minimum:g} and {maximum:g}.")
    return float(value) if not integer else int(value)


def parse_supabase_url(raw: str | None = None) -> str | None:
    """Validate the Supabase project URL used only for server-side token checks."""
    value = (raw if raw is not None else os.getenv("SUPABASE_URL", "")).strip().rstrip("/")
    if not value:
        return None
    parsed = urlparse(value)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.netloc
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ConfigError(
            "SUPABASE_URL must be the Supabase project URL, such as https://<project-ref>.supabase.co."
        )
    return f"{parsed.scheme}://{parsed.netloc}"


@dataclass(frozen=True)
class AISettings:
    """Optional AI/auth configuration; secrets are excluded from repr output."""

    gemini_api_key: str | None = field(repr=False)
    gemini_model: str
    gemini_timeout_seconds: float
    cache_ttl_seconds: int
    rate_limit_requests: int
    ip_rate_limit_requests: int
    rate_limit_window_seconds: int
    daily_quota: int
    supabase_url: str | None = field(repr=False)
    supabase_anon_key: str | None = field(repr=False)
    auth_timeout_seconds: float

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def auth_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_anon_key)

    @classmethod
    def from_env(cls) -> "AISettings":
        return cls(
            gemini_api_key=_read("GEMINI_API_KEY") or None,
            gemini_model=parse_gemini_model(),
            gemini_timeout_seconds=float(
                _bounded_number_env(
                    "GEMINI_TIMEOUT_SECONDS",
                    "12",
                    minimum=0.5,
                    maximum=60,
                    integer=False,
                )
            ),
            cache_ttl_seconds=int(
                _bounded_number_env(
                    "AI_CACHE_TTL_SECONDS",
                    "3600",
                    minimum=0,
                    maximum=86400,
                    integer=True,
                )
            ),
            rate_limit_requests=int(
                _bounded_number_env(
                    "AI_RATE_LIMIT_REQUESTS",
                    "12",
                    minimum=1,
                    maximum=10000,
                    integer=True,
                )
            ),
            ip_rate_limit_requests=int(
                _bounded_number_env(
                    "AI_IP_RATE_LIMIT_REQUESTS",
                    "60",
                    minimum=1,
                    maximum=100000,
                    integer=True,
                )
            ),
            rate_limit_window_seconds=int(
                _bounded_number_env(
                    "AI_RATE_LIMIT_WINDOW_SECONDS",
                    "300",
                    minimum=1,
                    maximum=86400,
                    integer=True,
                )
            ),
            daily_quota=int(
                _bounded_number_env(
                    "AI_DAILY_QUOTA",
                    "25",
                    minimum=1,
                    maximum=10000,
                    integer=True,
                )
            ),
            supabase_url=parse_supabase_url(),
            supabase_anon_key=_read("SUPABASE_ANON_KEY") or None,
            auth_timeout_seconds=float(
                _bounded_number_env(
                    "SUPABASE_AUTH_TIMEOUT_SECONDS",
                    "5",
                    minimum=0.5,
                    maximum=30,
                    integer=False,
                )
            ),
        )


def get_ai_settings() -> AISettings:
    """Load and validate AI/auth settings without requiring a database URL."""
    return AISettings.from_env()


@dataclass(frozen=True)
class CatalogueSettings:
    """Runtime scale controls for public catalogue reads."""

    cache_ttl_seconds: int

    @classmethod
    def from_env(cls) -> "CatalogueSettings":
        return cls(
            cache_ttl_seconds=int(
                _bounded_number_env(
                    "CATALOGUE_CACHE_TTL_SECONDS",
                    "300",
                    minimum=0,
                    maximum=86400,
                    integer=True,
                )
            )
        )


def get_catalogue_settings() -> CatalogueSettings:
    """Load catalogue scale settings without requiring a database URL."""
    return CatalogueSettings.from_env()


if __name__ == "__main__":
    try:
        settings = get_settings()
        ai_settings = get_ai_settings()
        catalogue_settings = get_catalogue_settings()
    except ConfigError as exc:
        raise SystemExit(f"Configuration error: {exc}") from exc

    print("Configuration OK")
    print("  Database: PostgreSQL connection string validated")
    print(
        f"  Gemini API key: {'configured' if ai_settings.gemini_configured else 'not configured'}"
    )
    print(f"  Gemini model: {ai_settings.gemini_model}")
    print(
        "  AI Supabase Auth verification: "
        f"{'configured' if ai_settings.auth_configured else 'not configured'}"
    )
    print(
        "  AI limits: "
        f"{ai_settings.rate_limit_requests} req/user, "
        f"{ai_settings.ip_rate_limit_requests} req/IP, "
        f"{ai_settings.daily_quota} provider calls/user/day, "
        f"{ai_settings.cache_ttl_seconds}s cache TTL"
    )
    print(f"  Catalogue cache TTL: {catalogue_settings.cache_ttl_seconds}s")
    print(f"  CORS origins: {', '.join(settings.cors_origins)}")
    print(f"  Port: {settings.port}")
