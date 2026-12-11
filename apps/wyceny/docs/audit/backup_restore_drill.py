"""Ćwiczenie odtworzenia kopii SQLite (przegląd etapu 1, pkt 3).

Kroki: kopia -> weryfikacja -> odtworzenie w OSOBNYM katalogu -> uruchomienie aplikacji
na odtworzonej bazie -> logowanie -> projekty, kosztorys, PDF, XLSX -> porównanie sum.
Baza źródłowa nie jest zmieniana (kopia jest robiona w trybie tylko do odczytu).

    python docs/audit/backup_restore_drill.py --db backend/wyceny.db --email admin@example.com --password '...'

Uruchamiać z katalogu głównego repozytorium (używa Pythona z bieżącego środowiska).
Hasło podawać tylko do bazy testowej albo kopii – skrypt nie zapisuje go nigdzie.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def call(base, path, token=None, data=None, form=None, method=None):
    headers = {}
    body = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if form is not None:
        body = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("content-type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", required=True, type=Path)
    ap.add_argument("--email", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--new-password", default="Cwiczenie-Odtworzenia-2026",
                    help="użyte, jeśli konto wymaga zmiany hasła (tylko w odtworzonej kopii)")
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="odtworzenie-"))
    env = {**os.environ, "WYCENY_NO_DOTENV": "1", "APP_ENV": "development", "SCHEMA_CHECK": "strict",
           "SECRET_KEY": "cwiczenie-odtworzenia-" + os.urandom(16).hex(), "BACKUP_DIR": str(work / "kopie")}
    py = sys.executable
    results: list[tuple[str, bool, str]] = []

    def step(name, ok, info=""):
        results.append((name, ok, info))
        print(f"[{'OK' if ok else 'BŁĄD'}] {name} {info}")
        return ok

    src_url = f"sqlite:///{a.db.resolve().as_posix()}"
    r = subprocess.run([py, "-m", "app.backup", "create", "--reason", "cwiczenie"], cwd=BACKEND,
                       env={**env, "DATABASE_URL": src_url}, capture_output=True, text=True)
    if not step("1. kopia", r.returncode == 0, r.stdout.strip() or r.stderr.strip()):
        return 1
    kopia = sorted((work / "kopie").glob("wyceny-*.db"))[-1]
    r = subprocess.run([py, "-m", "app.backup", "verify", str(kopia)], cwd=BACKEND, env=env, capture_output=True,
                       text=True)
    step("2. weryfikacja integralności", r.returncode == 0, r.stdout.strip() or r.stderr.strip())

    target = work / "odtworzona" / "wyceny.db"
    target.parent.mkdir()
    r = subprocess.run([py, "-m", "app.backup", "restore", str(kopia), "--yes"], cwd=BACKEND,
                       env={**env, "DATABASE_URL": f"sqlite:///{target.as_posix()}"}, capture_output=True, text=True)
    step("3. odtworzenie w osobnej lokalizacji", r.returncode == 0 and target.is_file(), str(target))

    port = free_port()
    base = f"http://127.0.0.1:{port}/api"
    srv = subprocess.Popen([py, "-m", "uvicorn", "app.main:app", "--port", str(port)], cwd=BACKEND,
                           env={**env, "DATABASE_URL": f"sqlite:///{target.as_posix()}"},
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(60):
            try:
                if call(base, "/health")[0] == 200:
                    break
            except OSError:
                pass
            time.sleep(0.5)
        st, _, body = call(base, "/health")
        step("4. aplikacja na odtworzonej bazie (SCHEMA_CHECK=strict)", st == 200, body.decode())

        st, _, body = call(base, "/auth/login", form={"username": a.email, "password": a.password})
        ok = st == 200
        tok = json.loads(body)["access_token"] if ok else None
        if ok and json.loads(body)["user"].get("must_change_password"):
            st2, _, b2 = call(base, "/auth/change-password", tok,
                              {"old_password": a.password, "new_password": a.new_password})
            ok = st2 == 200
            tok = json.loads(b2)["access_token"] if ok else None
        step("5a. logowanie", ok, f"HTTP {st}")
        if not ok:
            return 1
        st, _, body = call(base, "/projects", tok)
        rows = json.loads(body)
        rows = rows["items"] if isinstance(rows, dict) else rows
        step("5b. lista projektów", st == 200 and len(rows) > 0, f"{len(rows)} projektów")
        bad = []
        for pr in rows:
            st, _, body = call(base, f"/projects/{pr['id']}", tok)
            d = json.loads(body)
            if st != 200 or d["calculation"]["net"] != d["total_net"] and \
                    float(d["calculation"]["net"]) != float(d["total_net"]):
                bad.append(pr["number"])
        step("5c. kosztorysy: kalkulacja = zapisane sumy", not bad, ", ".join(bad) or "wszystkie zgodne")
        pid = rows[0]["id"]
        st, ct, body = call(base, f"/projects/{pid}/export/xlsx", tok)
        step("5d. eksport XLSX", st == 200 and body[:2] == b"PK", f"{len(body)} B")
        st, _, body = call(base, "/offers", tok)
        offers = json.loads(body) if st == 200 else []
        if offers:
            st, _, body = call(base, f"/offers/{offers[0]['id']}/pdf", tok)
            step("5e. ponowne pobranie oferty PDF", st == 200 and body[:4] == b"%PDF", f"{len(body)} B")
        else:
            step("5e. ponowne pobranie oferty PDF", True, "brak ofert w bazie – pominięto")
    finally:
        srv.terminate()
        srv.wait(timeout=10)
    failed = [n for n, ok, _ in results if not ok]
    print("WYNIK:", "wszystkie kroki OK" if not failed else f"błędy: {failed}")
    print("Katalog ćwiczenia:", work)
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
