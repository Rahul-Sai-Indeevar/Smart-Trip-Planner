import pytest
from fastapi.testclient import TestClient

import main
from config import ConfigError, Settings, parse_cors_origins, parse_port


client = TestClient(main.app)


def test_home_page_serves_ui():
    response = client.get("/")
    assert response.status_code == 200
    assert "<title>AI Trip Planner</title>" in response.text


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_settings_require_neo4j_credentials(monkeypatch):
    for name in ("NEO4J_URI", "NEO4J_USER", "NEO4J_PASSWORD"):
        monkeypatch.delenv(name, raising=False)

    with pytest.raises(ConfigError, match="NEO4J_URI"):
        Settings.from_env()


def test_settings_accept_valid_environment(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    monkeypatch.delenv("PORT", raising=False)

    settings = Settings.from_env()

    assert settings.neo4j_uri == "bolt://localhost:7687"
    assert settings.gemini_api_key is None
    assert settings.cors_origins == ("*",)
    assert settings.port == 8000
    assert "secret" not in repr(settings)


def test_gemini_key_is_not_exposed_in_settings_repr(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://localhost:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-secret")

    assert "gemini-secret" not in repr(Settings.from_env())


def test_invalid_neo4j_uri_is_rejected(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "http://localhost:7687")
    monkeypatch.setenv("NEO4J_USER", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "secret")

    with pytest.raises(ConfigError, match="NEO4J_URI"):
        Settings.from_env()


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


def test_configuration_error_returns_503(monkeypatch):
    def fail_to_connect():
        raise ConfigError("Missing required environment variables: NEO4J_URI.")

    monkeypatch.setattr(main, "get_driver", fail_to_connect)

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
    assert "NEO4J_URI" in response.json()["detail"]
