import pytest
from fastapi.testclient import TestClient

import main
from config import (
    DEFAULT_GEMINI_MODEL,
    ConfigError,
    Settings,
    parse_cors_origins,
    parse_database_url,
    parse_gemini_model,
    parse_port,
)


client = TestClient(main.app)

VALID_DATABASE_URL = (
    "postgresql://postgres.project:secret@db.example.com:5432/postgres?sslmode=require"
)


def test_root_describes_api_and_frontend_location():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "service": "Smart Trip Planner API",
        "status": "ok",
        "docs": "/docs",
        "frontend": "http://localhost:3000",
    }


def test_root_redirects_when_frontend_url_is_configured(monkeypatch):
    monkeypatch.setenv("FRONTEND_URL", "https://trips.example.com")
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "https://trips.example.com"


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_require_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ConfigError, match="DATABASE_URL"):
        Settings.from_env()


def test_settings_accept_valid_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", VALID_DATABASE_URL)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("PORT", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    settings = Settings.from_env()

    assert settings.database_url == VALID_DATABASE_URL
    assert settings.gemini_api_key is None
    assert settings.gemini_model == DEFAULT_GEMINI_MODEL
    assert settings.cors_origins == ("*",)
    assert settings.port == 8000
    assert "secret" not in repr(settings)


def test_gemini_key_is_not_exposed_in_settings_repr(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", VALID_DATABASE_URL)
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-secret")

    assert "gemini-secret" not in repr(Settings.from_env())


def test_valid_database_url_is_accepted():
    value = "postgresql://user:password@localhost:5432/postgres"
    assert parse_database_url(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "sqlite:///local.db",
        "postgresql://db.example.com:5432/postgres",
        "postgresql://user@localhost:5432/postgres",
        "postgresql://user:password@localhost:5432/",
    ],
)
def test_invalid_database_urls_are_rejected(value):
    with pytest.raises(ConfigError):
        parse_database_url(value)


def test_cors_origin_parsing():
    assert parse_cors_origins("*") == ["*"]
    assert parse_cors_origins("https://app.example.com/, http://localhost:3000") == [
        "https://app.example.com",
        "http://localhost:3000",
    ]

    with pytest.raises(ConfigError):
        parse_cors_origins("not-an-origin")
    with pytest.raises(ConfigError):
        parse_cors_origins("https://example.com/path")
    with pytest.raises(ConfigError):
        parse_cors_origins("https://example.com?query=1")


def test_port_validation():
    assert parse_port("9000") == 9000
    assert parse_port("") == 8000

    with pytest.raises(ConfigError):
        parse_port("not-a-port")
    with pytest.raises(ConfigError):
        parse_port("70000")


def test_gemini_model_validation():
    assert parse_gemini_model("") == DEFAULT_GEMINI_MODEL
    assert parse_gemini_model(" models/gemini-3.5-flash-lite ") == "gemini-3.5-flash-lite"
    assert parse_gemini_model("gemini-custom_1.0") == "gemini-custom_1.0"

    with pytest.raises(ConfigError, match="GEMINI_MODEL"):
        parse_gemini_model("bad model name")
    with pytest.raises(ConfigError, match="GEMINI_MODEL"):
        parse_gemini_model("models/")


def test_configuration_error_returns_503(monkeypatch):
    def fail_to_connect():
        raise ConfigError("Missing required environment variable: DATABASE_URL.")

    monkeypatch.setattr(main, "get_planning_repository", fail_to_connect)

    response = client.post(
        "/plan-trip",
        json={
            "source": "Hyderabad",
            "destinations": ["Chennai"],
            "days": 3,
            "budget": 20000,
            "preference": "any",
        },
    )

    assert response.status_code == 503
    assert "DATABASE_URL" in response.json()["detail"]
