"""Słownik walut ISO 4217 (wybór najczęściej używanych; kolejne można dopisać migracją lub w panelu)."""

# kod, nazwa, miejsca po przecinku, tabela NBP, aktywna domyślnie
CURRENCIES = [
    ("PLN", "złoty polski", 2, None, True),
    ("EUR", "euro", 2, "A", True),
    ("USD", "dolar amerykański", 2, "A", True),
    ("GBP", "funt szterling", 2, "A", True),
    ("CHF", "frank szwajcarski", 2, "A", True),
    ("CZK", "korona czeska", 2, "A", True),
    ("NOK", "korona norweska", 2, "A", False),
    ("SEK", "korona szwedzka", 2, "A", False),
    ("DKK", "korona duńska", 2, "A", False),
    ("HUF", "forint węgierski", 2, "A", False),
    ("RON", "lej rumuński", 2, "A", False),
    ("UAH", "hrywna ukraińska", 2, "A", False),
    ("CAD", "dolar kanadyjski", 2, "A", False),
    ("AUD", "dolar australijski", 2, "A", False),
    ("JPY", "jen japoński", 0, "A", False),
]


def ensure_currencies(db) -> int:
    from sqlalchemy.dialects.postgresql import insert

    from .models import Currency

    rows = [dict(code=c, name=n, minor_units=m, nbp_table=t, active=a) for c, n, m, t, a in CURRENCIES]
    return db.execute(insert(Currency).values(rows).on_conflict_do_nothing()).rowcount or 0
