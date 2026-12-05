"""D-07 b: produkcja startuje z pustą bazą – bez danych demo i przykładowych kont."""

import dataclasses
import sys

import pytest

from app import config, seed


@pytest.fixture()
def production(monkeypatch):
    monkeypatch.setattr(config, "settings", dataclasses.replace(config.settings, app_env="production"))


@pytest.mark.parametrize("args,msg", [
    (["--admin-email", "szef@firma.pl", "--generate-password", "--demo"], "DEMO"),
    (["--admin-email", "admin@example.com", "--generate-password"], "example.com"),
    (["--admin-email", "szef@firma.pl", "--admin-password", "Bardzo-Dlugie-Haslo-1"], "generate-password"),
])
def test_production_seed_guards(production, monkeypatch, args, msg):
    monkeypatch.setattr(sys, "argv", ["seed", *args])
    with pytest.raises(SystemExit, match=msg):
        seed.main()


def test_sqlite_refused_in_production(monkeypatch):
    monkeypatch.setenv("WYCENY_NO_DOTENV", "1")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "k" * 40)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./wyceny.db")
    monkeypatch.delenv("ALLOW_SQLITE_IN_PRODUCTION", raising=False)
    with pytest.raises(config.ConfigError, match="PostgreSQL"):
        config.load_settings()
