import pytest

from app.core import config


def test_parse_dotenv():
    env = config.parse_dotenv('A=1\n# komentarz\nexport B="x # y"\nC=z # koniec\nD=a=b\n')
    assert env == {"A": "1", "B": "x # y", "C": "z", "D": "a=b"}


def test_parse_dotenv_errors():
    with pytest.raises(config.ConfigError):
        config.parse_dotenv("BEZ_ROWNA\n")


def test_production_requires_secret(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(config.ConfigError, match="SECRET_KEY"):
        config.load_settings()


def test_only_postgresql(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///x.db")
    with pytest.raises(config.ConfigError, match="PostgreSQL"):
        config.load_settings()


def test_short_secret(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "krotki")
    with pytest.raises(config.ConfigError):
        config.load_settings()
