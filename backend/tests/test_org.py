from datetime import date

from app.org.holidays import easter, polish_holidays
from tests.conftest import role_headers


def test_easter():
    assert easter(2026) == date(2026, 4, 5)
    assert easter(2027) == date(2027, 3, 28)
    assert easter(2024) == date(2024, 3, 31)


def test_polish_holidays():
    h2024 = dict(polish_holidays(2024))
    assert len(h2024) == 13 and date(2024, 12, 24) not in h2024
    h2026 = dict(polish_holidays(2026))
    assert len(h2026) == 14
    assert h2026[date(2026, 12, 24)] == "Wigilia Bożego Narodzenia"
    assert h2026[date(2026, 6, 4)] == "Boże Ciało"


def test_holidays_endpoint(client, owner):
    r = client.get(f"/api/v1/org/holidays?year={date.today().year}", headers=role_headers(client, "EMPLOYEE"))
    assert r.status_code == 200 and len(r.json()) == 14


def test_company_and_settings(client, owner):
    r = client.put("/api/v1/org/company", headers=owner, json={"name": "Nowa nazwa", "tax_id": "1234567890"})
    assert r.status_code == 200 and r.json()["name"] == "Nowa nazwa"
    assert client.patch("/api/v1/org/settings", headers=owner, json={"night_start": "20:00"}).status_code == 422
    r = client.patch("/api/v1/org/settings", headers=owner, json={"night_start": "21:00"})
    assert r.status_code == 200 and r.json()["night_start"] == "21:00:00"


def test_currencies(client, owner):
    codes = [c["code"] for c in client.get("/api/v1/currency/currencies", headers=owner).json()]
    assert codes == ["CHF", "CZK", "EUR", "GBP", "PLN", "USD"]
