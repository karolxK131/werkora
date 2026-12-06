"""Drugi składnik logowania – TOTP (RFC 6238) i kody zapasowe (etap 7a, E7-07, decyzja J-2).

* Sekret TOTP jest przechowywany zaszyfrowany (AES-GCM, klucz wyprowadzony z SECRET_KEY przez HKDF).
  Zmiana SECRET_KEY wymaga ponownej konfiguracji MFA (polecenie operatora `python -m app.passwords mfa-reset`).
* Kod jednorazowy: 6 cyfr, krok 30 s, tolerancja ±1 krok; ten sam (lub wcześniejszy) krok nie przejdzie
  drugi raz (``users.totp_last_step`` – ochrona przed powtórzeniem podsłuchanego kodu).
* Kody zapasowe: 10 × 10 znaków; w bazie tylko HMAC-SHA256 (klucz z SECRET_KEY); każdy działa raz.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .config import settings

STEP = 30
DIGITS = 6
WINDOW = 1
ISSUER = "Wyceny Elektryczne"
RECOVERY_COUNT = 10
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # bez 0/o, 1/l/i


def _key(purpose: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"wyceny-mfa", info=purpose).derive(
        settings.secret_key.encode())


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def encrypt_secret(secret: str) -> str:
    nonce = secrets.token_bytes(12)
    ct = AESGCM(_key(b"totp-secret")).encrypt(nonce, secret.encode(), b"totp")
    return "v1:" + base64.urlsafe_b64encode(nonce + ct).decode()


def decrypt_secret(token: str) -> str:
    if not token.startswith("v1:"):
        raise ValueError("Nieznany format sekretu MFA")
    raw = base64.urlsafe_b64decode(token[3:])
    return AESGCM(_key(b"totp-secret")).decrypt(raw[:12], raw[12:], b"totp").decode()


def hotp(secret: str, counter: int, digits: int = DIGITS, digest=hashlib.sha1) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    mac = hmac.new(key, struct.pack(">Q", counter), digest).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // STEP)


def verify_totp(secret: str, code: str, last_step: int | None, now: float | None = None) -> int | None:
    """Zwraca krok czasowy, dla którego kod pasuje (do zapisania jako ostatni użyty), albo None."""
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != DIGITS:
        return None
    step = current_step(now)
    for s in range(step - WINDOW, step + WINDOW + 1):
        if last_step is not None and s <= last_step:
            continue
        if hmac.compare_digest(hotp(secret, s), code):
            return s
    return None


def otpauth_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}")
    return (f"otpauth://totp/{label}?secret={secret}&issuer={quote(ISSUER)}&algorithm=SHA1"
            f"&digits={DIGITS}&period={STEP}")


def qr_svg_data_uri(text: str) -> str:
    import io

    import segno

    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=5, border=2, xmldecl=False)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


def new_recovery_codes() -> list[str]:
    return ["".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10)) for _ in range(RECOVERY_COUNT)]


def normalize_recovery(code: str) -> str:
    return "".join(ch for ch in (code or "").lower() if ch.isalnum())


def recovery_hash(code: str) -> str:
    """ASVS 6.5.2: kod zapasowy ma ok. 50 bitów entropii (< 112), więc przechowujemy go jak hasło – bcrypt
    z solą (koszt 10: sprawdzenie 10 kodów trwa ułamek sekundy, a próby ogranicza limit logowania)."""
    import bcrypt

    return bcrypt.hashpw(normalize_recovery(code).encode(), bcrypt.gensalt(rounds=10)).decode()


def recovery_matches(code: str, hashed: str) -> bool:
    import bcrypt

    norm = normalize_recovery(code)
    if not norm or len(norm) > 30:
        return False
    try:
        return bcrypt.checkpw(norm.encode(), hashed.encode())
    except ValueError:
        return False


def format_recovery(code: str) -> str:
    return f"{code[:5]}-{code[5:]}"
