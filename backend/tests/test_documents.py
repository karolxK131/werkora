"""Archiwum ofert i magazyn dokumentów (etap 5a, E5-01/E5-02, decyzje H-1…H-4).

Oferta wystawiona = zapisany PDF. Ponowne pobranie zwraca te same bajty, choćby zmieniły się dane firmy,
logo, ceny, stawki, warianty, a nawet silnik obliczeń. Testy działają na osobnej firmie (E), żeby zmiany
ustawień nie wpływały na inne testy.
"""

from __future__ import annotations

import hashlib
import uuid
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.storage import LocalStorage, StorageError, get_storage
from tests.conftest import make_user

sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


@pytest.fixture(scope="module")
def firm(client):
    from app.auth import hash_password
    from app.models import Project, User
    from app.seed import seed_demo
    from app.tenancy import use_tenant
    from app.tenants import create_tenant

    suffix = uuid.uuid4().hex[:6]
    with SessionLocal() as db:
        o = User(email=f"wlasciciel-e-{suffix}@example.com", name="Właściciel E", role="admin",
                 password_hash=hash_password("Haslo-Firmy-E-1"))
        db.add(o)
        db.flush()
        t = create_tenant(db, "Firma E (archiwum)", o, examples=True)
        with use_tenant(db, t.id):
            seed_demo(db, o)
        db.commit()
        tid, email = t.id, o.email
        with use_tenant(db, tid):
            pid = db.scalars(select(Project.id).order_by(Project.id)).first()
    r = client.post("/api/auth/login", data={"username": email, "password": "Haslo-Firmy-E-1"})
    ho = {"Authorization": f"Bearer {r.json()['access_token']}"}
    he = make_user(client, ho, f"pracownik-e-{suffix}@example.com", "viewer")
    hs = make_user(client, ho, f"kosztorysant-e-{suffix}@example.com", "estimator")
    # wariant: porównanie wariantów w ofercie musi zostać zamrożone
    r = client.post(f"/api/projects/{pid}/duplicate", headers=ho, json={"variant_name": "Premium"})
    assert r.status_code == 200, r.text
    return {"tid": tid, "pid": pid, "variant": r.json()["id"], "owner": ho, "employee": he, "estimator": hs}


def _issue(client, firm, **opts):
    r = client.post(f"/api/projects/{firm['pid']}/offers", headers=firm["owner"],
                    json={"kind": "detailed", "accept_missing_prices": True, **opts})
    assert r.status_code == 200, r.text
    return int(r.headers["X-Offer-Id"]), r.content, r.headers["X-Document-SHA256"]


def _change_everything(firm):
    """Zmienia wszystko, z czego powstał PDF: dane firmy i logo, stawki, ceny, ilości, wariant."""
    from app.models import CompanySettings, EstimateItem, LaborTrade, Material, MaterialPrice, Project, Supplier
    from app.tenancy import use_tenant

    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 20), (200, 30, 30)).save(buf, "PNG")
    png = buf.getvalue()
    with SessionLocal() as db, use_tenant(db, firm["tid"]):
        c = db.scalars(select(CompanySettings)).one()
        c.name, c.address, c.offer_color, c.offer_footer = "Zupełnie Inna Firma", "ul. Nowa 9", "#aa0000", "nowa stopka"
        c.logo, c.logo_mime = png, "image/png"
        for t in db.scalars(select(LaborTrade)):
            t.hourly_rate = t.hourly_rate * 3 + 1
        sup = db.scalars(select(Supplier)).first()
        for m in db.scalars(select(Material).limit(20)):
            db.add(MaterialPrice(material_id=m.id, supplier_id=sup.id, currency="PLN", purchase_price=Decimal("999")))
        for it in db.scalars(select(EstimateItem)):
            it.quantity = it.quantity + 7
        v = db.get(Project, firm["variant"])
        v.name = "Wariant zmieniony"
        db.commit()


