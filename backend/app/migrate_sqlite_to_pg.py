"""Kopia bazy SQLite do PostgreSQL – TYLKO dev/staging (etap 2, E2-03/E2-04; D-07 b).

    python -m app.migrate_sqlite_to_pg --source KOPIA.db --target postgresql+psycopg://... [--report KATALOG]

Zasady (MIGRATION_PLAN §2):
* odmowa dla APP_ENV=production, dla celu innego niż PostgreSQL i dla niepustej bazy docelowej
  (nie ma trybu „dopisz”); ponowne uruchomienie dla tego samego, już zweryfikowanego pliku nic nie robi;
* przed startem zweryfikowana kopia pliku źródłowego (app.backup), źródło otwierane tylko do odczytu,
  SHA-256 pliku źródłowego przed = po;
* źródło musi mieć aktualny schemat (najpierw `python -m app.migrate` na KOPII);
* kwoty i ilości: wartość z SQLite (REAL, H-09) → Decimal → skala kolumny; każda różnica trafia do raportu;
* zachowane id, potem sekwencje = max(id); cały import w jednej transakcji;
* weryfikacja (E2-04): liczby wierszy, sumy kontrolne tabel, przeliczenie silnikiem każdego projektu
  i każdej wersji, identyczny PDF ofert (tryb deterministyczny ReportLab). Wynik: migration_report.json + .md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
import uuid
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Integer, Numeric, create_engine, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from . import backup as B
from . import migrate as M
from .config import settings
from .db import Base
from . import models  # noqa: F401  (rejestracja tabel)

RUNS_TABLE = "migration_runs"


class TransferError(RuntimeError):
    pass


# ---------------------------------------------------------------- pomocnicze

def _tables():
    return [t for t in Base.metadata.sorted_tables]


def _numeric_cols(table) -> dict[str, int]:
    return {c.name: c.type.scale for c in table.columns if isinstance(c.type, Numeric) and c.type.scale is not None}


def _quantize(raw: Any, scale: int) -> tuple[Decimal | None, Decimal]:
    if raw is None:
        return None, Decimal(0)
    exact = Decimal(str(raw))
    q = exact.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)
    return q, exact - q


def _canon(v: Any) -> Any:
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, Decimal):
        return format(v.normalize(), "f")
    if isinstance(v, datetime):
        if v.tzinfo is None:
            v = v.replace(tzinfo=timezone.utc)
        return v.astimezone(timezone.utc).isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return "sha256:" + hashlib.sha256(bytes(v)).hexdigest()
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, (dict, list)):
        return json.loads(json.dumps(v, sort_keys=True, default=str))
    return str(v)


def _pk(table):
    return [c for c in table.primary_key.columns]


def _rows(conn, table, overrides: dict | None = None) -> list[dict]:
    rows = [dict(r._mapping) for r in conn.execute(select(table).order_by(*_pk(table)))]
    if overrides:
        for r in rows:
            key = tuple(r[c.name] for c in _pk(table))
            r.update(overrides.get(key, {}))
    return rows


def _checksum(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps({k: _canon(v) for k, v in sorted(r.items())}, sort_keys=True,
                            ensure_ascii=False).encode())
        h.update(b"\n")
    return h.hexdigest()


def _numeric_overrides(src_ro: sqlite3.Connection, table) -> tuple[dict, list[dict]]:
    """Wartości NUMERIC czytane wprost z SQLite (bez konwersji SQLAlchemy) i skwantyzowane do skali kolumny."""
    cols = _numeric_cols(table)
    if not cols:
        return {}, []
    pk = [c.name for c in _pk(table)]
    sel = ", ".join(f'"{c}"' for c in pk + list(cols))
    out, diffs = {}, []
    for row in src_ro.execute(f'SELECT {sel} FROM "{table.name}"'):
        key = tuple(row[:len(pk)])
        vals = {}
        for name, raw in zip(cols, row[len(pk):]):
            q, d = _quantize(raw, cols[name])
            vals[name] = q
            if d != 0:
                diffs.append({"table": table.name, "key": list(key), "column": name, "sqlite": repr(raw),
                              "postgresql": str(q), "difference": str(d)})
        out[key] = vals
    return out, diffs


# ---------------------------------------------------------------- warunki wstępne

def _check_target(url: str) -> None:
    if settings.app_env == "production":
        raise TransferError("APP_ENV=production: kopia danych SQLite do produkcji jest zakazana (D-07 b).")
    u = make_url(url)
    if not u.drivername.startswith("postgresql"):
        raise TransferError("Cel musi być bazą PostgreSQL.")


def _ensure_runs_table(conn) -> None:
    conn.execute(text(f"""CREATE TABLE IF NOT EXISTS {RUNS_TABLE} (
        id text PRIMARY KEY, started_at timestamptz NOT NULL, finished_at timestamptz,
        source_sha256 text NOT NULL, source_file text NOT NULL, status text NOT NULL, report jsonb)"""))


def _target_rows(conn) -> dict[str, int]:
    return {t.name: conn.scalar(select(func.count()).select_from(t)) for t in _tables()}


# ---------------------------------------------------------------- weryfikacja (E2-04)

def _tenant_ids(session: Session) -> list:
    from .models import Tenant
    return list(session.scalars(select(Tenant.id).order_by(Tenant.id)))


def _engine_results(session: Session) -> dict:
    from .tenancy import use_tenant

    out: dict[str, Any] = {"projects": {}, "versions": {}}
    for tid in _tenant_ids(session):
        with use_tenant(session, tid):
            _engine_results_tenant(session, out)
    return out


def _engine_results_tenant(session: Session, out: dict) -> None:
    from .models import Project, ProjectVersion
    from .services.estimate import calculate_data, calculate_project

    for p in session.scalars(select(Project).order_by(Project.id)):
        r, rj = calculate_project(p)
        items = {}
        for s in rj["sections"]:
            for it in s["items"]:
                items[str(it["id"])] = [str(it["unit_price"]), str(it["value"])]
        out["projects"][str(p.id)] = {
            "net": str(r.net), "vat": str(r.vat), "gross": str(r.gross), "cost": str(r.cost_total),
            "margin": str(r.margin), "hours": str(r.labor_hours), "items": items,
            "cached": [str(p.total_net), str(p.total_gross)]}
    for v in session.scalars(select(ProjectVersion).order_by(ProjectVersion.id)):
        r, _ = calculate_data(v.data)
        out["versions"][str(v.id)] = {"net": str(r.net), "vat": str(r.vat), "gross": str(r.gross),
                                      "cost": str(r.cost_total), "hours": str(r.labor_hours),
                                      "stored_totals_sha256": hashlib.sha256(json.dumps(
                                          v.totals, sort_keys=True, default=str).encode()).hexdigest()}


def _offer_pdfs(session: Session, limit: int = 20) -> dict[str, str]:
    from reportlab import rl_config

    from .models import Offer, ProjectVersion
    from .routers.offers import _render

    from .tenancy import use_tenant

    old = rl_config.invariant
    rl_config.invariant = 1  # PDF bez dat i losowych identyfikatorów → porównanie bajt po bajcie
    try:
        out = {}
        for tid in _tenant_ids(session):
            with use_tenant(session, tid):
                for o in session.scalars(select(Offer).order_by(Offer.id).limit(limit)):
                    v = session.get(ProjectVersion, o.version_id)
                    pdf, _ = _render(session, o, v, kind=o.kind, reveal_breakdown=False, variants=None)
                    out[str(o.id)] = hashlib.sha256(pdf).hexdigest()
                session.rollback()  # _render może dopisać domyślne ustawienia firmy – nic nie zapisujemy
        return out
    finally:
        rl_config.invariant = old


def verify(src_engine, dst_engine, src_ro: sqlite3.Connection) -> dict:
    tables = {}
    with src_engine.connect() as s, dst_engine.connect() as d:
        for t in _tables():
            ov, _ = _numeric_overrides(src_ro, t)
            src_rows, dst_rows = _rows(s, t, ov), _rows(d, t)
            tables[t.name] = {"rows_sqlite": len(src_rows), "rows_postgresql": len(dst_rows),
                              "checksum_sqlite": _checksum(src_rows), "checksum_postgresql": _checksum(dst_rows)}
            tables[t.name]["ok"] = (len(src_rows) == len(dst_rows)
                                    and tables[t.name]["checksum_sqlite"] == tables[t.name]["checksum_postgresql"])
    with Session(src_engine) as s, Session(dst_engine) as d:
        es, ed = _engine_results(s), _engine_results(d)
        ps, pd = _offer_pdfs(s), _offer_pdfs(d)
    engine_diff = [k for k in sorted(set(es["projects"]) | set(ed["projects"]))
                   if es["projects"].get(k) != ed["projects"].get(k)]
    version_diff = [k for k in sorted(set(es["versions"]) | set(ed["versions"]))
                    if es["versions"].get(k) != ed["versions"].get(k)]
    pdf_diff = [k for k in sorted(set(ps) | set(pd)) if ps.get(k) != pd.get(k)]
    ok = all(v["ok"] for v in tables.values()) and not engine_diff and not version_diff and not pdf_diff
    return {"ok": ok, "tables": tables,
            "engine": {"projects": len(es["projects"]), "versions": len(es["versions"]),
                       "projects_different": engine_diff, "versions_different": version_diff,
                       "results_sqlite": es, "results_postgresql": ed},
            "pdf": {"offers_compared": len(ps), "different": pdf_diff}}


# ---------------------------------------------------------------- przebieg

def transfer(source: Path, target_url: str, report_dir: Path | None = None, backup_dir: Path | None = None) -> dict:
    _check_target(target_url)
    source = source.resolve()
    if not source.is_file():
        raise TransferError(f"Brak pliku źródłowego: {source}")
    sha_before = B.sha256(source)

    head = M.heads()[0]
    src_rev = M.current_revision(f"sqlite:///file:{source.as_posix()}?mode=ro&uri=true")
    if src_rev != head:
        raise TransferError(f"Źródło ma schemat {src_rev}, wymagany {head}. Najpierw zaktualizuj KOPIĘ bazy: "
                            f"DATABASE_URL=sqlite:///KOPIA.db python -m app.migrate")

    dst = create_engine(target_url)
    with dst.begin() as c:
        _ensure_runs_table(c)
        done = c.execute(text(f"SELECT id FROM {RUNS_TABLE} WHERE source_sha256 = :h AND status = 'verified'"),
                         {"h": sha_before}).first()
    if done:
        dst.dispose()
        return {"status": "already_done", "run_id": done[0], "source_sha256": sha_before}

    M.upgrade(target_url, backup=False)  # pusty schemat (blokada doradcza w env.py)
    with dst.connect() as c:
        busy = {k: v for k, v in _target_rows(c).items() if v}
    if busy:
        dst.dispose()
        raise TransferError(f"Baza docelowa nie jest pusta ({busy}). Import odmówiony – brak trybu „dopisz”.")

    kopia = B.create("przed-kopia-pg", source=source, out_dir=backup_dir)
    if B.verify(kopia).get("ok") is False:
        raise TransferError(f"Kopia {kopia} nie przeszła weryfikacji")

    run_id = uuid.uuid4().hex
    started = datetime.now(timezone.utc)
    with dst.begin() as c:
        c.execute(text(f"INSERT INTO {RUNS_TABLE} (id, started_at, source_sha256, source_file, status) "
                       "VALUES (:i, :t, :h, :f, 'running')"), {"i": run_id, "t": started, "h": sha_before,
                                                                 "f": str(source)})

    src = create_engine(f"sqlite:///file:{source.as_posix()}?mode=ro&uri=true")
    src_ro = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    diffs: list[dict] = []
    counts: dict[str, int] = {}
    try:
        with src.connect() as s, dst.begin() as d:
            for t in _tables():
                ov, dd = _numeric_overrides(src_ro, t)
                diffs += dd
                rows = _rows(s, t, ov)
                for i in range(0, len(rows), 500):
                    d.execute(t.insert(), rows[i:i + 500])
                counts[t.name] = len(rows)
                if "id" in t.c and t.c.id.primary_key and isinstance(t.c.id.type, Integer):
                    d.execute(text(f"SELECT setval(pg_get_serial_sequence('{t.name}', 'id'), "
                                   f"COALESCE((SELECT MAX(id) FROM {t.name}), 1), "
                                   f"(SELECT MAX(id) FROM {t.name}) IS NOT NULL)"))
        result = verify(src, dst, src_ro)
    except Exception:
        with dst.begin() as c:
            c.execute(text(f"UPDATE {RUNS_TABLE} SET status='failed', finished_at=now() WHERE id=:i"), {"i": run_id})
        raise
    finally:
        src_ro.close()
        src.dispose()

    sha_after = B.sha256(source)
    report = {
        "format": "wyceny-migration-report-1", "run_id": run_id, "started_at": started.isoformat(),
        "finished_at": datetime.now(timezone.utc).isoformat(), "source": str(source),
        "source_sha256_before": sha_before, "source_sha256_after": sha_after,
        "source_unchanged": sha_before == sha_after, "backup": str(kopia),
        "target": make_url(target_url).render_as_string(hide_password=True), "schema": head,
        "rows_copied": counts, "numeric_quantization_differences": diffs, **result,
    }
    report["ok"] = bool(result["ok"] and report["source_unchanged"])
    with dst.begin() as c:
        c.execute(text(f"UPDATE {RUNS_TABLE} SET status=:s, finished_at=now(), report=CAST(:r AS jsonb) "
                       "WHERE id=:i"), {"s": "verified" if report["ok"] else "failed", "i": run_id,
                                        "r": json.dumps({k: v for k, v in report.items() if k != "engine"},
                                                        default=str)})
    dst.dispose()
    if report_dir:
        write_report(report, report_dir)
    return report


def write_report(report: dict, out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    j = out / "migration_report.json"
    j.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    e = report["engine"]
    lines = [
        "# Raport kopii SQLite → PostgreSQL", "",
        f"- Wynik: **{'ZGODNE' if report['ok'] else 'NIEZGODNE'}**",
        f"- Przebieg: `{report['run_id']}`, {report['started_at']} → {report['finished_at']}",
        f"- Źródło: `{Path(report['source']).name}`, SHA-256 przed = po: **{report['source_unchanged']}**",
        f"- Kopia przed importem: `{Path(report['backup']).name}`",
        f"- Cel: `{report['target']}`, schemat `{report['schema']}`",
        f"- Projekty przeliczone silnikiem: {e['projects']} (różne: {len(e['projects_different'])}); "
        f"wersje: {e['versions']} (różne: {len(e['versions_different'])})",
        f"- Oferty PDF porównane bajt po bajcie: {report['pdf']['offers_compared']} "
        f"(różne: {len(report['pdf']['different'])})",
        f"- Różnice po kwantyzacji kwot (H-09): {len(report['numeric_quantization_differences'])}", "",
        "| Tabela | Wiersze SQLite | Wiersze PostgreSQL | Suma kontrolna zgodna |", "|---|---:|---:|---|",
    ]
    for name, t in report["tables"].items():
        lines.append(f"| {name} | {t['rows_sqlite']} | {t['rows_postgresql']} | {'tak' if t['ok'] else '**NIE**'} |")
    if report["numeric_quantization_differences"]:
        lines += ["", "## Różnice po kwantyzacji", "", "| Tabela | Klucz | Kolumna | SQLite | PostgreSQL |",
                  "|---|---|---|---|---|"]
        for d in report["numeric_quantization_differences"][:200]:
            lines.append(f"| {d['table']} | {d['key']} | {d['column']} | {d['sqlite']} | {d['postgresql']} |")
    m = out / "migration_report.md"
    m.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return j, m


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.migrate_sqlite_to_pg", description=__doc__.split("\n")[0])
    ap.add_argument("--source", type=Path, required=True, help="plik SQLite (najlepiej kopia)")
    ap.add_argument("--target", required=True, help="adres PostgreSQL (dev/staging)")
    ap.add_argument("--report", type=Path, default=Path("migration-report"), help="katalog raportu")
    a = ap.parse_args(argv)
    try:
        r = transfer(a.source, a.target, a.report)
    except (TransferError, B.BackupError, M.MigrationError) as e:
        print(f"BŁĄD: {e}", file=sys.stderr)
        return 2
    if r.get("status") == "already_done":
        print(f"Ten plik został już skopiowany i zweryfikowany (przebieg {r['run_id']}). Nic nie zmieniono.")
        return 0
    print(f"{'ZGODNE' if r['ok'] else 'NIEZGODNE'} – raport: {a.report}/migration_report.md")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
