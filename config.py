"""Application configuration and environment validation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import urlparse

from dotenv import load_dotenv

load_dotenv()

NEO4J_URI_SCHEMES = (
    "bolt://",
    "bolt+s://",
    "bolt+ssc://",
    "neo4j://",
    "neo4j+s://",
    "neo4j+ssc://",
)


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


@dataclass(frozen=True)
class Settings:
    """Validated runtime settings. Secrets are never included in repr output."""

    neo4j_uri: str
    neo4j_user: str
    neo4j_password: str = field(repr=False)
    gemini_api_key: str | None = field(repr=False)
    cors_origins: tuple[str, ...]
    port: int

    @classmethod
    def from_env(cls) -> "Settings":
        required = {
            "NEO4J_URI": _read("NEO4J_URI"),
            "NEO4J_USER": _read("NEO4J_USER"),
            "NEO4J_PASSWORD": _read("NEO4J_PASSWORD"),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ConfigError(
                "Missing required environment variables: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill in the values."
            )

        neo4j_uri = required["NEO4J_URI"]
        if not neo4j_uri.startswith(NEO4J_URI_SCHEMES):
            raise ConfigError(
                "NEO4J_URI must start with one of: " + ", ".join(NEO4J_URI_SCHEMES)
            )

        return cls(
            neo4j_uri=neo4j_uri,
            neo4j_user=required["NEO4J_USER"],
            neo4j_password=required["NEO4J_PASSWORD"],
            gemini_api_key=_read("GEMINI_API_KEY") or None,
            cors_origins=tuple(parse_cors_origins()),
            port=parse_port(),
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
    print(f"  Neo4j URI scheme: {settings.neo4j_uri.split('://', 1)[0]}")
    print(f"  Gemini API key: {'configured' if settings.gemini_api_key else 'not configured'}")
    print(f"  CORS origins: {', '.join(settings.cors_origins)}")
    print(f"  Port: {settings.port}")
