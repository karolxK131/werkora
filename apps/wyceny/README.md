# Wyceny Elektryczne

Program do kosztorysowania, kalkulacji i ofert dla firm elektrycznych (rynek PL; obsługa DE/EUR wyłączona flagą `ENABLED_MARKETS`).

- Backend: Python 3.12+, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (SQLite lokalnie i w testach).
- Frontend: React 19 + TypeScript, Vite, Mantine 7, React Query.
- Dokumentacja: [docs/ARCHITEKTURA.md](docs/ARCHITEKTURA.md), [docs/SILNIK.md](docs/SILNIK.md), [docs/PROJEKT_TESTOWY.md](docs/PROJEKT_TESTOWY.md).

## Uruchomienie

### Windows, lokalnie (SQLite): `start.bat`

Dwuklik `start.bat`. Przy **każdym** starcie skrypt:

1. instaluje pakiety (log: `backend\start.log`),
2. tworzy `backend\.env` z losowym `SECRET_KEY`, jeśli go nie ma (plik poza repozytorium),
3. robi kopię zapasową bazy do `backend\backups` (z weryfikacją; przy błędzie kopii program się nie uruchamia),
4. aktualizuje schemat bazy osobnym poleceniem `python -m app.migrate` (blokada, kontrola kolejności),
5. przy pierwszym starcie zakłada konto `admin@example.com` z **losowym hasłem startowym**, wyświetla je i zapisuje
   w `backend\pierwsze-logowanie.txt` (nie w logu; plik znika po zmianie hasła). Program wymusza zmianę hasła.

Sama aplikacja nigdy nie zmienia schematu bazy – tylko sprawdza jego zgodność (`SCHEMA_CHECK`).
W produkcji migracja jest osobnym krokiem wdrożenia: [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md).

Konto zalogowane dawnym hasłem domyślnym z wersji 0.1.0 również musi zmienić hasło przed dalszą pracą.

### Serwer / development

```bash
# 1. Baza (albo własny PostgreSQL)
docker compose up -d
cp backend/.env.example backend/.env   # uzupełnij SECRET_KEY i DATABASE_URL

# 2. Backend
cd backend
pip install -r requirements.txt
python -m app.migrate
python -m app.seed --admin-email admin@firma.pl --generate-password --demo   # --demo = dane przykładowe
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 3. Frontend
cd ../frontend
npm install
npm run dev        # development: http://localhost:5173 (proxy /api → :8000)
npm run build      # produkcja: backend serwuje frontend/dist pod tym samym adresem
```

Bez `--demo` baza dostaje strukturę (kategorie, normy, czynniki, zestawy, szablony), ale **bez cen i ze stawkami 0**. Ceny i stawki wprowadza firma.

### Konfiguracja

Wszystkie zmienne opisuje [`backend/.env.example`](backend/.env.example). Wartości ze środowiska mają pierwszeństwo
przed plikiem `backend/.env`. Błędna konfiguracja zatrzymuje start z komunikatem. Najważniejsze:

| Zmienna | Opis |
|---|---|
| `APP_ENV` | `development` / `test` / `production`; produkcja wymaga `SECRET_KEY` i PostgreSQL |
| `SECRET_KEY` | klucz podpisu sesji, min. 32 znaki, losowy |
| `DATABASE_URL` | adres bazy (domyślnie `sqlite:///./wyceny.db`) |
| `ENABLED_MARKETS` | rynki dostępne dla użytkowników, domyślnie `PL` |
| `TOKEN_HOURS` | ważność sesji, domyślnie 12 |
| `CORS_ORIGINS` | dozwolone adresy frontendu, rozdzielone przecinkami |
| `BACKUP_DIR`, `BACKUP_KEEP` | katalog kopii SQLite i liczba zachowywanych kopii automatycznych |

### Testy

```bash
cd backend && python -m pytest -q
```

Testy złote silnika (`tests/test_golden.py`) porównują wynik kalkulacji co do grosza z wersją odniesienia 0.1.0.

### Kopie zapasowe

SQLite (instalacja lokalna), z katalogu `backend`:

```bash
python -m app.backup create              # kopia ręczna + manifest (SHA-256, liczby wierszy, sumy projektów)
python -m app.backup list
python -m app.backup verify backups/wyceny-....db
python -m app.backup restore backups/wyceny-....db --yes   # zatrzymaj najpierw aplikację
```

Odtworzenie najpierw sprawdza kopię, zapisuje bieżącą bazę jako kopię „przed-odtworzeniem” i porównuje wynik
z manifestem. Rotacja usuwa tylko najstarsze kopie automatyczne (`start`) ponad `BACKUP_KEEP`.

PostgreSQL: `pg_dump -Fc wyceny > wyceny_$(date +%F).dump`, odtworzenie: `pg_restore -d wyceny plik.dump`
(docelowo PITR, etap 6).

Eksport JSON z panelu (Ustawienia → Kopie zapasowe) służy do wglądu w dane i **nie jest kopią zapasową**.

## Co działa (MVP)

- Logowanie, role admin / kosztorysant / podgląd, zmiana hasła, użytkownicy.
- Panel główny: wskaźniki, wykresy, szacowany przychód.
- Projekty: statusy, wyszukiwanie, duplikowanie, archiwum (miękkie usuwanie i przywracanie), warianty (ekonomiczny / standard / premium).
- Kreator wyceny: pusta, z sekcjami domyślnymi, z szablonu (ze skalowaniem do m²), z innego projektu.
- Kosztorys: sekcje, pozycje z zestawów / materiałów / robocizny, formuły ilości, piętro / pomieszczenie / etap, edycja składników, kopiowanie pozycji.
- Silnik: M/R/S/T/D, narzuty kolejne z wybieralną podstawą, rabaty, ryczałt, ceny stałe, VAT, czas pracy i ekipa.
- Biblioteki: materiały z historią cen per dostawca i waluta, import/eksport CSV/XLSX, normy robocizny z poziomami trudności, czynniki warunków, stawki, zestawy z wersjonowaniem i podglądem.
- Snapshot cen w pozycjach, jawne odświeżanie cen (najpierw tworzy wersję), porównanie dostawców.
- Wersje: tworzenie, przywracanie (z automatyczną kopią), porównanie, historia zmian.
- Kalkulator przewodów i rozdzielnicy.
- Oferty PDF (szczegółowa / uproszczona, PL / DE, logo, kolor, podpis, warunki) powiązane z zamrożoną wersją; koszty wewnętrzne ukryte, chyba że świadomie odkryte. Eksport XLSX.
- Tryb ciemny, układ responsywny, dziennik zdarzeń.
- 34 testy automatyczne, w tym ręcznie przeliczony projekt demo.

## Co zostało do zrobienia

- Przedmiar z rysunków PDF i liczenie symboli.
- Integracje z hurtowniami (API), import GAEB i Datanorm, KNR. **Nie są zaimplementowane i program nie deklaruje z nimi zgodności.**
- Moduł AI (architektura jest przygotowana, funkcji nie ma).
- Rozliczenie powykonawcze (rzeczywiste godziny i koszty).
- Raporty kosztów per piętro / pomieszczenie.
- Edytor szablonów ofert.
- Przywracanie pojedynczej usuniętej pozycji z historii (dane są w dzienniku, brak przycisku).
- Podział kodu frontendu (code splitting).

## Dane demo

Ceny, stawki i normy czasowe w danych demo są **fikcyjne**, oznaczone jako „DEMO” lub „przykładowy”. Nie są cenami rynkowymi ani oficjalnymi normatywami.
