"""Moduł konfiguracji (E1-11, E1-05)."""

import pytest

from app import config as C

KEY = "k" * 40


@pytest.fixture()
def env(monkeypatch):
    monkeypatch.setenv("WYCENY_NO_DOTENV", "1")
    for k in ("APP_ENV", "SECRET_KEY", "DATABASE_URL", "MIGRATION_DATABASE_URL", "RLS_CHECK", "ENABLED_MARKETS", "CORS_ORIGINS", "TOKEN_HOURS",
              "BACKUP_KEEP", "ALLOW_SQLITE_IN_PRODUCTION"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_defaults_dev_generate_temporary_key(env):
    s = C.load_settings()
    assert s.app_env == "development" and s.secret_key_generated and len(s.secret_key) >= 32
    assert s.enabled_markets == ("PL",) and s.is_sqlite and s.token_hours == 12


def test_production_requires_secret(env):
    env.setenv("APP_ENV", "production")
    env.setenv("DATABASE_URL", "postgresql+psycopg://u:p@db/w")
    with pytest.raises(C.ConfigError, match="SECRET_KEY jest wymagany"):
        C.load_settings()
    env.setenv("SECRET_KEY", KEY)
    assert C.load_settings().is_production


def test_production_rejects_sqlite(env):
    env.setenv("APP_ENV", "production")
    env.setenv("SECRET_KEY", KEY)
    with pytest.raises(C.ConfigError, match="PostgreSQL"):
        C.load_settings()


@pytest.mark.parametrize("key", ["short", "lokalny-klucz-0123456789abcdef0123456789abcdef"])
def test_weak_or_known_secret_rejected(env, key):
    env.setenv("SECRET_KEY", key)
    with pytest.raises(C.ConfigError):
        C.load_settings()


@pytest.mark.parametrize("name,value", [("APP_ENV", "prod"), ("ENABLED_MARKETS", "PL,FR"), ("CORS_ORIGINS", "*"),
                                        ("TOKEN_HOURS", "abc"), ("TOKEN_HOURS", "0"), ("BACKUP_KEEP", "-1")])
def test_invalid_values(env, name, value):
    env.setenv(name, value)
    with pytest.raises(C.ConfigError):
        C.load_settings()


def test_markets_normalized(env):
    env.setenv("ENABLED_MARKETS", " pl, de ,PL")
    s = C.load_settings()
    assert s.enabled_markets == ("PL", "DE") and s.market_enabled("DE") and s.market_enabled(None)


def test_dotenv_does_not_override_environment(env, tmp_path):
    f = tmp_path / ".env"
    f.write_text("# komentarz\nTOKEN_HOURS=24\nCORS_ORIGINS='http://a.test'\nAPP_ENV=test\n", encoding="utf-8")
    env.setenv("APP_ENV", "development")
    C.load_dotenv(f)
    import os
    assert os.environ["TOKEN_HOURS"] == "24" and os.environ["CORS_ORIGINS"] == "http://a.test"
    assert os.environ["APP_ENV"] == "development"


def test_dotenv_parser_edge_cases():
    text = (
        "﻿# komentarz na początku\n"
        "\n"
        "SECRET_KEY=abc=def==ghi\n"            # '=' w wartości
        "DATABASE_URL=postgresql+psycopg://u:p%40ss@h:5432/db?sslmode=require\n"
        "EMPTY=\n"
        "export TOKEN_HOURS=24\n"
        "CORS_ORIGINS=http://a.test # komentarz w linii\n"
        "HASH_IN_VALUE=abc#def\n"              # '#' bez spacji to część wartości
        "QUOTED=\"wartość # z krzyżykiem i spacjami \"\n"
        "SINGLE='ząb=1 #2'\n"
        "SPECIAL=!@$%^&*()_+-[]{};:,./<>?\\|`~\n"
        "  SPACED  =  x y  \r\n"
    )
    d = C.parse_dotenv(text)
    assert d["SECRET_KEY"] == "abc=def==ghi"
    assert d["DATABASE_URL"].endswith("p%40ss@h:5432/db?sslmode=require")
    assert d["EMPTY"] == "" and d["TOKEN_HOURS"] == "24"
    assert d["CORS_ORIGINS"] == "http://a.test" and d["HASH_IN_VALUE"] == "abc#def"
    assert d["QUOTED"] == "wartość # z krzyżykiem i spacjami " and d["SINGLE"] == "ząb=1 #2"
    assert d["SPECIAL"] == "!@$%^&*()_+-[]{};:,./<>?\\|`~" and d["SPACED"] == "x y"


@pytest.mark.parametrize("bad", ["BEZ_ROWNA_SIE", "ZLA NAZWA=1", "1KEY=x", "Q=\"niezamknięty", "Q='a' b"])
def test_dotenv_parser_rejects_invalid_lines(bad):
    with pytest.raises(C.ConfigError, match="linia 2"):
        C.parse_dotenv("OK=1\n" + bad + "\n")


def test_empty_secret_in_dotenv_treated_as_missing(env, tmp_path):
    f = tmp_path / ".env"
    f.write_text("SECRET_KEY=\nAPP_ENV=production\nDATABASE_URL=postgresql+psycopg://u:p@h/db\n", encoding="utf-8")
    C.load_dotenv(f)
    with pytest.raises(C.ConfigError, match="SECRET_KEY jest wymagany"):
        C.load_settings()


def test_environment_overrides_dotenv(env, tmp_path):
    f = tmp_path / ".env"
    f.write_text("ENABLED_MARKETS=PL,DE\n", encoding="utf-8")
    env.setenv("ENABLED_MARKETS", "PL")
    C.load_dotenv(f)
    assert C.load_settings().enabled_markets == ("PL",)
