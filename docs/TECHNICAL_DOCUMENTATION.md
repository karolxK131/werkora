# TECHNICAL_DOCUMENTATION – dokumentacja techniczna

Stan: MVP 0.1.0 (archiwum z 2026-12-01), opis zweryfikowany z kodem 2026-12-05. Uzupełnia istniejące `docs/ARCHITEKTURA.md` i `docs/SILNIK.md` w repozytorium aplikacji.

## 1. Stos technologiczny

| Warstwa | Technologia (wersje z plików zależności) |
|---|---|
| Backend | Python 3.12, FastAPI 0.165, Uvicorn 0.54, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.13, PyJWT 2.15, bcrypt 5.0 |
| Dokumenty | ReportLab 5.0 (PDF, czcionki DejaVu w repozytorium), openpyxl 3.1 (XLSX) |
| Baza | PostgreSQL 16 (psycopg 3) lub SQLite (instalacja lokalna, testy) |
| Frontend | React 19, TypeScript 7, Vite 8, Mantine 7, TanStack Query 5, React Router 6, Recharts 2 |
| Testy | pytest 9, httpx (TestClient FastAPI) |

## 2. Struktura kodu

```
wyceny/
├── backend/
│   ├── app/
│   │   ├── main.py          # aplikacja FastAPI, CORS, obsługa błędów, serwowanie frontendu
│   │   ├── auth.py          # bcrypt, JWT, zależności ról, zapis do dziennika
│   │   ├── db.py            # silnik SQLAlchemy, sesja, PRAGMA foreign_keys dla SQLite
│   │   ├── models.py        # 24 tabele (DATABASE_SCHEMA.md)
│   │   ├── util.py          # parser wyrażeń ilości, serializacja
│   │   ├── seed.py, seed_data.py   # katalog startowy i dane DEMO
│   │   ├── engine/          # czysty silnik obliczeń (bez bazy i HTTP)
│   │   │   ├── calc.py      # kosztorys: M/R/S/T/D, narzuty, ceny, VAT, ekipa
│   │   │   ├── labor.py     # czas pracy: poziom trudności, warunki, wydajność
│   │   │   ├── cable.py, switchboard.py  # kalkulatory ilości
│   │   │   ├── rounding.py  # Decimal, ROUND_HALF_UP
│   │   │   └── models.py    # struktury wejścia/wyjścia
│   │   ├── services/
│   │   │   ├── estimate.py  # projekt ORM/JSON → wejście silnika → wynik JSON (jedyny adapter)
│   │   │   ├── catalog.py   # snapshot materiałów/robocizny, wybór ceny, odświeżanie cen
│   │   │   └── versions.py  # wersje, przywracanie, duplikowanie, porównanie
│   │   ├── routers/         # auth, settings, materials, library, projects, offers
│   │   └── exports/         # pdf.py (oferta PL/DE), xlsx.py (kosztorys wewnętrzny)
│   ├── migrations/          # Alembic (1 migracja: 12fab7601da0)
│   └── tests/               # 34 testy
├── frontend/src/
│   ├── api.ts               # klient API, token, formatowanie
│   ├── App.tsx              # routing, układ
│   ├── pages/               # Dashboard, Projects, ProjectEditor (+ project/*Tab), Materials,
│   │                        # Assemblies, Labor, Suppliers, Clients, Templates, Settings, Login
│   └── components/          # CrudPage, Editable
├── docker-compose.yml       # tylko PostgreSQL do developmentu
└── start.bat (w project files) # uruchomienie na Windows z SQLite
```

## 3. Przepływ obliczeń

1. Dodanie pozycji kopiuje do `item_components` cenę materiału (wg `choose_price`: preferowany dostawca projektu, inaczej najniższa aktualna cena w walucie projektu), stawkę zawodu dla rynku projektu i normę czasu. To snapshot: późniejsze zmiany bibliotek nie zmieniają wyceny.
2. Każda zmiana projektu: `project_to_dict` → `dict_to_engine_input` → `calculate_estimate` → `result_to_json`. Wynik wraca w odpowiedzi API (`calculation`), a sumy trafiają do pól podręcznych projektu (`total_net` itd.) dla list i dashboardu.
3. Wersja projektu zapisuje wynik `project_to_dict` (pełny stan) i podsumowanie. PDF i XLSX z wersji liczą wynik od nowa z zapisanego stanu tym samym silnikiem.
4. Oferta tworzy wersję i rekord `offers` z sumami. PDF nie jest zapisywany (MASTER_AUDIT H-01).

Reguły silnika (narzuty kolejne z wybieralną podstawą, ceny stałe, ryczałt, zaokrąglenia): `docs/SILNIK.md` w repozytorium, zgodne z kodem.

## 4. Uwierzytelnianie i role

- `POST /api/auth/login` → JWT (`sub` = id użytkownika, `role`, `exp`). Klucz z `SECRET_KEY`, bez niego losowy przy każdym starcie (wylogowuje po restarcie).
- `current_user` sprawdza token i aktywność konta. `editor` = admin lub estimator, `admin` = tylko admin.
- Frontend przechowuje token w `localStorage` i przy 401 przekierowuje na `/login`.

## 5. Konfiguracja (zmienne środowiskowe)

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./wyceny.db` | adres bazy |
| `SECRET_KEY` | losowy przy starcie | klucz JWT |
| `TOKEN_HOURS` | 12 | ważność sesji |
| `CORS_ORIGINS` | `http://localhost:5173` | dozwolone adresy frontendu |
| `FRONTEND_DIST` | `../frontend/dist` | zbudowany frontend serwowany przez backend |

## 6. Uruchomienie deweloperskie

```bash
cd backend && pip install -r requirements.txt
alembic upgrade head
python -m app.seed --admin-email admin@example.com --admin-password 'Haslo12345' --demo
uvicorn app.main:app --reload
cd ../frontend && npm ci && npm run dev   # http://localhost:5173, proxy /api → :8000
```

Testy: `cd backend && python -m pytest -q`. Build: `cd frontend && npm run build`.

## 7. Ograniczenia znane w tej wersji

Jedna firma na instalację, brak archiwizacji PDF ofert, brak odtwarzania kopii, VAT jedną stawką, brak testów frontendu. Pełna lista z priorytetami: MASTER_AUDIT.md.
