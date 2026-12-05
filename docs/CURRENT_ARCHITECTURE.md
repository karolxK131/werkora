# CURRENT_ARCHITECTURE – architektura MVP (stan rzeczywisty)

Stan: MVP 0.1.0, zweryfikowany z kodem 2026-12-05. Szczegóły modułów i konfiguracji: TECHNICAL_DOCUMENTATION.md. Schemat bazy: DATABASE_SCHEMA.md.

## 1. Mapa

```
 Przeglądarka (React 19 + TS, Mantine, TanStack Query)
   │  token JWT w localStorage, fetch /api/*
   ▼
 Uvicorn (1 proces, 127.0.0.1:8000)  ── serwuje też frontend/dist (SPA)
   │
 FastAPI app (backend/app/main.py)
   ├── auth.py ............ bcrypt, JWT HS256, zależności ról (admin/estimator/viewer), audit()
   ├── routers/
   │    ├── auth .......... logowanie, użytkownicy, zmiana hasła
   │    ├── settings ...... firma (singleton id=1), logo, rynki, współczynniki, stawki, klienci, dostawcy, szablony
   │    ├── materials ..... materiały, historia cen, import/eksport CSV/XLSX
   │    ├── library ....... normy robocizny, zestawy (+ podgląd ceny)
   │    ├── projects ...... projekty, sekcje, pozycje, składniki, wersje, warianty, kalkulatory
   │    └── offers ........ oferty PDF, XLSX, dashboard, kopia JSON, dziennik
   ├── services/
   │    ├── estimate ...... ORM/JSON → wejście silnika → wynik JSON (jedyny adapter)
   │    ├── catalog ....... snapshot cen i norm do pozycji, wybór ceny, odświeżanie cen
   │    └── versions ...... wersje, przywracanie, duplikowanie, porównanie
   ├── engine/ ............ czysty silnik (Decimal, HALF_UP): calc, labor, cable, switchboard
   ├── exports/ ........... pdf (ReportLab, DejaVu), xlsx (openpyxl)
   └── models.py + db.py .. SQLAlchemy 2 (24 tabele), Alembic (1 migracja)
   │
   ▼
 SQLite: backend/wyceny.db  (u Karola: C:\Users\Karol\Documents\wyceny\backend\wyceny.db, wg notatek)
 Pliki: logo w bazie (BLOB); PDF nie są zapisywane
```

## 2. Przepływ typowej operacji (edycja pozycji)

1. UI: `PATCH /api/items/{id}` z polem (np. ilość).
2. Router: sprawdzenie roli (`editor`), wczytanie projektu z sekcjami, pozycjami i składnikami.
3. Zmiana pola, wpis do `audit_log`.
4. `commit_full`: flush → ponowne wczytanie projektu → przeliczenie silnikiem → zapis sum podręcznych (`total_net` itd.) → commit.
5. Odpowiedź: pełny stan projektu z wynikiem `calculation`. UI podmienia dane w cache TanStack Query.

## 3. Granice odpowiedzialności

| Warstwa | Odpowiada za | Nie robi |
|---|---|---|
| Frontend | wyświetlanie, formularze, wywołania API | żadnych obliczeń finansowych |
| Routery | walidacja wejścia (Pydantic), role, transakcja, dziennik | obliczeń (deleguje do silnika przez serwisy) |
| Serwisy | snapshoty, wybór cen, wersje | – |
| Silnik | cała matematyka kosztorysu i kalkulatorów | dostępu do bazy, HTTP |
| Eksporty | dokumenty z wyniku silnika | własnych obliczeń (poza agregacją listy materiałów) |

## 4. Czego architektura MVP nie ma

Warstwy firm (tenant) i członkostwa, sesji po stronie serwera, magazynu plików, kolejki zadań w tle, wersjonowania API, osobnych środowisk, konteneryzacji, monitoringu, automatycznych kopii. Plan uzupełnienia: TARGET_ARCHITECTURE.md.