def test_redownload_returns_identical_bytes_after_everything_changes(client, firm, monkeypatch):
    oid, issued, issued_sha = _issue(client, firm, include_variants=True)
    assert issued[:4] == b"%PDF" and sha(issued) == issued_sha
    first = client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"])
    assert first.status_code == 200 and first.content == issued
    assert first.headers["X-Document-SHA256"] == issued_sha

    _change_everything(firm)
    # pobranie nie może niczego przeliczać ani renderować – „zepsuty” silnik i generator PDF nie mają wpływu
    import app.routers.offers as offers

    def broken(*a, **k):
        raise AssertionError("pobranie archiwalnej oferty nie może liczyć ani renderować")

    monkeypatch.setattr(offers, "calculate_data", broken)
    monkeypatch.setattr(offers, "build_offer_pdf", broken)
    monkeypatch.setattr(offers, "_variants", broken)
    again = client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"])
    assert again.status_code == 200, again.text
    assert again.content == issued  # bajt w bajt
    lst = client.get("/api/offers", params={"project_id": firm["pid"]}, headers=firm["owner"]).json()
    assert next(o for o in lst if o["id"] == oid)["sha256"] == issued_sha


def test_options_are_frozen_and_breakdown_needs_cost_role(client, firm):
    oid, issued, _ = _issue(client, firm, include_variants=True)
    # wcześniej ponowne pobranie gubiło opcje wystawienia; teraz inne opcje = jasna odmowa, nie inny dokument
    r = client.get(f"/api/offers/{oid}/pdf", params={"include_variants": False}, headers=firm["owner"])
    assert r.status_code == 409
    emp = client.get(f"/api/offers/{oid}/pdf", headers=firm["employee"])
    assert emp.status_code == 200 and emp.content == issued
    assert client.get(f"/api/offers/{oid}/pdf", params={"reveal_breakdown": True},
                      headers=firm["employee"]).status_code == 403
    b1 = client.get(f"/api/offers/{oid}/pdf", params={"reveal_breakdown": True}, headers=firm["estimator"])
    assert b1.status_code == 200 and b1.content[:4] == b"%PDF" and b1.content != issued
    b2 = client.get(f"/api/offers/{oid}/pdf", params={"reveal_breakdown": True}, headers=firm["owner"])
    assert b2.content == b1.content and "rozbicie" in b2.headers["content-disposition"]


def test_offer_sent_with_breakdown_is_not_given_to_employee(client, firm):
    oid, issued, _ = _issue(client, firm, reveal_breakdown=True)
    assert client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"]).content == issued
    assert client.get(f"/api/offers/{oid}/pdf", headers=firm["employee"]).status_code == 403
    assert client.get(f"/api/offers/{oid}/pdf", params={"reveal_breakdown": False},
                      headers=firm["owner"]).status_code == 409


def test_damaged_or_missing_file_is_reported_not_served(client, firm):
    from app.models import Document, Offer
    from app.tenancy import use_tenant

    oid, issued, _ = _issue(client, firm)
    with SessionLocal() as db, use_tenant(db, firm["tid"]):
        doc = db.get(Document, db.get(Offer, oid).document_id)
        key = doc.storage_key
    st = get_storage()
    if not isinstance(st, LocalStorage):
        pytest.skip("podmiana pliku w magazynie S3 – sprawdzana na dysku lokalnym")
    path = st.root / key
    path.write_bytes(issued[:-10] + b"zmienione!")
    r = client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"])
    assert r.status_code == 500 and "SHA-256" in r.json()["detail"]
    path.unlink()
    r = client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"])
    assert r.status_code == 500 and "Brak pliku" in r.json()["detail"]
    path.write_bytes(issued)  # przywrócenie z „kopii” = znów ten sam dokument
    assert client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"]).content == issued


def test_storage_failure_means_no_offer(client, firm, monkeypatch):
    from app.models import Offer, ProjectVersion
    from app.tenancy import use_tenant

    def count():
        with SessionLocal() as db, use_tenant(db, firm["tid"]):
            return (db.scalar(select(func.count()).select_from(Offer)),
                    db.scalar(select(func.count()).select_from(ProjectVersion)))

    before = count()
    st = get_storage()

    def fail(key, data):
        raise StorageError("magazyn niedostępny")

    monkeypatch.setattr(st, "put", fail)
    r = client.post(f"/api/projects/{firm['pid']}/offers", headers=firm["owner"],
                    json={"kind": "detailed", "accept_missing_prices": True})
    assert r.status_code == 503 and "nie została wystawiona" in r.json()["detail"]
    assert count() == before  # ani oferty, ani wersji – transakcja wycofana


