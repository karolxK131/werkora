"""Lokalna konfiguracja tworzona przez start.bat (E1-05)."""

from app import config as C
from app.setup_local import ensure_env


def test_creates_env_with_random_valid_key(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    assert ensure_env(f) == "created"
    key = [ln.split("=", 1)[1] for ln in f.read_text().splitlines() if ln.startswith("SECRET_KEY=")][0]
    assert len(key) >= C.MIN_SECRET_LEN and key not in C.FORBIDDEN_SECRETS
    assert ensure_env(f) == "ok" and key in f.read_text()  # drugi start nie zmienia klucza
    f2 = tmp_path / "b.env"
    ensure_env(f2)
    assert f2.read_text() != f.read_text()


def test_adds_missing_key_keeps_other_values(tmp_path):
    f = tmp_path / ".env"
    f.write_text("TOKEN_HOURS=24\nSECRET_KEY=\n", encoding="utf-8")
    assert ensure_env(f) == "key_added"
    text = f.read_text()
    assert "TOKEN_HOURS=24" in text and text.count("SECRET_KEY=") == 1
