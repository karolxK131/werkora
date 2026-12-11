"""Kopia i odtworzenie SQLite (E1-03): odtworzenie daje identyczne dane i sumy projektów."""

import json
import sqlite3
import time

import pytest

from app import backup as B
from app.config import settings

pytestmark = pytest.mark.skipif(not settings.is_sqlite, reason="moduł kopii dotyczy tylko SQLite (PostgreSQL: pg_dump)")


@pytest.fixture()
def live(tmp_path):
    """Kopia roboczej bazy testowej, na której wolno psuć dane."""
    src = B.db_path()
    dst = tmp_path / "live.db"
    B._copy(src, dst)
    return dst


def test_create_verify_restore_roundtrip(live, tmp_path):
    out = tmp_path / "kopie"
    b = B.create("reczna", source=live, out_dir=out)
    m = B.verify(b)
    assert m["integrity"] == "ok" and m["schema_version"] is None or isinstance(m["schema_version"], str)
    assert len(m["project_totals"]) >= 1 and m["row_counts"]["projects"] >= 1
    before = B.fingerprint(live)

    con = sqlite3.connect(live)
    con.execute("UPDATE projects SET total_net = 1, total_gross = 2")
    con.execute("DELETE FROM audit_log")
    con.commit()
    con.close()
    assert B.fingerprint(live) != before

    safety, _ = B.restore(b, target=live)
    after = B.fingerprint(live)
    assert after == before
    assert safety is not None and B.verify(safety)["project_totals"] != before["project_totals"]


def test_tampered_backup_rejected(live, tmp_path):
    b = B.create("reczna", source=live, out_dir=tmp_path)
    with b.open("r+b") as f:
        f.seek(200)
        f.write(b"\x00\xff\x00\xff")
    with pytest.raises(B.BackupError, match="SHA-256"):
        B.verify(b)
    with pytest.raises(B.BackupError):
        B.restore(b, target=live)


def test_missing_manifest_rejected(live, tmp_path):
    b = B.create("reczna", source=live, out_dir=tmp_path)
    B.manifest_path(b).unlink()
    with pytest.raises(B.BackupError, match="manifestu"):
        B.verify(b)


def test_rotation_only_removes_automatic(live, tmp_path):
    manual = B.create("reczna", source=live, out_dir=tmp_path)
    autos = []
    for i in range(4):
        autos.append(B.create("start", source=live, out_dir=tmp_path))
        time.sleep(0.01)
    removed = B.rotate(tmp_path, keep=2)
    assert len(removed) == 2 and manual.exists()
    assert [p.exists() for p in autos] == [False, False, True, True]
    assert not B.manifest_path(autos[0]).exists()


def test_cli_restore_requires_confirmation(live, tmp_path, capsys):
    b = B.create("reczna", source=live, out_dir=tmp_path)
    assert B.main(["restore", str(b)]) == 2
    assert B.main(["verify", str(b)]) == 0
    assert "Kopia poprawna" in capsys.readouterr().out


def test_postgres_url_refused():
    with pytest.raises(B.BackupError, match="pg_dump"):
        B.db_path("postgresql+psycopg://u:p@h/db")


def test_manifest_is_json(live, tmp_path):
    b = B.create("Ręczna Kopia!", source=live, out_dir=tmp_path)
    m = json.loads(B.manifest_path(b).read_text(encoding="utf-8"))
    assert m["format"] == "wyceny-sqlite-backup-1" and m["reason"] == "r-czna-kopia"


def _add_document(db_file, docs_dir, key: str, data: bytes) -> None:
    import hashlib

    (docs_dir / key).parent.mkdir(parents=True, exist_ok=True)
    (docs_dir / key).write_bytes(data)
    con = sqlite3.connect(db_file)
    tid = con.execute("SELECT id FROM tenants LIMIT 1").fetchone()[0]
    con.execute("INSERT INTO documents (tenant_id, kind, storage_key, sha256, size, mime, filename, created_at, meta) "
                "VALUES (?, 'offer_pdf', ?, ?, ?, 'application/pdf', 'x.pdf', '2026-12-05 00:00:00', '{}')",
                (tid, key, hashlib.sha256(data).hexdigest(), len(data)))
    con.commit()
    con.close()


def test_backup_includes_offer_documents_and_restore_brings_them_back(live, tmp_path):
    """Etap 5a: kopia bazy bez plików zgubiłaby oryginały ofert."""
    docs, out = tmp_path / "dokumenty", tmp_path / "kopie"
    _add_document(live, docs, "firma/offer_pdf/a.pdf", b"%PDF oryginal A")
    b = B.create("reczna", source=live, out_dir=out, documents_dir=docs)
    m = B.verify(b)
    # (inne dokumenty bazy testowej leżą w innym katalogu – tu liczy się tylko dodany plik)
    assert "firma/offer_pdf/a.pdf" in m["documents"] and "firma/offer_pdf/a.pdf" not in m["documents_missing"]
    assert (out / "documents" / "firma/offer_pdf/a.pdf").read_bytes() == b"%PDF oryginal A"

    (docs / "firma/offer_pdf/a.pdf").unlink()  # utrata pliku w magazynie
    B.restore(b, target=live, documents_dir=docs)
    assert (docs / "firma/offer_pdf/a.pdf").read_bytes() == b"%PDF oryginal A"

    (docs / "firma/offer_pdf/a.pdf").write_bytes(b"podmieniony")  # uszkodzenie – przywrócony oryginał, zły obok
    B.restore(b, target=live, documents_dir=docs)
    assert (docs / "firma/offer_pdf/a.pdf").read_bytes() == b"%PDF oryginal A"
    assert (docs / "firma/offer_pdf/a.pdf.uszkodzony").read_bytes() == b"podmieniony"


def test_backup_reports_missing_document_and_verify_checks_files(live, tmp_path):
    docs, out = tmp_path / "dokumenty", tmp_path / "kopie"
    _add_document(live, docs, "firma/offer_pdf/b.pdf", b"%PDF B")
    (docs / "firma/offer_pdf/b.pdf").unlink()
    b = B.create("reczna", source=live, out_dir=out, documents_dir=docs)
    assert "firma/offer_pdf/b.pdf" in B.verify(b)["documents_missing"]  # brak zgłoszony, nie ukryty

    _add_document(live, docs, "firma/offer_pdf/c.pdf", b"%PDF C")
    b2 = B.create("reczna", source=live, out_dir=out, documents_dir=docs)
    (out / "documents" / "firma/offer_pdf/c.pdf").write_bytes(b"zepsuty")
    with pytest.raises(B.BackupError, match="dokumentów"):
        B.verify(b2)