def test_offer_from_before_upgrade_is_reconstructed_once_and_marked(client, firm):
    from app.models import Document, Offer
    from app.tenancy import use_tenant

    oid, _, _ = _issue(client, firm)
    from sqlalchemy import text

    with SessionLocal() as db, use_tenant(db, firm["tid"]):  # stan jak po migracji z 0.5.0: brak archiwum
        # (aplikacja nie pozwala zmienić wystawionej oferty – symulacja starej bazy zapytaniem SQL)
        db.execute(text("UPDATE offers SET document_id = NULL, breakdown_document_id = NULL, options = NULL "
                        "WHERE id = :id"), {"id": oid})
        db.commit()
    first = client.get(f"/api/offers/{oid}/pdf", headers=firm["employee"])
    assert first.status_code == 200 and first.headers["X-Offer-Reconstructed"] == "1"
    second = client.get(f"/api/offers/{oid}/pdf", headers=firm["owner"])
    assert second.content == first.content  # od teraz zawsze ten sam plik
    with SessionLocal() as db, use_tenant(db, firm["tid"]):
        o = db.get(Offer, oid)
        doc = db.get(Document, o.document_id)
        assert o.reconstructed and doc.meta["reconstructed"] is True
        assert doc.sha256 == sha(first.content)
    lst = client.get("/api/offers", params={"project_id": firm["pid"]}, headers=firm["owner"]).json()
    assert next(x for x in lst if x["id"] == oid)["reconstructed"] is True


def test_documents_are_isolated_per_firm(client, firm, auth):
    from app.models import Document, Offer
    from app.tenancy import use_tenant
    from tests.conftest import TENANT

    oid, _, _ = _issue(client, firm)
    assert client.get(f"/api/offers/{oid}/pdf", headers=auth).status_code == 404  # firma testowa nr 1
    with SessionLocal() as db:
        with use_tenant(db, firm["tid"]):
            doc_id = db.get(Offer, oid).document_id
            key = db.get(Document, doc_id).storage_key
        with use_tenant(db, TENANT["id"]):
            assert db.get(Document, doc_id) is None
    assert key.startswith(f"{firm['tid']}/offer_pdf/") and key.endswith(".pdf")


def test_local_storage_never_overwrites(tmp_path):
    st = LocalStorage(tmp_path)
    st.put("a/b/c.pdf", b"jeden")
    st.put("a/b/c.pdf", b"jeden")  # ten sam plik – bez błędu
    with pytest.raises(StorageError):
        st.put("a/b/c.pdf", b"inny")
    assert st.get("a/b/c.pdf") == b"jeden"
    for bad in ("../x.pdf", "/etc/passwd", "a/../../b", "a//b", ""):
        with pytest.raises(StorageError):
            st.put(bad, b"x")
    assert st.keys() == ["a/b/c.pdf"]


@pytest.mark.skipif(get_storage().name != "s3", reason="tylko z STORAGE_BACKEND=s3 (MinIO w CI)")
def test_s3_storage_roundtrip_and_no_overwrite():
    st = get_storage()
    key = f"test/{uuid.uuid4().hex}.bin"
    assert not st.exists(key)
    st.put(key, b"zawartosc")
    assert st.exists(key) and st.get(key) == b"zawartosc" and key in st.keys("test/")
    with pytest.raises(StorageError):
        st.put(key, b"inna")
    with pytest.raises(StorageError):
        st.get(f"test/{uuid.uuid4().hex}.bin")


def test_operator_check_finds_damaged_files_and_orphans(client, firm):
    from app.documents import check, main
    from app.models import Document, Offer
    from app.tenancy import use_tenant

    oid, issued, _ = _issue(client, firm)
    with SessionLocal() as db:
        r = check(db)
    assert r["checked"] >= 2 and r["missing_or_damaged"] == []
    st = get_storage()
    orphan = f"{firm['tid']}/offer_pdf/{uuid.uuid4().hex}.pdf"
    st.put(orphan, b"%PDF przerwany zapis")
    with SessionLocal() as db, use_tenant(db, firm["tid"]):
        key = db.get(Document, db.get(Offer, oid).document_id).storage_key
    with SessionLocal() as db:
        assert orphan in check(db)["orphans"]
    if isinstance(st, LocalStorage):
        (st.root / key).write_bytes(b"uszkodzony")
        with SessionLocal() as db:
            assert [p["document"] for p in check(db)["missing_or_damaged"]]
        assert main(["check"]) == 1
        (st.root / key).write_bytes(issued)
        (st.root / orphan).unlink()
    assert main(["check"]) == 0
